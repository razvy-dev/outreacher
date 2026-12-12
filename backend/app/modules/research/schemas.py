import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.modules.research.models import RawPayload, SourceRecord


class WikipediaSearchRequest(BaseModel):
    organization_id: uuid.UUID
    query: str = Field(min_length=1, max_length=255, pattern=r".*\S.*")
    language_tag: str = Field(default="en", min_length=2, max_length=8)
    limit: int = Field(default=5, ge=1, le=10)


class SourceFetchRequest(BaseModel):
    organization_id: uuid.UUID


class SourceRecordPublic(BaseModel):
    id: uuid.UUID
    source_type: str
    url: str
    external_key: str
    title: str
    publisher: str
    language_tag: str
    country_code: str | None
    category: str | None
    description: str | None
    published_at: datetime | None
    retrieved_at: datetime | None
    content_hash: str | None
    status: str
    latest_payload_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class SourceRecordsPublic(BaseModel):
    data: list[SourceRecordPublic]
    count: int


class RawPayloadPublic(BaseModel):
    id: uuid.UUID
    source_id: uuid.UUID
    request_params: dict[str, object]
    adapter_version: str
    content_type: str
    content_hash: str
    excerpt: str | None
    retrieved_at: datetime
    created_at: datetime


class SourceRecordDetail(SourceRecordPublic):
    latest_payload: RawPayloadPublic | None = None


def source_to_public(record: SourceRecord) -> SourceRecordPublic:
    return SourceRecordPublic.model_validate(record, from_attributes=True)


def payload_to_public(payload: RawPayload) -> RawPayloadPublic:
    return RawPayloadPublic.model_validate(payload, from_attributes=True)
