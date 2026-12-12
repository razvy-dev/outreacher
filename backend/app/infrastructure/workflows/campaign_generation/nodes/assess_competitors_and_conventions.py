"""N09: assess local competitor examples and creative conventions."""

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.nodes.research_contracts import (
    CompetitorConventionResult,
)
from app.infrastructure.workflows.campaign_generation.nodes.research_node_runtime import (
    PersistedResearchNodeServices,
    execute_research_node,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

PROMPT_ID = "campaign_generation.n09.assess_competitors_and_conventions"
PROMPT_VERSION = "1.0"


def build_assess_competitors_and_conventions_node(
    services: PersistedResearchNodeServices,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def assess_competitors_and_conventions(
        state: CampaignGenerationState,
    ) -> dict[str, Any]:
        return await execute_research_node(
            state,
            services=services,
            node_id="N09",
            schema_version="n09-competitor-conventions-v1",
            result_type=CompetitorConventionResult,
            prepare_input=services.research.prepare_n09_input,
            execute=lambda node_input, prompt: (
                services.research.assess_competitors_and_conventions(
                    node_input,
                    prompt,
                )
            ),
            prompt_id=PROMPT_ID,
            prompt_version=PROMPT_VERSION,
        )

    return assess_competitors_and_conventions
