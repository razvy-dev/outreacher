"""Add short table linking campaigns to video assets.

Revision ID: b5e7c1a9d3f2
Revises: 81eaf5fd8c15
Create Date: 2026-12-12
"""

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

revision = "b5e7c1a9d3f2"
down_revision = "81eaf5fd8c15"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "short",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("asset_id", sa.Uuid(), nullable=False),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column("date", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaign.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["asset_id"], ["asset.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_id"),
    )
    op.create_index(op.f("ix_short_campaign_id"), "short", ["campaign_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_short_campaign_id"), table_name="short")
    op.drop_table("short")
