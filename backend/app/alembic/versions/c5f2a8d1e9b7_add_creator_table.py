"""Add creator table for influencer discovery.

Revision ID: c5f2a8d1e9b7
Revises: d81a9e3b4c62
Create Date: 2026-12-12
"""

from alembic import op
import sqlalchemy as sa


revision = "c5f2a8d1e9b7"
down_revision = "d81a9e3b4c62"
branch_labels = None
depends_on = None


def _enum(*values: str) -> sa.Enum:
    return sa.Enum(*values, name="creator_platform", native_enum=False)


def upgrade() -> None:
    op.create_table(
        "creator",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column(
            "platform",
            _enum("tiktok", "instagram", "youtube", "facebook", "other"),
            nullable=False,
        ),
        sa.Column("external_id", sa.String(length=128), nullable=False),
        sa.Column("username", sa.String(length=128), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=True),
        sa.Column("profile_url", sa.String(length=2048), nullable=False),
        sa.Column("avatar_url", sa.String(length=2048), nullable=True),
        sa.Column("bio", sa.Text(), nullable=True),
        sa.Column("external_url", sa.String(length=2048), nullable=True),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.Column("is_private", sa.Boolean(), nullable=False),
        sa.Column("is_business_account", sa.Boolean(), nullable=True),
        sa.Column("category_name", sa.String(length=128), nullable=True),
        sa.Column("followers_count", sa.Integer(), nullable=True),
        sa.Column("following_count", sa.Integer(), nullable=True),
        sa.Column("posts_count", sa.Integer(), nullable=True),
        sa.Column("bio_links", sa.JSON(), nullable=False),
        sa.Column("business_address", sa.JSON(), nullable=True),
        sa.Column("raw_profile", sa.JSON(), nullable=True),
        sa.Column("contact_email", sa.String(length=320), nullable=True),
        sa.Column("contact_phone", sa.String(length=64), nullable=True),
        sa.Column("is_paid_ugc_suitable", sa.Boolean(), nullable=True),
        sa.Column("last_fetched_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organization.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id", "platform", "external_id"
        ),
    )
    op.create_index(op.f("ix_creator_organization_id"), "creator", ["organization_id"])
    op.create_index(op.f("ix_creator_platform"), "creator", ["platform"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_creator_platform"), table_name="creator")
    op.drop_index(op.f("ix_creator_organization_id"), table_name="creator")
    op.drop_table("creator")
