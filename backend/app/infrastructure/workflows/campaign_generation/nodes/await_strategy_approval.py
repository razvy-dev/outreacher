"""N13 legacy node: automatically advance past the retired strategy gate."""

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

NODE_ID = "N13"


def build_await_strategy_approval_node() -> Callable[
    [CampaignGenerationState], Awaitable[dict[str, Any]]
]:
    async def advance_strategy(_state: CampaignGenerationState) -> dict[str, Any]:
        return {
            "current_stage": NODE_ID,
            "node_outputs": {NODE_ID: {"status": "auto_advanced"}},
        }

    return advance_strategy
