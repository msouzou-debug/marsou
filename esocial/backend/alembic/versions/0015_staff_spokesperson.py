"""staff photos, spokesperson alerts, statements log

Revision ID: 0015
Revises: 0014
"""
from alembic import op
import sqlalchemy as sa


revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('assets', sa.Column('staff', sa.Boolean(), nullable=False, server_default='0'))
    op.add_column('assets', sa.Column('staff_by', sa.String(length=200), nullable=False, server_default=''))
    op.add_column('inbox_items', sa.Column('alerted_at', sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        'statements',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('said_on', sa.Date(), nullable=False),
        sa.Column('channel', sa.String(length=10), nullable=False),
        sa.Column('outlet', sa.String(length=200), nullable=False),
        sa.Column('topic', sa.String(length=200), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('url', sa.String(length=500), nullable=False),
        sa.Column('speaker', sa.String(length=200), nullable=False),
        sa.Column('inbox_item_id', sa.Integer(), nullable=True),
        sa.Column('created_by', sa.String(length=200), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['inbox_item_id'], ['inbox_items.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_statements_said_on'), 'statements', ['said_on'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_statements_said_on'), table_name='statements')
    op.drop_table('statements')
    op.drop_column('inbox_items', 'alerted_at')
    op.drop_column('assets', 'staff_by')
    op.drop_column('assets', 'staff')
