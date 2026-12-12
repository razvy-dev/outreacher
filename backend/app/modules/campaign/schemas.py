import uuid
from datetime import date, datetime

from sqlmodel import Field, SQLModel

from app.modules.campaign.enums import CampaignObjective, CampaignStatus


class CampaignInputFields(SQLModel):
    original_text: str
    source_country_code: str = Field(max_length=2)
    source_language_code: str = Field(max_length=8)
    objective: CampaignObjective
    asset_ids: list[uuid.UUID] = Field(default_factory=list)


class CampaignCreate(CampaignInputFields):
    name: str = Field(max_length=255)
    product_ids: list[uuid.UUID] = Field(min_length=1)
    start_date: date | None = None
    end_date: date | None = None


class CampaignUpdate(SQLModel):
    name: str | None = Field(default=None, max_length=255)
    product_ids: list[uuid.UUID] | None = Field(default=None, min_length=1)
    original_text: str | None = None
    source_country_code: str | None = Field(default=None, max_length=2)
    source_language_code: str | None = Field(default=None, max_length=8)
    objective: CampaignObjective | None = None
    asset_ids: list[uuid.UUID] | None = None
    start_date: date | None = None
    end_date: date | None = None


class CampaignInputVersionPublic(SQLModel):
    id: uuid.UUID
    campaign_id: uuid.UUID
    version: int
    original_text: str
    source_country_code: str
    source_language_code: str
    objective: CampaignObjective
    asset_ids: list[uuid.UUID] = Field(default_factory=list)
    created_at: datetime


class CampaignPublic(SQLModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    source_campaign_id: uuid.UUID | None = None
    status: CampaignStatus
    target_country_codes: list[str] = Field(default_factory=list)
    product_ids: list[uuid.UUID] = Field(default_factory=list)
    start_date: date | None = None
    end_date: date | None = None
    created_at: datetime
    updated_at: datetime
    current_input: CampaignInputVersionPublic | None = None


class CampaignsPublic(SQLModel):
    data: list[CampaignPublic]
    count: int
