"""Add organization asset metadata table.

Revision ID: d7a2c9e4f610
Revises: c4e8a1b7d205
Create Date: 2026-12-12
"""

from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


revision = "d7a2c9e4f610"
down_revision = "c4e8a1b7d205"
branch_labels = None
depends_on = None


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False)


def upgrade() -> None:
    op.create_table(
        "asset",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("storage_key", sqlmodel.sql.sqltypes.AutoString(length=1024), nullable=False),
        sa.Column("checksum", sqlmodel.sql.sqltypes.AutoString(length=128), nullable=False),
        sa.Column("mime", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("duration", sa.Integer(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column(
            "kind",
            _enum(
                "asset_assetkind",
                "logo",
                "font",
                "brand_guide",
                "photo",
                "video",
                "music",
                "reference_ad",
            ),
            nullable=False,
        ),
        sa.Column("origin", sqlmodel.sql.sqltypes.AutoString(length=2048), nullable=False),
        sa.Column(
            "processing_status",
            _enum(
                "asset_assetprocessingstatus",
                "pending",
                "processing",
                "ready",
                "failed",
            ),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key"),
    )
    op.create_index(op.f("ix_asset_organization_id"), "asset", ["organization_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_asset_organization_id"), table_name="asset")
    op.drop_table("asset")
