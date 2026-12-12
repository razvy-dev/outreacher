"""N10: assess consumer motivations and constrain offer adaptation."""

from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.nodes.research_contracts import (
    ConsumerOfferResult,
)
from app.infrastructure.workflows.campaign_generation.nodes.research_node_runtime import (
    PersistedResearchNodeServices,
    execute_research_node,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)

PROMPT_ID = "campaign_generation.n10.assess_consumer_and_offer_fit"
PROMPT_VERSION = "1.0"


def build_assess_consumer_and_offer_fit_node(
    services: PersistedResearchNodeServices,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def assess_consumer_and_offer_fit(
        state: CampaignGenerationState,
    ) -> dict[str, Any]:
        return await execute_research_node(
            state,
            services=services,
            node_id="N10",
            schema_version="n10-consumer-offer-v1",
            result_type=ConsumerOfferResult,
            prepare_input=services.research.prepare_n10_input,
            execute=lambda node_input, prompt: (
                services.research.assess_consumer_and_offer_fit(
                    node_input,
                    prompt,
                )
            ),
            prompt_id=PROMPT_ID,
            prompt_version=PROMPT_VERSION,
        )

    return assess_consumer_and_offer_fit
