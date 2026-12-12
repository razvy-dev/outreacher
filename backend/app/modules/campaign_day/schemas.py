import uuid
from datetime import date, datetime

from sqlmodel import Field, SQLModel

from app.modules.campaign_day.enums import CampaignDayItemKind


class CampaignDayItemCreate(SQLModel):
    day: date
    kind: CampaignDayItemKind
    text: str = Field(max_length=2000)
    done: bool = False


class CampaignDayItemUpdate(SQLModel):
    text: str | None = Field(default=None, max_length=2000)
    done: bool | None = None


class CampaignDayItemPublic(SQLModel):
    id: uuid.UUID
    campaign_id: uuid.UUID
    day: date
    kind: CampaignDayItemKind
    text: str
    done: bool
    created_at: datetime
    updated_at: datetime


class CampaignDayItemsPublic(SQLModel):
    data: list[CampaignDayItemPublic]
    count: int
