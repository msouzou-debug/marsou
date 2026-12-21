"""Events: the register, with links from posts and statements

Revision ID: 0024
Revises: 0023
"""
from alembic import op
import sqlalchemy as sa


revision = '0024'
down_revision = '0023'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=300), nullable=False),
        sa.Column('kind', sa.String(length=10), nullable=False),
        sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ends_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('place', sa.String(length=300), nullable=False),
        sa.Column('unit_key', sa.String(length=20), nullable=False),
        sa.Column('organiser', sa.String(length=200), nullable=False),
        sa.Column('speaker', sa.String(length=200), nullable=False),
        sa.Column('notes', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('checklist', sa.JSON(), nullable=False),
        sa.Column('attendees', sa.JSON(), nullable=False),
        sa.Column('keywords', sa.String(length=300), nullable=False),
        sa.Column('summary', sa.Text(), nullable=False),
        sa.Column('created_by', sa.String(length=200), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['unit_key'], ['units.key']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_events_starts_at'), 'events', ['starts_at'])
    for table in ('posts', 'statements'):
        op.add_column(table, sa.Column('event_id', sa.Integer(), nullable=True))
        op.create_index(op.f(f'ix_{table}_event_id'), table, ['event_id'])
        op.create_foreign_key(f'fk_{table}_event', table, 'events', ['event_id'], ['id'], ondelete='SET NULL')


def downgrade():
    for table in ('posts', 'statements'):
        op.drop_constraint(f'fk_{table}_event', table, type_='foreignkey')
        op.drop_index(op.f(f'ix_{table}_event_id'), table_name=table)
        op.drop_column(table, 'event_id')
    op.drop_index(op.f('ix_events_starts_at'), table_name='events')
    op.drop_table('events')
