"""N15 plan_video_edit graph node (thin orchestration)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.creative.edit_service import (
    build_prompt_context,
    edit_payload,
    generate_edit,
)
from app.infrastructure.workflows.campaign_generation.creative.inputs import (
    artifact_id,
    output,
    read_campaign_creative_context,
    read_placement,
    read_source_media,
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
    focus_short,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

NODE_ID = "N15"
SCHEMA_VERSION = "n15-edit-decision-list-v1"
INPUT_NODES = ["N02", "N03", "N04", "N11", "N12", "N14"]


def build_plan_video_edit_graph_node(
    deps: CampaignGraphDeps,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def plan_video_edit_node(state: CampaignGenerationState) -> dict[str, Any]:
        recorder = NodeRecorder(deps, node_id=NODE_ID, schema_version=SCHEMA_VERSION)
        llm: CreativeLLM | None = None
        try:
            prompt = load_prompt(deps, node_code="n15", capability="plan_video_edit")
            llm = CreativeLLM(deps, prompt=prompt)
            copy = output(state, "N14")
            recorder.begin(
                {
                    **{node: output(state, node) for node in INPUT_NODES},
                    "prompt_hash": prompt.content_hash,
                    "model": deps.ai_model,
                },
                input_artifact_ids(state, INPUT_NODES),
            )
            strategy, reason = read_strategy(state)
            if strategy is None:
                return recorder.unavailable(
                    reason or "strategy_not_ready",
                    "The edit plan needs a ready N12 strategy.",
                )
            if focus_short(state) is None:
                return recorder.unavailable(
                    "no_source_short", "Text-only campaign: no Short to edit."
                )
            media = read_source_media(state)
            if media is None:
                return recorder.unavailable(
                    "source_media_unavailable",
                    "N02 source asset id or duration is unavailable.",
                )
            copy_id = artifact_id(state, "N14")
            if (
                copy.get("status") not in {"valid", "review_required"}
                or copy_id is None
            ):
                return recorder.unavailable(
                    "localized_copy_not_ready",
                    "N14 localized copy is missing, unavailable or blocked.",
                )
            text = read_source_text(state)
            placement = read_placement(state)
            generation_input = state["generation_input"]
            prompt_context = build_prompt_context(
                media=media,
                text=text,
                strategy=strategy,
                copy=copy,
                source_analysis=output(state, "N04").get("source_strategy") or {},
                placement=placement,
                target_country=generation_input.target_country_name,
                campaign_context=read_campaign_creative_context(state),
            )
            generation = await generate_edit(
                llm,
                media=media,
                text=text,
                placement=placement,
                strategy=strategy,
                copy=copy,
                copy_artifact_id=copy_id,
                prompt_context=prompt_context,
            )
            payload = edit_payload(
                generation,
                strategy=strategy,
                copy_artifact_id=copy_id,
                placement=placement,
                revision=0,
            )
            warnings = [
                *generation.warnings,
                *(generation.check.issues if generation.check else []),
                *(issue.message for issue in generation.validated.issues),
            ]
            artifact = recorder.save(payload, llm=llm, warnings=warnings)
            return node_update(NODE_ID, artifact, payload)
        except Exception as exc:
            return recorder.fail(exc, llm=llm)

    return plan_video_edit_node
