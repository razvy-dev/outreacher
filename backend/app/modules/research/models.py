import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Column, Enum, Text
from sqlmodel import Field, SQLModel

from app.modules.research.enums import SourceStatus, SourceType


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


def enum_column(enum_type: type[StrEnum]) -> Column[Any]:
    return Column(
        Enum(
            enum_type,
            name=f"source_record_{enum_type.__name__.lower()}",
            native_enum=False,
            values_callable=lambda members: [item.value for item in members],
        ),
        nullable=False,
        index=True,
    )


class SourceRecord(SQLModel, table=True):
    """A retrieved research source with provenance and scope metadata.

    Raw responses are immutable rows in ``raw_payload``; re-fetching appends a
    new payload and repoints ``latest_payload_id``. Organization research stays
    private to the organization; a null ``organization_id`` is reserved for
    the platform knowledge pipeline.
    """

    __tablename__ = "source_record"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID | None = Field(
        default=None, foreign_key="organization.id", index=True
    )
    source_type: SourceType = Field(sa_column=enum_column(SourceType))
    # Canonical, adapter-resolved URL. Never composed from model output.
    url: str = Field(max_length=2048)
    # Adapter-specific resource key used to re-fetch (e.g. Wikipedia page key).
    external_key: str = Field(max_length=512)
    title: str = Field(max_length=512)
    publisher: str = Field(max_length=255)
    language_tag: str = Field(max_length=8, index=True)
    # Applicability scope; a language-wiki measurement is a language proxy
    # and is never relabeled as a country measurement.
    country_code: str | None = Field(
        default=None, foreign_key="country.alpha2_code", max_length=2, index=True
    )
    research_target_country_code: str | None = Field(
        default=None, max_length=2, index=True
    )
    category: str | None = Field(default=None, max_length=255)
    source_role: str = Field(default="general", max_length=32)
    access_status: str = Field(default="unverified", max_length=24)
    paid_organic: str = Field(default="unknown", max_length=16)
    publisher_verified: bool = Field(default=False)
    applicability: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False, default=dict)
    )
    description: str | None = Field(default=None, sa_type=Text)
    published_at: datetime | None = None
    retrieved_at: datetime | None = None
    content_hash: str | None = Field(default=None, max_length=64)
    status: SourceStatus = Field(
        default=SourceStatus.FOUND, sa_column=enum_column(SourceStatus)
    )
    latest_payload_id: uuid.UUID | None = Field(
        default=None, foreign_key="raw_payload.id"
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class RawPayload(SQLModel, table=True):
    """An immutable raw provider response for a source record."""

    __tablename__ = "raw_payload"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    source_id: uuid.UUID = Field(foreign_key="source_record.id", index=True)
    request_params: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, default=dict),
    )
    adapter_version: str = Field(max_length=32)
    content_type: str = Field(max_length=64)
    content: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, default=dict),
    )
    content_hash: str = Field(max_length=64, index=True)
    excerpt: str | None = Field(default=None, sa_type=Text)
    retrieved_at: datetime = Field(default_factory=get_datetime_utc)
    created_at: datetime = Field(default_factory=get_datetime_utc)
