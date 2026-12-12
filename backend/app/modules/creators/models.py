import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Column, Enum, Text, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.modules.icp.enums import Platform


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


def enum_column(enum_type: type) -> Column[Any]:
    return Column(
        Enum(
            enum_type,
            name=f"creator_{enum_type.__name__.lower()}",
            native_enum=False,
            values_callable=lambda members: [item.value for item in members],
        ),
        nullable=False,
        index=True,
    )


class Creator(SQLModel, table=True):
    """A public creator/influencer profile discovered for outreach campaigns."""

    __tablename__ = "creator"
    __table_args__ = (UniqueConstraint("organization_id", "platform", "external_id"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(foreign_key="organization.id", index=True)

    platform: Platform = Field(sa_column=enum_column(Platform))
    external_id: str = Field(max_length=128)
    username: str = Field(max_length=128)
    display_name: str | None = Field(default=None, max_length=255)
    profile_url: str = Field(max_length=2048)
    avatar_url: str | None = Field(default=None, max_length=2048)
    bio: str | None = Field(default=None, sa_type=Text)
    external_url: str | None = Field(default=None, max_length=2048)

    is_verified: bool = False
    is_private: bool = False
    is_business_account: bool | None = None
    category_name: str | None = Field(default=None, max_length=128)

    followers_count: int | None = None
    following_count: int | None = None
    posts_count: int | None = None

    bio_links: list[dict[str, Any]] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, default=list),
    )
    business_address: dict[str, Any] | None = Field(
        default=None, sa_column=Column(JSON, nullable=True)
    )
    raw_profile: dict[str, Any] | None = Field(
        default=None, sa_column=Column(JSON, nullable=True)
    )

    contact_email: str | None = Field(default=None, max_length=320)
    contact_phone: str | None = Field(default=None, max_length=64)
    is_paid_ugc_suitable: bool | None = None

    last_fetched_at: datetime | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)
