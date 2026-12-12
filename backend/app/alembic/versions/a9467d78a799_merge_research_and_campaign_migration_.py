"""merge research and campaign migration heads

Revision ID: a9467d78a799
Revises: 110ddd116f0f, a8f4c2d9e1b0
Create Date: 2026-12-12 17:53:12.605483

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = 'a9467d78a799'
down_revision = ('110ddd116f0f', 'a8f4c2d9e1b0')
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
