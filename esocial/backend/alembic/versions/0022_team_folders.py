"""team folders in the library: groups inside Logos and folders the administrator adds

Revision ID: 0022
Revises: 0021
"""
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa


revision = '0022'
down_revision = '0021'
branch_labels = None
depends_on = None

# The folders the owner asked for on 21/12/2026. They go in once, here: an administrator who deletes one does not get it back.
TOP = ["Φωτογραφίες και βιογραφικά ιατρών", "Φωτογραφίες ιατρικού εξοπλισμού"]
LOGO = ["Κυπριακή Δημοκρατία", "Ευρωπαϊκή Ένωση", "ΟΚΥπΥ", "Σημαίες"]


def upgrade():
    with op.batch_alter_table('folders') as b:
        b.alter_column('owner_id', existing_type=sa.Integer(), nullable=True)
        b.add_column(sa.Column('shared', sa.Boolean(), server_default='0', nullable=False))
        b.add_column(sa.Column('shelf', sa.String(length=10), server_default='', nullable=False))
    t = sa.table('folders', sa.column('name', sa.String), sa.column('shared', sa.Boolean), sa.column('shelf', sa.String), sa.column('created_at', sa.DateTime))
    at = datetime.now(timezone.utc).replace(tzinfo=None)
    op.bulk_insert(t, [{"name": n, "shared": True, "shelf": "", "created_at": at} for n in TOP]
                   + [{"name": n, "shared": True, "shelf": "logo", "created_at": at} for n in LOGO])


def downgrade():
    op.execute("DELETE FROM folder_items WHERE folder_id IN (SELECT id FROM folders WHERE shared)")
    op.execute("DELETE FROM folders WHERE shared")
    with op.batch_alter_table('folders') as b:
        b.drop_column('shelf')
        b.drop_column('shared')
        b.alter_column('owner_id', existing_type=sa.Integer(), nullable=False)
