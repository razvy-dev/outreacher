import asyncio
import logging
import random
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from typing import Protocol

from app.infrastructure.ai.audio_to_text.types import (
    Transcript,
    TranscriptionConfig,
    TranscriptionResult,
)
from app.infrastructure.ai.messages.errors import (
    AIError,
    AIRateLimitError,
    AIResponseError,
    classify,
)

logger = logging.getLogger(__name__)

BACKOFF_BASE_S = 0.5
BACKOFF_CAP_S = 30.0


class AudioToTextClient(Protocol):
    async def transcribe(
        self, audio: bytes, *, config: TranscriptionConfig
    ) -> TranscriptionResult: ...

    async def aclose(self) -> None: ...


class BaseAudioToTextClient(ABC):
    def __init__(self, *, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep):
        self._sleep = sleep

    async def aclose(self) -> None:
        """Release the SDK's HTTP resources; must never raise."""
        sdk = getattr(self, "_sdk", None)
        closer = getattr(sdk, "aclose", None) or getattr(sdk, "close", None)
        if closer is None:
            return
        try:
            await closer()
        except Exception:
            logger.warning("stt client close failed", exc_info=False)

    @abstractmethod
    async def _transcribe(
        self, audio: bytes, config: TranscriptionConfig
    ) -> Transcript:
        """One raw provider call taking mp3 bytes and returning a transcript. May raise anything."""

    async def transcribe(
        self, audio: bytes, *, config: TranscriptionConfig
    ) -> TranscriptionResult:
        try:
            transcript = await self._transcribe_with_retry(audio, config)
        except Exception as exc:
            err = classify(exc)
            logger.warning(
                "stt.transcribe failed kind=%s model=%s", err.kind, config.model
            )
            return TranscriptionResult(error=err.to_chat_error())
        return TranscriptionResult(
            text=transcript.text,
            segments=transcript.segments,
            words=transcript.words,
            language=transcript.language,
            duration_s=transcript.duration_s,
            audio_bytes=len(audio),
        )

    async def _transcribe_with_retry(
        self, audio: bytes, config: TranscriptionConfig
    ) -> Transcript:
        if not audio:
            raise AIError("audio must not be empty")
        if len(audio) > config.max_bytes:
            raise AIError(f"audio exceeds {config.max_bytes} bytes")

        for attempt in range(config.max_retries + 1):
            try:
                async with asyncio.timeout(config.timeout_s):
                    transcript = await self._transcribe(audio, config)
                if not isinstance(transcript.text, str):
                    raise AIResponseError("Provider returned no transcript")
                return transcript.model_copy(update={"text": transcript.text.strip()})
            except Exception as exc:
                err = classify(exc)
                if not err.retryable or attempt >= config.max_retries:
                    raise err from exc
                delay = self._delay(err, attempt)
                logger.info(
                    "stt retry kind=%s attempt=%d delay=%.1fs",
                    err.kind,
                    attempt + 1,
                    delay,
                )
                await self._sleep(delay)
        raise AIError("retry loop exited unexpectedly")

    @staticmethod
    def _delay(err: AIError, attempt: int) -> float:
        if isinstance(err, AIRateLimitError) and err.retry_after_s is not None:
            return min(float(err.retry_after_s), BACKOFF_CAP_S)
        backoff: float = min(BACKOFF_CAP_S, BACKOFF_BASE_S * 2**attempt)
        return backoff * random.uniform(0.5, 1.0)
