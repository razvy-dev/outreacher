"""Add organization table.

Revision ID: b2d4f7a91c30
Revises: a7c3e1b4f902
Create Date: 2026-12-12
"""

from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


revision = "b2d4f7a91c30"
down_revision = "a7c3e1b4f902"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "organization",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column("website", sqlmodel.sql.sqltypes.AutoString(length=2048), nullable=False),
        sa.Column("industry_code", sqlmodel.sql.sqltypes.AutoString(length=10), nullable=False),
        sa.Column("home_country_code", sqlmodel.sql.sqltypes.AutoString(length=2), nullable=False),
        sa.Column(
            "primary_language_code",
            sqlmodel.sql.sqltypes.AutoString(length=8),
            nullable=False,
        ),
        sa.Column(
            "onboarding_state",
            sa.Enum(
                "draft",
                "profile_submitted",
                "approved",
                name="organization_onboarding_state",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "deletion_state",
            sa.Enum(
                "active",
                "deletion_requested",
                "purging",
                "deleted",
                name="organization_deletion_state",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
        sa.ForeignKeyConstraint(["industry_code"], ["industry.code"]),
        sa.ForeignKeyConstraint(["home_country_code"], ["country.alpha2_code"]),
        sa.ForeignKeyConstraint(["primary_language_code"], ["language.glottocode"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_organization_user_id"), "organization", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_organization_user_id"), table_name="organization")
    op.drop_table("organization")
