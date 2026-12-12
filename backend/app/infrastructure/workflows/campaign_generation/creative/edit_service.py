"""N15 service: media analysis + strategy + localized copy -> plan -> shared EDL."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.infrastructure.workflows.campaign_generation.creative.edl import (
    CAPTION_FONT,
    BuiltPlan,
    EdlSelfCheck,
    build_video_edit_plan,
    self_check,
    to_edit_decision_list,
)
from app.infrastructure.workflows.campaign_generation.creative.inputs import (
    ApprovedStrategy,
    PlacementContext,
    SourceMedia,
    SourceText,
)
from app.infrastructure.workflows.campaign_generation.creative.llm import (
    CreativeLLM,
    EditBriefResponse,
)
from app.infrastructure.workflows.campaign_generation.nodes.plan_video_edit import (
    EditPlanContext,
    EditPlanValidationError,
    ValidatedVideoEditPlan,
    VideoEditPlan,
    plan_video_edit,
)

_TASK = "Follow the Task section of the system prompt for this input."


class LLMEditPlanner:
    """Implements Alex's ``EditPlanDraftingService``: model brief -> deterministic plan."""

    def __init__(
        self,
        llm: CreativeLLM,
        *,
        media: SourceMedia,
        placement: PlacementContext,
        language_code: str,
        cta: str,
        prompt_context: dict[str, Any],
        on_screen: list[dict[str, Any]],
    ) -> None:
        self.llm = llm
        self.media = media
        self.placement = placement
        self.language_code = language_code
        self.cta = cta
        self.prompt_context = prompt_context
        self.on_screen = on_screen
        self.brief: EditBriefResponse | None = None
        self.built: BuiltPlan | None = None

    async def draft_video_edit_plan(self, context: EditPlanContext) -> VideoEditPlan:
        brief = await self.llm.generate(
            task=_TASK, context=self.prompt_context, response_model=EditBriefResponse
        )
        self.brief = brief
        self.built = build_video_edit_plan(
            brief,
            media=self.media,
            placement=self.placement,
            language_code=self.language_code,
            cta=self.cta,
            strategy_id=context.approved_strategy_artifact_id,
            copy_artifact_id=context.copy_artifact_id,
            allowed_evidence=set(context.evidence_ids),
            on_screen=self.on_screen,
        )
        return self.built.plan


@dataclass(frozen=True)
class EditGeneration:
    status: str
    validated: ValidatedVideoEditPlan
    built: BuiltPlan
    brief: EditBriefResponse
    edit_decision_list: dict[str, Any] | None
    check: EdlSelfCheck | None
    warnings: list[str]


def build_prompt_context(
    *,
    media: SourceMedia,
    text: SourceText,
    strategy: ApprovedStrategy,
    copy: dict[str, Any],
    source_analysis: dict[str, Any],
    placement: PlacementContext,
    target_country: str,
    revision_issues: list[str] | None = None,
) -> dict[str, Any]:
    context: dict[str, Any] = {
        "target_country": target_country,
        "target_language_code": copy.get("target_language_code"),
        "source_duration_ms": media.duration_ms,
        "source_scenes": [
            {
                "scene_id": s.scene_id,
                "start_ms": s.source_start_ms,
                "end_ms": s.source_end_ms,
            }
            for s in media.scenes
        ],
        "source_speech": [
            {"text": s["text"], "start_ms": s["start_ms"], "end_ms": s["end_ms"]}
            for s in text.speech[:80]
        ],
        "on_screen_text_to_replace": [
            {"text": s["text"], "start_ms": s["start_ms"], "end_ms": s["end_ms"]}
            for s in text.on_screen[:40]
        ],
        "approved_strategy": {
            "hook": strategy.result.hook,
            "audience": strategy.result.audience,
            "positioning": strategy.result.positioning,
            "approved_offer_cta": strategy.result.approved_offer_cta,
            "scene_instructions": strategy.result.scene_instructions,
        },
        "source_strategy_analysis": source_analysis,
        "localized_copy": {
            "on_screen_hook": copy.get("on_screen_hook"),
            "caption_lines": copy.get("caption_lines"),
            "call_to_action": copy.get("call_to_action"),
            "headline": copy.get("headline"),
        },
        "allowed_evidence_ids": strategy.result.evidence_ids[:100],
        "placement": {
            "status": placement.status,
            "max_duration_ms": placement.max_duration_ms,
            "min_duration_ms": placement.min_duration_ms,
        },
    }
    if revision_issues:
        context["revision_issues_to_fix"] = revision_issues[:40]
    return context


