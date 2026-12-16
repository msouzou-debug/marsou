"""comparison period on reports sent by e-mail

Revision ID: 0011
Revises: 0010
"""
from alembic import op
import sqlalchemy as sa


revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('report_schedules', sa.Column('compare', sa.String(length=10), nullable=False, server_default='prev'))


def downgrade():
    op.drop_column('report_schedules', 'compare')
