"""N14 draft_localized_copy graph node (thin orchestration)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.creative.copy_service import (
    build_copy_context,
    build_copy_extra_context,
    copy_payload,
    generate_localized_copy,
)
from app.infrastructure.workflows.campaign_generation.creative.guardrail_inputs import (
    copy_guardrail_context,
)
from app.infrastructure.workflows.campaign_generation.creative.inputs import (
    as_list,
    output,
    read_campaign_creative_context,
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
from app.infrastructure.workflows.campaign_generation.creative.support import (
    NodeRecorder,
    input_artifact_ids,
    node_update,
)
from app.infrastructure.workflows.campaign_generation.runtime import (
    CampaignGraphDeps,
    focus_short,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

NODE_ID = "N14"
SCHEMA_VERSION = "n14-localized-copy-v1"
INPUT_NODES = ["N01", "N03", "N04", "N05", "N06", "N10", "N11", "N12"]


def allowed_evidence_ids(
    state: CampaignGenerationState, strategy_evidence: list[str]
) -> list[str]:
    n04 = output(state, "N04")
    catalog = as_list(n04.get("evidence_catalog"))
    ids = [
        *strategy_evidence,
        *(str(item.get("evidence_id")) for item in catalog if isinstance(item, dict)),
    ]
    return list(dict.fromkeys(item for item in ids if item and item != "None"))[:100]


def build_draft_localized_copy_graph_node(
    deps: CampaignGraphDeps,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def draft_localized_copy_node(
        state: CampaignGenerationState,
    ) -> dict[str, Any]:
        recorder = NodeRecorder(deps, node_id=NODE_ID, schema_version=SCHEMA_VERSION)
        llm: CreativeLLM | None = None
        try:
            generation_input = state["generation_input"]
            strategy, reason = read_strategy(state)
            language_code = generation_input.target_language_code
            language_name = generation_input.target_language_name or language_code
            campaign_context = read_campaign_creative_context(state)
            prompt = load_prompt(
                deps, node_code="n14", capability="draft_localized_copy"
            )
            llm = CreativeLLM(deps, prompt=prompt)
            recorder.begin(
                {
                    "n12": output(state, "N12"),
                    "n04": output(state, "N04").get("source_strategy"),
                    "n01": output(state, "N01"),
                    "campaign_context": {
                        "source_nodes": campaign_context.source_nodes,
                        "claim_ids": campaign_context.claim_ids,
                        "unknowns": campaign_context.unknowns,
                    },
                    "language": language_code,
                    "target": generation_input.target_country_code,
                    "prompt_hash": prompt.content_hash,
                    "model": deps.ai_model,
                },
                input_artifact_ids(state, INPUT_NODES),
            )
            if strategy is None:
                return recorder.unavailable(
                    reason or "strategy_not_ready",
                    "Localized copy needs a ready N12 strategy artifact.",
                )
            if not language_code or not language_name:
                return recorder.unavailable(
                    "target_language_missing",
                    "The generation input has no target language.",
                )
            short = focus_short(state)
            text = read_source_text(state)
            audio = classify_audio(text, language_code)
            budget = (
                voiceover_budget_for(state, language_code)
                if short is not None and audio.voiceover_required
                else None
            )
            copy_context = build_copy_context(
                strategy,
                language_code=language_code,
                allowed_evidence_ids=allowed_evidence_ids(
                    state, strategy.result.evidence_ids
                ),
                campaign_context=campaign_context,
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
                voiceover_budget=budget,
            )
            guardrails = copy_guardrail_context(state)
            if guardrails is not None:
                extra["cultural_guardrails"] = guardrails
            generation = await generate_localized_copy(
                llm,
                copy_context=copy_context,
                language_name=language_name,
                extra_context=extra,
                short=short,
                voiceover_budget=budget,
                audio_plan=audio.report(),
            )
            payload = copy_payload(
                generation,
                strategy=strategy,
                language_name=language_name,
                revision=0,
                campaign_context=campaign_context,
            )
            artifact = recorder.save(
                payload,
                llm=llm,
                warnings=[
                    *generation.warnings,
                    *(i.message for i in generation.validated.issues),
                ],
                evidence=[
                    {"kind": "source", "reference_id": item}
                    for item in generation.validated.draft.evidence_ids
                ],
            )
            return node_update(NODE_ID, artifact, payload)
        except Exception as exc:
            return recorder.fail(exc, llm=llm)

    return draft_localized_copy_node
