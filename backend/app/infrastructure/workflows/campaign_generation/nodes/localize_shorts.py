from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.services import (
    CampaignGenerationServices,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.modules.campaign_internationalization.generation_schemas import (
    LocalizedShortDraft,
)
from app.modules.cultural_guardrails.schemas import CulturalRiskAssessment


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
        short_cultural_assessments: dict[UUID, CulturalRiskAssessment] = {}
        blocked_short_ids: list[UUID] = []

        for source_short in generation_input.shorts:
            if source_short.status.value == "ready":
                continue

            services.mark_short_running(source_short.generation_id)
            try:
                pre_risk = await services.assess_short_cultural_risk(
                    generation_input,
                    source_short,
                )
                draft = source_short.saved_draft
                if draft is None:
                    draft = await services.generate_short_copy(
                        generation_input,
                        source_short,
                        campaign_draft,
                        cultural_prohibitions=pre_risk.confirmed_prohibitions,
                    )
                post_risk = await services.assess_short_cultural_risk(
                    generation_input,
                    source_short,
                    draft=draft,
                )
                short_cultural_assessments[source_short.source_short_id] = post_risk
                if post_risk.status == "blocked":
                    blocked_short_ids.append(source_short.source_short_id)
                    error_code = services.mark_short_failed(
                        source_short.generation_id,
                        AppError(
                            422,
                            "cultural_risk_blocked",
                            "Short contains confirmed cultural risk prohibitions and cannot be auto-rendered.",
                        ),
                    )
                    failed_short_errors[source_short.source_short_id] = error_code
                    continue
                short_drafts[source_short.source_short_id] = draft
            except Exception as exc:
                error_code = services.mark_short_failed(source_short.generation_id, exc)
                failed_short_errors[source_short.source_short_id] = error_code

        return {
            "short_drafts": short_drafts,
            "failed_short_errors": failed_short_errors,
            "short_cultural_assessments": short_cultural_assessments,
            "blocked_short_ids": blocked_short_ids,
        }

    return localize_shorts
