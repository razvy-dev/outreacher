import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Column, Text, UniqueConstraint
from sqlmodel import Field, SQLModel


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


class InterestEntity(SQLModel, table=True):
    """A canonical, reviewed public interest entity.

    Entities are global; country-specific meaning lives in role versions.
    The optional Wikidata QID is stored only when actually verified.
    """

    __tablename__ = "interest_entity"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    wikidata_qid: str | None = Field(
        default=None, max_length=16, index=True, unique=True
    )
    canonical_name: str = Field(max_length=255, index=True)
    description: str | None = Field(default=None, sa_type=Text)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class InterestTerm(SQLModel, table=True):
    """A language- and country-specific alias for an interest entity."""

    __tablename__ = "interest_term"
    __table_args__ = (
        UniqueConstraint("entity_id", "term", "language_tag", "country_code"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    entity_id: uuid.UUID = Field(foreign_key="interest_entity.id", index=True)
    term: str = Field(max_length=255, index=True)
    # Validated BCP-47 primary language tag, e.g. "en", "ro", "de", "fr".
    language_tag: str = Field(max_length=8, index=True)
    country_code: str | None = Field(
        default=None, foreign_key="country.alpha2_code", max_length=2, index=True
    )
    is_primary: bool = False
    created_at: datetime = Field(default_factory=get_datetime_utc)


class InterestRoleVersion(SQLModel, table=True):
    """A country-specific social role of an interest, versioned and reviewed.

    Controlled attributes follow technical spec §6.1: social_context, setting,
    participation, season, spend_context, motivation. AI-drafted descriptions
    remain ``draft`` until a human review promotes them.
    """

    __tablename__ = "interest_role_version"
    __table_args__ = (UniqueConstraint("entity_id", "country_code", "version"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    entity_id: uuid.UUID = Field(foreign_key="interest_entity.id", index=True)
    country_code: str = Field(
        foreign_key="country.alpha2_code", max_length=2, index=True
    )
    version: int = Field(ge=1, default=1)

    status: str = Field(max_length=16, index=True)  # draft | reviewed | superseded

    social_context: str = Field(sa_type=Text)
    setting: str = Field(sa_type=Text)
    participation: str = Field(sa_type=Text)
    season: str = Field(sa_type=Text)
    spend_context: str = Field(sa_type=Text)
    motivation: str = Field(sa_type=Text)

    # Evidence references: finding IDs are stored as UUID strings and resolved
    # once the research/finding tables (T09) exist. Empty until then.
    evidence_ids: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, default=list),
    )
    # Persisted multilingual role embedding, filled by the matching pipeline.
    embedding_model: str | None = Field(default=None, max_length=64)
    embedding: list[float] | None = Field(
        default=None, sa_column=Column(JSON, nullable=True)
    )

    reviewed_by: uuid.UUID | None = Field(default=None, foreign_key="user.id")
    reviewed_at: datetime | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)
