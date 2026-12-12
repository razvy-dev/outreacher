"""N25 await_final_review: pass only on a human approval of the exact final output.

The reviewed output is the N24 (fixed/re-rendered) artifact when present,
otherwise the N21 render artifact.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.nodes.approval_gate import (
    ApprovalGatePort,
    GateSpec,
    run_approval_gate,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

NODE_ID = "N25"
FINAL_OUTPUT_GATE = GateSpec(
    node_id=NODE_ID,
    gate="final_output",
    source_nodes=("N24", "N21"),
    schema_version="n25.gate.v1",
    awaiting_stage="awaiting_final_review",
    rejected_code="FINAL_OUTPUT_REJECTED",
)


def build_await_final_review_node(
    store: ApprovalGatePort,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def await_final_review(state: CampaignGenerationState) -> dict[str, Any]:
        return run_approval_gate(FINAL_OUTPUT_GATE, store, state)

    return await_final_review
