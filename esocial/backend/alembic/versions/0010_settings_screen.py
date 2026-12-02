"""settings saved from the screen

Revision ID: 0010
Revises: 0009
"""
from alembic import op
import sqlalchemy as sa


revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('app_settings',
                    sa.Column('key', sa.String(length=60), nullable=False),
                    sa.Column('value', sa.Text(), nullable=False),
                    sa.Column('updated_by', sa.String(length=200), nullable=True),
                    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
                    sa.PrimaryKeyConstraint('key'))


def downgrade():
    op.drop_table('app_settings')
