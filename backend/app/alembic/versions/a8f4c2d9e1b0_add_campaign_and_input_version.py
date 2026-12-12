"""Add campaign, campaign_input_version, and campaign_input_asset tables.

Revision ID: a8f4c2d9e1b0
Revises: 1ed0daa19ca4
Create Date: 2026-12-12
"""

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

revision = "a8f4c2d9e1b0"
down_revision = "1ed0daa19ca4"
branch_labels = None
depends_on = None


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False)


def upgrade() -> None:
    op.create_table(
        "campaign",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_campaign_organization_id"),
        "campaign",
        ["organization_id"],
    )

    op.create_table(
        "campaign_input_version",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("original_text", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column(
            "source_country_code",
            sqlmodel.sql.sqltypes.AutoString(length=2),
            nullable=False,
        ),
        sa.Column(
            "source_language_code",
            sqlmodel.sql.sqltypes.AutoString(length=8),
            nullable=False,
        ),
        sa.Column(
            "objective",
            _enum(
                "campaign_campaignobjective",
                "ticket_sales",
                "awareness",
                "presale",
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "version >= 1", name="ck_campaign_input_version_positive"
        ),
        sa.ForeignKeyConstraint(
            ["campaign_id"], ["campaign.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["product_id"], ["product.id"]),
        sa.ForeignKeyConstraint(["source_country_code"], ["country.alpha2_code"]),
        sa.ForeignKeyConstraint(["source_language_code"], ["language.glottocode"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "campaign_id",
            "version",
            name="uq_campaign_input_version_campaign_version",
        ),
    )
    op.create_index(
        op.f("ix_campaign_input_version_campaign_id"),
        "campaign_input_version",
        ["campaign_id"],
    )
    op.create_index(
        op.f("ix_campaign_input_version_product_id"),
        "campaign_input_version",
        ["product_id"],
    )

    op.create_table(
        "campaign_input_asset",
        sa.Column("campaign_input_version_id", sa.Uuid(), nullable=False),
        sa.Column("asset_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["asset.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["campaign_input_version_id"],
            ["campaign_input_version.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("campaign_input_version_id", "asset_id"),
    )


def downgrade() -> None:
    op.drop_table("campaign_input_asset")
    op.drop_index(
        op.f("ix_campaign_input_version_product_id"),
        table_name="campaign_input_version",
    )
    op.drop_index(
        op.f("ix_campaign_input_version_campaign_id"),
        table_name="campaign_input_version",
    )
    op.drop_table("campaign_input_version")
    op.drop_index(op.f("ix_campaign_organization_id"), table_name="campaign")
    op.drop_table("campaign")
