"""Events get a folder in the media library

Revision ID: 0025
Revises: 0024
"""
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa


revision = '0025'
down_revision = '0024'
branch_labels = None
depends_on = None

NAME, NAME_EN = "Εκδηλώσεις", "Events"


def upgrade():
    op.add_column('events', sa.Column('folder_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_events_folder', 'events', 'folders', ['folder_id'], ['id'], ondelete='SET NULL')
    db = op.get_bind()
    there = db.execute(sa.text("select id from folders where shared and parent_id is null and shelf = '' and name = :n"), {"n": NAME}).first()
    if not there:
        db.execute(sa.text("insert into folders (owner_id, parent_id, name, name_en, shared, shelf, created_at) values (null, null, :n, :e, true, '', :t)"),
                   {"n": NAME, "e": NAME_EN, "t": datetime.now(timezone.utc)})


def downgrade():
    # the team folder and what was filed in it stay: files may have been added by hand
    op.drop_constraint('fk_events_folder', 'events', type_='foreignkey')
    op.drop_column('events', 'folder_id')
