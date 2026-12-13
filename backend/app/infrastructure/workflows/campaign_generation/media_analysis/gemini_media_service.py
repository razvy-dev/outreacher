"""Bounded Gemini multimodal (video) analysis service for media graph nodes.

Kept separate from the text ``AIClient`` because the shared message protocol has
no media parts. One call = one video + prompt -> JSON validated against a caller
supplied Pydantic model, with one retry on invalid JSON / truncated output.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from google.genai import Client, errors, types
from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

PROVIDER = "gemini"
SERVICE_VERSION = "1"
_INLINE_LIMIT_BYTES = 18 * 1024 * 1024
_MAX_VIDEO_BYTES = 200 * 1024 * 1024
_FILE_POLL_INTERVAL_S = 2.0
_FILE_POLL_TIMEOUT_S = 120.0
_MAX_TRANSIENT_RETRIES = 5
_MAX_JSON_ATTEMPTS = 2


def _retry_delay(code: str, attempt: int) -> float:
    if code == "provider_rate_limited":
        return float(min(60.0, 10.0 * (2.0**attempt)))
    return float(min(20.0, 2.0 * (2.0**attempt)))


class MediaAnalysisError(Exception):
    """Safe, code-bearing error; ``message`` never contains provider payloads."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class MediaAnalysisUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    thoughts_tokens: int = 0
    total_tokens: int = 0
    calls: int = 0
    elapsed_ms: int = 0
    finish_reasons: list[str] = field(default_factory=list)

    def add(self, response: Any) -> None:
        meta = getattr(response, "usage_metadata", None)
        if meta is not None:
            self.input_tokens += meta.prompt_token_count or 0
            self.output_tokens += meta.candidates_token_count or 0
            self.thoughts_tokens += meta.thoughts_token_count or 0
            self.total_tokens += meta.total_token_count or 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "thoughts_tokens": self.thoughts_tokens,
            "total_tokens": self.total_tokens,
            "calls": self.calls,
            "elapsed_ms": self.elapsed_ms,
            "finish_reasons": self.finish_reasons,
        }


@dataclass(frozen=True)
class MediaAnalysisResult[T: BaseModel]:
    output: T
    usage: MediaAnalysisUsage
    provider: str
    model_version: str


