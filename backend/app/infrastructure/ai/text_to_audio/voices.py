from collections.abc import Mapping
from typing import Any

from app.infrastructure.ai.text_to_audio.types import SpeechConfig


def normalize_language(language: str) -> str:
    """'RO', 'ro-RO', 'ro_RO' -> 'ro'. Raises ValueError if not a language code."""
    code = language.strip().lower().replace("_", "-").split("-")[0]
    if not (2 <= len(code) <= 3 and code.isalpha()):
        raise ValueError(f"Invalid language code {language!r}")
    return code


def resolve_voice(language: str, voices: Mapping[str, str], default_voice: str) -> str:
    """Voice id mapped to the language, falling back to default_voice.

    The multilingual models can speak any language with any voice, so the fallback still
    works, but a voice mapped to the language sounds more native.
    """
    normalized = {normalize_language(k): v for k, v in voices.items()}
    return normalized.get(normalize_language(language), default_voice)


def speech_config_for_language(
    language: str,
    *,
    model: str,
    voices: Mapping[str, str],
    default_voice: str,
    **overrides: Any,
) -> SpeechConfig:
    """SpeechConfig with the language set and the voice picked for that language."""
    code = normalize_language(language)
    return SpeechConfig(
        model=model,
        voice=resolve_voice(code, voices, default_voice),
        language_code=code,
        **overrides,
    )
