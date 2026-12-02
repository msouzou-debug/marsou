"""forced password change after a temporary password

Revision ID: 0009
Revises: 0008
"""
from alembic import op
import sqlalchemy as sa


revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('must_change_password', sa.Boolean(), server_default='0', nullable=False))


def downgrade():
    op.drop_column('users', 'must_change_password')
