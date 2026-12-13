"""Shared ElevenLabs HTTP plumbing for text_to_audio and audio_to_text."""

from typing import Any

import httpx

from app.infrastructure.ai.messages.errors import (
    AIAuthError,
    AIError,
    AIRateLimitError,
    AIResponseError,
    AITransportError,
)
from app.infrastructure.ai.messages.providers.common import parse_retry_after

BASE_URL = "https://api.elevenlabs.io"


def build_http_client(api_key: str) -> httpx.AsyncClient:
    """One shared client. Timeouts are owned by the Base*Client (asyncio.timeout)."""
    return httpx.AsyncClient(
        base_url=BASE_URL,
        headers={"xi-api-key": api_key},
        timeout=httpx.Timeout(None, connect=10.0),
    )


def _error_status(response: httpx.Response) -> str | None:
    """The `detail.status` code from an ElevenLabs error body, if present (never the message)."""
    try:
        detail: Any = response.json().get("detail")
    except (ValueError, AttributeError):
        return None
    if isinstance(detail, dict):
        status = detail.get("status")
        return status if isinstance(status, str) else None
    return None


def map_error(exc: Exception) -> AIError | None:
    """Translate an httpx exception; None if it is not one. Never uses str(exc)."""
    if isinstance(exc, httpx.HTTPStatusError):
        response = exc.response
        status = response.status_code
        if _error_status(response) in ("quota_exceeded", "insufficient_credits"):
            return AIResponseError(f"ElevenLabs quota exceeded ({status})")
        if status == 429:
            return AIRateLimitError(
                "ElevenLabs rate limit (429)", retry_after_s=parse_retry_after(response)
            )
        if status in (401, 403):
            return AIAuthError(f"ElevenLabs authentication failed ({status})")
        if status in (408, 409) or status >= 500:
            return AITransportError(f"ElevenLabs service error ({status})")
        return AIResponseError(f"ElevenLabs request rejected ({status})")
    if isinstance(exc, httpx.TransportError):
        return AITransportError("ElevenLabs connection failed or timed out")
    return None
