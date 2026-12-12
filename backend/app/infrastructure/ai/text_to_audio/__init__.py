from app.infrastructure.ai.text_to_audio.base import TextToAudioClient
from app.infrastructure.ai.text_to_audio.factory import (
    PROVIDERS,
    Provider,
    build_client,
)
from app.infrastructure.ai.text_to_audio.types import (
    SpeechConfig,
    SpeechError,
    SpeechResult,
)
from app.infrastructure.ai.text_to_audio.voices import (
    resolve_voice,
    speech_config_for_language,
)

__all__ = [
    "PROVIDERS",
    "Provider",
    "SpeechConfig",
    "SpeechError",
    "SpeechResult",
    "TextToAudioClient",
    "build_client",
    "resolve_voice",
    "speech_config_for_language",
]
