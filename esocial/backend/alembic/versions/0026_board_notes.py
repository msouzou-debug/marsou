"""weekly note to the Board

Revision ID: 0026
Revises: 0025
"""
from alembic import op
import sqlalchemy as sa


revision = '0026'
down_revision = '0025'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'board_notes',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('week_start', sa.Date(), nullable=False),
        sa.Column('week_end', sa.Date(), nullable=False),
        sa.Column('status', sa.String(10), nullable=False, server_default='draft'),
        sa.Column('items', sa.JSON(), nullable=False),
        sa.Column('made_by', sa.String(10), nullable=False, server_default='rules'),
        sa.Column('edited', sa.Boolean(), nullable=False),
        sa.Column('mailed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('updated_by', sa.String(200), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_board_notes_week_end', 'board_notes', ['week_end'], unique=True)


def downgrade():
    op.drop_index('ix_board_notes_week_end', table_name='board_notes')
    op.drop_table('board_notes')
