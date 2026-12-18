"""Key calendar dates: the reminder on the Overview and by e-mail, the proposed text, and the link from a post."""
from datetime import datetime, timedelta

from sqlalchemy import select

from app import keydays
from app.common import TZ, today
from app.config import settings
from app.models import EmailOutbox, HealthDay
from .conftest import EDITOR, VIEWER


def test_reminder_proposal_and_link(login, db, monkeypatch):
    ed, vw = login(EDITOR), login(VIEWER)
    t = today()
    d7, d5 = t + timedelta(days=7), t + timedelta(days=5)
    db.query(HealthDay).delete()
    a, b = HealthDay(month=d7.month, day=d7.day, name_el="Παγκόσμια Ημέρα Δοκιμής", name_en="World Test Day"), HealthDay(month=d5.month, day=d5.day, name_el="Ημέρα Πέντε", name_en="Day Five")
    far = t + timedelta(days=40)
    db.add_all([a, b, HealthDay(month=far.month, day=far.day, name_el="Μακρινή ημέρα", name_en="Far day")])
    db.commit()
    assert [(r["id"], r["days"]) for r in keydays.upcoming(db)] == [(b.id, 5), (a.id, 7)]
    # the Overview shows both; the e-mail lists only the date that is exactly a lead time away
    att = [x for x in vw.get("/api/overview").json()["attention"] if x["kind"] == "keyday"]
    assert len(att) == 2 and "Δοκιμής" in att[1]["el"] and att[1]["day"]["date"] == d7.isoformat()
    early = datetime(t.year, t.month, t.day, 6, tzinfo=TZ)
    assert keydays.send(db, early) is None
    before = len(db.scalars(select(EmailOutbox)).all())
    assert keydays.send(db, early.replace(hour=9)) == 1
    db.commit()
    mails = db.scalars(select(EmailOutbox).order_by(EmailOutbox.id)).all()[before:]
    assert mails and all("Δοκιμής" in m.body and "Ημέρα Πέντε" not in m.body for m in mails)
    assert keydays.send(db, early.replace(hour=10)) is None   # once a day
    db.commit()
    # the proposed text: nothing is invented while the assistant is not connected
    assert vw.post(f"/api/health-days/{a.id}/proposal").status_code == 403 and ed.post("/api/health-days/999999/proposal").status_code == 404
    p = ed.post(f"/api/health-days/{a.id}/proposal").json()
    assert p["stub"] and "Δοκιμής" in p["text"] and keydays.GAP in p["text"]
    # a post linked to the date and scheduled for it ends the reminder
    at = datetime(d7.year, d7.month, d7.day, 10, tzinfo=TZ).isoformat()
    assert ed.post("/api/posts", json={"text_el": "x", "accounts": [1], "health_day_id": 999999}).status_code == 422
    post = ed.post("/api/posts", json={"text_el": p["text"], "accounts": [1], "scheduled_at": at, "health_day_id": a.id}).json()
    assert post["health_day_id"] == a.id and [r["id"] for r in keydays.upcoming(db)] == [b.id]
    assert ed.put(f"/api/posts/{post['id']}", json={"health_day_id": None}).json()["health_day_id"] is None
    db.expire_all()
    assert len(keydays.upcoming(db)) == 2
    # lead times: the administrator's numbers, with a safe fallback
    monkeypatch.setattr(settings, "keydate_days", "14, 3")
    assert keydays.leads() == [14, 3]
    monkeypatch.setattr(settings, "keydate_days", "soon")
    assert keydays.leads() == [7, 2]
    monkeypatch.setattr(settings, "keydate_remind", False)
    assert not [x for x in vw.get("/api/overview").json()["attention"] if x["kind"] == "keyday"]
