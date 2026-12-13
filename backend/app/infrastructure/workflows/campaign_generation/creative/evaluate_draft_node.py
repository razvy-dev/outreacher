"""N17 evaluate_draft graph node (thin orchestration)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.creative.evaluation_service import (
    build_evaluation_input,
    critical_upstream_issues,
    evaluation_payload,
    run_evaluation,
    video_context,
    visual_evidence_records,
)
from app.infrastructure.workflows.campaign_generation.creative.guardrail_inputs import (
    evaluation_guardrail_fields,
)
from app.infrastructure.workflows.campaign_generation.creative.inputs import (
    latest_copy_payload,
    latest_edit_payload,
    output,
    read_campaign_creative_context,
    read_placement,
    read_source_text,
    read_strategy,
)
from app.infrastructure.workflows.campaign_generation.creative.llm import (
    CreativeLLM,
    load_prompt,
)
from app.infrastructure.workflows.campaign_generation.creative.support import (
    NodeRecorder,
    input_artifact_ids,
    node_update,
)
from app.infrastructure.workflows.campaign_generation.runtime import (
    CampaignGraphDeps,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

NODE_ID = "N17"
SCHEMA_VERSION = "n17-draft-evaluation-v1"
# N02/N03/N10 feed only the deterministic fact checks (duration, music, OCR,
# cited research values).
INPUT_NODES = ["N02", "N03", "N04", "N10", "N11", "N12", "N14", "N15", "N16"]


def placement_checks(edit: dict[str, Any], preflight: dict[str, Any]) -> list[str]:
    """Facts for the evaluator; known infrastructure blockers stay out (deterministic)."""
    checks = [
        f"{c.get('key')}: {c.get('status')}"
        for c in preflight.get("checks") or []
        if isinstance(c, dict)
    ]
    if edit.get("safe_zone_source"):
        checks.append(f"caption safe zone source: {edit['safe_zone_source']}")
    return checks


def build_evaluate_draft_graph_node(
    deps: CampaignGraphDeps,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def evaluate_draft_node(state: CampaignGenerationState) -> dict[str, Any]:
        recorder = NodeRecorder(deps, node_id=NODE_ID, schema_version=SCHEMA_VERSION)
        llm: CreativeLLM | None = None
        try:
            prompt = load_prompt(deps, node_code="n17", capability="evaluate_draft")
            llm = CreativeLLM(deps, prompt=prompt)
            copy, copy_id = latest_copy_payload(state)
            edit, edit_id = latest_edit_payload(state)
            preflight = output(state, "N16")
            recorder.begin(
                {
                    "copy": copy,
                    "edit": edit,
                    "n16": preflight,
                    "n11": output(state, "N11"),
                    "n12": output(state, "N12"),
                    "prompt_hash": prompt.content_hash,
                    "model": deps.ai_model,
                },
                input_artifact_ids(state, INPUT_NODES),
            )
            strategy, reason = read_strategy(state)
            if strategy is None:
                return recorder.unavailable(
                    reason or "strategy_not_ready",
                    "Evaluation needs a ready N12 strategy.",
                )
            if not copy or copy.get("status") == "unavailable":
                return recorder.unavailable(
                    "localized_copy_unavailable", "N14 localized copy is unavailable."
                )
            generation_input = state["generation_input"]
            text = read_source_text(state)
            visual_evidence = visual_evidence_records(text)
            draft_input = build_evaluation_input(
                objective=generation_input.objective,
                product_facts=list(generation_input.product_context),
                strategy=strategy,
                target_country=generation_input.target_country_name,
                language_name=str(
                    copy.get("target_language_name") or copy.get("target_language_code")
                ),
                source_analysis=output(state, "N04").get("source_strategy") or {},
                copy=copy,
                placement_status=read_placement(state).status,
                placement_checks=placement_checks(edit, preflight),
                critical_issues=critical_upstream_issues(copy, edit),
                copy_artifact_id=copy_id,
                edit_artifact_id=edit_id,
                source_text=generation_input.original_text,
                research_payload=output(state, "N10"),
                source_media={"N02": output(state, "N02"), "N03": output(state, "N03")},
                **evaluation_guardrail_fields(state),
                campaign_context=read_campaign_creative_context(state),
                visual_scene_evidence=visual_evidence,
            )
            outcome = await run_evaluation(
                llm, draft_input=draft_input, video=video_context(edit, preflight)
            )
            payload = evaluation_payload(
                outcome,
                copy_artifact_id=copy_id,
                edit_artifact_id=edit_id,
                preflight_status=preflight.get("status") if preflight else None,
            )
            warnings = [
                f"{issue.code}: {issue.message}"
                for issue in (
                    *outcome.evaluation.issues,
                    *outcome.evaluation.paid_ad_checks,
                )
                if issue.severity != "info"
            ]
            artifact = recorder.save(payload, llm=llm, warnings=warnings)
            return node_update(NODE_ID, artifact, payload)
        except Exception as exc:
            return recorder.fail(exc, llm=llm)

    return evaluate_draft_node