async def generate_edit(
    llm: CreativeLLM,
    *,
    media: SourceMedia,
    text: SourceText,
    placement: PlacementContext,
    strategy: ApprovedStrategy,
    copy: dict[str, Any],
    copy_artifact_id: UUID,
    prompt_context: dict[str, Any],
) -> EditGeneration:
    language_code = str(copy.get("target_language_code") or "")
    cta = str(copy.get("call_to_action") or strategy.result.approved_offer_cta)
    zone = placement.safe_zone
    context = EditPlanContext(
        approved_strategy_artifact_id=strategy.artifact_id,
        approved_strategy_hash=strategy.payload_hash,
        copy_artifact_id=copy_artifact_id,
        source_duration_ms=media.duration_ms,
        source_scenes=media.scenes,
        evidence_ids=strategy.result.evidence_ids[:200],
        allowed_fonts=[CAPTION_FONT],
        safe_zone=(zone.x, zone.y, zone.width, zone.height),
    )
    planner = LLMEditPlanner(
        llm,
        media=media,
        placement=placement,
        language_code=language_code,
        cta=cta,
        prompt_context=prompt_context,
        on_screen=text.on_screen,
    )
    try:
        validated = await plan_video_edit(context, planner=planner)
    except EditPlanValidationError as exc:
        validated = exc.result
    if planner.built is None or planner.brief is None:  # pragma: no cover
        raise RuntimeError("Edit planner returned no plan.")
    warnings = [*planner.built.warnings, *media.warnings]
    edl_payload: dict[str, Any] | None = None
    check: EdlSelfCheck | None = None
    status = validated.status
    try:
        edl = to_edit_decision_list(
            validated.plan,
            end_card_index=planner.built.end_card_index,
            placement=placement,
            cta=cta,
        )
        check = self_check(edl, media=media, placement=placement)
        edl_payload = edl.model_dump(mode="json")
    except ValueError as exc:
        warnings.append(f"EDL conversion failed: {type(exc).__name__}.")
        status = "blocked"
    if check is not None and not check.passed:
        status = "blocked"
    return EditGeneration(
        status=status,
        validated=validated,
        built=planner.built,
        brief=planner.brief,
        edit_decision_list=edl_payload,
        check=check,
        warnings=warnings,
    )


def edit_payload(
    generation: EditGeneration,
    *,
    strategy: ApprovedStrategy,
    copy_artifact_id: UUID,
    placement: PlacementContext,
    revision: int,
    previous_edit_artifact_id: UUID | None = None,
) -> dict[str, Any]:
    return {
        "status": generation.status,
        "revision": revision,
        "previous_edit_artifact_id": str(previous_edit_artifact_id)
        if previous_edit_artifact_id
        else None,
        "strategy_id": str(strategy.artifact_id),
        "copy_artifact_id": str(copy_artifact_id),
        "edit_decision_list": generation.edit_decision_list,
        "video_edit_plan": generation.validated.plan.model_dump(mode="json"),
        "plan_validation": {
            "status": generation.validated.status,
            "issues": [
                issue.model_dump(mode="json") for issue in generation.validated.issues
            ],
        },
        "self_check": generation.check.model_dump(mode="json")
        if generation.check
        else None,
        "non_translation_changes": generation.built.non_translation_changes,
        "rationale": generation.brief.rationale,
        "safe_zone": placement.safe_zone.model_dump(mode="json"),
        "safe_zone_source": placement.safe_zone_source,
        "placement_status": placement.status,
        "warnings": generation.warnings[:50],
    }
