import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from app.infrastructure.ai.elevenlabs import map_error
from app.infrastructure.ai.messages.errors import AIResponseError
from app.infrastructure.ai.text_to_audio.base import BaseTextToAudioClient
from app.infrastructure.ai.text_to_audio.providers.elevenlabs_voices import (
    VoiceResolver,
)
from app.infrastructure.ai.text_to_audio.types import SpeechConfig

OUTPUT_FORMAT = "mp3_44100_128"


class ElevenLabsTextToAudioClient(BaseTextToAudioClient):
    def __init__(
        self,
        sdk: httpx.AsyncClient,
        *,
        fallback_voice: str | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        super().__init__(sleep=sleep)
        self._sdk = sdk
        self._fallback_voice = fallback_voice
        self._voices = VoiceResolver(sdk)

    async def _pick_voice(self, config: SpeechConfig) -> str:
        if config.voice:
            return config.voice
        language = config.language_code or ""
        try:
            voice = await self._voices.resolve(language, config.gender)
        except Exception as exc:
            mapped = map_error(exc)
            if mapped is None:
                raise
            raise mapped from exc
        voice = voice or self._fallback_voice
        if voice is None:
            raise AIResponseError(
                f"No ElevenLabs voice found for language {language!r}"
            )
        return voice

    async def _synthesize(self, text: str, config: SpeechConfig) -> bytes:
        voice_settings: dict[str, Any] = {}
        if config.stability is not None:
            voice_settings["stability"] = config.stability
        if config.similarity_boost is not None:
            voice_settings["similarity_boost"] = config.similarity_boost
        if config.style is not None:
            voice_settings["style"] = config.style
        if config.speed is not None:
            voice_settings["speed"] = config.speed

        body: dict[str, Any] = {"text": text, "model_id": config.model}
        if voice_settings:
            body["voice_settings"] = voice_settings
        if config.language_code:
            body["language_code"] = config.language_code

        voice = await self._pick_voice(config)
        try:
            response = await self._sdk.post(
                f"/v1/text-to-speech/{voice}",
                params={"output_format": OUTPUT_FORMAT},
                json=body,
            )
            response.raise_for_status()
        except Exception as exc:
            mapped = map_error(exc)
            if mapped is None:
                raise
            raise mapped from exc
        return response.content
