"""Add organization ICP profile and reference selections.

Revision ID: c4e8a1b7d205
Revises: b2d4f7a91c30
Create Date: 2026-12-12
"""

from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


revision = "c4e8a1b7d205"
down_revision = "b2d4f7a91c30"
branch_labels = None
depends_on = None


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False)


def upgrade() -> None:
    op.create_table(
        "icp",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("age_min", sa.Integer(), nullable=True),
        sa.Column("age_max", sa.Integer(), nullable=True),
        sa.Column("minors_share", sa.Float(), nullable=True),
        sa.Column("gender_split", sa.JSON(), nullable=True),
        sa.Column(
            "purchasing_power",
            _enum(
                "icp_purchasingpower",
                "low",
                "low_medium",
                "medium",
                "medium_high",
                "high",
                "unknown",
            ),
            nullable=False,
        ),
        sa.Column(
            "payer",
            _enum("icp_payer", "self", "parents", "employer", "other", "unknown"),
            nullable=False,
        ),
        sa.Column("group_types", sa.JSON(), nullable=False),
        sa.Column("motivations", sa.JSON(), nullable=False),
        sa.Column("pain_points", sa.JSON(), nullable=False),
        sa.Column("interests", sa.JSON(), nullable=False),
        sa.Column("platforms", sa.JSON(), nullable=False),
        sa.Column("discovery_channels", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id"),
    )
    op.create_index(op.f("ix_icp_organization_id"), "icp", ["organization_id"])

    op.create_table(
        "icp_language",
        sa.Column("icp_id", sa.Uuid(), nullable=False),
        sa.Column(
            "language_glottocode",
            sqlmodel.sql.sqltypes.AutoString(length=8),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["icp_id"], ["icp.id"]),
        sa.ForeignKeyConstraint(["language_glottocode"], ["language.glottocode"]),
        sa.PrimaryKeyConstraint("icp_id", "language_glottocode"),
    )
    op.create_table(
        "icp_occupation",
        sa.Column("icp_id", sa.Uuid(), nullable=False),
        sa.Column(
            "industry_code",
            sqlmodel.sql.sqltypes.AutoString(length=10),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["icp_id"], ["icp.id"]),
        sa.ForeignKeyConstraint(["industry_code"], ["industry.code"]),
        sa.PrimaryKeyConstraint("icp_id", "industry_code"),
    )


def downgrade() -> None:
    op.drop_table("icp_occupation")
    op.drop_table("icp_language")
    op.drop_index(op.f("ix_icp_organization_id"), table_name="icp")
    op.drop_table("icp")
