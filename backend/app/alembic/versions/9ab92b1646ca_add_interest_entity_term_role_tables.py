"""add interest entity term role tables

Revision ID: 9ab92b1646ca
Revises: c5f2a8d1e9b7
Create Date: 2026-12-12 15:29:16.631646

"""

from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = '9ab92b1646ca'
down_revision = 'c5f2a8d1e9b7'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('interest_entity',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('wikidata_qid', sqlmodel.sql.sqltypes.AutoString(length=16), nullable=True),
    sa.Column('canonical_name', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
    sa.Column('updated_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_interest_entity_canonical_name'), 'interest_entity', ['canonical_name'], unique=False)
    op.create_index(op.f('ix_interest_entity_wikidata_qid'), 'interest_entity', ['wikidata_qid'], unique=True)
    op.create_table('interest_role_version',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('entity_id', sa.Uuid(), nullable=False),
    sa.Column('country_code', sqlmodel.sql.sqltypes.AutoString(length=2), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('status', sqlmodel.sql.sqltypes.AutoString(length=16), nullable=False),
    sa.Column('social_context', sa.Text(), nullable=False),
    sa.Column('setting', sa.Text(), nullable=False),
    sa.Column('participation', sa.Text(), nullable=False),
    sa.Column('season', sa.Text(), nullable=False),
    sa.Column('spend_context', sa.Text(), nullable=False),
    sa.Column('motivation', sa.Text(), nullable=False),
    sa.Column('evidence_ids', sa.JSON(), nullable=False),
    sa.Column('embedding_model', sqlmodel.sql.sqltypes.AutoString(length=64), nullable=True),
    sa.Column('embedding', sa.JSON(), nullable=True),
    sa.Column('reviewed_by', sa.Uuid(), nullable=True),
    sa.Column('reviewed_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
    sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
    sa.ForeignKeyConstraint(['country_code'], ['country.alpha2_code'], ),
    sa.ForeignKeyConstraint(['entity_id'], ['interest_entity.id'], ),
    sa.ForeignKeyConstraint(['reviewed_by'], ['user.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('entity_id', 'country_code', 'version')
    )
    op.create_index(op.f('ix_interest_role_version_country_code'), 'interest_role_version', ['country_code'], unique=False)
    op.create_index(op.f('ix_interest_role_version_entity_id'), 'interest_role_version', ['entity_id'], unique=False)
    op.create_index(op.f('ix_interest_role_version_status'), 'interest_role_version', ['status'], unique=False)
    op.create_table('interest_term',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('entity_id', sa.Uuid(), nullable=False),
    sa.Column('term', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
    sa.Column('language_tag', sqlmodel.sql.sqltypes.AutoString(length=8), nullable=False),
    sa.Column('country_code', sqlmodel.sql.sqltypes.AutoString(length=2), nullable=True),
    sa.Column('is_primary', sa.Boolean(), nullable=False),
    sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
    sa.ForeignKeyConstraint(['country_code'], ['country.alpha2_code'], ),
    sa.ForeignKeyConstraint(['entity_id'], ['interest_entity.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('entity_id', 'term', 'language_tag', 'country_code')
    )
    op.create_index(op.f('ix_interest_term_country_code'), 'interest_term', ['country_code'], unique=False)
    op.create_index(op.f('ix_interest_term_entity_id'), 'interest_term', ['entity_id'], unique=False)
    op.create_index(op.f('ix_interest_term_language_tag'), 'interest_term', ['language_tag'], unique=False)
    op.create_index(op.f('ix_interest_term_term'), 'interest_term', ['term'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_interest_term_term'), table_name='interest_term')
    op.drop_index(op.f('ix_interest_term_language_tag'), table_name='interest_term')
    op.drop_index(op.f('ix_interest_term_entity_id'), table_name='interest_term')
    op.drop_index(op.f('ix_interest_term_country_code'), table_name='interest_term')
    op.drop_table('interest_term')
    op.drop_index(op.f('ix_interest_role_version_status'), table_name='interest_role_version')
    op.drop_index(op.f('ix_interest_role_version_entity_id'), table_name='interest_role_version')
    op.drop_index(op.f('ix_interest_role_version_country_code'), table_name='interest_role_version')
    op.drop_table('interest_role_version')
    op.drop_index(op.f('ix_interest_entity_wikidata_qid'), table_name='interest_entity')
    op.drop_index(op.f('ix_interest_entity_canonical_name'), table_name='interest_entity')
    op.drop_table('interest_entity')
