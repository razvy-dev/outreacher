"""N25 legacy node: automatically advance past the retired final review gate.

This node is kept so older paused runs can resume after the gate was retired.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

NODE_ID = "N25"


def build_await_final_review_node() -> Callable[
    [CampaignGenerationState], Awaitable[dict[str, Any]]
]:
    async def advance_final_output(_state: CampaignGenerationState) -> dict[str, Any]:
        return {
            "current_stage": NODE_ID,
            "node_outputs": {NODE_ID: {"status": "auto_advanced"}},
        }

    return advance_final_output
