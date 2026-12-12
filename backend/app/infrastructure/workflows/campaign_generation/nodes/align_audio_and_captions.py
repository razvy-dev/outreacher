"""N20: align approved narration and caption cues to the edit-plan timeline."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.infrastructure.workflows.campaign_generation.nodes.plan_video_edit import (
    AudioAction,
    VideoEditPlan,
)


class TimedCaption(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=2000)
    scene_index: int = Field(ge=0)

    @model_validator(mode="after")
    def valid_duration(self) -> TimedCaption:
        if self.end_ms <= self.start_ms:
            raise ValueError("Caption end must be after its start.")
        return self


class AudioAlignmentInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    edit_plan: VideoEditPlan
    voiceover_asset_id: UUID | None = None
    approved_voiceover_script: str | None = Field(default=None, max_length=20000)
    source_speech_is_intelligible: bool = False
    source_audio_separation_available: bool = False
    max_caption_chars: int = Field(default=42, ge=10, le=120)
    min_reading_speed_cps: float = Field(default=8.0, gt=0, le=40)
    max_reading_speed_cps: float = Field(default=20.0, gt=0, le=60)


class WordTiming(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    word: str = Field(min_length=1, max_length=128)


class ForcedAlignmentService(Protocol):
    async def align(
        self,
        *,
        audio_asset_id: UUID,
        text: str,
        duration_ms: int,
    ) -> list[WordTiming]: ...


class AudioAlignmentIssue(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    severity: str = "warning"
    message: str = Field(min_length=1, max_length=2000)


class AudioAlignmentResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: str
    voiceover_asset_id: UUID | None = None
    captions: list[TimedCaption] = Field(default_factory=list, max_length=1000)
    scene_audio_actions: list[AudioAction] = Field(default_factory=list, max_length=120)
    issues: list[AudioAlignmentIssue] = Field(default_factory=list, max_length=100)
    warnings: list[str] = Field(default_factory=list, max_length=100)


def _caption_cues(
    words: list[WordTiming],
    *,
    scene_ranges: list[tuple[int, int]],
    max_chars: int,
    min_cps: float,
    max_cps: float,
) -> tuple[list[TimedCaption], list[str]]:
    cues: list[TimedCaption] = []
    warnings: list[str] = []
    chunk: list[WordTiming] = []

    def flush() -> None:
        if not chunk:
            return
        start, end = chunk[0].start_ms, chunk[-1].end_ms
        text = " ".join(item.word for item in chunk)
        scene_index = next(
            (
                i
                for i, (scene_start, scene_end) in enumerate(scene_ranges)
                if scene_start <= start < scene_end
            ),
            max(0, len(scene_ranges) - 1),
        )
        speed = len(text) / max((end - start) / 1000, 0.001)
        if speed < min_cps or speed > max_cps:
            warnings.append(
                f"Caption reading speed {speed:.1f} chars/s is outside the configured range."
            )
        cues.append(
            TimedCaption(start_ms=start, end_ms=end, text=text, scene_index=scene_index)
        )
        chunk.clear()

    previous_end = -1
    for word in words:
        if word.end_ms <= word.start_ms or word.start_ms < previous_end:
            warnings.append(
                "Word alignment contains invalid or overlapping timestamps."
            )
            continue
        if chunk and (
            len(" ".join(item.word for item in [*chunk, word])) > max_chars
            or any(start <= word.start_ms < end for start, end in scene_ranges)
            and not any(start <= chunk[0].start_ms < end for start, end in scene_ranges)
        ):
            flush()
        chunk.append(word)
        previous_end = word.end_ms
    flush()
    return cues, warnings


async def align_audio_and_captions(
    request: AudioAlignmentInput,
    *,
    aligner: ForcedAlignmentService | None = None,
) -> AudioAlignmentResult:
    actions = [scene.audio_action for scene in request.edit_plan.scenes]
    issues: list[AudioAlignmentIssue] = []
    warnings: list[str] = []
    if (
        request.source_speech_is_intelligible
        and not request.source_audio_separation_available
    ):
        if not all(action in {"mute", "replace_voiceover"} for action in actions):
            issues.append(
                AudioAlignmentIssue(
                    code="source_speech_audio_conflict",
                    severity="critical",
                    message="Intelligible source speech must be muted or replaced when separation is unavailable.",
                )
            )

    if request.voiceover_asset_id is None:
        return AudioAlignmentResult(
            status="blocked" if issues else "review_required",
            scene_audio_actions=actions,
            issues=issues,
            warnings=[
                *warnings,
                "No approved voiceover asset was supplied; generated captions are unavailable.",
            ],
        )
    if not request.approved_voiceover_script or aligner is None:
        return AudioAlignmentResult(
            status="blocked" if issues else "review_required",
            voiceover_asset_id=request.voiceover_asset_id,
            scene_audio_actions=actions,
            issues=issues,
            warnings=[
                *warnings,
                "Voiceover timing requires the approved script and an alignment provider.",
            ],
        )

    scene_ranges: list[tuple[int, int]] = []
    cursor = 0
    for scene in request.edit_plan.scenes:
        end = cursor + scene.duration_ms
        scene_ranges.append((cursor, end))
        cursor = end
    words = await aligner.align(
        audio_asset_id=request.voiceover_asset_id,
        text=request.approved_voiceover_script,
        duration_ms=request.edit_plan.output_duration_ms,
    )
    captions, caption_warnings = _caption_cues(
        words,
        scene_ranges=scene_ranges,
        max_chars=request.max_caption_chars,
        min_cps=request.min_reading_speed_cps,
        max_cps=request.max_reading_speed_cps,
    )
    for cue in captions:
        if cue.end_ms > request.edit_plan.output_duration_ms:
            issues.append(
                AudioAlignmentIssue(
                    code="caption_outside_timeline",
                    severity="critical",
                    message="Aligned caption extends beyond the approved output timeline.",
                )
            )
    return AudioAlignmentResult(
        status="blocked"
        if any(item.severity == "critical" for item in issues)
        else "ready",
        voiceover_asset_id=request.voiceover_asset_id,
        captions=captions,
        scene_audio_actions=actions,
        issues=issues,
        warnings=[*warnings, *caption_warnings],
    )
