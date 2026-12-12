import uuid
from datetime import UTC, datetime

from sqlalchemy import Column, Text
from sqlmodel import Field, SQLModel


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


class Short(SQLModel, table=True):
    __tablename__ = "short"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    campaign_id: uuid.UUID = Field(
        foreign_key="campaign.id", index=True, ondelete="CASCADE"
    )
    asset_id: uuid.UUID = Field(foreign_key="asset.id", unique=True, ondelete="CASCADE")
    name: str = Field(max_length=255)
    date: datetime = Field(default_factory=get_datetime_utc)
    # Speech-to-text of the video's audio; filled in by the shorts.transcribe task.
    transcript: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
