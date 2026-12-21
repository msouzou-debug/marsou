"""enquiry owner and notes, holding lines, campaign audience and key messages

Revision ID: 0021
Revises: 0020
"""
from alembic import op
import sqlalchemy as sa


revision = '0021'
down_revision = '0020'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('enquiries') as b:
        b.add_column(sa.Column('owner_id', sa.Integer(), nullable=True))
        b.add_column(sa.Column('notes', sa.JSON(), nullable=True))
        b.create_foreign_key('fk_enquiries_owner', 'users', ['owner_id'], ['id'], ondelete='SET NULL')
    op.add_column('qa_items', sa.Column('holding', sa.Boolean(), server_default='0', nullable=False))
    op.add_column('qa_items', sa.Column('approved_by', sa.String(length=200), server_default='', nullable=False))
    op.add_column('qa_items', sa.Column('valid_until', sa.Date(), nullable=True))
    op.add_column('campaigns', sa.Column('audience', sa.Text(), server_default='', nullable=False))
    op.add_column('campaigns', sa.Column('messages', sa.Text(), server_default='', nullable=False))


def downgrade():
    op.drop_column('campaigns', 'messages')
    op.drop_column('campaigns', 'audience')
    op.drop_column('qa_items', 'valid_until')
    op.drop_column('qa_items', 'approved_by')
    op.drop_column('qa_items', 'holding')
    with op.batch_alter_table('enquiries') as b:
        b.drop_constraint('fk_enquiries_owner', type_='foreignkey')
        b.drop_column('notes')
        b.drop_column('owner_id')
