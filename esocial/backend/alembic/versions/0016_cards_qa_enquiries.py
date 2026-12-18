"""cards made from a photo, questions and answers, journalists' enquiries

Revision ID: 0016
Revises: 0015
"""
from alembic import op
import sqlalchemy as sa


revision = '0016'
down_revision = '0015'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('assets') as b:
        b.add_column(sa.Column('made_from', sa.Integer(), nullable=True))
        b.create_foreign_key('fk_assets_made_from', 'assets', ['made_from'], ['id'], ondelete='SET NULL')
    op.create_table(
        'qa_items',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('topic', sa.String(length=200), nullable=False),
        sa.Column('question', sa.Text(), nullable=False),
        sa.Column('answer', sa.Text(), nullable=False),
        sa.Column('updated_by', sa.String(length=200), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_qa_items_topic'), 'qa_items', ['topic'], unique=False)
    op.create_table(
        'enquiries',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('received_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('journalist', sa.String(length=200), nullable=False),
        sa.Column('outlet', sa.String(length=200), nullable=False),
        sa.Column('contact', sa.String(length=200), nullable=False),
        sa.Column('topic', sa.String(length=200), nullable=False),
        sa.Column('question', sa.Text(), nullable=False),
        sa.Column('deadline', sa.DateTime(timezone=True), nullable=True),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.Column('answer', sa.Text(), nullable=False),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('closed_by', sa.String(length=200), nullable=False),
        sa.Column('created_by', sa.String(length=200), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_enquiries_received_at'), 'enquiries', ['received_at'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_enquiries_received_at'), table_name='enquiries')
    op.drop_table('enquiries')
    op.drop_index(op.f('ix_qa_items_topic'), table_name='qa_items')
    op.drop_table('qa_items')
    with op.batch_alter_table('assets') as b:
        b.drop_constraint('fk_assets_made_from', type_='foreignkey')
        b.drop_column('made_from')
