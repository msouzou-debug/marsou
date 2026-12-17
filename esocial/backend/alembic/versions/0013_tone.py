"""tone of comments, mentions and news items

Revision ID: 0013
Revises: 0012
"""
from alembic import op
import sqlalchemy as sa


revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('inbox_items', sa.Column('tone', sa.String(length=3), nullable=False, server_default=''))
    op.add_column('inbox_items', sa.Column('tone_by', sa.String(length=5), nullable=False, server_default=''))


def downgrade():
    op.drop_column('inbox_items', 'tone_by')
    op.drop_column('inbox_items', 'tone')
