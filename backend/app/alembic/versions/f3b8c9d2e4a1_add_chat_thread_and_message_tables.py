"""Add chat_thread and chat_message tables.

Revision ID: f3b8c9d2e4a1
Revises: a9467d78a799
Create Date: 2026-12-12
"""

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

revision = "f3b8c9d2e4a1"
down_revision = "a9467d78a799"
branch_labels = None
depends_on = None


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False)


def upgrade() -> None:
    op.create_table(
        "chat_thread",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "title",
            sqlmodel.sql.sqltypes.AutoString(length=255),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organization.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_chat_thread_organization_id"),
        "chat_thread",
        ["organization_id"],
    )
    op.create_index(
        op.f("ix_chat_thread_user_id"),
        "chat_thread",
        ["user_id"],
    )

    op.create_table(
        "chat_message",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("thread_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column(
            "role",
            _enum("chat_chatmessagerole", "user", "assistant"),
            nullable=False,
        ),
        sa.Column("content", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("citations", sa.JSON(), nullable=False),
        sa.Column("tool_calls_count", sa.Integer(), nullable=False),
        sa.Column(
            "provider",
            sqlmodel.sql.sqltypes.AutoString(length=32),
            nullable=True,
        ),
        sa.Column(
            "model",
            sqlmodel.sql.sqltypes.AutoString(length=128),
            nullable=True,
        ),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "tool_calls_count >= 0",
            name="ck_chat_message_tool_calls_nonnegative",
        ),
        sa.CheckConstraint(
            "input_tokens >= 0",
            name="ck_chat_message_input_tokens_nonnegative",
        ),
        sa.CheckConstraint(
            "output_tokens >= 0",
            name="ck_chat_message_output_tokens_nonnegative",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organization.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["thread_id"],
            ["chat_thread.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_chat_message_organization_id"),
        "chat_message",
        ["organization_id"],
    )
    op.create_index(
        op.f("ix_chat_message_thread_id"),
        "chat_message",
        ["thread_id"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_chat_message_thread_id"), table_name="chat_message")
    op.drop_index(
        op.f("ix_chat_message_organization_id"),
        table_name="chat_message",
    )
    op.drop_table("chat_message")
    op.drop_index(op.f("ix_chat_thread_user_id"), table_name="chat_thread")
    op.drop_index(
        op.f("ix_chat_thread_organization_id"),
        table_name="chat_thread",
    )
    op.drop_table("chat_thread")
