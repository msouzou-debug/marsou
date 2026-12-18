"""tone on enquiries and statements

Revision ID: 0019
Revises: 0018
"""
from alembic import op
import sqlalchemy as sa


revision = '0019'
down_revision = '0018'
branch_labels = None
depends_on = None


def upgrade():
    for table in ('enquiries', 'statements'):
        op.add_column(table, sa.Column('tone', sa.String(length=3), server_default='', nullable=False))
        op.add_column(table, sa.Column('tone_by', sa.String(length=5), server_default='', nullable=False))
    with op.batch_alter_table('posts') as b:
        b.add_column(sa.Column('health_day_id', sa.Integer(), nullable=True))
        b.create_foreign_key('fk_posts_health_day', 'health_days', ['health_day_id'], ['id'], ondelete='SET NULL')


def downgrade():
    with op.batch_alter_table('posts') as b:
        b.drop_constraint('fk_posts_health_day', type_='foreignkey')
        b.drop_column('health_day_id')
    for table in ('enquiries', 'statements'):
        op.drop_column(table, 'tone_by')
        op.drop_column(table, 'tone')
