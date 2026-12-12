from collections.abc import Awaitable, Callable
from typing import Any

from app.infrastructure.workflows.campaign_generation.services import (
    CampaignGenerationServices,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)


def build_localize_campaign_node(
    services: CampaignGenerationServices,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def localize_campaign(
        state: CampaignGenerationState,
    ) -> dict[str, Any]:
        generation_input = state["generation_input"]
        draft = generation_input.saved_draft
        if draft is None:
            draft = await services.generate_campaign_copy(generation_input)
        return {"campaign_draft": draft}

    return localize_campaign
