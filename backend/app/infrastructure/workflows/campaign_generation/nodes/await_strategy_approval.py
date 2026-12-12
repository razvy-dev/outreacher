"""N13 await_strategy_approval: pass only on a human approval of the exact N12 hash."""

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

NODE_ID = "N13"
STRATEGY_GATE = GateSpec(
    node_id=NODE_ID,
    gate="strategy",
    source_nodes=("N12",),
    schema_version="n13.gate.v1",
    awaiting_stage="awaiting_strategy_approval",
    rejected_code="STRATEGY_REJECTED",
)


def build_await_strategy_approval_node(
    store: ApprovalGatePort,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def await_strategy_approval(state: CampaignGenerationState) -> dict[str, Any]:
        return run_approval_gate(STRATEGY_GATE, store, state)

    return await_strategy_approval
