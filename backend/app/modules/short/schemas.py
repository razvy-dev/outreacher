import uuid
from datetime import datetime

from sqlmodel import Field, SQLModel

from app.modules.assets.enums import AssetProcessingStatus


class ShortUpdate(SQLModel):
    name: str | None = Field(default=None, max_length=255)
    date: datetime | None = None


class ShortPublic(SQLModel):
    id: uuid.UUID
    campaign_id: uuid.UUID
    asset_id: uuid.UUID
    name: str
    date: datetime
    transcript: str | None = None
    mime: str
    size: int
    processing_status: AssetProcessingStatus


class ShortsPublic(SQLModel):
    data: list[ShortPublic]
    count: int


class ShortURLPublic(SQLModel):
    short_id: uuid.UUID
    asset_id: uuid.UUID
    url: str
    expires_in: int
