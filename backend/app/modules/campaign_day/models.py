import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import Column, Enum, Index, Text
from sqlmodel import Field, SQLModel

from app.modules.campaign_day.enums import CampaignDayItemKind


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


def enum_column(enum_type: type[CampaignDayItemKind]) -> Column[Any]:
    return Column(
        Enum(
            enum_type,
            name=f"campaign_day_{enum_type.__name__.lower()}",
            native_enum=False,
            values_callable=lambda members: [item.value for item in members],
        ),
        nullable=False,
    )


class CampaignDayItem(SQLModel, table=True):
    """Mutable planning content attached to one day of a campaign."""

    __tablename__ = "campaign_day_item"
    __table_args__ = (
        Index(
            "ix_campaign_day_item_campaign_day",
            "campaign_id",
            "day",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    campaign_id: uuid.UUID = Field(
        foreign_key="campaign.id", index=True, ondelete="CASCADE"
    )
    day: date
    kind: CampaignDayItemKind = Field(sa_column=enum_column(CampaignDayItemKind))
    text: str = Field(sa_column=Column(Text, nullable=False))
    done: bool = False
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)
