"""Add fields needed to edit onboarding data from settings.

- icp.name, icp.created_at, icp.updated_at: an organization can have several
  ICPs, so each one needs a label and a stable order.
- brand.font_asset_ids: font files uploaded with the brand were not linked to
  it, so they could not be listed or removed later. Existing brands are
  backfilled with the font assets of their organization.

Revision ID: b8e3f1a9c472
Revises: c2d9dadfd7dd
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "b8e3f1a9c472"
down_revision = "c2d9dadfd7dd"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("icp", sa.Column("name", sa.String(length=120), nullable=True))
    op.add_column(
        "icp",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.add_column(
        "icp",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    op.add_column(
        "brand",
        sa.Column(
            "font_asset_ids",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    op.execute(
        """
        UPDATE brand
        SET font_asset_ids = coalesce(
            (
                SELECT json_agg(asset.id::text ORDER BY asset.id)
                FROM asset
                WHERE asset.organization_id = brand.organization_id
                  AND asset.kind = 'font'
            ),
            '[]'::json
        )
        """
    )


def downgrade() -> None:
    op.drop_column("brand", "font_asset_ids")
    op.drop_column("icp", "updated_at")
    op.drop_column("icp", "created_at")
    op.drop_column("icp", "name")
