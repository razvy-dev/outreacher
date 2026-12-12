"""N15: draft and validate a declarative, timecoded video edit plan."""

from __future__ import annotations

from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

EditOperation = Literal["keep", "trim", "reorder", "overlay", "caption", "mask_crop"]
AudioAction = Literal["keep", "mute", "replace_voiceover", "mix_approved"]


class SourceScene(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    scene_id: str = Field(min_length=1, max_length=128)
    source_asset_id: UUID
    source_start_ms: int = Field(ge=0)
    source_end_ms: int = Field(gt=0)
    representative_frame_ms: int = Field(ge=0)

    @model_validator(mode="after")
    def valid_range(self) -> SourceScene:
        if self.source_end_ms <= self.source_start_ms:
            raise ValueError("Scene source end must be after its start.")
        if (
            not self.source_start_ms
            <= self.representative_frame_ms
            <= self.source_end_ms
        ):
            raise ValueError("Representative frame must fall inside the source scene.")
        return self


class EditPlanContext(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    approved_strategy_artifact_id: UUID
    approved_strategy_hash: str = Field(min_length=64, max_length=64)
    copy_artifact_id: UUID
    source_duration_ms: int = Field(gt=0)
    source_scenes: list[SourceScene] = Field(min_length=1, max_length=120)
    approved_claim_ids: list[str] = Field(default_factory=list, max_length=100)
    evidence_ids: list[str] = Field(default_factory=list, max_length=200)
    allowed_fonts: list[str] = Field(default_factory=list, max_length=100)
    safe_zone: tuple[float, float, float, float] = (0.05, 0.05, 0.9, 0.9)
    requires_non_translation_change: bool = True


class TextOverlay(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    text: str = Field(min_length=1, max_length=2000)
    language_code: str = Field(min_length=2, max_length=8)
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    width: float = Field(gt=0.0, le=1.0)
    height: float = Field(gt=0.0, le=1.0)
    font_family: str = Field(min_length=1, max_length=128)
    font_size_px: int = Field(gt=0, le=300)
    evidence_ids: list[str] = Field(default_factory=list, max_length=30)


class PlannedScene(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source_scene_id: str = Field(min_length=1, max_length=128)
    source_asset_id: UUID
    source_in_ms: int = Field(ge=0)
    source_out_ms: int = Field(gt=0)
    output_start_ms: int = Field(ge=0)
    operation: EditOperation
    audio_action: AudioAction
    overlay: TextOverlay | None = None
    evidence_ids: list[str] = Field(default_factory=list, max_length=30)
    rationale: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def valid_ranges(self) -> PlannedScene:
        if self.source_out_ms <= self.source_in_ms:
            raise ValueError("Scene source out must be after source in.")
        if self.operation in {"overlay", "caption"} and self.overlay is None:
            raise ValueError("Overlay and caption operations require overlay text.")
        if self.operation not in {"overlay", "caption"} and self.overlay is not None:
            raise ValueError("Overlay text requires overlay or caption operation.")
        return self

    @property
    def duration_ms(self) -> int:
        return self.source_out_ms - self.source_in_ms


class VideoEditPlan(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["1"] = "1"
    strategy_artifact_id: UUID
    copy_artifact_id: UUID
    scenes: list[PlannedScene] = Field(min_length=1, max_length=120)
    output_duration_ms: int = Field(gt=0)
    end_card_asset_id: UUID | None = None
    end_card_cta: str | None = Field(default=None, max_length=1000)
    non_translation_change: str | None = Field(default=None, max_length=2000)
    warnings: list[str] = Field(default_factory=list, max_length=100)


class EditPlanDraftingService(Protocol):
    async def draft_video_edit_plan(
        self, context: EditPlanContext
    ) -> VideoEditPlan: ...


class EditPlanIssue(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=2000)
    scene_id: str | None = Field(default=None, max_length=128)


class ValidatedVideoEditPlan(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    plan: VideoEditPlan
    issues: list[EditPlanIssue] = Field(default_factory=list, max_length=200)
    status: Literal["valid", "blocked", "review_required"]


class EditPlanValidationError(ValueError):
    def __init__(self, result: ValidatedVideoEditPlan) -> None:
        super().__init__("Video edit plan failed deterministic validation.")
        self.result = result


def validate_edit_plan(
    context: EditPlanContext,
    plan: VideoEditPlan,
) -> ValidatedVideoEditPlan:
    issues: list[EditPlanIssue] = []
    scenes_by_id = {scene.scene_id: scene for scene in context.source_scenes}
    allowed_evidence = set(context.evidence_ids)
    cursor_ms = 0
    for item in plan.scenes:
        source_scene = scenes_by_id.get(item.source_scene_id)
        if source_scene is None or source_scene.source_asset_id != item.source_asset_id:
            issues.append(
                EditPlanIssue(
                    code="unknown_source_scene",
                    message="Edit plan references a scene or asset outside the inspected source.",
                    scene_id=item.source_scene_id,
                )
            )
            continue
        if (
            item.source_in_ms < source_scene.source_start_ms
            or item.source_out_ms > source_scene.source_end_ms
            or item.source_out_ms > context.source_duration_ms
        ):
            issues.append(
                EditPlanIssue(
                    code="source_range_out_of_bounds",
                    message="Planned source range is outside its inspected scene.",
                    scene_id=item.source_scene_id,
                )
            )
        if item.output_start_ms != cursor_ms:
            issues.append(
                EditPlanIssue(
                    code="timeline_gap_or_overlap",
                    message="Scene output ranges must be contiguous and non-overlapping.",
                    scene_id=item.source_scene_id,
                )
            )
        cursor_ms = item.output_start_ms + item.duration_ms
        unknown_refs = set(item.evidence_ids) - allowed_evidence
        if unknown_refs:
            issues.append(
                EditPlanIssue(
                    code="unknown_evidence_reference",
                    message="Scene uses evidence outside the approved context.",
                    scene_id=item.source_scene_id,
                )
            )
        if item.overlay:
            overlay = item.overlay
            x, y, width, height = context.safe_zone
            if (
                overlay.x < x
                or overlay.y < y
                or overlay.x + overlay.width > x + width
                or overlay.y + overlay.height > y + height
            ):
                issues.append(
                    EditPlanIssue(
                        code="overlay_outside_safe_zone",
                        message="Text overlay falls outside the configured safe zone.",
                        scene_id=item.source_scene_id,
                    )
                )
            if (
                context.allowed_fonts
                and overlay.font_family not in context.allowed_fonts
            ):
                issues.append(
                    EditPlanIssue(
                        code="font_not_available",
                        message="Text overlay uses a font not present in the approved font list.",
                        scene_id=item.source_scene_id,
                    )
                )

    if cursor_ms != plan.output_duration_ms:
        issues.append(
            EditPlanIssue(
                code="output_duration_mismatch",
                message="Declared output duration does not match the scene timeline.",
            )
        )
    if plan.strategy_artifact_id != context.approved_strategy_artifact_id:
        issues.append(
            EditPlanIssue(
                code="strategy_version_mismatch",
                message="Edit plan does not reference the approved strategy artifact.",
            )
        )
    if plan.copy_artifact_id != context.copy_artifact_id:
        issues.append(
            EditPlanIssue(
                code="copy_version_mismatch",
                message="Edit plan does not reference the supplied localized copy artifact.",
            )
        )
    if context.requires_non_translation_change and not plan.non_translation_change:
        issues.append(
            EditPlanIssue(
                code="non_translation_change_missing",
                message="Plan must include an approved change beyond literal translation.",
            )
        )
    status: Literal["valid", "blocked", "review_required"] = (
        "blocked" if issues else "review_required" if plan.warnings else "valid"
    )
    return ValidatedVideoEditPlan(plan=plan, issues=issues, status=status)


async def plan_video_edit(
    context: EditPlanContext,
    *,
    planner: EditPlanDraftingService,
) -> ValidatedVideoEditPlan:
    plan = await planner.draft_video_edit_plan(context)
    result = validate_edit_plan(context, plan)
    if result.status == "blocked":
        raise EditPlanValidationError(result)
    return result
