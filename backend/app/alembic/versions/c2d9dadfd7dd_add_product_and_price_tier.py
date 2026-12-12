"""Add products and EUR price tiers.

Revision ID: c2d9dadfd7dd
Revises: a6c8d4e2f109
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "c2d9dadfd7dd"
down_revision = "a6c8d4e2f109"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "product",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("event_start", sa.Date(), nullable=True),
        sa.Column("event_end", sa.Date(), nullable=True),
        sa.Column("venue", sa.String(), nullable=True),
        sa.Column("venue_latitude", sa.Float(), nullable=True),
        sa.Column("venue_longitude", sa.Float(), nullable=True),
        sa.CheckConstraint("price >= 0", name="ck_product_price_nonnegative"),
        sa.CheckConstraint(
            "event_start IS NULL OR event_end IS NULL OR event_start <= event_end",
            name="ck_product_event_dates_ordered",
        ),
        sa.CheckConstraint(
            "venue_latitude IS NULL OR (venue_latitude >= -90 AND venue_latitude <= 90)",
            name="ck_product_venue_latitude_range",
        ),
        sa.CheckConstraint(
            "venue_longitude IS NULL OR (venue_longitude >= -180 AND venue_longitude <= 180)",
            name="ck_product_venue_longitude_range",
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_product_organization_id"), "product", ["organization_id"])
    op.create_table(
        "product_price_tier",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.CheckConstraint(
            "price >= 0", name="ck_product_price_tier_price_nonnegative"
        ),
        sa.CheckConstraint(
            "start_date <= end_date", name="ck_product_price_tier_dates_ordered"
        ),
        sa.ForeignKeyConstraint(["product_id"], ["product.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_product_price_tier_product_id"),
        "product_price_tier",
        ["product_id"],
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_product_price_tier_product_id"), table_name="product_price_tier"
    )
    op.drop_table("product_price_tier")
    op.drop_index(op.f("ix_product_organization_id"), table_name="product")
    op.drop_table("product")
