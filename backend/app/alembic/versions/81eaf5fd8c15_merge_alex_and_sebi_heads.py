"""merge alex and sebi heads

Revision ID: 81eaf5fd8c15
Revises: a8f4c2d9e1b0, b8e3f1a9c472
Create Date: 2026-12-12 15:53:07.920034

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = '81eaf5fd8c15'
down_revision = ('a8f4c2d9e1b0', 'b8e3f1a9c472')
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
