"""English names for team folders; logos filed into their groups by name

Revision ID: 0023
Revises: 0022
"""
import re
import unicodedata

from alembic import op
import sqlalchemy as sa


revision = '0023'
down_revision = '0022'
branch_labels = None
depends_on = None

EN = {"Φωτογραφίες και βιογραφικά ιατρών": "Doctors' photos and CVs", "Φωτογραφίες ιατρικού εξοπλισμού": "Medical equipment photos",
      "Κυπριακή Δημοκρατία": "Republic of Cyprus", "Ευρωπαϊκή Ένωση": "European Union", "ΟΚΥπΥ": "SHSO", "Σημαίες": "Flags"}
# Owner, 21/12/2026: "physically move the logos to their folders". Done once, by what the title, file name and tags say.
# The first group that matches takes the logo; a logo that matches none stays under "Not in a group".
RULES = [("Σημαίες", r"σημαι|flag"),
         ("ΟΚΥπΥ", r"οκυπυ|okypy|shso"),
         ("Ευρωπαϊκή Ένωση", r"ευρωπα|europ|\b(eu|ee|εε)\b"),
         ("Κυπριακή Δημοκρατία", r"κυπριακ\w* δημοκρατ|republic of cyprus|υπουργ|ministr|κυβερν|\bgov")]


def fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", (s or "").lower()) if unicodedata.category(c) != "Mn")


def group_for(text: str):
    t = re.sub(r"[_\-.]+", " ", fold(text))
    return next((g for g, rx in RULES if re.search(rx, t)), None)


def upgrade():
    op.add_column('folders', sa.Column('name_en', sa.String(length=80), server_default='', nullable=False))
    db = op.get_bind()
    for el, en in EN.items():
        db.execute(sa.text("UPDATE folders SET name_en = :en WHERE shared AND owner_id IS NULL AND name = :el"), {"en": en, "el": el})
    groups = {r.name: r.id for r in db.execute(sa.text("SELECT id, name FROM folders WHERE shared AND shelf = 'logo' AND parent_id IS NULL"))}
    filed = {r.asset_id for r in db.execute(sa.text("SELECT fi.asset_id FROM folder_items fi JOIN folders f ON f.id = fi.folder_id WHERE f.shared AND f.shelf = 'logo'"))}
    for a in db.execute(sa.text("SELECT id, name_el, name_en, filename, tags FROM assets WHERE brand AND deleted_at IS NULL")).fetchall():
        tags = a.tags if isinstance(a.tags, list) else []
        g = group_for(" ".join([a.name_el or "", a.name_en or "", a.filename or "", *map(str, tags)]))
        if a.id not in filed and g in groups:
            db.execute(sa.text("INSERT INTO folder_items (folder_id, asset_id) VALUES (:f, :a)"), {"f": groups[g], "a": a.id})


def downgrade():
    op.drop_column('folders', 'name_en')
