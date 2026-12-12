"""add research source and raw payload tables

Revision ID: 110ddd116f0f
Revises: 9ab92b1646ca
Create Date: 2026-12-12 15:34:30.542908

"""

from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = '110ddd116f0f'
down_revision = '9ab92b1646ca'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('source_record',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('organization_id', sa.Uuid(), nullable=True),
    sa.Column('source_type', sa.Enum('wikipedia', name='source_record_sourcetype', native_enum=False), nullable=False),
    sa.Column('url', sqlmodel.sql.sqltypes.AutoString(length=2048), nullable=False),
    sa.Column('external_key', sqlmodel.sql.sqltypes.AutoString(length=512), nullable=False),
    sa.Column('title', sqlmodel.sql.sqltypes.AutoString(length=512), nullable=False),
    sa.Column('publisher', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
    sa.Column('language_tag', sqlmodel.sql.sqltypes.AutoString(length=8), nullable=False),
    sa.Column('country_code', sqlmodel.sql.sqltypes.AutoString(length=2), nullable=True),
    sa.Column('category', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('published_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
    sa.Column('retrieved_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
    sa.Column('content_hash', sqlmodel.sql.sqltypes.AutoString(length=64), nullable=True),
    sa.Column('status', sa.Enum('found', 'fetched', 'unavailable', 'failed', name='source_record_sourcestatus', native_enum=False), nullable=False),
    sa.Column('latest_payload_id', sa.Uuid(), nullable=True),
    sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
    sa.Column('updated_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
    sa.ForeignKeyConstraint(['country_code'], ['country.alpha2_code'], ),
    sa.ForeignKeyConstraint(['organization_id'], ['organization.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_source_record_country_code'), 'source_record', ['country_code'], unique=False)
    op.create_index(op.f('ix_source_record_language_tag'), 'source_record', ['language_tag'], unique=False)
    op.create_index(op.f('ix_source_record_organization_id'), 'source_record', ['organization_id'], unique=False)
    op.create_index(op.f('ix_source_record_source_type'), 'source_record', ['source_type'], unique=False)
    op.create_index(op.f('ix_source_record_status'), 'source_record', ['status'], unique=False)
    op.create_table('raw_payload',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('source_id', sa.Uuid(), nullable=False),
    sa.Column('request_params', sa.JSON(), nullable=False),
    sa.Column('adapter_version', sqlmodel.sql.sqltypes.AutoString(length=32), nullable=False),
    sa.Column('content_type', sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
    sa.Column('content', sa.JSON(), nullable=False),
    sa.Column('content_hash', sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
    sa.Column('excerpt', sa.Text(), nullable=True),
    sa.Column('retrieved_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
    sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
    sa.ForeignKeyConstraint(['source_id'], ['source_record.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_raw_payload_content_hash'), 'raw_payload', ['content_hash'], unique=False)
    op.create_index(op.f('ix_raw_payload_source_id'), 'raw_payload', ['source_id'], unique=False)
    op.create_foreign_key(
        'source_record_latest_payload_id_fkey',
        'source_record',
        'raw_payload',
        ['latest_payload_id'],
        ['id'],
    )


def downgrade():
    op.drop_constraint('source_record_latest_payload_id_fkey', 'source_record', type_='foreignkey')
    op.drop_index(op.f('ix_raw_payload_source_id'), table_name='raw_payload')
    op.drop_index(op.f('ix_raw_payload_content_hash'), table_name='raw_payload')
    op.drop_table('raw_payload')
    op.drop_index(op.f('ix_source_record_status'), table_name='source_record')
    op.drop_index(op.f('ix_source_record_source_type'), table_name='source_record')
    op.drop_index(op.f('ix_source_record_organization_id'), table_name='source_record')
    op.drop_index(op.f('ix_source_record_language_tag'), table_name='source_record')
    op.drop_index(op.f('ix_source_record_country_code'), table_name='source_record')
    op.drop_table('source_record')
