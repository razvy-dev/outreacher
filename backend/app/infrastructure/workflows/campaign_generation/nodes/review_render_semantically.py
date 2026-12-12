"""N23: advisory semantic review of rendered frames/audio against approved intent."""

from __future__ import annotations

from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RenderReviewFrame(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    timestamp_ms: int = Field(ge=0)
    image_path: str = Field(min_length=1, max_length=2048)
    scene_index: int = Field(ge=0)


class RenderReviewInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    organization_id: UUID
    video_asset_id: UUID
    expected_language: str = Field(min_length=2, max_length=8)
    approved_copy: dict[str, str]
    approved_claims: list[str] = Field(default_factory=list, max_length=100)
    prohibited_content: list[str] = Field(default_factory=list, max_length=100)
    brand_constraints: list[str] = Field(default_factory=list, max_length=100)
    cultural_cautions: list[str] = Field(default_factory=list, max_length=100)
    expected_scenes: list[str] = Field(default_factory=list, max_length=120)
    frames: list[RenderReviewFrame] = Field(min_length=1, max_length=120)
    audio_transcript: str = Field(default="", max_length=20000)


class SemanticReviewIssue(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    severity: Literal["critical", "warning", "info"]
    description: str = Field(min_length=1, max_length=3000)
    confidence: Literal["high", "medium", "low", "unknown"] = "unknown"
    frame_timestamp_ms: int | None = Field(default=None, ge=0)
    scene_index: int | None = Field(default=None, ge=0)
    evidence: str | None = Field(default=None, max_length=2000)
    recommended_action: str | None = Field(default=None, max_length=2000)


class SemanticReviewResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["clear", "issues_found", "review_required"]
    issues: list[SemanticReviewIssue] = Field(default_factory=list, max_length=500)
    reviewed_frame_timestamps_ms: list[int] = Field(
        default_factory=list, max_length=120
    )
    warnings: list[str] = Field(default_factory=list, max_length=100)
    advisory_only: Literal[True] = True


class SemanticReviewService(Protocol):
    async def review_render(
        self,
        request: RenderReviewInput,
    ) -> SemanticReviewResult: ...


async def review_render_semantically(
    request: RenderReviewInput,
    *,
    reviewer: SemanticReviewService,
) -> SemanticReviewResult:
    """Review sampled media and preserve subjective uncertainty explicitly."""
    result = await reviewer.review_render(request)
    valid_frames = {frame.timestamp_ms: frame.scene_index for frame in request.frames}
    issues: list[SemanticReviewIssue] = []
    warnings = list(result.warnings)
    for issue in result.issues:
        if issue.frame_timestamp_ms is not None:
            expected_scene = valid_frames.get(issue.frame_timestamp_ms)
            if expected_scene is None:
                warnings.append(
                    "Reviewer returned an issue at an unsampled frame timestamp; location was removed."
                )
                issue = issue.model_copy(
                    update={"frame_timestamp_ms": None, "scene_index": None}
                )
            elif issue.scene_index is not None and issue.scene_index != expected_scene:
                warnings.append(
                    "Reviewer scene index disagreed with the sampled frame map; canonical index used."
                )
                issue = issue.model_copy(update={"scene_index": expected_scene})
            elif issue.scene_index is None:
                issue = issue.model_copy(update={"scene_index": expected_scene})
        issues.append(issue)

    status: Literal["clear", "issues_found", "review_required"] = (
        "issues_found"
        if issues
        else "review_required"
        if any(issue.confidence in {"low", "unknown"} for issue in issues)
        else "clear"
    )
    # Subjective cultural and language judgments remain advisory and require a
    # human even when the automated reviewer reports no located issue.
    warnings.append(
        "Automated semantic review is advisory; human review is still required."
    )
    if not issues:
        status = "review_required"
    return result.model_copy(
        update={
            "status": status,
            "issues": issues,
            "warnings": warnings,
            "reviewed_frame_timestamps_ms": sorted(valid_frames),
        }
    )
