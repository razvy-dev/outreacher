"""N21 graph node: compile the approved EDL into a private 1080x1920 MP4 asset."""

from __future__ import annotations

from typing import Any

from app.infrastructure.workflows.campaign_generation.media_render.common import (
    GraphNode,
    NodeResult,
    NodeUnavailable,
    read_edit_decision_list,
    run_media_node,
)
from app.infrastructure.workflows.campaign_generation.media_render.compiler import (
    COMPILER_VERSION,
)
from app.infrastructure.workflows.campaign_generation.media_render.render_service import (
    render_edl,
    render_payload,
)
from app.infrastructure.workflows.campaign_generation.runtime import CampaignGraphDeps
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

NODE_ID = "N21"


def build_compile_video_graph_node(deps: CampaignGraphDeps) -> GraphNode:
    async def compile_video_node(state: CampaignGenerationState) -> dict[str, Any]:
        async def body() -> NodeResult:
            edl = read_edit_decision_list(state)
            n20 = state.get("node_outputs", {}).get("N20") or {}
            if n20.get("status") == "blocked":
                raise NodeUnavailable(
                    "alignment_blocked",
                    "N20 reported critical caption/timeline issues.",
                    issues=n20.get("issues", [])[:50],
                )
            outcome, warnings = await render_edl(
                deps=deps, state=state, edl=edl, node_id=NODE_ID
            )
            payload = render_payload(outcome, status="rendered")
            payload["audio_plan_mode"] = (n20.get("audio_plan") or {}).get(
                "mode", "keep_source_audio"
            )
            payload["warnings"] = warnings
            return NodeResult(
                payload=payload,
                assets=[outcome.asset_ref],
                warnings=warnings,
                provider="ffmpeg",
                model_version=COMPILER_VERSION,
            )

        return await run_media_node(
            deps=deps,
            state=state,
            node_id=NODE_ID,
            input_node_ids=("N15", "N16", "N19", "N20", "N11"),
            body=body,
        )

    return compile_video_node
