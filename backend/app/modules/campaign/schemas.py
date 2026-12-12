import uuid
from datetime import datetime

from sqlmodel import Field, SQLModel

from app.modules.campaign.enums import CampaignObjective


class CampaignInputFields(SQLModel):
    product_id: uuid.UUID
    original_text: str
    source_country_code: str = Field(max_length=2)
    source_language_code: str = Field(max_length=8)
    objective: CampaignObjective
    asset_ids: list[uuid.UUID] = Field(default_factory=list)


class CampaignCreate(CampaignInputFields):
    name: str = Field(max_length=255)


class CampaignUpdate(SQLModel):
    name: str | None = Field(default=None, max_length=255)
    product_id: uuid.UUID | None = None
    original_text: str | None = None
    source_country_code: str | None = Field(default=None, max_length=2)
    source_language_code: str | None = Field(default=None, max_length=8)
    objective: CampaignObjective | None = None
    asset_ids: list[uuid.UUID] | None = None


class CampaignInputVersionPublic(SQLModel):
    id: uuid.UUID
    campaign_id: uuid.UUID
    version: int
    product_id: uuid.UUID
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
    created_at: datetime
    updated_at: datetime
    current_input: CampaignInputVersionPublic | None = None


class CampaignsPublic(SQLModel):
    data: list[CampaignPublic]
    count: int
