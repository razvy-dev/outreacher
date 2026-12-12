from typing import Literal, get_args

from openai import AsyncOpenAI

from app.infrastructure.ai.elevenlabs import build_http_client
from app.infrastructure.ai.text_to_audio.base import TextToAudioClient
from app.infrastructure.ai.text_to_audio.providers.elevenlabs import (
    ElevenLabsTextToAudioClient,
)
from app.infrastructure.ai.text_to_audio.providers.openai import (
    OpenAITextToAudioClient,
)

Provider = Literal["elevenlabs", "openai"]
PROVIDERS: tuple[str, ...] = get_args(Provider)


def build_client(
    provider: str, api_key: str, *, fallback_voice: str | None = None
) -> TextToAudioClient:
    """Build one shared client. Raises ValueError on bad config: call it at startup, not per request.

    The HTTP client has no retries of its own, so BaseTextToAudioClient owns the only retry policy.
    """
    if not api_key:
        raise ValueError("api_key must not be empty")
    if provider == "elevenlabs":
        return ElevenLabsTextToAudioClient(
            build_http_client(api_key), fallback_voice=fallback_voice
        )
    if provider == "openai":
        return OpenAITextToAudioClient(
            AsyncOpenAI(api_key=api_key, max_retries=0), fallback_voice=fallback_voice
        )
    raise ValueError(f"Unknown TTS provider {provider!r}; expected one of {PROVIDERS}")
