import uuid
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, Column, Enum, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.modules.campaign.enums import CampaignObjective, CampaignStatus


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


def enum_column(enum_type: type[StrEnum]) -> Column[Any]:
    return Column(
        Enum(
            enum_type,
            name=f"campaign_{enum_type.__name__.lower()}",
            native_enum=False,
            values_callable=lambda members: [item.value for item in members],
        ),
        nullable=False,
    )


class Campaign(SQLModel, table=True):
    __tablename__ = "campaign"
    __table_args__ = (
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name="ck_campaign_date_range",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(foreign_key="organization.id", index=True)
    source_campaign_id: uuid.UUID | None = Field(
        default=None,
        foreign_key="campaign.id",
        index=True,
        ondelete="SET NULL",
    )
    name: str = Field(max_length=255)
    status: CampaignStatus = Field(
        default=CampaignStatus.WORKING,
        sa_column=enum_column(CampaignStatus),
    )
    start_date: date | None = None
    end_date: date | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class CampaignProduct(SQLModel, table=True):
    __tablename__ = "campaign_product"

    campaign_id: uuid.UUID = Field(
        foreign_key="campaign.id", primary_key=True, ondelete="CASCADE"
    )
    product_id: uuid.UUID = Field(
        foreign_key="product.id", primary_key=True, ondelete="CASCADE"
    )


class CampaignInputVersion(SQLModel, table=True):
    __tablename__ = "campaign_input_version"
    __table_args__ = (
        UniqueConstraint(
            "campaign_id",
            "version",
            name="uq_campaign_input_version_campaign_version",
        ),
        CheckConstraint("version >= 1", name="ck_campaign_input_version_positive"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    campaign_id: uuid.UUID = Field(
        foreign_key="campaign.id", index=True, ondelete="CASCADE"
    )
    version: int = Field(default=1, ge=1)
    original_text: str
    source_country_code: str = Field(foreign_key="country.alpha2_code", max_length=2)
    source_language_code: str = Field(foreign_key="language.glottocode", max_length=8)
    objective: CampaignObjective = Field(sa_column=enum_column(CampaignObjective))
    created_at: datetime = Field(default_factory=get_datetime_utc)


class CampaignInputAsset(SQLModel, table=True):
    __tablename__ = "campaign_input_asset"

    campaign_input_version_id: uuid.UUID = Field(
        foreign_key="campaign_input_version.id", primary_key=True, ondelete="CASCADE"
    )
    asset_id: uuid.UUID = Field(
        foreign_key="asset.id", primary_key=True, ondelete="CASCADE"
    )
