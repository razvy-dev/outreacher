from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.exceptions import AppError

AudioMode = Literal["replace", "mix"]
DurationPolicy = Literal["match_video", "match_audio", "shortest"]


class VideoGenerationError(AppError):
    """Raised when media probing or FFmpeg video rendering fails."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 422,
        code: str = "video_generation_error",
    ) -> None:
        super().__init__(status_code=status_code, code=code, message=message)


class VideoStreamInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    codec: str
    width: int = Field(ge=0)
    height: int = Field(ge=0)
    fps: float | None = Field(default=None, ge=0.0)
    duration_ms: int | None = Field(default=None, ge=0)


class AudioStreamInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    codec: str
    sample_rate: int | None = Field(default=None, ge=0)
    channels: int | None = Field(default=None, ge=0)
    duration_ms: int | None = Field(default=None, ge=0)


class MediaProbe(BaseModel):
    model_config = ConfigDict(frozen=True)

    format_name: str
    duration_ms: int | None = Field(default=None, ge=0)
    size_bytes: int = Field(ge=0)
    has_video: bool
    has_audio: bool
    video: VideoStreamInfo | None = None
    audio: AudioStreamInfo | None = None


class RenderConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    audio_mode: AudioMode = "replace"
    duration_policy: DurationPolicy = "match_video"
    source_audio_volume: float = Field(default=0.15, ge=0.0, le=1.0)
    voiceover_volume: float = Field(default=1.0, ge=0.0, le=2.0)
    video_codec: str = "libx264"
    audio_codec: str = "aac"
    audio_bitrate: str = "192k"
    preset: str = "medium"
    crf: int = Field(default=23, ge=0, le=51)
    pixel_format: str = "yuv420p"
    faststart: bool = True
    timeout_s: float = Field(default=120.0, gt=0.0)


class RenderResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    output_path: Path
    probe: MediaProbe
    audio_mode: AudioMode
    duration_policy: DurationPolicy
    elapsed_ms: int = Field(ge=0)
