"""N12: synthesize joined market findings into an evidence-linked strategy."""

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.nodes.research_contracts import (
    StrategyResult,
)
from app.infrastructure.workflows.campaign_generation.nodes.research_node_runtime import (
    PersistedResearchNodeServices,
    execute_research_node,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

PROMPT_ID = "campaign_generation.n12.synthesize_strategy"
PROMPT_VERSION = "1.0"


def build_synthesize_strategy_node(
    services: PersistedResearchNodeServices,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def synthesize_strategy(
        state: CampaignGenerationState,
    ) -> dict[str, Any]:
        return await execute_research_node(
            state,
            services=services,
            node_id="N12",
            schema_version="n12-strategy-v1",
            result_type=StrategyResult,
            prepare_input=services.research.prepare_n12_input,
            execute=lambda node_input, prompt: services.research.synthesize_strategy(
                node_input,
                prompt,
            ),
            prompt_id=PROMPT_ID,
            prompt_version=PROMPT_VERSION,
        )

    return synthesize_strategy
