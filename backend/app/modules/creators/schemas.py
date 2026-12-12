import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import Field as PydanticField
from sqlmodel import SQLModel

from app.modules.icp.enums import Platform


class CreatorBase(SQLModel):
    platform: Platform
    external_id: str
    username: str
    display_name: str | None = None
    profile_url: str
    avatar_url: str | None = None
    bio: str | None = None
    external_url: str | None = None
    is_verified: bool = False
    is_private: bool = False
    is_business_account: bool | None = None
    category_name: str | None = None
    followers_count: int | None = None
    following_count: int | None = None
    posts_count: int | None = None
    bio_links: list[dict[str, Any]] = PydanticField(default_factory=list)
    business_address: dict[str, Any] | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    is_paid_ugc_suitable: bool | None = None


class CreatorCreate(CreatorBase):
    organization_id: uuid.UUID
    raw_profile: dict[str, Any] | None = None
    last_fetched_at: datetime | None = None


class CreatorUpdate(SQLModel):
    display_name: str | None = None
    avatar_url: str | None = None
    bio: str | None = None
    external_url: str | None = None
    is_verified: bool | None = None
    is_private: bool | None = None
    is_business_account: bool | None = None
    category_name: str | None = None
    followers_count: int | None = None
    following_count: int | None = None
    posts_count: int | None = None
    bio_links: list[dict[str, Any]] | None = None
    business_address: dict[str, Any] | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    is_paid_ugc_suitable: bool | None = None
    raw_profile: dict[str, Any] | None = None
    last_fetched_at: datetime | None = None


class CreatorPublic(CreatorBase):
    id: uuid.UUID
    organization_id: uuid.UUID
    raw_profile: dict[str, Any] | None = None
    last_fetched_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class CreatorSearchResult(SQLModel):
    """One creator row returned by an external no-auth search endpoint."""

    platform: Platform
    external_id: str
    username: str
    display_name: str | None = None
    profile_url: str
    avatar_url: str | None = None
    is_verified: bool = False
    followers_count: int | None = None
    following_count: int | None = None
    posts_count: int | None = None
    bio: str | None = None
    bio_links: list[dict[str, Any]] = PydanticField(default_factory=list)
    external_url: str | None = None
    contact_email: str | None = None
    raw: dict[str, Any] | None = None


class CreatorSearchResponse(SQLModel):
    """Aggregated results across both no-auth search endpoints."""

    query: str
    instagram: list[CreatorSearchResult]
    tiktok: list[CreatorSearchResult]


def _utcnow() -> datetime:
    return datetime.now(UTC)
