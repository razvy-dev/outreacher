import asyncio
from collections.abc import Awaitable, Callable

from openai import AsyncOpenAI

from app.infrastructure.ai.messages.providers.openai import map_error
from app.infrastructure.ai.text_to_audio.base import BaseTextToAudioClient
from app.infrastructure.ai.text_to_audio.types import SpeechConfig

# Generic stock voices OpenAI ships for every account (never a cloned voice).
DEFAULT_FEMALE_VOICE = "coral"
DEFAULT_MALE_VOICE = "ash"
OPENAI_VOICES = frozenset(
    {
        "alloy",
        "ash",
        "ballad",
        "coral",
        "echo",
        "fable",
        "nova",
        "onyx",
        "sage",
        "shimmer",
        "verse",
    }
)

_LANGUAGE_NAMES = {
    "bg": "Bulgarian",
    "ro": "Romanian",
    "en": "English",
    "de": "German",
    "fr": "French",
    "es": "Spanish",
    "it": "Italian",
    "pl": "Polish",
    "pt": "Portuguese",
    "nl": "Dutch",
    "cs": "Czech",
    "hu": "Hungarian",
    "el": "Greek",
    "tr": "Turkish",
    "sr": "Serbian",
    "hr": "Croatian",
    "uk": "Ukrainian",
    "ru": "Russian",
}


def ad_read_instructions(language_code: str | None) -> str:
    """Style prompt for gpt-4o-mini-tts: a natural, energetic short-form ad read."""
    language = _LANGUAGE_NAMES.get((language_code or "").lower())
    spoken = (
        f"Speak {language} like a native speaker, with natural local pronunciation "
        "and no foreign accent. "
        if language
        else "Speak in the language of the text with natural native pronunciation. "
    )
    return (
        f"{spoken}Deliver a warm, upbeat, energetic ad read for a short social "
        "video: conversational, confident, brisk pacing, clear diction, natural "
        "emphasis on key words, short pauses between sentences. Read the text "
        "exactly as written; do not add, skip or translate anything."
    )


class OpenAITextToAudioClient(BaseTextToAudioClient):
    def __init__(
        self,
        sdk: AsyncOpenAI,
        *,
        fallback_voice: str | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        super().__init__(sleep=sleep)
        self._sdk = sdk
        self._fallback_voice = fallback_voice

    def pick_voice(self, config: SpeechConfig) -> str:
        if config.voice:
            return config.voice
        if config.gender == "male":
            return DEFAULT_MALE_VOICE
        return self._fallback_voice or DEFAULT_FEMALE_VOICE

    async def _synthesize(self, text: str, config: SpeechConfig) -> bytes:
        voice = self.pick_voice(config)
        try:
            response = await self._sdk.audio.speech.create(
                model=config.model,
                voice=voice,
                input=text,
                response_format="mp3",
                instructions=ad_read_instructions(config.language_code),
                timeout=config.timeout_s,
            )
            return response.content
        except Exception as exc:
            mapped = map_error(exc)
            if mapped is None:
                raise
            raise mapped from exc
