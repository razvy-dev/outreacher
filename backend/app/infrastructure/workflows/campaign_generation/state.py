from typing import TypedDict
from uuid import UUID

from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
    LocalizedCampaignDraft,
    LocalizedShortDraft,
)


class CampaignGenerationState(TypedDict, total=False):
    generation_input: CountryGenerationInput
    campaign_draft: LocalizedCampaignDraft
    short_drafts: dict[UUID, LocalizedShortDraft]
    failed_short_errors: dict[UUID, str]
