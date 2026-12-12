from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from app.infrastructure.workflows.campaign_generation.services import (
    CampaignGenerationServices,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.modules.campaign_internationalization.generation_schemas import (
    LocalizedShortDraft,
)


def build_localize_shorts_node(
    services: CampaignGenerationServices,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def localize_shorts(
        state: CampaignGenerationState,
    ) -> dict[str, Any]:
        generation_input = state["generation_input"]
        campaign_draft = state["campaign_draft"]
        short_drafts: dict[UUID, LocalizedShortDraft] = {}
        failed_short_errors: dict[UUID, str] = {}

        for source_short in generation_input.shorts:
            if source_short.status.value == "ready":
                continue

            services.mark_short_running(source_short.generation_id)
            try:
                draft = source_short.saved_draft
                if draft is None:
                    draft = await services.generate_short_copy(
                        generation_input,
                        source_short,
                        campaign_draft,
                    )
                short_drafts[source_short.source_short_id] = draft
            except Exception as exc:
                error_code = services.mark_short_failed(source_short.generation_id, exc)
                failed_short_errors[source_short.source_short_id] = error_code

        return {
            "short_drafts": short_drafts,
            "failed_short_errors": failed_short_errors,
        }

    return localize_shorts
