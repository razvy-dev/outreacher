"""Persist localized copy and per-country render outputs.

Revision ID: 71bc8a4d5e20
Revises: 9c1f4a7b2d35
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "71bc8a4d5e20"
down_revision = "9c1f4a7b2d35"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "campaign_country_generation",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "running",
                "ready",
                "failed",
                name="campaign_country_generation_status",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("target_language_name", sa.String(length=100), nullable=True),
        sa.Column("target_language_code", sa.String(length=3), nullable=True),
        sa.Column("headline", sa.String(length=500), nullable=True),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("call_to_action", sa.String(length=500), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("video_asset_id", sa.Uuid(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["campaign_id"], ["campaign.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["country_code"], ["country.alpha2_code"]),
        sa.ForeignKeyConstraint(["video_asset_id"], ["asset.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "campaign_id", "country_code", name="uq_campaign_country_generation"
        ),
    )
    op.create_index(
        op.f("ix_campaign_country_generation_campaign_id"),
        "campaign_country_generation",
        ["campaign_id"],
    )
    op.create_index(
        op.f("ix_campaign_country_generation_country_code"),
        "campaign_country_generation",
        ["country_code"],
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_campaign_country_generation_country_code"),
        table_name="campaign_country_generation",
    )
    op.drop_index(
        op.f("ix_campaign_country_generation_campaign_id"),
        table_name="campaign_country_generation",
    )
    op.drop_table("campaign_country_generation")
