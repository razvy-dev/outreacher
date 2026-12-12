"""merge razvan2 shorts and alex-dev2 chat heads

Revision ID: ba369450abd5
Revises: 68792857d874, f3b8c9d2e4a1
Create Date: 2026-12-12 20:15:00.000000

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = 'ba369450abd5'
down_revision = ('68792857d874', 'f3b8c9d2e4a1')
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
