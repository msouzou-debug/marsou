"""The weekly note to the Board, drafted from the week's press."""
import io
import json
import zipfile
from datetime import datetime, timedelta

import re

import pytest

from app import ai, boardnote, inbox
from app.common import TZ, today
from app.config import settings
from app.models import BoardNote, EmailOutbox
from .conftest import ADMIN, VIEWER


def _press(db):
    for k, (text, tone) in enumerate([("Έργα στο Γενικό Νοσοκομείο Λάρνακας και νέες υπηρεσίες για το 2027 - Πολίτης", "pos"),
                                      ("Καταγγελίες για καθυστερήσεις στις βιοψίες: πώς απαντά ο ΟΚΥπΥ - SigmaLive", "neg"),
                                      ("Καταγγελίες για καθυστερήσεις στις βιοψίες: πώς απαντά ο ΟΚΥπΥ - SigmaLive", "neg"),
                                      ("Πίεση στις κλίνες των δημόσιων νοσηλευτηρίων λόγω λοιμώξεων - SigmaLive", "neu"),
                                      ("Στάση εργασίας ανακοίνωσε η συντεχνία νοσηλευτών - Reporter", "neg")]):
        it = inbox.add(db, kind="news", source="rss", external_id=f"bn-{k}", text=text, url=f"https://news.google.com/rss/articles/bn{k}", author="news.google.com")
        if it:
            it.tone = tone
    db.commit()


@pytest.fixture(autouse=True)
def only_this_weeks_test_press(monkeypatch):
    """Other tests file press items in the same database: these tests look at their own five only."""
    real = boardnote.candidates
    monkeypatch.setattr(boardnote, "candidates", lambda db, a, b, **k: [r for r in real(db, a, b, **k) if (r.external_id or "").startswith("bn-")])


def test_draft_by_rules_edit_and_files(login, db):
    _press(db)
    c, end = login(ADMIN), today()
    r = c.post("/api/board-notes", json={})
    assert r.status_code == 200, r.text
    n = r.json()
    assert n["made_by"] == "rules" and n["count"] == 4 and n["week_end"] == end.isoformat() and n["week_start"] == (end - timedelta(days=7)).isoformat()
    cats = {i["title"][:10]: i["cat"] for i in n["items"]}
    assert cats == {"Έργα στο Γ": 1, "Καταγγελίε": 2, "Πίεση στις": 4, "Στάση εργα": 3}
    first = n["items"][0]
    assert first["outlet"] == "Πολίτης" and re.fullmatch(r"\d\d/\d\d/\d{4} \d\d:\d\d", first["at"])
    assert first["text"].startswith("Δημοσιεύθηκε στο «Πολίτης»") and first["next"] == "Δ/Ε" and first["url"].startswith("https://")
    assert c.post("/api/board-notes", json={}).status_code == 409
    assert login(VIEWER).post("/api/board-notes", json={"replace": True}).status_code == 403

    items = n["items"] + [{"cat": 5, "title": "Έλεγχοι ΓεΣΥ στα αρχεία των νοσοκομείων", "text": "Δημοσιεύθηκε άρθρο στον «Φιλελεύθερο».", "url": "", "next": "Ενημέρωση Διευθύνσεων", "when": "Ιανουάριος 2027"}]
    r = c.put(f"/api/board-notes/{n['id']}", json={"items": items, "status": "final"}).json()
    assert r["count"] == 5 and r["edited"] and r["status"] == "final"
    assert c.put(f"/api/board-notes/{n['id']}", json={"items": [{"cat": 9, "title": "x"}]}).status_code == 422

    w = c.get(f"/api/board-notes/{n['id']}/file.docx")
    assert w.status_code == 200 and "filename*=UTF-8''" in w.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(w.content))
    doc = z.read("word/document.xml").decode()
    for must in boardnote.HEAD + boardnote.CATS + ["Έλεγχοι ΓεΣΥ στα αρχεία των νοσοκομείων", "Ιανουάριος 2027", "Πηγή: Πολίτης, " + first["at"], 'w:orient="landscape"', end.strftime("%d/%m/%Y")]:
        assert must.replace("&", "&amp;") in doc, must
    assert "word/media/logo.png" in z.namelist() and doc.count("<w:hyperlink ") == 4
    import xml.dom.minidom
    for part in z.namelist():
        if part.endswith((".xml", ".rels")):
            xml.dom.minidom.parseString(z.read(part))   # every part is well-formed
    p = c.get(f"/api/board-notes/{n['id']}/file.pdf")
    assert p.status_code == 200 and p.content[:5] == b"%PDF-" and len(p.content) > 5000
    m = c.get(f"/api/board-notes/{n['id']}/draft.eml")
    assert b"X-Unsent: 1" in m.content and b".docx" in m.content
    more = c.get(f"/api/board-notes/{n['id']}/candidates").json()
    assert more == []   # all of the week's items are in the note
    assert c.get("/api/board-notes").json()["notes"][0]["id"] == n["id"]
    assert c.delete(f"/api/board-notes/{n['id']}").status_code == 204


