from typing import Literal, get_args

from app.infrastructure.ai.audio_to_text.base import AudioToTextClient
from app.infrastructure.ai.audio_to_text.providers.elevenlabs import (
    ElevenLabsAudioToTextClient,
)
from app.infrastructure.ai.elevenlabs import build_http_client

Provider = Literal["elevenlabs"]
PROVIDERS: tuple[str, ...] = get_args(Provider)


def build_client(provider: str, api_key: str) -> AudioToTextClient:
    """Build one shared client. Raises ValueError on bad config: call it at startup, not per request.

    The HTTP client has no retries of its own, so BaseAudioToTextClient owns the only retry policy.
    """
    if not api_key:
        raise ValueError("api_key must not be empty")
    if provider == "elevenlabs":
        return ElevenLabsAudioToTextClient(build_http_client(api_key))
    raise ValueError(f"Unknown STT provider {provider!r}; expected one of {PROVIDERS}")
