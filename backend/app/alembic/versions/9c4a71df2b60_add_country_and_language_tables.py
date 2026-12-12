"""Add country and language reference tables.

Revision ID: 9c4a71df2b60
Revises: 6a2f9d1c4b80
Create Date: 2026-12-12
"""

from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


revision = "9c4a71df2b60"
down_revision = "6a2f9d1c4b80"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "country",
        sa.Column("alpha2_code", sqlmodel.sql.sqltypes.AutoString(length=2), nullable=False),
        sa.Column("alpha3_code", sqlmodel.sql.sqltypes.AutoString(length=3), nullable=False),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column("capital", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True),
        sa.Column("region", sqlmodel.sql.sqltypes.AutoString(length=100), nullable=True),
        sa.Column("subregion", sqlmodel.sql.sqltypes.AutoString(length=100), nullable=True),
        sa.PrimaryKeyConstraint("alpha2_code"),
    )
    op.create_index(op.f("ix_country_alpha3_code"), "country", ["alpha3_code"], unique=True)
    op.create_index(op.f("ix_country_name"), "country", ["name"], unique=False)
    op.create_index(op.f("ix_country_region"), "country", ["region"], unique=False)

    op.create_table(
        "language",
        sa.Column("glottocode", sqlmodel.sql.sqltypes.AutoString(length=8), nullable=False),
        sa.Column("iso639_3", sqlmodel.sql.sqltypes.AutoString(length=3), nullable=True),
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column("macroareas", sa.JSON(), nullable=False),
        sa.Column("countries", sa.JSON(), nullable=False),
        sa.Column("catalogue_version", sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
        sa.PrimaryKeyConstraint("glottocode"),
    )
    op.create_index(op.f("ix_language_iso639_3"), "language", ["iso639_3"], unique=False)
    op.create_index(op.f("ix_language_name"), "language", ["name"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_language_name"), table_name="language")
    op.drop_index(op.f("ix_language_iso639_3"), table_name="language")
    op.drop_table("language")
    op.drop_index(op.f("ix_country_region"), table_name="country")
    op.drop_index(op.f("ix_country_name"), table_name="country")
    op.drop_index(op.f("ix_country_alpha3_code"), table_name="country")
    op.drop_table("country")
