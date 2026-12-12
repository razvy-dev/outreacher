"""N08: map evidence-backed audience motivations and interest analogues."""

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.nodes.research_contracts import (
    AudienceInterestResult,
)
from app.infrastructure.workflows.campaign_generation.nodes.research_node_runtime import (
    PersistedResearchNodeServices,
    execute_research_node,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

PROMPT_ID = "campaign_generation.n08.map_audience_and_interests"
PROMPT_VERSION = "1.1"


def build_map_audience_and_interests_node(
    services: PersistedResearchNodeServices,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def map_audience_and_interests(
        state: CampaignGenerationState,
    ) -> dict[str, Any]:
        return await execute_research_node(
            state,
            services=services,
            node_id="N08",
            schema_version="n08-audience-interest-v1",
            result_type=AudienceInterestResult,
            prepare_input=services.research.prepare_n08_input,
            execute=lambda node_input, prompt: (
                services.research.map_audience_and_interests(
                    node_input,
                    prompt,
                )
            ),
            prompt_id=PROMPT_ID,
            prompt_version=PROMPT_VERSION,
        )

    return map_audience_and_interests
