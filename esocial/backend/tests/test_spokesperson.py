"""Staff photos, the spokesperson's brief, alerts and statements (owner's decisions of 18/12/2026)."""
import io
from datetime import date, timedelta

from sqlalchemy import select

from app import inbox
from app.config import settings
from app.db import now
from app.models import Account, Asset, AuditLog, EmailOutbox, InboxItem
from .conftest import EDITOR, INBOX, LCA, VIEWER
from .test_workflow import PNG, new_post, upload


def test_staff_photo_needs_no_form(login, db):
    ed = login(EDITOR)
    bare = {"name_el": "Δρ. Δοκιμή", "alt_el": "Πορτρέτο γιατρού", "has_people": "true"}
    assert ed.post("/api/assets", data=bare, files={"file": ("a.png", io.BytesIO(PNG), "image/png")}).status_code == 422  # a person, no form, no tick
    r = ed.post("/api/assets", data=bare | {"staff": "true"}, files={"file": ("a.png", io.BytesIO(PNG), "image/png")})
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["staff"] and a["staff_by"] == EDITOR and a["has_people"] and a["consent_state"]["k"] == "staff"
    p = new_post(ed, assets=[a["id"]])
    assert p["blockers"] == [] and ed.post(f"/api/posts/{p['id']}/submit").json()["status"] == "review"
    log = db.scalars(select(AuditLog).where(AuditLog.entity == "asset", AuditLog.entity_id == str(a["id"]))).all()
    assert log and log[0].after.get("staff") is True  # who ticked it stays on record
    # taking the tick back is refused while no form is on file
    assert ed.put(f"/api/assets/{a['id']}", json={"staff": False}).status_code == 422
    # a file with a form can gain and lose the tick; an expired form stops blocking once it is ticked
    old = next(x for x in ed.get("/api/assets").json() if x["consent_state"]["k"] == "expired")
    p2 = new_post(ed, accounts=[1], assets=[old["id"]])
    assert ed.post(f"/api/posts/{p2['id']}/submit").status_code == 422
    assert ed.put(f"/api/assets/{old['id']}", json={"staff": True}).json()["staff"] is True
    assert ed.post(f"/api/posts/{p2['id']}/submit").json()["status"] == "review"
    assert ed.put(f"/api/assets/{old['id']}", json={"staff": False}).json()["staff"] is False
    assert db.get(Asset, old["id"]).staff_by == ""  # and the seeded file is back as it was


def test_statements_log(login):
    ed, vw, lca = login(EDITOR), login(VIEWER), login(LCA)
    body = {"said_on": date.today().isoformat(), "channel": "tv", "outlet": "ΡΙΚ1", "topic": "Λίστες αναμονής",
            "text": "Ο Οργανισμός προσλαμβάνει προσωπικό για να μειώσει τις λίστες.", "url": ""}
    assert vw.post("/api/statements", json=body).status_code == 403 and lca.post("/api/statements", json=body).status_code == 403
    assert ed.post("/api/statements", json=body | {"channel": "fax"}).status_code == 422
    assert ed.post("/api/statements", json=body | {"said_on": (date.today() + timedelta(days=1)).isoformat()}).status_code == 422
    assert ed.post("/api/statements", json=body | {"url": "javascript:alert(1)"}).status_code == 422
    old = settings.spokesperson_name
    settings.spokesperson_name = "Δοκιμαστικός Εκπρόσωπος"
    try:
        s = ed.post("/api/statements", json=body).json()
    finally:
        settings.spokesperson_name = old
    assert s["speaker"] == "Δοκιμαστικός Εκπρόσωπος" and s["created_by"] == EDITOR
    news = next(i for i in ed.get("/api/inbox?view=listen&status=all").json()["items"] if i["kind"] == "news")
    s2 = ed.put(f"/api/statements/{s['id']}", json=body | {"speaker": "Άλλος", "inbox_item_id": news["id"]}).json()
    assert s2["speaker"] == "Άλλος" and s2["inbox_item_id"] == news["id"]
    lst = vw.get("/api/statements?q=λιστες").json()  # read-only users see the log; search ignores accents
    assert [x["id"] for x in lst["items"]] == [s["id"]] and not lst["can_edit"] and "tv" in lst["channels"]
    assert vw.get("/api/statements?q=καιρός").json()["items"] == []
    assert vw.delete(f"/api/statements/{s['id']}").status_code == 403
    assert ed.delete(f"/api/statements/{s['id']}").status_code == 204 and ed.get("/api/statements").json()["items"] == []


def _item(db, text, tone, hours=1, kind="news"):
    acc = db.scalars(select(Account)).first()
    it = InboxItem(kind=kind, source="feed", network="web", account_id=None, external_id=f"t-{text[:20]}-{now().timestamp()}", author="Εφημερίδα",
                   text=text, url="https://news.example.cy/x", received_at=now() - timedelta(hours=hours), status="open", tone=tone)
    db.add(it)
    db.flush()
    return it


