"""Add organization brand profile table.

Revision ID: e83b2a1c7d40
Revises: d7a2c9e4f610
Create Date: 2026-12-12
"""

from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


revision = "e83b2a1c7d40"
down_revision = "d7a2c9e4f610"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "brand",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("voice", sa.JSON(), nullable=True),
        sa.Column(
            "slang_level",
            sa.Enum("none", "moderate", "high", name="brand_slanglevel", native_enum=False),
            nullable=True,
        ),
        sa.Column("colors", sa.JSON(), nullable=False),
        sa.Column("fonts", sa.JSON(), nullable=False),
        sa.Column("logo_asset_ids", sa.JSON(), nullable=False),
        sa.Column("brand_guide_asset_id", sa.Uuid(), nullable=True),
        sa.Column("visual_style", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.ForeignKeyConstraint(["brand_guide_asset_id"], ["asset.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id"),
    )
    op.create_index(op.f("ix_brand_organization_id"), "brand", ["organization_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_brand_organization_id"), table_name="brand")
    op.drop_table("brand")
