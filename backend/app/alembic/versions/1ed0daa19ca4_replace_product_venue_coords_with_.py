"""Replace product venue coords with address and add organization languages

Revision ID: 1ed0daa19ca4
Revises: c2d9dadfd7dd
Create Date: 2026-12-12 15:04:34.473876

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes

# revision identifiers, used by Alembic.
revision = '1ed0daa19ca4'
down_revision = 'c2d9dadfd7dd'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'organization_language',
        sa.Column('organization_id', sa.Uuid(), nullable=False),
        sa.Column('language_glottocode', sqlmodel.sql.sqltypes.AutoString(length=8), nullable=False),
        sa.ForeignKeyConstraint(['language_glottocode'], ['language.glottocode']),
        sa.ForeignKeyConstraint(['organization_id'], ['organization.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('organization_id', 'language_glottocode'),
    )
    op.add_column('product', sa.Column('venue_address', sqlmodel.sql.sqltypes.AutoString(), nullable=True))
    op.drop_constraint('ck_product_venue_latitude_range', 'product', type_='check')
    op.drop_constraint('ck_product_venue_longitude_range', 'product', type_='check')
    op.drop_column('product', 'venue_longitude')
    op.drop_column('product', 'venue_latitude')


def downgrade():
    op.add_column('product', sa.Column('venue_latitude', sa.DOUBLE_PRECISION(precision=53), autoincrement=False, nullable=True))
    op.add_column('product', sa.Column('venue_longitude', sa.DOUBLE_PRECISION(precision=53), autoincrement=False, nullable=True))
    op.create_check_constraint(
        'ck_product_venue_latitude_range',
        'product',
        'venue_latitude IS NULL OR (venue_latitude >= -90 AND venue_latitude <= 90)',
    )
    op.create_check_constraint(
        'ck_product_venue_longitude_range',
        'product',
        'venue_longitude IS NULL OR (venue_longitude >= -180 AND venue_longitude <= 180)',
    )
    op.drop_column('product', 'venue_address')
    op.drop_table('organization_language')