def test_brief_and_alerts(login, db, monkeypatch):
    for k, v in (("spokesperson_email", ""), ("brief_daily", True), ("brief_hour", 8), ("alert_negative", True)):
        monkeypatch.setattr(settings, k, v)
    bad = _item(db, "Απεργία στο νοσοκομείο, καταγγελίες για τον ΟΚΥπΥ", "neg")
    good = _item(db, "Νέος αξονικός τομογράφος στον ΟΚΥπΥ", "pos", hours=2)
    _item(db, "Παλιά είδηση για τον ΟΚΥπΥ", "neg", hours=80)
    db.commit()
    at = now().astimezone(inbox.TZ).replace(hour=9, minute=0)
    assert inbox.send_brief(db, at=at) is None and inbox.send_alerts(db) == 0  # no address, nothing goes out
    assert login(EDITOR).post("/api/inbox/brief").status_code == 409
    monkeypatch.setattr(settings, "spokesperson_email", "spokes@example.org")
    assert inbox.send_brief(db, at=at.replace(hour=7)) is None  # before the hour
    n = inbox.send_brief(db, at=at)
    assert n is not None and n >= 2 and inbox.send_brief(db, at=at) is None  # once a day
    mail = db.scalars(select(EmailOutbox).where(EmailOutbox.to == "spokes@example.org")).all()[-1]
    assert "ενημέρωση για τα μέσα" in mail.subject and mail.body.index("Απεργία") < mail.body.index("αξονικός")  # negative first
    assert "Παλιά είδηση" not in mail.body and "/#/spokes" in mail.body
    assert inbox.send_alerts(db) >= 1 and db.get(InboxItem, bad.id).alerted_at and not db.get(InboxItem, good.id).alerted_at
    assert inbox.send_alerts(db) == 0  # each item is announced once
    alert = db.scalars(select(EmailOutbox).where(EmailOutbox.to == "spokes@example.org")).all()[-1]
    assert "αρνητικ" in alert.subject and "Απεργία" in alert.body
    db.commit()
    assert login(VIEWER).post("/api/inbox/brief").status_code == 403
    assert login(INBOX).post("/api/inbox/brief").json()["items"] >= 2  # sent on demand, even after today's brief
    monkeypatch.setattr(settings, "brief_daily", False)
    assert inbox.send_brief(db, at=at + timedelta(days=1)) is None
    db.commit()


def test_topics_and_name_feed(login, db, monkeypatch):
    monkeypatch.setattr(settings, "listen_topics", "απεργία, ΤΑΕΠ, xx")
    monkeypatch.setattr(settings, "spokesperson_name", "Χαράλαμπος Δοκιμίδης")
    monkeypatch.setattr(settings, "listen_feeds", "https://news.example.cy/rss")
    _item(db, "Απεργία νοσηλευτών την Πέμπτη", "neu")
    db.commit()
    vw = login(VIEWER)
    r = vw.get("/api/inbox?view=listen&status=all&topic=απεργια").json()
    assert r["topics"] == ["απεργία", "ΤΑΕΠ"] and r["items"] and all("περγ" in i["text"] for i in r["items"])
    assert r["spokesperson"]["name"] == "Χαράλαμπος Δοκιμίδης" and r["spokesperson"]["email"] is False  # the address itself is not shown
    assert inbox.matches("Δηλώσεις του Χαράλαμπου Δοκιμίδη", inbox.keywords()) is False  # another case of the name does not match
    assert inbox.matches("Ο Χαράλαμπος Δοκιμίδης δήλωσε", inbox.keywords())
    feeds = inbox.feed_list()
    assert feeds[0] == "https://news.example.cy/rss" and feeds[1].startswith("https://news.google.com/rss/search?q=%22") and feeds[-1].endswith("%22&hl=el&gl=CY&ceid=CY:el")
    assert "%CE%94%CE%BF%CE%BA%CE%B9%CE%BC%CE%AF%CE%B4%CE%B7%CF%82" in feeds[-1]   # the spokesperson's name is searched too, after the keywords


def test_item_closed_in_listening_leaves_the_spokesperson_screen(login, db):
    """Closed in Listening means not relevant: it is not listed or counted for the spokesperson."""
    from app import inbox
    from app.models import InboxItem
    from .conftest import ADMIN
    it = InboxItem(kind="news", source="rss", external_id="cl-1", text="ΟΚΥπΥ: δοκιμαστικό άρθρο QQCLOSED για το κλείσιμο", author="sigmalive.com", tone="neg", tone_by="ai", notes=[])
    db.add(it)
    db.commit()
    c = login(ADMIN)
    ids = lambda: [r["id"] for r in c.get("/api/spokes/summary?days=1").json()["items"]]   # noqa: E731
    assert it.id in ids() and c.get("/api/spokes/topic?days=7&q=QQCLOSED").json()["tone"]["neg"] == 1
    assert c.put(f"/api/inbox/{it.id}", json={"status": "closed"}).status_code == 200
    assert it.id not in ids() and c.get("/api/spokes/topic?days=7&q=QQCLOSED").json()["tone"]["neg"] == 0
    assert it.id in [r["id"] for r in c.get("/api/inbox?view=listen&status=closed").json()["items"]]   # still there in Listening, under Closed
    db.delete(db.get(InboxItem, it.id))
    db.commit()
