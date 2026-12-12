"""Add ISIC industry taxonomy table.

Revision ID: 6a2f9d1c4b80
Revises: 3fc9dee69bae
Create Date: 2026-12-12
"""

from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


revision = "6a2f9d1c4b80"
down_revision = "3fc9dee69bae"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "industry",
        sa.Column("code", sqlmodel.sql.sqltypes.AutoString(length=10), nullable=False),
        sa.Column("label", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column("level", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
        sa.Column("parent_code", sqlmodel.sql.sqltypes.AutoString(length=10), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("language", sqlmodel.sql.sqltypes.AutoString(length=2), nullable=False),
        sa.ForeignKeyConstraint(["parent_code"], ["industry.code"]),
        sa.PrimaryKeyConstraint("code"),
    )
    op.create_index(op.f("ix_industry_level"), "industry", ["level"], unique=False)
    op.create_index(
        op.f("ix_industry_parent_code"), "industry", ["parent_code"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_industry_parent_code"), table_name="industry")
    op.drop_index(op.f("ix_industry_level"), table_name="industry")
    op.drop_table("industry")
