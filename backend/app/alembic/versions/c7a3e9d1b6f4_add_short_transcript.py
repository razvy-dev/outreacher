"""Add transcript column to short.

Revision ID: c7a3e9d1b6f4
Revises: b5e7c1a9d3f2
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "c7a3e9d1b6f4"
down_revision = "b5e7c1a9d3f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("short", sa.Column("transcript", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("short", "transcript")
