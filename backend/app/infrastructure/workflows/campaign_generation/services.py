from typing import Protocol
from uuid import UUID

from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
    CountryShortInput,
    LocalizedCampaignDraft,
    LocalizedShortDraft,
)
from app.modules.cultural_guardrails.schemas import (
    CulturalRiskAssessment,
    GuardrailBundle,
)


class CampaignGenerationServices(Protocol):
    async def assess_campaign_guardrails(
        self,
        generation_input: CountryGenerationInput,
        *,
        draft: LocalizedCampaignDraft | None = None,
    ) -> GuardrailBundle: ...

    async def assess_short_cultural_risk(
        self,
        generation_input: CountryGenerationInput,
        source_short: CountryShortInput,
        *,
        draft: LocalizedShortDraft | None = None,
    ) -> CulturalRiskAssessment: ...

    async def generate_campaign_copy(
        self,
        generation_input: CountryGenerationInput,
        *,
        cultural_prohibitions: list[str] | None = None,
        calendar_notes: list[str] | None = None,
    ) -> LocalizedCampaignDraft: ...

    async def generate_short_copy(
        self,
        generation_input: CountryGenerationInput,
        source_short: CountryShortInput,
        campaign_draft: LocalizedCampaignDraft,
        *,
        cultural_prohibitions: list[str] | None = None,
    ) -> LocalizedShortDraft: ...

    def mark_short_running(self, generation_id: UUID) -> None: ...

    def mark_short_failed(self, generation_id: UUID, error: Exception) -> str: ...
