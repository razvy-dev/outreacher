from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.infrastructure.ai.messages.types import ChatError as SpeechError
from app.infrastructure.ai.messages.types import ErrorKind

__all__ = ["ErrorKind", "SpeechConfig", "SpeechError", "SpeechResult"]

AudioFormat = Literal["mp3"]


class SpeechConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    model: str  # e.g. eleven_multilingual_v2, eleven_v3
    # ElevenLabs voice_id. None = pick automatically for language_code (and gender).
    voice: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]+$")
    language_code: str | None = Field(default=None, pattern=r"^[a-z]{2,3}$")
    gender: Literal["female", "male"] | None = (
        None  # only used for automatic voice choice
    )
    stability: float | None = Field(default=None, ge=0, le=1)
    similarity_boost: float | None = Field(default=None, ge=0, le=1)
    style: float | None = Field(default=None, ge=0, le=1)
    speed: float | None = Field(default=None, ge=0.7, le=1.2)
    max_chars: int = Field(default=5000, gt=0)
    timeout_s: float = Field(default=120, gt=0)
    max_retries: int = Field(default=3, ge=0)

    @model_validator(mode="after")
    def _need_voice_or_language(self) -> SpeechConfig:
        if self.voice is None and self.language_code is None:
            raise ValueError(
                "set voice, or language_code to choose a voice automatically"
            )
        return self


class SpeechResult(BaseModel):
    audio: bytes = b""
    format: AudioFormat = "mp3"
    characters: int = 0
    error: SpeechError | None = None

    @property
    def ok(self) -> bool:
        return self.error is None
