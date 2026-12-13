"""Runway Aleph (video-to-video) adapter: edit a short clip from a text prompt.

Provider SDK/HTTP logic only (AGENTS.md); cutting, caching and compositing live
in ``media_render.aleph_text_edit``. API: ``POST /v1/video_to_video`` with
``model``, ``videoUri`` and ``promptText``, then ``GET /v1/tasks/{id}`` until
``SUCCEEDED``; ``output[0]`` is a short-lived URL that is downloaded at once.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import time
from pathlib import Path
from typing import Protocol

import httpx

logger = logging.getLogger(__name__)

# Data URIs are capped at 5 MB encoded (~3.3 MB raw); larger clips are uploaded.
DATA_URI_MAX_RAW_BYTES = 3_200_000
POLL_INTERVAL_S = 5.0  # Runway asks for no faster polling than every 5 s
MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024
PROMPT_MAX_CHARS = 1000
MAX_TASK_ATTEMPTS = 2


class TextEditError(Exception):
    """Provider failure with a stable code and a log-safe message."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class VideoTextEditor(Protocol):
    """Edits one clip (2-30 s) according to a prompt and writes the result."""

    @property
    def model(self) -> str: ...

    async def edit(
        self, *, clip_path: Path, prompt: str, output_path: Path
    ) -> None: ...


class RunwayAlephEditor:
    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.dev.runwayml.com",
        api_version: str = "2024-11-06",
        model: str = "aleph2",
        timeout_s: float = 900.0,
    ) -> None:
        self._headers = {
            "Authorization": f"Bearer {api_key}",
            "X-Runway-Version": api_version,
        }
        self._base = base_url.rstrip("/")
        self._model = model
        self._timeout_s = timeout_s

    @property
    def model(self) -> str:
        return self._model

    async def edit(self, *, clip_path: Path, prompt: str, output_path: Path) -> None:
        async with httpx.AsyncClient(timeout=httpx.Timeout(60.0)) as client:
            video_uri = await self._video_uri(client, clip_path)
            for attempt in range(1, MAX_TASK_ATTEMPTS + 1):
                task_id = await self._create_task(client, video_uri, prompt)
                try:
                    output_url = await self._wait(client, task_id)
                    break
                except TextEditError as exc:
                    # Provider-side internal failures are refunded and often
                    # transient: retry once; anything else is final.
                    if "internal" not in exc.code or attempt == MAX_TASK_ATTEMPTS:
                        raise
                    logger.warning(
                        "runway aleph task %s failed internally; retrying", task_id
                    )
            await self._download(client, output_url, output_path)

    async def _video_uri(self, client: httpx.AsyncClient, clip_path: Path) -> str:
        data = await asyncio.to_thread(clip_path.read_bytes)
        if len(data) <= DATA_URI_MAX_RAW_BYTES:
            return "data:video/mp4;base64," + base64.b64encode(data).decode("ascii")
        resp = await client.post(
            f"{self._base}/v1/uploads",
            headers=self._headers,
            json={"filename": "segment.mp4", "type": "ephemeral"},
        )
        self._raise_for(resp, "runway_upload_failed")
        body = resp.json()
        try:
            upload_url, fields, runway_uri = (
                body["uploadUrl"],
                body.get("fields") or {},
                body["runwayUri"],
            )
        except KeyError as exc:
            raise TextEditError(
                "runway_upload_failed", "Upload response is missing fields."
            ) from exc
        put = await client.post(
            upload_url,
            data={str(k): str(v) for k, v in fields.items()},
            files={"file": ("segment.mp4", data, "video/mp4")},
            timeout=httpx.Timeout(300.0),
        )
        if put.status_code >= 300:
            raise TextEditError(
                "runway_upload_failed", f"Upload POST returned {put.status_code}."
            )
        return str(runway_uri)

    async def _create_task(
        self, client: httpx.AsyncClient, video_uri: str, prompt: str
    ) -> str:
        resp = await client.post(
            f"{self._base}/v1/video_to_video",
            headers=self._headers,
            json={
                "model": self._model,
                "videoUri": video_uri,
                "promptText": prompt[:PROMPT_MAX_CHARS],
            },
        )
        self._raise_for(resp, "runway_task_rejected")
        task_id = resp.json().get("id")
        if not task_id:
            raise TextEditError("runway_task_rejected", "Task response has no id.")
        logger.info("runway aleph task created id=%s", task_id)
        return str(task_id)

    async def _wait(self, client: httpx.AsyncClient, task_id: str) -> str:
        deadline = time.monotonic() + self._timeout_s
        while True:
            await asyncio.sleep(POLL_INTERVAL_S)
            resp = await client.get(
                f"{self._base}/v1/tasks/{task_id}", headers=self._headers
            )
            self._raise_for(resp, "runway_poll_failed")
            body = resp.json()
            status = body.get("status")
            if status == "SUCCEEDED":
                outputs = body.get("output") or []
                if not outputs:
                    raise TextEditError("runway_no_output", "Task has no output.")
                logger.info(
                    "runway aleph task done id=%s cost=%s", task_id, body.get("cost")
                )
                return str(outputs[0])
            if status in {"FAILED", "CANCELLED"}:
                code = str(body.get("failureCode") or status).lower()
                raise TextEditError(
                    f"runway_{code}"[:64],
                    str(body.get("failure") or status)[:300],
                )
            if time.monotonic() > deadline:
                raise TextEditError("runway_timeout", f"Task {task_id} timed out.")

    async def _download(
        self, client: httpx.AsyncClient, url: str, output_path: Path
    ) -> None:
        async with client.stream(
            "GET", url, timeout=httpx.Timeout(300.0), follow_redirects=True
        ) as resp:
            if resp.status_code >= 300:
                raise TextEditError(
                    "runway_download_failed", f"Download returned {resp.status_code}."
                )
            size = 0
            with output_path.open("wb") as fh:
                async for chunk in resp.aiter_bytes():
                    size += len(chunk)
                    if size > MAX_DOWNLOAD_BYTES:
                        raise TextEditError(
                            "runway_download_too_large", "Output exceeds size cap."
                        )
                    fh.write(chunk)

    @staticmethod
    def _raise_for(resp: httpx.Response, code: str) -> None:
        if resp.status_code < 300:
            return
        detail = ""
        try:
            body = resp.json()
            detail = str(body.get("error") or body.get("message") or body)[:300]
        except ValueError:
            detail = resp.text[:300]
        raise TextEditError(code, f"HTTP {resp.status_code}: {detail}")
