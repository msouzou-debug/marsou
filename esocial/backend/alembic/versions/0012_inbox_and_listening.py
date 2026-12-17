"""inbox (comments) and listening (mentions, news)

Revision ID: 0012
Revises: 0011
"""
from alembic import op
import sqlalchemy as sa


revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'inbox_items',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('kind', sa.String(length=10), nullable=False),
        sa.Column('source', sa.String(length=10), nullable=False),
        sa.Column('external_id', sa.String(length=200)),
        sa.Column('network', sa.String(length=10)),
        sa.Column('account_id', sa.Integer(), sa.ForeignKey('accounts.id', ondelete='SET NULL')),
        sa.Column('unit_key', sa.String(length=20), sa.ForeignKey('units.key'), nullable=False),
        sa.Column('url', sa.String(length=800), nullable=False, server_default=''),
        sa.Column('author', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('text', sa.Text(), nullable=False, server_default=''),
        sa.Column('received_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False, server_default='new'),
        sa.Column('category', sa.String(length=12), nullable=False, server_default=''),
        sa.Column('assignee_id', sa.Integer(), sa.ForeignKey('users.id')),
        sa.Column('notes', sa.JSON(), nullable=False),
        sa.Column('referred_at', sa.DateTime(timezone=True)),
        sa.Column('referral_note', sa.Text(), nullable=False, server_default=''),
        sa.Column('answered_at', sa.DateTime(timezone=True)),
        sa.Column('answered_by', sa.String(length=200)),
        sa.UniqueConstraint('source', 'external_id'),
    )
    op.create_index('ix_inbox_items_received_at', 'inbox_items', ['received_at'])
    op.create_index('ix_inbox_items_status', 'inbox_items', ['status'])


def downgrade():
    op.drop_table('inbox_items')
