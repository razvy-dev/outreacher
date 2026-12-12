"""merge razvan2 research and sebi shorts heads

Revision ID: 68792857d874
Revises: 110ddd116f0f, c7a3e9d1b6f4
Create Date: 2026-12-12 18:30:00.000000

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = '68792857d874'
down_revision = ('110ddd116f0f', 'c7a3e9d1b6f4')
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
