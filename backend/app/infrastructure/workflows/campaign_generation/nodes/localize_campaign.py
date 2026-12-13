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
        pre_bundle = await services.assess_campaign_guardrails(generation_input)
        calendar_notes = [
            f"[{sig.signal_type}] {sig.title}: {sig.explanation}"
            for sig in pre_bundle.calendar_fit.signals
            if sig.signal_type in {"sensitive_conflict", "audience_likely_unavailable"}
        ]
        draft = generation_input.saved_draft
        if draft is None:
            draft = await services.generate_campaign_copy(
                generation_input,
                cultural_prohibitions=pre_bundle.cultural_risk.confirmed_prohibitions,
                calendar_notes=calendar_notes,
            )
        post_bundle = await services.assess_campaign_guardrails(
            generation_input,
            draft=draft,
        )
        return {
            "campaign_draft": draft,
            "cultural_assessment": post_bundle.cultural_risk,
            "calendar_assessment": post_bundle.calendar_fit,
            "guardrail_bundle": post_bundle,
        }

    return localize_campaign