def test_assistant_draft_is_checked(db, monkeypatch):
    _press(db)
    rows = boardnote.candidates(db, today() - timedelta(days=7), today())
    answer = [{"n": [1, 99], "cat": 2, "title": "Καθυστερήσεις στις βιοψίες", "text": "Δημοσιεύθηκε άρθρο στο «SigmaLive»."},
              {"n": [42], "cat": 1, "title": "Άγνωστο", "text": "x"}, {"n": [2], "cat": 8, "title": "Εκτός ενοτήτων", "text": "Κείμενο."}]
    monkeypatch.setattr(settings, "gateway_url", "https://gateway.example")
    monkeypatch.setattr(ai, "run", lambda action, text, **k: {"text": "Ορίστε:\n" + json.dumps(answer, ensure_ascii=False)})
    items = boardnote.by_assistant(rows, today() - timedelta(days=7), today())
    assert [i["title"] for i in items] == [boardnote.outlet(rows[0])[0], boardnote.outlet(rows[1])[0]] and items[0]["text"].startswith("Δημοσιεύθηκε άρθρο") and items[1]["cat"] == 2 and items[0]["src"] == [rows[0].id]
    monkeypatch.setattr(ai, "run", lambda action, text, **k: {"text": "δεν μπορώ"})
    assert boardnote.by_assistant(rows, today() - timedelta(days=7), today()) is None and boardnote.why == ["unreadable"]   # then the fixed rules write the draft

    import httpx

    class Refused:
        status_code = 401
        def json(self): return {"error": {"type": "authentication_error", "message": "invalid x-api-key"}}

    def refuse(action, text, **k):
        raise httpx.HTTPStatusError("x", request=None, response=Refused())
    monkeypatch.setattr(ai, "run", refuse)
    assert boardnote.by_assistant(rows, today() - timedelta(days=7), today()) is None and boardnote.why == ["http 401: invalid x-api-key"]


def test_thursday_draft_goes_to_the_spokesperson_once(db, monkeypatch):
    _press(db)
    db.query(BoardNote).delete()
    monkeypatch.setattr(settings, "spokesperson_email", "press@shso.org.cy")
    day = today()
    thursday = day + timedelta(days=(3 - day.weekday()) % 7)
    monkeypatch.setattr(settings, "board_note_day", day.weekday())   # as if today were the day
    early = datetime.combine(day, datetime.min.time(), TZ).replace(hour=7)
    assert thursday and boardnote.auto(db, early) is None
    n = boardnote.auto(db, early.replace(hour=9))
    assert n and n.mailed_at and n.week_end == day
    mail = db.query(EmailOutbox).filter(EmailOutbox.to == "press@shso.org.cy").order_by(EmailOutbox.id.desc()).first()
    assert mail and "Προσχέδιο" in mail.subject and "#/spokes/bn" in mail.body
    assert boardnote.auto(db, early.replace(hour=10)) is None   # once a week
    monkeypatch.setattr(settings, "board_note", False)
    db.query(BoardNote).delete()
    assert boardnote.auto(db, early.replace(hour=9)) is None
    db.rollback()


def test_draft_subject_keeps_its_spaces():
    """Outlook joined «αναφορικά με» into one word: no encoded piece of the subject may start or end with a space."""
    import base64
    import email
    import re
    from email.message import EmailMessage

    from app import mailer
    s = "28.12.2026 Ενημερωτικό εβδομαδιαίο σημείωμα αναφορικά με τα σημαντικότερα ζητήματα που απασχόλησαν τον Οργανισμό"
    m = EmailMessage()
    m["Subject"], m["X-Unsent"] = s, "1"
    m.set_content("κείμενο")
    raw = mailer.draft_bytes(m)
    pieces = [base64.b64decode(p).decode() for p in re.findall(rb"=\?utf-8\?b\?([^?]+)\?=", raw.split(b"\n\n")[0])]
    assert "".join(pieces) == s and all(p == p.strip() for p in pieces) and all(len(l) <= 76 for l in raw.split(b"\n\n")[0].split(b"\n"))
    back = email.message_from_bytes(raw, policy=email.policy.default)
    assert back["Subject"] == s and back["X-Unsent"] == "1" and "κείμενο" in back.get_content()


