"""Add campaign schedule dates and day planning items.

Revision ID: d4e8f2a6c910
Revises: ba369450abd5
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "d4e8f2a6c910"
down_revision = "ba369450abd5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("campaign", sa.Column("start_date", sa.Date(), nullable=True))
    op.add_column("campaign", sa.Column("end_date", sa.Date(), nullable=True))
    op.create_check_constraint(
        "ck_campaign_date_range",
        "campaign",
        "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
    )

    op.create_table(
        "campaign_day_item",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "note",
                "task",
                name="campaign_day_campaigndayitemkind",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("done", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaign.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_campaign_day_item_campaign_id"),
        "campaign_day_item",
        ["campaign_id"],
    )
    op.create_index(
        "ix_campaign_day_item_campaign_day",
        "campaign_day_item",
        ["campaign_id", "day"],
    )


def downgrade() -> None:
    op.drop_index("ix_campaign_day_item_campaign_day", table_name="campaign_day_item")
    op.drop_index(
        op.f("ix_campaign_day_item_campaign_id"), table_name="campaign_day_item"
    )
    op.drop_table("campaign_day_item")
    op.drop_constraint("ck_campaign_date_range", "campaign", type_="check")
    op.drop_column("campaign", "end_date")
    op.drop_column("campaign", "start_date")
