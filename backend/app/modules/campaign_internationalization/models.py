import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import Column, Enum, Text, UniqueConstraint
from sqlmodel import Field, SQLModel


class CampaignCountryGenerationStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    READY = "ready"
    FAILED = "failed"


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


def status_column() -> Column[Any]:
    return Column(
        Enum(
            CampaignCountryGenerationStatus,
            name="campaign_country_generation_status",
            native_enum=False,
            values_callable=lambda members: [item.value for item in members],
        ),
        nullable=False,
    )


class CampaignTargetCountry(SQLModel, table=True):
    """Countries selected for a campaign's internationalization."""

    __tablename__ = "campaign_target_country"

    campaign_id: uuid.UUID = Field(
        foreign_key="campaign.id", primary_key=True, ondelete="CASCADE"
    )
    country_code: str = Field(
        foreign_key="country.alpha2_code", primary_key=True, max_length=2
    )


class CampaignCountryGeneration(SQLModel, table=True):
    """Saved localized campaign copy and country-level generation state."""

    __tablename__ = "campaign_country_generation"
    __table_args__ = (
        UniqueConstraint(
            "campaign_id", "country_code", name="uq_campaign_country_generation"
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    campaign_id: uuid.UUID = Field(
        foreign_key="campaign.id", index=True, ondelete="CASCADE"
    )
    country_code: str = Field(
        foreign_key="country.alpha2_code", max_length=2, index=True
    )
    status: CampaignCountryGenerationStatus = Field(sa_column=status_column())
    target_language_name: str | None = Field(default=None, max_length=100)
    target_language_code: str | None = Field(default=None, max_length=3)
    headline: str | None = Field(default=None, max_length=500)
    body: str | None = Field(default=None, sa_type=Text)
    call_to_action: str | None = Field(default=None, max_length=500)
    rationale: str | None = Field(default=None, sa_type=Text)
    video_asset_id: uuid.UUID | None = Field(
        default=None, foreign_key="asset.id", ondelete="SET NULL"
    )
    error_message: str | None = Field(default=None, sa_type=Text)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class CampaignShortGeneration(SQLModel, table=True):
    """Localized render of one source short for one target country."""

    __tablename__ = "campaign_short_generation"
    __table_args__ = (
        UniqueConstraint(
            "campaign_id",
            "country_code",
            "source_short_id",
            name="uq_campaign_short_generation_source",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    campaign_id: uuid.UUID = Field(
        foreign_key="campaign.id", index=True, ondelete="CASCADE"
    )
    country_code: str = Field(
        foreign_key="country.alpha2_code", max_length=2, index=True
    )
    source_short_id: uuid.UUID = Field(
        foreign_key="short.id", index=True, ondelete="CASCADE"
    )
    status: CampaignCountryGenerationStatus = Field(sa_column=status_column())
    localized_name: str | None = Field(default=None, max_length=255)
    voiceover_text: str | None = Field(default=None, sa_type=Text)
    rationale: str | None = Field(default=None, sa_type=Text)
    video_asset_id: uuid.UUID | None = Field(
        default=None, foreign_key="asset.id", ondelete="SET NULL"
    )
    error_message: str | None = Field(default=None, sa_type=Text)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)