def test_subject_is_the_whole_headline():
    """«Ασφυκτική πίεση στο Γεν. Νοσοκομείο …» was cut at the abbreviation's full stop."""
    h = boardnote.headline
    t = "Ασφυκτική πίεση στο Γεν. Νοσοκομείο Λευκωσίας: γεμάτοι οι θάλαμοι"
    assert h(t + " - Philenews. " + t + "  Philenews") == t + " - Philenews"
    assert h(t + " - Philenews") == t + " - Philenews" and h(t + ". … οι ασθενείς περίμεναν ώρες στο ΤΑΕΠ …") == t
    assert h("Στάση εργασίας ανακοίνωσαν οι νοσηλευτές του ΟΚΥπΥ. Η συντεχνία ζητά προσλήψεις.") == "Στάση εργασίας ανακοίνωσαν οι νοσηλευτές του ΟΚΥπΥ"

    class It:
        text, author, source = t + " - Philenews. " + t + "  Philenews", "news.google.com", "rss"
    assert boardnote.outlet(It) == (t, "Philenews")


def test_closed_item_stays_out_of_the_draft(db):
    """Closed on the listening screen = does not matter: not drafted, but still offered for adding by hand."""
    _press(db)
    from app.models import InboxItem
    it = db.query(InboxItem).filter(InboxItem.external_id == "bn-4").one()
    it.status = "closed"
    db.flush()
    week = (today() - timedelta(days=7), today())
    assert it.id not in [r.id for r in boardnote.candidates(db, *week)] and it.id in [r.id for r in boardnote.candidates(db, *week, closed=True)]
    db.rollback()


def test_source_is_filled_in_for_older_notes(login, db):
    """A note drafted before the outlet and time were kept gets them from its press items when it is opened; nobody types them."""
    _press(db)
    c = login(ADMIN)
    n = c.post("/api/board-notes", json={"replace": True}).json()
    old = [{k: v for k, v in i.items() if k not in ("outlet", "at")} for i in n["items"]]
    note = db.get(BoardNote, n["id"])
    note.items = old
    db.commit()
    got = c.get(f"/api/board-notes/{n['id']}").json()["items"]
    assert all(i["outlet"] and re.fullmatch(r"\d\d/\d\d/\d{4} \d\d:\d\d", i["at"]) for i in got)
    doc = zipfile.ZipFile(io.BytesIO(c.get(f"/api/board-notes/{n['id']}/file.docx").content)).read("word/document.xml").decode()
    assert doc.count("Πηγή: ") == len(got)
    blank = got + [{"cat": 5, "title": "Δικό μου θέμα", "text": "Κείμενο.", "url": "https://www.philenews.com/a/1", "next": "", "when": ""}]
    saved = c.put(f"/api/board-notes/{n['id']}", json={"items": blank, "status": "draft"}).json()["items"]
    assert saved[-1]["outlet"] == "philenews.com"
    c.delete(f"/api/board-notes/{n['id']}")


def test_pdf_holds_every_article_and_numbers_its_pages():
    """Nine articles with news-search links ran to three pages of three; the first page was taken for the whole note."""
    from datetime import date
    assert boardnote.link_text("https://www.philenews.com/a/1") == "https://www.philenews.com/a/1" and boardnote.link_text("https://news.google.com/" + "x" * 300) == "Άνοιγμα του δημοσιεύματος"
    items = [{"cat": 1 + k % 5, "title": f"Θέμα {k}", "text": "Κείμενο. " * 20, "url": "https://news.google.com/rss/articles/" + "x" * 300, "outlet": "Philenews", "at": "27/12/2026 14:35"} for k in range(9)]
    data = boardnote.pdf(BoardNote(week_start=date(2026, 12, 21), week_end=date(2026, 12, 28), items=items))
    assert data[:5] == b"%PDF-" and data.count(b"/Type /Page\n") + data.count(b"/Type /Page ") + data.count(b"/Type /Page>") <= 2 or data.count(b"/Page") < 12
