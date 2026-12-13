"""N15 service: media analysis + strategy + localized copy -> plan -> shared EDL."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any
from uuid import UUID

from app.infrastructure.workflows.campaign_generation.creative.edit_rules import (
    StrategyTextRules,
)
from app.infrastructure.workflows.campaign_generation.creative.edl import (
    CAPTION_FONT,
    BuiltPlan,
    EditRulesInput,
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
    TextLocalizationResponse,
)
from app.infrastructure.workflows.campaign_generation.creative.minimal_edit import (
    AudioPlan,
    MinimalEdit,
    build_minimal_edit,
    classify_audio,
    decide_end_card,
    decide_text,
    localization_items,
    mandatory_disclaimers,
    strategy_flags,
)
from app.infrastructure.workflows.campaign_generation.nodes.plan_video_edit import (
    EditPlanContext,
    EditPlanValidationError,
    SourceScene,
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
        rules: EditRulesInput | None = None,
    ) -> None:
        self.llm = llm
        self.media = media
        self.placement = placement
        self.language_code = language_code
        self.cta = cta
        self.prompt_context = prompt_context
        self.on_screen = on_screen
        self.rules = rules or EditRulesInput()
        self.brief: EditBriefResponse | None = None
        self.built: BuiltPlan | None = None

    async def draft_video_edit_plan(self, context: EditPlanContext) -> VideoEditPlan:
        brief = await self.llm.generate(
            task=_TASK, context=self.prompt_context, response_model=EditBriefResponse
        )
        self.brief = brief
        rules = replace(
            self.rules,
            strategy=replace(
                self.rules.strategy,
                model_flagged_ids=frozenset(brief.strategy_conflicting_text_ids),
            ),
        )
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
            rules=rules,
        )
        return self.built.plan


class MinimalEditPlanner:
    """Minimal-change N15 (plan_video_edit v1.2): keep the source whole, localize
    only country-specific on-screen text in place."""

    def __init__(
        self,
        llm: CreativeLLM,
        *,
        media: SourceMedia,
        text: SourceText,
        language_code: str,
        prompt_context: dict[str, Any],
        strategy_rules: StrategyTextRules,
        audio: AudioPlan,
        placement: PlacementContext,
    ) -> None:
        self.placement = placement
        self.llm = llm
        self.media = media
        self.text = text
        self.language_code = language_code
        self.prompt_context = prompt_context
        self.strategy_rules = strategy_rules
        self.audio = audio
        self.response: TextLocalizationResponse | None = None
        self.edit: MinimalEdit | None = None

    async def draft_video_edit_plan(self, context: EditPlanContext) -> VideoEditPlan:
        on_screen = self.text.on_screen
        if on_screen:
            self.response = await self.llm.generate(
                task=_TASK,
                context={
                    **self.prompt_context,
                    "on_screen_text": localization_items(
                        on_screen,
                        source_language=self.text.detected_language,
                        target=self.language_code,
                    ),
                },
                response_model=TextLocalizationResponse,
                max_tokens=4_000,
            )
        decisions = decide_text(
            on_screen,
            self.response,
            source_language=self.text.detected_language,
            target=self.language_code,
        )
        self.edit = build_minimal_edit(
            media=self.media,
            decisions=decisions,
            flags=strategy_flags(
                [i for i in on_screen if i.get("evidence_id")], self.strategy_rules
            ),
            audio=self.audio,
            strategy_id=context.approved_strategy_artifact_id,
            copy_artifact_id=context.copy_artifact_id,
            end_card=decide_end_card(
                disclaimers=mandatory_disclaimers(self.strategy_rules),
                on_screen=on_screen,
                audio=self.audio,
                lyrics_present=self.text.lyrics_present,
                source_duration_ms=self.media.duration_ms,
                max_duration_ms=self.placement.max_duration_ms,
            ),
            zone=self.placement.safe_zone,
            language_code=self.language_code,
        )
        return self.edit.plan


@dataclass(frozen=True)
class EditGeneration:
    status: str
    validated: ValidatedVideoEditPlan
    built: BuiltPlan
    brief: EditBriefResponse | TextLocalizationResponse | None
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
    """Shared context of plan_video_edit v1.2 (on_screen_text is added by the
    planner from the code's per-item hints)."""
    del media, placement, source_analysis
    context: dict[str, Any] = {
        "target_country": target_country,
        "target_language_code": copy.get("target_language_code"),
        "source_on_screen_language": text.detected_language,
        "strategy_constraints": {
            "brand_constraints": strategy.result.brand_constraints,
            "unresolved_claims": strategy.result.unresolved_claims,
        },
        "approved_offer_cta": strategy.result.approved_offer_cta,
        "localized_copy": {
            "headline": copy.get("headline"),
            "call_to_action": copy.get("call_to_action"),
            "on_screen_hook": copy.get("on_screen_hook"),
            "caption_lines": copy.get("caption_lines"),
        },
    }
    if revision_issues:
        context["revision_issues_to_fix"] = revision_issues[:40]
    return context


def strategy_text_rules(strategy: ApprovedStrategy) -> StrategyTextRules:
    result = strategy.result
    return StrategyTextRules(
        brand_constraints=list(result.brand_constraints),
        unresolved_claims=list(result.unresolved_claims),
        scene_instructions=list(result.scene_instructions),
        approved_text=" ".join(
            [result.hook, result.positioning, result.benefit, result.approved_offer_cta]
        ),
    )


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
    """Minimal-change edit: full source in order + in-place text replacements.

    Cutting, reordering and end cards are no longer produced by default (product
    decision 2026-12-13); the legacy planner (:class:`LLMEditPlanner`) stays for
    an explicit, recorded country-specific exception."""
    language_code = str(copy.get("target_language_code") or "")
    cta = str(copy.get("call_to_action") or strategy.result.approved_offer_cta)
    audio = classify_audio(text, language_code)
    planner = MinimalEditPlanner(
        llm,
        media=media,
        text=text,
        language_code=language_code,
        prompt_context=prompt_context,
        strategy_rules=strategy_text_rules(strategy),
        audio=audio,
        placement=placement,
    )
    zone = placement.safe_zone

    def context_for(scenes: list[SourceScene]) -> EditPlanContext:
        return EditPlanContext(
            approved_strategy_artifact_id=strategy.artifact_id,
            approved_strategy_hash=strategy.payload_hash,
            copy_artifact_id=copy_artifact_id,
            source_duration_ms=media.duration_ms,
            source_scenes=scenes,
            evidence_ids=[
                *strategy.result.evidence_ids[:150],
                *(i["evidence_id"] for i in text.on_screen[:50]),
            ],
            allowed_fonts=[CAPTION_FONT],
            safe_zone=(zone.x, zone.y, zone.width, zone.height),
            requires_non_translation_change=False,
        )

    full_scene = SourceScene(
        scene_id="source-full",
        source_asset_id=media.source_asset_id,
        source_start_ms=0,
        source_end_ms=media.duration_ms,
        representative_frame_ms=media.duration_ms // 2,
    )
    # The planner may split into the N02 scenes; validate against both views.
    context = context_for([full_scene, *media.scenes])
    try:
        validated = await plan_video_edit(context, planner=planner)
    except EditPlanValidationError as exc:
        validated = exc.result
    edit = planner.edit
    if edit is None:  # pragma: no cover - the planner always builds an edit
        raise RuntimeError("Edit planner returned no plan.")
    warnings = [*edit.warnings, *media.warnings]
    if planner.response is not None:
        warnings += [w for w in planner.response.warnings[:10] if w.strip()]
    if placement.min_duration_ms and media.duration_ms < placement.min_duration_ms:
        warnings.append(
            f"Source ({media.duration_ms} ms) is shorter than the verified placement "
            f"minimum ({placement.min_duration_ms} ms); kept as is (minimal change)."
        )
    if placement.max_duration_ms and media.duration_ms > placement.max_duration_ms:
        warnings.append(
            f"Source ({media.duration_ms} ms) is longer than the verified placement "
            f"maximum ({placement.max_duration_ms} ms); kept whole (minimal change) "
            "- a cut needs an explicit human decision."
        )
    replacements_report = [
        {
            "output_scene_index": index,
            **r.model_dump(mode="json"),
        }
        for index, items in enumerate(edit.replacements)
        for r in items
    ]
    built = BuiltPlan(
        plan=edit.plan,
        end_card_index=edit.end_card_index,
        non_translation_changes=[
            f"Localized on-screen {r.source_text[:50]!r} -> {r.text[:50]!r} ({r.reason})"
            for items in edit.replacements
            for r in items
        ][:20],
        warnings=warnings,
        report={
            "mode": "minimal_change",
            "no_change": edit.no_change,
            "audio_plan": audio.report(),
            "on_screen_decisions": [d.report() for d in edit.decisions],
            "text_replacements": replacements_report,
            "strategy_conflicts": edit.flags,
            "end_card": edit.end_card.report(),
            "dropped_replacements": edit.dropped_replacements,
            "output_duration_ms": edit.plan.output_duration_ms,
            "source_duration_ms": media.duration_ms,
        },
    )
    edl_payload: dict[str, Any] | None = None
    check: EdlSelfCheck | None = None
    status: str = validated.status
    try:
        edl = to_edit_decision_list(
            validated.plan,
            end_card_index=edit.end_card_index,
            placement=placement,
            cta=cta,
            text_replacements=edit.replacements,
        )
        check = self_check(edl, media=media, placement=placement)
        edl_payload = edl.model_dump(mode="json")
    except ValueError as exc:
        warnings.append(f"EDL conversion failed: {type(exc).__name__}: {exc}"[:300])
        status = "blocked"
    if check is not None and not check.passed:
        status = "blocked"
    elif edit.no_change and status != "blocked":
        # Nothing to localize: the renderer passes the original through; any
        # strategy flags stay in warnings for the human reviewer.
        status = "no_change"
    elif (edit.flags or edit.dropped_replacements or audio.review_flag) and (
        status == "valid"
    ):
        status = "review_required"
    return EditGeneration(
        status=status,
        validated=validated,
        built=built,
        brief=planner.response,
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
        # Minimal-change evidence: audio plan, per-OCR-item keep/change decision,
        # text replacements and strategy conflicts kept for human review.
        "edit_rules": generation.built.report,
        "rationale": generation.brief.rationale if generation.brief else None,
        "safe_zone": placement.safe_zone.model_dump(mode="json"),
        "safe_zone_source": placement.safe_zone_source,
        "placement_status": placement.status,
        "warnings": generation.warnings[:50],
    }
