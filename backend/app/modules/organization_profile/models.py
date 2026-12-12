import uuid
from datetime import UTC, datetime

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


class OrganizationProfile(SQLModel, table=True):
    __tablename__ = "organization_profile"
    __table_args__ = (UniqueConstraint("organization_id"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(foreign_key="organization.id", index=True)
    description: str | None = None
    positioning: str | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class OrganizationProfileMarket(SQLModel, table=True):
    __tablename__ = "organization_profile_market"

    organization_profile_id: uuid.UUID = Field(
        foreign_key="organization_profile.id", primary_key=True
    )
    market_id: uuid.UUID = Field(foreign_key="market.id", primary_key=True)
