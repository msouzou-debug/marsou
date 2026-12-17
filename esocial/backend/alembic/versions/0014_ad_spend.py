"""spend from the ad accounts

Revision ID: 0014
Revises: 0013
"""
from alembic import op
import sqlalchemy as sa


revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('campaign_budgets', sa.Column('imported_at', sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        'ad_campaigns',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('network', sa.String(length=10), nullable=False),
        sa.Column('key', sa.String(length=300), nullable=False),
        sa.Column('name', sa.String(length=300), nullable=False),
        sa.Column('campaign_id', sa.Integer(), nullable=True),
        sa.Column('skip', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['campaign_id'], ['campaigns.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('network', 'key'),
    )
    op.create_index(op.f('ix_ad_campaigns_campaign_id'), 'ad_campaigns', ['campaign_id'], unique=False)
    op.create_table(
        'ad_spend',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('ad_campaign_id', sa.Integer(), nullable=False),
        sa.Column('start', sa.Date(), nullable=True),
        sa.Column('end', sa.Date(), nullable=True),
        sa.Column('spent', sa.Float(), nullable=False),
        sa.Column('clicks', sa.Integer(), nullable=False),
        sa.Column('impressions', sa.BigInteger(), nullable=False),
        sa.Column('source', sa.String(length=10), nullable=False),
        sa.Column('filename', sa.String(length=300), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.String(length=200), nullable=False),
        sa.ForeignKeyConstraint(['ad_campaign_id'], ['ad_campaigns.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_ad_spend_ad_campaign_id'), 'ad_spend', ['ad_campaign_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_ad_spend_ad_campaign_id'), table_name='ad_spend')
    op.drop_table('ad_spend')
    op.drop_index(op.f('ix_ad_campaigns_campaign_id'), table_name='ad_campaigns')
    op.drop_table('ad_campaigns')
    op.drop_column('campaign_budgets', 'imported_at')
