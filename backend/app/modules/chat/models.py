import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, CheckConstraint, Column, Enum
from sqlmodel import Field, SQLModel

from app.modules.chat.enums import ChatMessageRole


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


def enum_column(enum_type: type[StrEnum]) -> Column[Any]:
    return Column(
        Enum(
            enum_type,
            name=f"chat_{enum_type.__name__.lower()}",
            native_enum=False,
            values_callable=lambda members: [item.value for item in members],
        ),
        nullable=False,
    )


class ChatThread(SQLModel, table=True):
    __tablename__ = "chat_thread"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id",
        index=True,
        ondelete="CASCADE",
    )
    user_id: uuid.UUID = Field(
        foreign_key="user.id",
        index=True,
        ondelete="CASCADE",
    )
    title: str = Field(max_length=255)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class ChatMessage(SQLModel, table=True):
    __tablename__ = "chat_message"
    __table_args__ = (
        CheckConstraint(
            "tool_calls_count >= 0",
            name="ck_chat_message_tool_calls_nonnegative",
        ),
        CheckConstraint(
            "input_tokens >= 0",
            name="ck_chat_message_input_tokens_nonnegative",
        ),
        CheckConstraint(
            "output_tokens >= 0",
            name="ck_chat_message_output_tokens_nonnegative",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    thread_id: uuid.UUID = Field(
        foreign_key="chat_thread.id",
        index=True,
        ondelete="CASCADE",
    )
    organization_id: uuid.UUID = Field(
        foreign_key="organization.id",
        index=True,
        ondelete="CASCADE",
    )
    role: ChatMessageRole = Field(sa_column=enum_column(ChatMessageRole))
    content: str
    citations: list[dict[str, Any]] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False),
    )
    tool_calls_count: int = Field(default=0, ge=0)
    provider: str | None = Field(default=None, max_length=32)
    model: str | None = Field(default=None, max_length=128)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    created_at: datetime = Field(default_factory=get_datetime_utc)
