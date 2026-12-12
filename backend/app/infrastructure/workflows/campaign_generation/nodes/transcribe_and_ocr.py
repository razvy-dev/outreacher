"""N03: timestamped speech transcription and on-screen text extraction."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.infrastructure.ai.audio_to_text.types import (
    TranscriptionConfig,
    TranscriptionResult,
)
from app.infrastructure.generate_video.probe import probe_media
from app.infrastructure.generate_video.types import VideoGenerationError
from app.infrastructure.workflows.campaign_generation.nodes.inspect_source_media import (
    SceneCandidate,
    SourceMediaInspection,
)


class SpeechSpan(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=5000)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class TextBox(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=2000)
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    width: float = Field(gt=0.0, le=1.0)
    height: float = Field(gt=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)


class OcrFrameInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    timestamp_ms: int = Field(ge=0)
    image_path: Path


class OcrFrameResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    timestamp_ms: int = Field(ge=0)
    text_boxes: list[TextBox] = Field(default_factory=list, max_length=100)


class OcrService(Protocol):
    async def recognize(self, frame: OcrFrameInput) -> OcrFrameResult: ...


class TranscriptionService(Protocol):
    async def transcribe(
        self, audio: bytes, config: TranscriptionConfig
    ) -> TranscriptionResult: ...


class TranscriptOcrResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    transcript: list[SpeechSpan] = Field(default_factory=list, max_length=10000)
    on_screen_text: list[TextBox] = Field(default_factory=list, max_length=10000)
    low_confidence_spans: list[SpeechSpan] = Field(
        default_factory=list, max_length=10000
    )
    detected_language: str | None = Field(default=None, max_length=8)
    warnings: list[str] = Field(default_factory=list, max_length=50)


async def _extract_audio(path: Path, *, timeout_s: float) -> bytes:
    command = [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-i",
        str(path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-f",
        "mp3",
        "pipe:1",
    ]
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise VideoGenerationError(
            "ffmpeg executable not found in PATH",
            status_code=503,
            code="ffmpeg_not_found",
        ) from exc
    try:
        audio, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout_s)
    except TimeoutError as exc:
        process.kill()
        await process.wait()
        raise VideoGenerationError(
            "Audio extraction timed out.",
            status_code=504,
            code="audio_extraction_timeout",
        ) from exc
    if process.returncode != 0 or not audio:
        detail = stderr.decode("utf-8", errors="replace")[-1000:].strip()
        raise VideoGenerationError(
            f"Could not extract source audio: {detail or 'empty audio'}",
            status_code=422,
            code="audio_extraction_failed",
        )
    return audio


def _speech_spans(result: TranscriptionResult) -> list[SpeechSpan]:
    spans = [
        SpeechSpan(
            start_ms=max(0, round(segment.start_s * 1000)),
            end_ms=max(1, round(segment.end_s * 1000)),
            text=segment.text.strip(),
        )
        for segment in result.segments
        if segment.text.strip() and segment.end_s > segment.start_s
    ]
    if spans:
        return spans
    if result.text.strip():
        return [
            SpeechSpan(
                start_ms=0,
                end_ms=max(1, round((result.duration_s or 0.001) * 1000)),
                text=result.text.strip(),
            )
        ]
    return []


async def transcribe_and_ocr(
    media_path: str | Path,
    inspection: SourceMediaInspection,
    *,
    transcriber: TranscriptionService,
    ocr: OcrService,
    transcription_config: TranscriptionConfig,
    frame_extractor: Callable[
        [Path, Sequence[SceneCandidate]], Awaitable[list[OcrFrameInput]]
    ],
    audio_timeout_s: float = 120.0,
    low_confidence_threshold: float = 0.65,
) -> TranscriptOcrResult:
    """Transcribe source speech and OCR bounded representative frames.

    `frame_extractor` must be an injected async callable accepting a media path
    and timestamps and returning OcrFrameInput records. Keeping frame decoding
    injected avoids hidden file/layout policy in this provider adapter.
    """
    path = Path(media_path)
    probe = await probe_media(path)
    warnings: list[str] = []
    spans: list[SpeechSpan] = []
    detected_language: str | None = None

    if probe.has_audio:
        audio = await _extract_audio(path, timeout_s=audio_timeout_s)
        transcription = await transcriber.transcribe(audio, transcription_config)
        if not transcription.ok:
            detail = (
                transcription.error.message
                if transcription.error
                else "Unknown provider error."
            )
            warnings.append(f"Speech transcription unavailable: {detail}")
        else:
            spans = _speech_spans(transcription)
            detected_language = transcription.language
    else:
        warnings.append("Source video has no audio; speech transcription was skipped.")

    if not callable(frame_extractor):
        raise TypeError("frame_extractor must be an async callable")
    frame_inputs = await frame_extractor(path, inspection.scene_candidates)
    ocr_results = await asyncio.gather(
        *(ocr.recognize(frame) for frame in frame_inputs)
    )
    text_boxes = [box for result in ocr_results for box in result.text_boxes]
    if not text_boxes:
        warnings.append("No on-screen text was detected in sampled frames.")

    low_confidence = [
        span
        for span in spans
        if span.confidence is not None and span.confidence < low_confidence_threshold
    ]
    return TranscriptOcrResult(
        transcript=spans,
        on_screen_text=text_boxes,
        low_confidence_spans=low_confidence,
        detected_language=detected_language,
        warnings=warnings,
    )
