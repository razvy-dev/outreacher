import uuid
from datetime import datetime

from sqlmodel import Field, SQLModel

from app.modules.campaign.enums import CampaignStatus
from app.modules.campaign_internationalization.models import (
    CampaignCountryGenerationStatus,
)


class CampaignInternationalizationCreate(SQLModel):
    source_campaign_id: uuid.UUID
    target_country_codes: list[str] = Field(min_length=1)


class CampaignInternationalizationPublic(SQLModel):
    id: uuid.UUID
    source_campaign_id: uuid.UUID
    name: str
    status: CampaignStatus
    target_country_codes: list[str]
    created_at: datetime
    updated_at: datetime


class CampaignCountryGenerationPublic(SQLModel):
    id: uuid.UUID
    campaign_id: uuid.UUID
    country_code: str
    status: CampaignCountryGenerationStatus
    target_language_name: str | None = None
    target_language_code: str | None = None
    headline: str | None = None
    body: str | None = None
    call_to_action: str | None = None
    rationale: str | None = None
    video_asset_id: uuid.UUID | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class CampaignCountryGenerationsPublic(SQLModel):
    data: list[CampaignCountryGenerationPublic]
    count: int
