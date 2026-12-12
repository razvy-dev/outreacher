"""Persist localized outputs for every source campaign short.

Revision ID: 8d4a2f6c1b90
Revises: 71bc8a4d5e20
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "8d4a2f6c1b90"
down_revision = "71bc8a4d5e20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "campaign_short_generation",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("source_short_id", sa.Uuid(), nullable=False),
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
        sa.Column("localized_name", sa.String(length=255), nullable=True),
        sa.Column("voiceover_text", sa.Text(), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("video_asset_id", sa.Uuid(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaign.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["country_code"], ["country.alpha2_code"]),
        sa.ForeignKeyConstraint(["source_short_id"], ["short.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["video_asset_id"], ["asset.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "campaign_id",
            "country_code",
            "source_short_id",
            name="uq_campaign_short_generation_source",
        ),
    )
    op.create_index(
        op.f("ix_campaign_short_generation_campaign_id"),
        "campaign_short_generation",
        ["campaign_id"],
    )
    op.create_index(
        op.f("ix_campaign_short_generation_country_code"),
        "campaign_short_generation",
        ["country_code"],
    )
    op.create_index(
        op.f("ix_campaign_short_generation_source_short_id"),
        "campaign_short_generation",
        ["source_short_id"],
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_campaign_short_generation_source_short_id"),
        table_name="campaign_short_generation",
    )
    op.drop_index(
        op.f("ix_campaign_short_generation_country_code"),
        table_name="campaign_short_generation",
    )
    op.drop_index(
        op.f("ix_campaign_short_generation_campaign_id"),
        table_name="campaign_short_generation",
    )
    op.drop_table("campaign_short_generation")