class GeminiMediaAnalysisService:
    """Send one local MP4 plus instructions to Gemini and validate JSON output."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_s: float = 240.0,
        max_output_tokens: int = 32768,
        thinking_level: str | None = "low",
        client: Client | None = None,
        fallback_models: list[str] | None = None,
    ) -> None:
        if not api_key:
            raise MediaAnalysisError("provider_unavailable", "Gemini key missing.")
        self._model = model
        self._fallback_models = [m for m in (fallback_models or []) if m != model]
        self._timeout_s = timeout_s
        self._max_output_tokens = max_output_tokens
        self._thinking_level = thinking_level
        self._client = client or Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=int(timeout_s * 1000)),
        )

    @property
    def model(self) -> str:
        return self._model

    async def analyze_video[T: BaseModel](
        self,
        *,
        video_path: Path,
        instructions: str,
        context: str,
        response_model: type[T],
    ) -> MediaAnalysisResult[T]:
        size = video_path.stat().st_size
        if size <= 0 or size > _MAX_VIDEO_BYTES:
            raise MediaAnalysisError("video_size_out_of_bounds", "Video size invalid.")
        usage = MediaAnalysisUsage()
        started = time.monotonic()
        uploaded: types.File | None = None
        try:
            if size <= _INLINE_LIMIT_BYTES:
                video_part = types.Part.from_bytes(
                    data=video_path.read_bytes(), mime_type="video/mp4"
                )
            else:
                uploaded = await self._upload(video_path)
                assert uploaded.uri is not None
                video_part = types.Part.from_uri(
                    file_uri=uploaded.uri, mime_type="video/mp4"
                )
            output = await self._generate_validated(
                video_part=video_part,
                instructions=instructions,
                context=context,
                response_model=response_model,
                usage=usage,
            )
        finally:
            usage.elapsed_ms = int((time.monotonic() - started) * 1000)
            if uploaded is not None and uploaded.name:
                try:
                    await self._client.aio.files.delete(name=uploaded.name)
                except Exception:  # noqa: BLE001 - best-effort cleanup
                    logger.warning("gemini_file_cleanup_failed")
        return MediaAnalysisResult(
            output=output,
            usage=usage,
            provider=PROVIDER,
            model_version=self._model,
        )

    async def _upload(self, video_path: Path) -> types.File:
        file: types.File | None = None
        for attempt in range(_MAX_TRANSIENT_RETRIES + 1):
            try:
                file = await self._client.aio.files.upload(
                    file=str(video_path),
                    config=types.UploadFileConfig(mime_type="video/mp4"),
                )
                break
            except errors.APIError as exc:
                mapped = _api_error(exc)
                if (
                    mapped.code in {"provider_rate_limited", "provider_error"}
                    and attempt < _MAX_TRANSIENT_RETRIES
                ):
                    delay = _retry_delay(mapped.code, attempt)
                    logger.warning(
                        "gemini_file_upload_retry code=%s attempt=%s delay=%s",
                        mapped.code,
                        attempt + 1,
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise mapped from None
        assert file is not None
        try:
            deadline = time.monotonic() + _FILE_POLL_TIMEOUT_S
            while file.state == types.FileState.PROCESSING:
                if time.monotonic() > deadline:
                    raise MediaAnalysisError(
                        "provider_file_timeout", "Provider file processing timed out."
                    )
                await asyncio.sleep(_FILE_POLL_INTERVAL_S)
                assert file.name is not None
                file = await self._client.aio.files.get(name=file.name)
        except errors.APIError as exc:
            raise _api_error(exc) from None
        if file.state != types.FileState.ACTIVE:
            raise MediaAnalysisError("provider_file_failed", "Provider file failed.")
        return file

    async def _generate_validated[T: BaseModel](
        self,
        *,
        video_part: types.Part,
        instructions: str,
        context: str,
        response_model: type[T],
        usage: MediaAnalysisUsage,
    ) -> T:
        config = types.GenerateContentConfig(
            system_instruction=instructions,
            response_mime_type="application/json",
            response_json_schema=response_model.model_json_schema(),
            max_output_tokens=self._max_output_tokens,
            temperature=0.0,
            thinking_config=(
                types.ThinkingConfig(thinking_level=self._thinking_level)  # type: ignore[arg-type]
                if self._thinking_level
                else None
            ),
        )
        contents = [
            types.Content(role="user", parts=[video_part, types.Part(text=context)])
        ]
        last_code = "provider_invalid_json"
        json_attempts = 0
        transient_attempts = 0
        max_transient_attempts = _MAX_TRANSIENT_RETRIES + len(self._fallback_models)
        while json_attempts < _MAX_JSON_ATTEMPTS:
            try:
                response = await asyncio.wait_for(
                    self._client.aio.models.generate_content(
                        model=self._model, contents=contents, config=config
                    ),
                    timeout=self._timeout_s,
                )
            except TimeoutError:
                if transient_attempts < max_transient_attempts:
                    delay = _retry_delay("provider_timeout", transient_attempts)
                    transient_attempts += 1
                    logger.warning(
                        "gemini_media_timeout; retry attempt=%s delay=%s model=%s",
                        transient_attempts,
                        delay,
                        self._model,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise MediaAnalysisError(
                    "provider_timeout", "Provider call timed out."
                ) from None
            except errors.APIError as exc:
                mapped = _api_error(exc)
                if mapped.code in {"provider_rate_limited", "provider_error"}:
                    if transient_attempts < max_transient_attempts:
                        delay = _retry_delay(mapped.code, transient_attempts)
                        transient_attempts += 1
                        if self._fallback_models:
                            self._model = self._fallback_models.pop(0)
                        logger.warning(
                            "gemini_media_retry code=%s attempt=%s delay=%s model=%s",
                            mapped.code,
                            transient_attempts,
                            delay,
                            self._model,
                        )
                        await asyncio.sleep(delay)
                        continue
                raise mapped from None
            usage.calls += 1
            usage.add(response)
            finish = _finish_reason(response)
            usage.finish_reasons.append(finish)
            text = _response_text(response)
            try:
                return response_model.model_validate(json.loads(text))
            except (ValueError, ValidationError):
                json_attempts += 1
                last_code = (
                    "provider_output_truncated"
                    if finish == "MAX_TOKENS"
                    else "provider_invalid_json"
                )
                logger.warning(
                    "gemini_media_invalid_json attempt=%s finish=%s chars=%s",
                    json_attempts,
                    finish,
                    len(text),
                )
        raise MediaAnalysisError(last_code, "Provider returned invalid JSON twice.")


def _finish_reason(response: Any) -> str:
    try:
        reason = response.candidates[0].finish_reason
    except (AttributeError, IndexError, TypeError):
        return "NONE"
    return str(getattr(reason, "name", reason) or "NONE")


def _response_text(response: Any) -> str:
    try:
        parts = response.candidates[0].content.parts or []
    except (AttributeError, IndexError, TypeError):
        return ""
    return "".join(p.text for p in parts if p.text and not p.thought)


def _api_error(exc: errors.APIError) -> MediaAnalysisError:
    status = getattr(exc, "code", None)
    if status in (401, 403):
        return MediaAnalysisError("provider_auth_failed", "Provider auth failed.")
    if status == 429:
        return MediaAnalysisError("provider_rate_limited", "Provider rate limited.")
    if status == 400:
        return MediaAnalysisError("provider_bad_request", "Provider rejected request.")
    return MediaAnalysisError("provider_error", f"Provider error (status {status}).")
