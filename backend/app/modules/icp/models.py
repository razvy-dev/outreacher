import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Column, DateTime, Enum
from sqlmodel import Field, SQLModel

from app.modules.icp.enums import (
    DiscoveryChannel,
    GroupType,
    Payer,
    Platform,
    PurchasingPower,
)


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


def enum_column(enum_type: type[StrEnum]) -> Column[Any]:
    return Column(
        Enum(
            enum_type,
            name=f"icp_{enum_type.__name__.lower()}",
            native_enum=False,
            values_callable=lambda members: [item.value for item in members],
        ),
        nullable=False,
    )


class ICP(SQLModel, table=True):
    __tablename__ = "icp"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(foreign_key="organization.id", index=True)
    name: str | None = Field(default=None, max_length=120)
    age_min: int | None = Field(default=None, ge=0, le=120)
    age_max: int | None = Field(default=None, ge=0, le=120)
    minors_share: float | None = Field(default=None, ge=0, le=100)
    gender_split: dict[str, float] | None = Field(default=None, sa_type=JSON)
    purchasing_power: PurchasingPower = Field(
        default=PurchasingPower.UNKNOWN,
        sa_column=enum_column(PurchasingPower),
    )
    payer: Payer = Field(default=Payer.UNKNOWN, sa_column=enum_column(Payer))
    group_types: list[GroupType] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, default=list),
    )
    motivations: list[str] = Field(default_factory=list, sa_type=JSON)
    pain_points: list[str] = Field(default_factory=list, sa_type=JSON)
    interests: list[str] = Field(default_factory=list, sa_type=JSON)
    platforms: list[Platform] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, default=list),
    )
    discovery_channels: list[DiscoveryChannel] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, default=list),
    )
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),
    )
    updated_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),
    )


class ICPLanguage(SQLModel, table=True):
    __tablename__ = "icp_language"

    icp_id: uuid.UUID = Field(foreign_key="icp.id", primary_key=True)
    language_glottocode: str = Field(
        foreign_key="language.glottocode", primary_key=True, max_length=8
    )


class ICPOccupation(SQLModel, table=True):
    __tablename__ = "icp_occupation"

    icp_id: uuid.UUID = Field(foreign_key="icp.id", primary_key=True)
    industry_code: str = Field(
        foreign_key="industry.code", primary_key=True, max_length=10
    )
