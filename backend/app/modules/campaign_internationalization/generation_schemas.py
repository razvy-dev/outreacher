from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.campaign_internationalization.models import (
    CampaignCountryGenerationStatus,
)
from app.modules.cultural_guardrails.schemas import AudienceSnapshot


class LocalizedCampaignDraft(BaseModel):
    language_name: str = Field(min_length=1, max_length=100)
    language_code: str = Field(pattern=r"^[a-z]{2,3}$")
    headline: str = Field(min_length=1, max_length=350)
    body: str = Field(min_length=1, max_length=3000)
    call_to_action: str = Field(min_length=1, max_length=350)
    rationale: str = Field(min_length=1, max_length=2000)


class LocalizedShortDraft(BaseModel):
    localized_name: str = Field(min_length=1, max_length=255)
    voiceover_text: str = Field(min_length=1, max_length=4000)
    rationale: str = Field(min_length=1, max_length=2000)


class CountryShortInput(BaseModel):
    source_short_id: UUID
    name: str
    date: datetime
    transcript: str | None
    storage_key: str
    generation_id: UUID
    status: CampaignCountryGenerationStatus
    saved_draft: LocalizedShortDraft | None = None


class CountryGenerationInput(BaseModel):
    campaign_id: UUID
    organization_id: UUID
    organization_owner_id: UUID
    original_text: str
    source_country_name: str
    source_country_code: str = Field(pattern=r"^[A-Z]{2}$")
    source_language_name: str
    source_language_code: str = Field(min_length=2, max_length=8)
    objective: str
    product_context: list[str]
    target_country_code: str
    target_country_name: str
    target_language_code: str | None = Field(default=None, pattern=r"^[a-z]{2,3}$")
    shorts: list[CountryShortInput]
    generation_id: UUID
    saved_draft: LocalizedCampaignDraft | None = None
    focus_short_id: UUID | None = None
    target_language_name: str | None = None
    campaign_start_date: date | None = None
    campaign_end_date: date | None = None
    event_format: str = "paid_ad_campaign"
    audience: AudienceSnapshot | None = None
    org_prohibited_terms: list[str] = Field(default_factory=list)
