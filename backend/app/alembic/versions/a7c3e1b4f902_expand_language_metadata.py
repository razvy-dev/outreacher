"""Align language table to Glottolog languoid fields.

Revision ID: a7c3e1b4f902
Revises: 9c4a71df2b60
Create Date: 2026-12-12
"""

from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


revision = "a7c3e1b4f902"
down_revision = "9c4a71df2b60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("language", "macroareas")
    op.add_column(
        "language",
        sa.Column(
            "level",
            sqlmodel.sql.sqltypes.AutoString(length=16),
            server_default="language",
            nullable=False,
        ),
    )
    op.add_column(
        "language",
        sa.Column("family_glottocode", sqlmodel.sql.sqltypes.AutoString(length=8)),
    )
    op.add_column(
        "language",
        sa.Column("parent_glottocode", sqlmodel.sql.sqltypes.AutoString(length=8)),
    )
    op.add_column("language", sa.Column("latitude", sa.Float(), nullable=True))
    op.add_column("language", sa.Column("longitude", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("language", "longitude")
    op.drop_column("language", "latitude")
    op.drop_column("language", "parent_glottocode")
    op.drop_column("language", "family_glottocode")
    op.drop_column("language", "level")
    op.add_column(
        "language",
        sa.Column("macroareas", sa.JSON(), nullable=False, server_default="[]"),
    )
