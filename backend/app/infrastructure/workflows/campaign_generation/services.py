from typing import Protocol
from uuid import UUID

from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
    CountryShortInput,
    LocalizedCampaignDraft,
    LocalizedShortDraft,
)


class CampaignGenerationServices(Protocol):
    async def generate_campaign_copy(
        self, generation_input: CountryGenerationInput
    ) -> LocalizedCampaignDraft: ...

    async def generate_short_copy(
        self,
        generation_input: CountryGenerationInput,
        source_short: CountryShortInput,
        campaign_draft: LocalizedCampaignDraft,
    ) -> LocalizedShortDraft: ...

    def mark_short_running(self, generation_id: UUID) -> None: ...

    def mark_short_failed(self, generation_id: UUID, error: Exception) -> str: ...
