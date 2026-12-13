"""Persist typed commercial research source metadata.

Revision ID: d7c4a19e2f60
Revises: ce12a9f4b670
"""
from alembic import op
import sqlalchemy as sa

revision = "d7c4a19e2f60"
down_revision = "ce12a9f4b670"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "source_record", "source_type",
        existing_type=sa.Enum("wikipedia", name="source_record_sourcetype", native_enum=False),
        type_=sa.Enum("wikipedia", "public_web", name="source_record_sourcetype", native_enum=False),
        existing_nullable=False,
    )
    op.add_column("source_record", sa.Column("source_role", sa.String(length=32), server_default="general", nullable=False))
    op.add_column("source_record", sa.Column("access_status", sa.String(length=24), server_default="unverified", nullable=False))
    op.add_column("source_record", sa.Column("paid_organic", sa.String(length=16), server_default="unknown", nullable=False))
    op.add_column("source_record", sa.Column("publisher_verified", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("source_record", sa.Column("research_target_country_code", sa.String(length=2), nullable=True))
    op.create_index(op.f("ix_source_record_research_target_country_code"), "source_record", ["research_target_country_code"], unique=False)
    op.add_column("source_record", sa.Column("applicability", sa.JSON(), server_default="{}", nullable=False))
    op.alter_column("source_record", "source_role", server_default=None)
    op.alter_column("source_record", "access_status", server_default=None)
    op.alter_column("source_record", "paid_organic", server_default=None)
    op.alter_column("source_record", "publisher_verified", server_default=None)
    op.alter_column("source_record", "applicability", server_default=None)


def downgrade() -> None:
    op.drop_column("source_record", "applicability")
    op.drop_column("source_record", "paid_organic")
    op.drop_column("source_record", "publisher_verified")
    op.drop_index(op.f("ix_source_record_research_target_country_code"), table_name="source_record")
    op.drop_column("source_record", "research_target_country_code")
    op.drop_column("source_record", "access_status")
    op.drop_column("source_record", "source_role")
    op.alter_column(
        "source_record", "source_type",
        existing_type=sa.Enum("wikipedia", "public_web", name="source_record_sourcetype", native_enum=False),
        type_=sa.Enum("wikipedia", name="source_record_sourcetype", native_enum=False),
        existing_nullable=False,
    )
