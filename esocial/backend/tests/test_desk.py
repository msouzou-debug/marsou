"""Enquiry owner and notes, holding lines, the subject view, the journalists list and the campaign brief (v1.21)."""
from datetime import timedelta

from app.db import now
from app.models import Campaign, Enquiry, InboxItem, QaItem, Statement
from app.routers.meta import campaign_brief

from .conftest import EDITOR, VIEWER
from .test_cards_desk import SPOKES

TOPIC = "Κλιματισμός χειρουργείων"


def test_owner_notes_holding_lines_subject_view(login, db):
    sp, vw = login(SPOKES), login(VIEWER)
    body = {"journalist": "Δοκιμαστικός Α", "outlet": "Εφημερίδα Ω", "contact": "a@example.cy", "topic": TOPIC, "question": "Γιατί έκλεισαν τα χειρουργεία;"}
    e = sp.post("/api/enquiries", json=body).json()
    assert e["owner"] is None and e["notes"] == []
    lst = sp.get("/api/enquiries").json()
    me = lst["me"]
    assert any(u["id"] == me for u in lst["desk"])
    # owner: a person who can work enquiries, nobody else
    viewer_id = vw.get("/api/auth/me").json()["id"]
    assert sp.put(f"/api/enquiries/{e['id']}", json=body | {"owner_id": viewer_id}).status_code == 422
    assert sp.put(f"/api/enquiries/{e['id']}", json=body | {"owner_id": me}).json()["owner"]["id"] == me
    assert sp.put(f"/api/enquiries/{e['id']}", json=body).json()["owner"]["id"] == me   # left out: stays
    assert [x["id"] for x in sp.get("/api/enquiries?mine=true").json()["items"]] == [e["id"]]
    # notes: internal, appended, never editable by a read-only user
    assert vw.post(f"/api/enquiries/{e['id']}/notes", json={"text": "x y"}).status_code == 403
    assert sp.post(f"/api/enquiries/{e['id']}/notes", json={"text": "Ζητήθηκαν στοιχεία από την Τεχνική Υπηρεσία."}).json()["notes"][0]["text"].startswith("Ζητήθηκαν")
    assert len(sp.post(f"/api/enquiries/{e['id']}/notes", json={"text": "Αναμένεται απάντηση αύριο."}).json()["notes"]) == 2
    assert sp.put(f"/api/enquiries/{e['id']}", json=body | {"owner_id": 0}).json()["owner"] is None
    # journalists: built from the log
    sp.post("/api/enquiries", json=body | {"question": "Πότε ανοίγουν ξανά;", "contact": ""})
    j = next(x for x in sp.get("/api/enquiries/journalists").json()["items"] if x["journalist"] == "Δοκιμαστικός Α")
    assert j["n"] == 2 and j["open"] == 2 and j["contact"] == "a@example.cy" and j["topics"] == [TOPIC]
    assert vw.get("/api/enquiries/journalists").status_code == 403
    # holding lines
    today = now().date()
    qa = {"topic": TOPIC, "question": "Τι λέμε μέχρι να υπάρχει πόρισμα;", "answer": "Το θέμα εξετάζεται και θα υπάρξει ενημέρωση."}
    assert sp.post("/api/qa", json=qa | {"holding": True}).status_code == 422   # no approver
    h = sp.post("/api/qa", json=qa | {"holding": True, "approved_by": "Γενικός Διευθυντής", "valid_until": (today + timedelta(days=2)).isoformat()}).json()
    assert h["holding"] and not h["expired"] and h["approved_by"] == "Γενικός Διευθυντής"
    rel = sp.get(f"/api/enquiries/{e['id']}/related").json()["qa"]
    assert rel and rel[0]["holding"] and rel[0]["id"] == h["id"]
    old = sp.put(f"/api/qa/{h['id']}", json=qa | {"holding": True, "approved_by": "Γενικός Διευθυντής", "valid_until": (today - timedelta(days=3)).isoformat()}).json()
    assert old["expired"] and sp.get("/api/qa").json()["expired"] == 1
    assert sp.get(f"/api/enquiries/{e['id']}/related").json()["qa"] == []   # an expired line is not offered
    plain = sp.put(f"/api/qa/{h['id']}", json=qa).json()
    assert not plain["holding"] and plain["approved_by"] == "" and plain["valid_until"] is None
    # the subject view: four lists under one search
    db.add(InboxItem(kind="news", source="feed", network="web", external_id=f"tv-{now().timestamp()}", author="Εφημερίδα Ω", text="Χωρίς κλιματισμό τα χειρουργεία", url="https://news.example.cy/k",
                     received_at=now() - timedelta(hours=3), status="open", tone="neg"))
    db.add(Statement(said_on=today, topic=TOPIC, text="Η βλάβη αποκαταστάθηκε.", channel="press"))
    db.commit()
    assert sp.get("/api/spokes/topic?q=κ").status_code == 422
    t = sp.get("/api/spokes/topic?q=ΚΛΙΜΑΤΙΣΜ").json()   # accents and case do not matter
    assert t["total"] == 1 and t["tone"]["neg"] == 1 and len(t["enquiries"]) == 2 and len(t["statements"]) == 1 and len(t["qa"]) == 1
    assert "journalist" not in t["enquiries"][0]
    v = vw.get("/api/spokes/topic?q=κλιματισμ").json()
    assert v["enquiries"] == [] and v["total"] == 1 and not v["can_edit"]
    for m, col in ((Enquiry, Enquiry.topic), (QaItem, QaItem.topic), (Statement, Statement.topic)):   # leave the shared test database as it was found
        db.query(m).filter(col == TOPIC).delete(synchronize_session=False)
    db.query(InboxItem).filter(InboxItem.url == "https://news.example.cy/k").delete(synchronize_session=False)
    db.commit()


def test_campaign_audience_and_messages(login, db):
    ed = login(EDITOR)
    c = ed.post("/api/campaigns", json={"name_el": "Δοκιμή κοινού", "start": "2026-11-01", "end": "2026-12-31", "audience": "Άτομα άνω των 65", "messages": "Το εμβόλιο είναι δωρεάν.\nΚλείστε ραντεβού."}).json()
    assert c["audience"] == "Άτομα άνω των 65" and "δωρεάν" in c["messages"]
    assert ed.get(f"/api/campaigns/{c['id']}").json()["messages"].count("\n") == 1
    brief = campaign_brief(db.get(Campaign, c["id"]))
    assert "Δοκιμή κοινού" in brief and "Audience: Άτομα άνω των 65" in brief and "Κλείστε ραντεβού" in brief
    assert campaign_brief(None) == "" and campaign_brief(Campaign(name_el="x", audience="", messages=" ")) == ""
    r = ed.post("/api/ai", json={"action": "draft", "text": "αντιγριπικό εμβόλιο", "campaign_id": c["id"]}).json()
    assert r["campaign"] is True and r["stub"]
    assert ed.post("/api/ai", json={"action": "draft", "text": "αντιγριπικό εμβόλιο"}).json()["campaign"] is False
    db.delete(db.get(Campaign, c["id"]))   # leave the shared test database as it was found
    db.commit()
