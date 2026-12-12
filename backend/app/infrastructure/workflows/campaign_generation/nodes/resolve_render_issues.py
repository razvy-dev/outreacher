"""N24: apply bounded render fixes and request at most one rerender."""

from __future__ import annotations

from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.infrastructure.workflows.campaign_generation.nodes.review_render_semantically import (
    SemanticReviewIssue,
    SemanticReviewResult,
)

SAFE_FIX_CODES = frozenset(
    {
        "subtitle_interval_out_of_bounds",
        "caption_timing_overlap",
        "known_overlay_safe_zone_violation",
        "deterministic_audio_trim",
    }
)


class RenderIssueFix(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    issue_code: str = Field(min_length=1, max_length=64)
    disposition: Literal[
        "fixed_deterministically", "plan_revision_required", "unresolved"
    ]
    rationale: str = Field(min_length=1, max_length=2000)
    revised_plan_artifact_id: UUID | None = None


class RenderIssueResolutionInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    original_video_asset_id: UUID
    original_video_checksum: str = Field(min_length=64, max_length=64)
    original_plan_artifact_id: UUID
    original_output_hash: str = Field(min_length=64, max_length=64)
    review: SemanticReviewResult
    rerender_count: int = Field(default=0, ge=0, le=1)


class RenderIssueResolutionResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["unchanged", "rerendered", "blocked"]
    rerender_count: int = Field(ge=0, le=1)
    original_video_asset_id: UUID
    original_video_checksum: str
    original_plan_artifact_id: UUID
    original_output_hash: str
    fixes: list[RenderIssueFix] = Field(default_factory=list, max_length=500)
    unresolved_issues: list[SemanticReviewIssue] = Field(
        default_factory=list, max_length=500
    )
    warnings: list[str] = Field(default_factory=list, max_length=100)
    revised_video_asset_id: UUID | None = None
    revised_video_checksum: str | None = Field(
        default=None, min_length=64, max_length=64
    )
    revised_plan_artifact_id: UUID | None = None


class DeterministicRenderRepairService(Protocol):
    async def repair_deterministic_issue(
        self,
        issue: SemanticReviewIssue,
        *,
        video_asset_id: UUID,
    ) -> RenderIssueFix | None: ...


class RenderPlanRepairService(Protocol):
    async def revise_plan_for_issues(
        self,
        issues: list[SemanticReviewIssue],
        *,
        original_plan_artifact_id: UUID,
    ) -> UUID | None: ...


class RenderRetryService(Protocol):
    async def rerender(
        self,
        *,
        revised_plan_artifact_id: UUID,
        supersedes_video_asset_id: UUID,
    ) -> tuple[UUID, str]: ...


async def resolve_render_issues(
    request: RenderIssueResolutionInput,
    *,
    deterministic_repair: DeterministicRenderRepairService,
    plan_repair: RenderPlanRepairService,
    rerender: RenderRetryService,
) -> RenderIssueResolutionResult:
    """Repair known-safe defects or produce one revised render, preserving prior output."""
    if not request.review.issues:
        return RenderIssueResolutionResult(
            status="unchanged",
            rerender_count=request.rerender_count,
            original_video_asset_id=request.original_video_asset_id,
            original_video_checksum=request.original_video_checksum,
            original_plan_artifact_id=request.original_plan_artifact_id,
            original_output_hash=request.original_output_hash,
        )

    fixes: list[RenderIssueFix] = []
    unresolved: list[SemanticReviewIssue] = []
    revision_issues: list[SemanticReviewIssue] = []
    for issue in request.review.issues:
        fix = None
        if issue.code in SAFE_FIX_CODES:
            fix = await deterministic_repair.repair_deterministic_issue(
                issue,
                video_asset_id=request.original_video_asset_id,
            )
        if fix is not None and fix.disposition == "fixed_deterministically":
            fixes.append(fix)
        elif issue.severity == "critical" or issue.code not in SAFE_FIX_CODES:
            revision_issues.append(issue)
        else:
            unresolved.append(issue)

    if unresolved and any(issue.severity == "critical" for issue in unresolved):
        revision_issues.extend(unresolved)
        unresolved = []
    if revision_issues:
        if request.rerender_count >= 1:
            return RenderIssueResolutionResult(
                status="blocked",
                rerender_count=request.rerender_count,
                original_video_asset_id=request.original_video_asset_id,
                original_video_checksum=request.original_video_checksum,
                original_plan_artifact_id=request.original_plan_artifact_id,
                original_output_hash=request.original_output_hash,
                fixes=fixes,
                unresolved_issues=revision_issues,
                warnings=["Rerender limit reached; unresolved issues block delivery."],
            )
        revised_plan_id = await plan_repair.revise_plan_for_issues(
            revision_issues,
            original_plan_artifact_id=request.original_plan_artifact_id,
        )
        if revised_plan_id is None:
            return RenderIssueResolutionResult(
                status="blocked",
                rerender_count=request.rerender_count,
                original_video_asset_id=request.original_video_asset_id,
                original_video_checksum=request.original_video_checksum,
                original_plan_artifact_id=request.original_plan_artifact_id,
                original_output_hash=request.original_output_hash,
                fixes=fixes,
                unresolved_issues=revision_issues,
                warnings=["No valid revised plan could resolve the render issues."],
            )
        revised_asset_id, checksum = await rerender.rerender(
            revised_plan_artifact_id=revised_plan_id,
            supersedes_video_asset_id=request.original_video_asset_id,
        )
        return RenderIssueResolutionResult(
            status="rerendered",
            rerender_count=1,
            original_video_asset_id=request.original_video_asset_id,
            original_video_checksum=request.original_video_checksum,
            original_plan_artifact_id=request.original_plan_artifact_id,
            original_output_hash=request.original_output_hash,
            fixes=fixes,
            unresolved_issues=revision_issues,
            revised_video_asset_id=revised_asset_id,
            revised_video_checksum=checksum,
            revised_plan_artifact_id=revised_plan_id,
        )

    status: Literal["unchanged", "rerendered", "blocked"] = (
        "blocked" if unresolved else "unchanged"
    )
    return RenderIssueResolutionResult(
        status=status,
        rerender_count=request.rerender_count,
        original_video_asset_id=request.original_video_asset_id,
        original_video_checksum=request.original_video_checksum,
        original_plan_artifact_id=request.original_plan_artifact_id,
        original_output_hash=request.original_output_hash,
        fixes=fixes,
        unresolved_issues=unresolved,
        warnings=["Some non-critical issues remain unresolved."] if unresolved else [],
    )
