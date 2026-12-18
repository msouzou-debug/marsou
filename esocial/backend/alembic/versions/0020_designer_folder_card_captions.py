"""designer folder, card captions

Revision ID: 0020
Revises: 0019
"""
from alembic import op
import sqlalchemy as sa


revision = '0020'
down_revision = '0019'
branch_labels = None
depends_on = None

assets = sa.table('assets', sa.column('brand', sa.Boolean), sa.column('design', sa.Boolean))
tpl = sa.table('post_templates', sa.column('name_el', sa.String), sa.column('card', sa.String))


def upgrade():
    op.add_column('assets', sa.Column('design', sa.Boolean(), server_default='0', nullable=False))
    op.add_column('post_templates', sa.Column('card', sa.String(length=10), server_default='', nullable=False))
    # Owner, 18/12/2026: what sits in the Logos folder is the designer's artwork, not logos. It all moves to the new
    # folder; real logos are put back by hand.
    op.execute(assets.update().where(assets.c.brand == sa.true()).values(design=sa.true(), brand=sa.false()))
    # The two card captions leave the template list of New post; the card maker writes them into the post.
    op.execute(tpl.update().where(tpl.c.name_el == 'Προφίλ γιατρού').values(card='doctor'))
    op.execute(tpl.update().where(tpl.c.name_el.like('Νέος εξοπλισμός%')).values(card='equipment'))


def downgrade():
    op.execute(assets.update().where(assets.c.design == sa.true()).values(brand=sa.true()))
    op.drop_column('post_templates', 'card')
    op.drop_column('assets', 'design')
