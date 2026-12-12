import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator
from pydantic import Field as PydanticField
from sqlmodel import SQLModel


class OrganizationKnowledgeQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = PydanticField(min_length=3, max_length=2000)
    top_k: int = PydanticField(default=8, ge=1, le=20)

    @field_validator("question")
    @classmethod
    def question_must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError(
                "question must contain at least three non-space characters"
            )
        return cleaned


class OrganizationKnowledgeCitation(SQLModel):
    passage_id: uuid.UUID
    source_kind: str
    source_id: str
    source_title: str
    locator: str | None = None
    excerpt: str
    score: float


class OrganizationKnowledgeSearchResult(SQLModel):
    organization_id: uuid.UUID
    index_revision: int
    stale_sources_excluded: int
    index_stale: bool
    citations: list[OrganizationKnowledgeCitation]


class OrganizationKnowledgeAnswer(SQLModel):
    organization_id: uuid.UUID
    answer: str
    citations: list[OrganizationKnowledgeCitation]
    index_stale: bool
    stale_sources_excluded: int
    generated_at: datetime


class OrganizationKnowledgeStatus(SQLModel):
    organization_id: uuid.UUID
    status: str
    revision: int
    index_stale: bool
    source_count: int
    passage_count: int
    updated_at: datetime | None
