"""Add organization-scoped derived knowledge index.

Revision ID: ab41d72c95e0
Revises: f1a6c8d3e902
Create Date: 2026-12-12
"""

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

revision = "ab41d72c95e0"
down_revision = "f1a6c8d3e902"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "organization_knowledge_index",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sqlmodel.sql.sqltypes.AutoString(length=24), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id"),
    )
    op.create_index(
        op.f("ix_organization_knowledge_index_organization_id"),
        "organization_knowledge_index",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "organization_knowledge_passage",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("source_key", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("source_kind", sqlmodel.sql.sqltypes.AutoString(length=32), nullable=False),
        sa.Column("source_id", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("source_title", sqlmodel.sql.sqltypes.AutoString(length=512), nullable=False),
        sa.Column("source_fingerprint", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
        sa.Column("locator", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=True),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding_model", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("embedding_dimensions", sa.Integer(), nullable=False),
        sa.Column("embedding", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id", "source_key", "ordinal", name="uq_org_knowledge_source_ordinal"
        ),
    )
    op.create_index(
        op.f("ix_organization_knowledge_passage_organization_id"),
        "organization_knowledge_passage",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organization_knowledge_passage_source_key"),
        "organization_knowledge_passage",
        ["source_key"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organization_knowledge_passage_source_fingerprint"),
        "organization_knowledge_passage",
        ["source_fingerprint"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_organization_knowledge_passage_source_fingerprint"),
        table_name="organization_knowledge_passage",
    )
    op.drop_index(
        op.f("ix_organization_knowledge_passage_source_key"),
        table_name="organization_knowledge_passage",
    )
    op.drop_index(
        op.f("ix_organization_knowledge_passage_organization_id"),
        table_name="organization_knowledge_passage",
    )
    op.drop_table("organization_knowledge_passage")
    op.drop_index(
        op.f("ix_organization_knowledge_index_organization_id"),
        table_name="organization_knowledge_index",
    )
    op.drop_table("organization_knowledge_index")
