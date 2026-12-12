from pydantic import BaseModel, ConfigDict, Field

from app.infrastructure.ai.messages.types import ChatError as TranscriptionError
from app.infrastructure.ai.messages.types import ErrorKind

__all__ = [
    "ErrorKind",
    "TranscriptionConfig",
    "TranscriptionError",
    "TranscriptionResult",
]


class TranscriptionConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    model: str
    language: str | None = Field(
        default=None, pattern=r"^[a-z]{2,3}$"
    )  # ISO-639-1, e.g. "ro"
    temperature: float | None = Field(default=None, ge=0, le=1)
    # Word + sentence timecodes, detected language and duration.
    timestamps: bool = False
    max_bytes: int = Field(default=25 * 1024 * 1024, gt=0)
    timeout_s: float = Field(default=120, gt=0)
    max_retries: int = Field(default=3, ge=0)


class TranscriptSegment(BaseModel):
    start_s: float
    end_s: float
    text: str


class TranscriptWord(BaseModel):
    start_s: float
    end_s: float
    text: str


class Transcript(BaseModel):
    """What a provider adapter returns for one successful call."""

    text: str
    segments: list[TranscriptSegment] = Field(default_factory=list)
    words: list[TranscriptWord] = Field(default_factory=list)
    language: str | None = None
    duration_s: float | None = None


class TranscriptionResult(BaseModel):
    text: str = ""
    segments: list[TranscriptSegment] = Field(default_factory=list)
    words: list[TranscriptWord] = Field(default_factory=list)
    language: str | None = None
    duration_s: float | None = None
    audio_bytes: int = 0
    error: TranscriptionError | None = None

    @property
    def ok(self) -> bool:
        return self.error is None
