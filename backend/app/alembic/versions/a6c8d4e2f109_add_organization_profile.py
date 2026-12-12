"""Add organization profile and market selections.

Revision ID: a6c8d4e2f109
Revises: f1a6c8d3e902
Create Date: 2026-12-12
"""

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

revision = "a6c8d4e2f109"
down_revision = "f1a6c8d3e902"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "organization_profile",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("description", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("positioning", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id"),
    )
    op.create_index(
        op.f("ix_organization_profile_organization_id"),
        "organization_profile",
        ["organization_id"],
    )
    op.create_table(
        "organization_profile_market",
        sa.Column("organization_profile_id", sa.Uuid(), nullable=False),
        sa.Column("market_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["market_id"], ["market.id"]),
        sa.ForeignKeyConstraint(
            ["organization_profile_id"], ["organization_profile.id"]
        ),
        sa.PrimaryKeyConstraint("organization_profile_id", "market_id"),
    )


def downgrade() -> None:
    op.drop_table("organization_profile_market")
    op.drop_index(
        op.f("ix_organization_profile_organization_id"),
        table_name="organization_profile",
    )
    op.drop_table("organization_profile")
