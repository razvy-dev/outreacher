"""Move campaign product associations to campaigns.

Revision ID: 9c1f4a7b2d35
Revises: f2a7c9d4e610
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "9c1f4a7b2d35"
down_revision = "f2a7c9d4e610"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "campaign_product",
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaign.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["product.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("campaign_id", "product_id"),
    )
    op.execute(
        """
        INSERT INTO campaign_product (campaign_id, product_id)
        SELECT DISTINCT iv.campaign_id, iv.product_id
        FROM campaign_input_version iv
        JOIN (
            SELECT campaign_id, MAX(version) AS version
            FROM campaign_input_version
            GROUP BY campaign_id
        ) latest
            ON latest.campaign_id = iv.campaign_id
            AND latest.version = iv.version
        JOIN campaign c ON c.id = iv.campaign_id
        JOIN product p
            ON p.id = iv.product_id
            AND p.organization_id = c.organization_id
        ON CONFLICT DO NOTHING
        """
    )
    op.drop_index(
        op.f("ix_campaign_input_version_product_id"),
        table_name="campaign_input_version",
    )
    op.drop_column("campaign_input_version", "product_id")


def downgrade() -> None:
    op.add_column(
        "campaign_input_version",
        sa.Column("product_id", sa.Uuid(), nullable=True),
    )
    op.execute(
        """
        UPDATE campaign_input_version iv
        SET product_id = (
            SELECT cp.product_id
            FROM campaign_product cp
            WHERE cp.campaign_id = iv.campaign_id
            ORDER BY cp.product_id
            LIMIT 1
        )
        """
    )
    op.alter_column("campaign_input_version", "product_id", nullable=False)
    op.create_foreign_key(
        "fk_campaign_input_version_product_id_product",
        "campaign_input_version",
        "product",
        ["product_id"],
        ["id"],
    )
    op.create_index(
        op.f("ix_campaign_input_version_product_id"),
        "campaign_input_version",
        ["product_id"],
    )
    op.drop_table("campaign_product")
