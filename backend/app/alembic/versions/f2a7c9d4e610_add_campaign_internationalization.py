"""Add campaign internationalization source and target countries.

Revision ID: f2a7c9d4e610
Revises: d4e8f2a6c910
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "f2a7c9d4e610"
down_revision = "d4e8f2a6c910"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "campaign",
        sa.Column("source_campaign_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "campaign",
        sa.Column(
            "status",
            sa.Enum("working", name="campaign_campaignstatus", native_enum=False),
            nullable=False,
            server_default="working",
        ),
    )
    op.create_foreign_key(
        "fk_campaign_source_campaign_id_campaign",
        "campaign",
        "campaign",
        ["source_campaign_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        op.f("ix_campaign_source_campaign_id"),
        "campaign",
        ["source_campaign_id"],
    )
    op.create_table(
        "campaign_target_country",
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaign.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["country_code"], ["country.alpha2_code"]),
        sa.PrimaryKeyConstraint("campaign_id", "country_code"),
    )


def downgrade() -> None:
    op.drop_table("campaign_target_country")
    op.drop_index(op.f("ix_campaign_source_campaign_id"), table_name="campaign")
    op.drop_constraint(
        "fk_campaign_source_campaign_id_campaign", "campaign", type_="foreignkey"
    )
    op.drop_column("campaign", "status")
    op.drop_column("campaign", "source_campaign_id")
