import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from app.infrastructure.ai.audio_to_text.base import BaseAudioToTextClient
from app.infrastructure.ai.audio_to_text.types import (
    Transcript,
    TranscriptionConfig,
    TranscriptSegment,
    TranscriptWord,
)
from app.infrastructure.ai.elevenlabs import map_error
from app.infrastructure.ai.messages.errors import AIResponseError

SENTENCE_END = (".", "!", "?", "…")


def _group_sentences(words: list[TranscriptWord]) -> list[TranscriptSegment]:
    segments: list[TranscriptSegment] = []
    current: list[TranscriptWord] = []
    for word in words:
        current.append(word)
        if word.text.endswith(SENTENCE_END):
            segments.append(_to_segment(current))
            current = []
    if current:
        segments.append(_to_segment(current))
    return segments


def _to_segment(words: list[TranscriptWord]) -> TranscriptSegment:
    return TranscriptSegment(
        start_s=words[0].start_s,
        end_s=words[-1].end_s,
        text=" ".join(w.text for w in words),
    )


def from_elevenlabs_response(data: Any, timestamps: bool) -> Transcript:
    try:
        text = str(data["text"])
        language = data.get("language_code")
        if not timestamps:
            return Transcript(text=text, language=str(language) if language else None)
        words = [
            TranscriptWord(
                start_s=float(w["start"]),
                end_s=float(w["end"]),
                text=str(w["text"]).strip(),
            )
            for w in data.get("words") or []
            if w.get("type") == "word"
        ]
        return Transcript(
            text=text,
            segments=_group_sentences(words),
            words=words,
            language=str(language) if language else None,
            duration_s=words[-1].end_s if words else None,
        )
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise AIResponseError(
            "Unexpected ElevenLabs transcription response shape"
        ) from exc


class ElevenLabsAudioToTextClient(BaseAudioToTextClient):
    def __init__(
        self,
        sdk: httpx.AsyncClient,
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        super().__init__(sleep=sleep)
        self._sdk = sdk

    async def _transcribe(
        self, audio: bytes, config: TranscriptionConfig
    ) -> Transcript:
        form: dict[str, str] = {
            "model_id": config.model,
            "timestamps_granularity": "word" if config.timestamps else "none",
            "tag_audio_events": "false",
            "diarize": "false",
        }
        if config.language:
            form["language_code"] = config.language
        if config.temperature is not None:
            form["temperature"] = str(config.temperature)

        try:
            response = await self._sdk.post(
                "/v1/speech-to-text",
                data=form,
                files={"file": ("audio.mp3", audio, "audio/mpeg")},
            )
            response.raise_for_status()
            data = response.json()
        except ValueError as exc:
            raise AIResponseError("ElevenLabs returned invalid JSON") from exc
        except Exception as exc:
            mapped = map_error(exc)
            if mapped is None:
                raise
            raise mapped from exc
        return from_elevenlabs_response(data, config.timestamps)
