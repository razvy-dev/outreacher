"""Add IAB market taxonomy and country/industry associations.

Revision ID: f1a6c8d3e902
Revises: e83b2a1c7d40
Create Date: 2026-12-12
"""

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

revision = "f1a6c8d3e902"
down_revision = "e83b2a1c7d40"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "market",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "taxonomy", sqlmodel.sql.sqltypes.AutoString(length=32), nullable=False
        ),
        sa.Column(
            "taxonomy_version",
            sqlmodel.sql.sqltypes.AutoString(length=16),
            nullable=False,
        ),
        sa.Column(
            "source_code", sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False
        ),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(length=512), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column(
            "source_url", sqlmodel.sql.sqltypes.AutoString(length=2048), nullable=False
        ),
        sa.ForeignKeyConstraint(["parent_id"], ["market.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "taxonomy", "source_code", name="uq_market_taxonomy_source_code"
        ),
    )
    op.create_index(op.f("ix_market_taxonomy"), "market", ["taxonomy"])
    op.create_table(
        "market_country",
        sa.Column("market_id", sa.Uuid(), nullable=False),
        sa.Column(
            "country_code", sqlmodel.sql.sqltypes.AutoString(length=2), nullable=False
        ),
        sa.ForeignKeyConstraint(["country_code"], ["country.alpha2_code"]),
        sa.ForeignKeyConstraint(["market_id"], ["market.id"]),
        sa.PrimaryKeyConstraint("market_id", "country_code"),
    )
    op.create_table(
        "market_industry",
        sa.Column("market_id", sa.Uuid(), nullable=False),
        sa.Column(
            "industry_code", sqlmodel.sql.sqltypes.AutoString(length=10), nullable=False
        ),
        sa.ForeignKeyConstraint(["industry_code"], ["industry.code"]),
        sa.ForeignKeyConstraint(["market_id"], ["market.id"]),
        sa.PrimaryKeyConstraint("market_id", "industry_code"),
    )


def downgrade() -> None:
    op.drop_table("market_industry")
    op.drop_table("market_country")
    op.drop_index(op.f("ix_market_taxonomy"), table_name="market")
    op.drop_table("market")
