"""N18 revise_draft_once graph node: at most one copy/EDL revision.

Revised copy and EDL are persisted as NEW artifact versions under node ids
``N14`` / ``N15`` (so the DB history keeps both versions), embedded in the N18
payload (``revised_copy`` / ``revised_edit``) and returned as the new
``node_outputs["N14"/"N15"]`` + ``workflow_artifact_ids`` so downstream nodes
(N16/N17/N21) read the revision. This relies on ``merge_node_maps`` being
newest-write-wins; ``inputs.latest_copy_payload`` / ``latest_edit_payload``
give the same answer from the N18 payload alone.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.creative.copy_service import (
    build_copy_context,
    build_copy_extra_context,
    copy_payload,
    generate_localized_copy,
    missing_offer_numbers,
)
from app.infrastructure.workflows.campaign_generation.creative.draft_localized_copy_node import (
    SCHEMA_VERSION as COPY_SCHEMA_VERSION,
)
from app.infrastructure.workflows.campaign_generation.creative.draft_localized_copy_node import (
    allowed_evidence_ids,
)
from app.infrastructure.workflows.campaign_generation.creative.edit_service import (
    build_prompt_context,
    edit_payload,
    generate_edit,
)
from app.infrastructure.workflows.campaign_generation.creative.evaluate_draft_node import (
    placement_checks,
)
from app.infrastructure.workflows.campaign_generation.creative.evaluation_service import (
    build_evaluation_input,
    critical_upstream_issues,
    run_evaluation,
    video_context,
    visual_evidence_records,
)
from app.infrastructure.workflows.campaign_generation.creative.guardrail_inputs import (
    copy_guardrail_context,
    evaluation_guardrail_fields,
)
from app.infrastructure.workflows.campaign_generation.creative.inputs import (
    artifact_id,
    output,
    read_campaign_creative_context,
    read_placement,
    read_source_media,
    read_source_text,
    read_strategy,
    voiceover_budget_for,
)
from app.infrastructure.workflows.campaign_generation.creative.llm import (
    CreativeLLM,
    load_prompt,
)
from app.infrastructure.workflows.campaign_generation.creative.minimal_edit import (
    classify_audio,
)
from app.infrastructure.workflows.campaign_generation.creative.plan_video_edit_node import (
    SCHEMA_VERSION as EDIT_SCHEMA_VERSION,
)
from app.infrastructure.workflows.campaign_generation.creative.revision_service import (
    dispositions,
    revision_record,
)
from app.infrastructure.workflows.campaign_generation.creative.support import (
    NodeRecorder,
    input_artifact_ids,
    node_update,
)
from app.infrastructure.workflows.campaign_generation.nodes.evaluate_draft import (
    DraftEvaluation,
)
from app.infrastructure.workflows.campaign_generation.runtime import (
    CampaignGraphDeps,
    focus_short,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

NODE_ID = "N18"
SCHEMA_VERSION = "n18-revision-v1"
INPUT_NODES = ["N11", "N12", "N14", "N15", "N16", "N17"]


def _quality_score_percent(evaluation: DraftEvaluation) -> float | None:
    known = [item.score for item in evaluation.rubric if item.score is not None]
    return round(sum(known) / (2 * len(known)) * 100, 1) if known else None


def _sum_usage(*llms: CreativeLLM | None) -> dict[str, Any]:
    present = [llm for llm in llms if llm is not None]
    return {
        "input_tokens": sum(llm.usage.input_tokens for llm in present),
        "output_tokens": sum(llm.usage.output_tokens for llm in present),
        "calls": sum(llm.calls for llm in present),
        "prompts": [llm.persisted_prompt_id for llm in present if llm.calls],
    }


def build_revise_draft_once_graph_node(
    deps: CampaignGraphDeps,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def revise_draft_once_node(state: CampaignGenerationState) -> dict[str, Any]:
        recorder = NodeRecorder(deps, node_id=NODE_ID, schema_version=SCHEMA_VERSION)
        revise_llm: CreativeLLM | None = None
        plan_llm: CreativeLLM | None = None
        eval_llm: CreativeLLM | None = None
        try:
            revise_llm = CreativeLLM(
                deps,
                prompt=load_prompt(
                    deps, node_code="n18", capability="revise_draft_once"
                ),
            )
            evaluation = output(state, "N17")
            copy = output(state, "N14")
            edit = output(state, "N15")
            copy_id, edit_id = artifact_id(state, "N14"), artifact_id(state, "N15")
            recorder.begin(
                {
                    "n14": copy,
                    "n15": edit,
                    "n17": evaluation,
                    "prior_n18": output(state, "N18"),
                    "prompt_hash": revise_llm.prompt.content_hash,
                    "model": deps.ai_model,
                },
                input_artifact_ids(state, INPUT_NODES),
            )

            def finish(
                payload: dict[str, Any], warnings: list[str] | None = None
            ) -> dict[str, Any]:
                artifact = recorder.save(
                    payload,
                    llm=revise_llm,
                    warnings=warnings,
                    usage=_sum_usage(revise_llm, plan_llm, eval_llm),
                )
                return node_update(NODE_ID, artifact, payload)

            prior = output(state, "N18")
            if (
                int(prior.get("revision_count") or 0) >= 1
                or int(copy.get("revision") or 0) >= 1
            ):
                return finish({"status": "revision_limit_reached", "revision_count": 1})
            if not evaluation or evaluation.get("status") != "ready":
                return recorder.unavailable(
                    "evaluation_unavailable",
                    "N17 evaluation is missing or unavailable.",
                )
            if evaluation.get("strategy_change_required"):
                return finish(
                    {
                        "status": "strategy_change_required",
                        "revision_count": 0,
                        "reason": "N17 reported issues that need a strategy/offer change (return to N13).",
                        "actionable_issues": evaluation.get("actionable_issues") or [],
                    }
                )
            if not evaluation.get("needs_revision"):
                return finish({"status": "not_needed", "revision_count": 0})
            strategy, reason = read_strategy(state)
            if strategy is None or not copy.get("copy"):
                return recorder.unavailable(
                    reason or "localized_copy_unavailable",
                    "Revision needs the ready strategy and N14 copy.",
                )

            generation_input = state["generation_input"]
            language_code = str(
                copy.get("target_language_code")
                or generation_input.target_language_code
            )
            language_name = str(copy.get("target_language_name") or language_code)
            issues_to_fix = [
                str(item) for item in evaluation.get("actionable_issues") or []
            ]
            short = focus_short(state)
            text = read_source_text(state)
            audio = classify_audio(text, language_code)
            campaign_context = read_campaign_creative_context(state)
            budget = (
                voiceover_budget_for(state, language_code)
                if short is not None and audio.voiceover_required
                else None
            )
            extra = build_copy_extra_context(
                generation_input,
                strategy,
                source_analysis=output(state, "N04").get("source_strategy") or {},
                short=short,
                source_speech=text.speech,
                source_on_screen=text.on_screen,
                audio_plan=audio.report(),
                source_visual_observations=[
                    item.model_dump(mode="json") for item in text.visual_observations
                ],
                campaign_context=campaign_context,
                previous_draft={
                    key: copy.get(key)
                    for key in (
                        "headline",
                        "primary_text",
                        "call_to_action",
                        "on_screen_hook",
                        "caption_lines",
                        "voiceover_text",
                    )
                },
                voiceover_budget=budget,
            )
            guardrails = copy_guardrail_context(state)
            if guardrails is not None:
                extra["cultural_guardrails"] = guardrails
            copy_generation = await generate_localized_copy(
                revise_llm,
                copy_context=build_copy_context(
                    strategy,
                    language_code=language_code,
                    allowed_evidence_ids=allowed_evidence_ids(
                        state, strategy.result.evidence_ids
                    ),
                    campaign_context=campaign_context,
                ),
                language_name=language_name,
                extra_context=extra,
                short=short,
                previous_issues=issues_to_fix,
                voiceover_budget=budget,
                audio_plan=audio.report(),
            )
            revised_copy = copy_payload(
                copy_generation,
                strategy=strategy,
                language_name=language_name,
                revision=1,
                previous_copy_artifact_id=copy_id,
                campaign_context=campaign_context,
            )
            dropped_offer = missing_offer_numbers(
                strategy.result.approved_offer_cta, revised_copy, copy
            )
            if copy_generation.response.strategy_change_required or dropped_offer:
                return finish(
                    {
                        "status": "strategy_change_required",
                        "revision_count": 0,
                        "reason": copy_generation.response.strategy_change_reason
                        or (
                            "The revision dropped approved offer terms: "
                            + ", ".join(dropped_offer)
                            if dropped_offer
                            else None
                        )
                        or "The revision requires a strategy/offer change (return to N13).",
                        "proposed_copy": revised_copy,
                        "actionable_issues": issues_to_fix,
                    }
                )

            copy_recorder = NodeRecorder(
                deps, node_id="N14", schema_version=COPY_SCHEMA_VERSION
            )
            copy_recorder.begin(
                {"revision_of": str(copy_id), "payload": revised_copy},
                input_artifact_ids(state, ["N14", "N17"]),
            )
            copy_artifact = copy_recorder.save(revised_copy, llm=revise_llm)

            revised_edit: dict[str, Any] | None = None
            edit_artifact_id = None
            media = read_source_media(state)
            if (
                short is not None
                and media is not None
                and revised_copy["status"] in {"valid", "review_required"}
            ):
                plan_llm = CreativeLLM(
                    deps,
                    prompt=load_prompt(
                        deps, node_code="n15", capability="plan_video_edit"
                    ),
                )
                placement = read_placement(state)
                edit_generation = await generate_edit(
                    plan_llm,
                    media=media,
                    text=text,
                    placement=placement,
                    strategy=strategy,
                    copy=revised_copy,
                    copy_artifact_id=copy_artifact.id,
                    prompt_context=build_prompt_context(
                        media=media,
                        text=text,
                        strategy=strategy,
                        copy=revised_copy,
                        source_analysis=output(state, "N04").get("source_strategy")
                        or {},
                        placement=placement,
                        target_country=generation_input.target_country_name,
                        campaign_context=campaign_context,
                        revision_issues=issues_to_fix,
                    ),
                )
                revised_edit = edit_payload(
                    edit_generation,
                    strategy=strategy,
                    copy_artifact_id=copy_artifact.id,
                    placement=placement,
                    revision=1,
                    previous_edit_artifact_id=edit_id,
                )
                edit_recorder = NodeRecorder(
                    deps, node_id="N15", schema_version=EDIT_SCHEMA_VERSION
                )
                edit_recorder.begin(
                    {"revision_of": str(edit_id), "payload": revised_edit},
                    input_artifact_ids(state, ["N15", "N17"]),
                )
                edit_artifact_id = edit_recorder.save(revised_edit, llm=plan_llm).id

            eval_llm = CreativeLLM(
                deps,
                prompt=load_prompt(deps, node_code="n17", capability="evaluate_draft"),
            )
            edit_for_eval = revised_edit or edit
            outcome = await run_evaluation(
                eval_llm,
                draft_input=build_evaluation_input(
                    objective=generation_input.objective,
                    product_facts=list(generation_input.product_context),
                    source_text=generation_input.original_text,
                    research_payload=output(state, "N10"),
                    source_media={
                        "N02": output(state, "N02"),
                        "N03": output(state, "N03"),
                    },
                    strategy=strategy,
                    target_country=generation_input.target_country_name,
                    language_name=language_name,
                    source_analysis=output(state, "N04").get("source_strategy") or {},
                    copy=revised_copy,
                    placement_status=read_placement(state).status,
                    placement_checks=placement_checks(edit_for_eval, {}),
                    critical_issues=critical_upstream_issues(
                        revised_copy, edit_for_eval
                    ),
                    copy_artifact_id=copy_artifact.id,
                    edit_artifact_id=edit_artifact_id or edit_id,
                    **evaluation_guardrail_fields(state),
                    campaign_context=campaign_context,
                    visual_scene_evidence=visual_evidence_records(text),
                ),
                video=video_context(edit_for_eval, {}),
                prior_issue_codes=[
                    str(item.get("code"))
                    for key in ("issues", "paid_ad_checks")
                    for item in evaluation["evaluation"].get(key, [])
                ],
            )
            original_eval = DraftEvaluation.model_validate(evaluation["evaluation"])
            issue_dispositions = dispositions(original_eval, outcome.evaluation)
            # Block on what the re-evaluation still rates critical. An original
            # critical issue the evaluator now reports only as a warning was
            # mitigated (e.g. a price claim replaced by a neutral CTA) and goes
            # to the human final review instead of stopping the run.
            still_critical = {
                i.code
                for i in (
                    *outcome.evaluation.issues,
                    *outcome.evaluation.paid_ad_checks,
                )
                if i.severity == "critical"
            }
            blocked = bool(still_critical)
            status = "blocked" if blocked else "revised"
            record = revision_record(
                status=status,
                original_copy=copy,
                original_edit=edit,
                original_evaluation=evaluation["evaluation"],
                revised_copy=revised_copy,
                revised_edit=revised_edit,
                revised_evaluation=outcome.evaluation,
                issues=issue_dispositions,
                warnings=copy_generation.warnings,
                original_copy_artifact_id=copy_id,
                original_edit_artifact_id=edit_id,
                revised_copy_artifact_id=copy_artifact.id,
                revised_edit_artifact_id=edit_artifact_id,
            )
            payload = {
                "status": status,
                "revision_count": 1,
                "revision": record.model_dump(mode="json"),
                "revised_copy": revised_copy,
                "revised_copy_artifact_id": str(copy_artifact.id),
                "revised_edit": revised_edit,
                "revised_edit_artifact_id": str(edit_artifact_id)
                if edit_artifact_id
                else None,
                "revised_rubric_scores": {
                    f.dimension: f.score for f in outcome.evaluation.rubric
                },
                "revised_quality_score_percent": _quality_score_percent(
                    outcome.evaluation
                ),
                "original_quality_score_percent": _quality_score_percent(original_eval),
                "revised_overall_status": outcome.evaluation.overall_status,
                "remaining_actionable_issues": outcome.actionable_issues,
                "issues_fixed": sum(
                    1 for i in issue_dispositions if i.disposition == "fixed"
                ),
                "issues_unresolved": sum(
                    1 for i in issue_dispositions if i.disposition == "unresolved"
                ),
            }
            update = finish(
                payload,
                warnings=[
                    i.message
                    for i in issue_dispositions
                    if i.disposition == "unresolved"
                ],
            )
            update["workflow_artifact_ids"]["N14"] = copy_artifact.id
            update["node_outputs"]["N14"] = revised_copy
            if revised_edit is not None and edit_artifact_id is not None:
                update["workflow_artifact_ids"]["N15"] = edit_artifact_id
                update["node_outputs"]["N15"] = revised_edit
            return update
        except Exception as exc:
            return recorder.fail(exc, llm=revise_llm)

    return revise_draft_once_node
