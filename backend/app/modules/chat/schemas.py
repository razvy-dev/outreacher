import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator
from pydantic import Field as PydanticField
from sqlmodel import SQLModel

from app.modules.chat.enums import ChatMessageRole
from app.modules.organization_knowledge.schemas import (
    OrganizationKnowledgeCitation,
    OrganizationKnowledgeStatus,
)


class ChatThreadCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = PydanticField(default=None, max_length=255)


class ChatThreadUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = PydanticField(min_length=1, max_length=255)

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("title must not be blank")
        return cleaned


class ChatThreadPublic(SQLModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    title: str
    message_count: int = 0
    last_message_preview: str | None = None
    created_at: datetime
    updated_at: datetime


class ChatThreadsPublic(SQLModel):
    data: list[ChatThreadPublic]
    count: int


class ChatMessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = PydanticField(min_length=1, max_length=8000)
    auto_refresh_knowledge: bool = True

    @field_validator("content")
    @classmethod
    def content_must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("content must not be blank")
        return cleaned


class ChatMessagePublic(SQLModel):
    id: uuid.UUID
    thread_id: uuid.UUID
    organization_id: uuid.UUID
    role: ChatMessageRole
    content: str
    citations: list[OrganizationKnowledgeCitation]
    tool_calls_count: int
    provider: str | None = None
    model: str | None = None
    input_tokens: int
    output_tokens: int
    created_at: datetime


class ChatThreadDetail(SQLModel):
    thread: ChatThreadPublic
    messages: list[ChatMessagePublic]


class ChatTurnResponse(SQLModel):
    thread: ChatThreadPublic
    user_message: ChatMessagePublic
    assistant_message: ChatMessagePublic
    knowledge_status: OrganizationKnowledgeStatus
    knowledge_refreshed: bool = False
