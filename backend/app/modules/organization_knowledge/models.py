import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, Column, UniqueConstraint
from sqlmodel import Field, SQLModel


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


class OrganizationKnowledgeIndex(SQLModel, table=True):
    __tablename__ = "organization_knowledge_index"
    __table_args__ = (UniqueConstraint("organization_id"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(foreign_key="organization.id", index=True)
    revision: int = Field(default=0, ge=0)
    status: str = Field(default="stale", max_length=24)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class OrganizationKnowledgePassage(SQLModel, table=True):
    __tablename__ = "organization_knowledge_passage"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "source_key",
            "ordinal",
            name="uq_org_knowledge_source_ordinal",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(foreign_key="organization.id", index=True)
    source_key: str = Field(max_length=128, index=True)
    source_kind: str = Field(max_length=32)
    source_id: str = Field(max_length=64)
    source_title: str = Field(max_length=512)
    source_fingerprint: str = Field(max_length=64, index=True)
    locator: str | None = Field(default=None, max_length=128)
    ordinal: int = Field(ge=0)
    content: str
    embedding_model: str = Field(max_length=128)
    embedding_dimensions: int = Field(ge=1)
    embedding: list[float] = Field(sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(default_factory=get_datetime_utc)
