"""Cards drawn from a library photo, and the spokesperson's desk: role, questions and answers, enquiries, weekly summary."""
import io
from datetime import date, datetime, timedelta, timezone

from PIL import Image
from sqlalchemy import select

from app import cards, inbox, spokes
from app.config import settings
from app.db import now
from app.models import Asset, AuditLog, EmailOutbox, Enquiry, InboxItem
from .conftest import ADMIN, APPROVER, EDITOR, INBOX, LCA, VIEWER
from .test_workflow import new_post

SPOKES = "spokesperson@shso.org.cy"


def _jpg(w=900, h=1200):
    b = io.BytesIO()
    Image.new("RGB", (w, h), (200, 210, 220)).save(b, "JPEG")
    return b.getvalue()


def _up(c, **form):
    data = {"name_el": "Φωτογραφία", "alt_el": "Περιγραφή", "has_people": "false", **form}
    r = c.post("/api/assets", data=data, files={"file": ("p.jpg", io.BytesIO(_jpg()), "image/jpeg")})
    assert r.status_code == 201, r.text
    return r.json()


def test_capitals_and_layout():
    assert cards.caps("Χρήστος Νίκας, προϊόν") == "ΧΡΗΣΤΟΣ ΝΙΚΑΣ, ΠΡΟΪΟΝ"  # no accent on capitals, the diaeresis stays
    long = {"prefix": "Δρ.", "name": "Κωνσταντίνος Παπαχριστοδούλου-Χατζηγεωργίου", "specialty": "Ειδικός Παθολόγος με εξειδίκευση στη Λοιμωξιολογία",
            "hospital": "Γενικό Νοσοκομείο Λευκωσίας, Τμήμα Ατυχημάτων και Επειγόντων Περιστατικών", "website": "www.shso.org.cy"}
    im = cards.render("doctor", _jpg(), long, [])
    assert im.size == (1080, 1080) and im.mode == "RGB"
    im = cards.render("equipment", _jpg(1600, 900), {"headline": "Χτίζουμε σήμερα\nτη φροντίδα του αύριο", "caption_el": "Νέος αξονικός τομογράφος " * 8, "caption_en": "A new CT scanner"}, [_jpg(300, 100)] * 3)
    assert im.size == (1080, 1080) and cards.png(im)[:4] == b"\x89PNG"


def test_doctor_card_from_a_staff_photo(login, db):
    ed = login(EDITOR)
    plain = _up(ed)
    body = {"kind": "doctor", "photo_id": plain["id"], "name": "Χρήστος Δοκιμαστικός", "specialty": "Παιδίατρος", "hospital": "Γενικό Νοσοκομείο Αμμοχώστου"}
    assert ed.post("/api/cards", json=body).status_code == 422  # the photo does not say a person is shown
    photo = _up(ed, has_people="true", staff="true")
    body["photo_id"] = photo["id"]
    assert ed.post("/api/cards", json=body | {"name": ""}).status_code == 422
    assert ed.post("/api/cards", json=body | {"logo_ids": [plain["id"]]}).status_code == 422  # a logo must be in the brand kit
    assert login(VIEWER).post("/api/cards/preview", json=body).status_code == 403
    pv = ed.post("/api/cards/preview", json=body)
    assert pv.status_code == 200 and pv.headers["content-type"] == "image/jpeg" and Image.open(io.BytesIO(pv.content)).size == (720, 720)
    logo = _up(ed, brand="true")
    r = ed.post("/api/cards", json=body | {"logo_ids": [logo["id"]]})
    assert r.status_code == 201, r.text
    card = r.json()
    assert card["made_from"] == photo["id"] and card["staff"] and card["has_people"] and card["consent_state"]["k"] == "staff"
    assert "Χρήστος Δοκιμαστικός" in card["alt_el"] and "Παιδίατρος" in card["alt_el"] and card["name_el"].startswith("Κάρτα προφίλ: Δρ.") and "κάρτα" in card["tags"]
    f = ed.get(f"/api/assets/{card['id']}/file")
    assert Image.open(io.BytesIO(f.content)).size == (1080, 1080)
    p = new_post(ed, accounts=[1], assets=[card["id"]])
    assert p["blockers"] == []
    assert db.scalars(select(AuditLog).where(AuditLog.action == "asset.card", AuditLog.entity_id == str(card["id"]))).first()
    # the photo is deleted (consent withdrawn): the card goes with it and the post loses it
    assert login(APPROVER).delete(f"/api/assets/{photo['id']}").status_code == 204
    db.expire_all()
    assert db.get(Asset, card["id"]).deleted_at is not None
    assert ed.get(f"/api/posts/{p['id']}").json()["asset_ids"] == []


def test_equipment_card(login):
    ed = login(EDITOR)
    photo = _up(ed)
    body = {"kind": "equipment", "photo_id": photo["id"], "caption_el": "Προμήθεια Συστημάτων Παρακολούθησης Ασθενών", "caption_en": "Patient monitoring systems"}
    assert ed.post("/api/cards", json=body | {"caption_el": ""}).status_code == 422
    assert ed.post("/api/cards", json=body | {"kind": "poster"}).status_code == 422
    card = ed.post("/api/cards", json=body | {"title": "Κάρτα μόνιτορ", "alt_el": "Δική μου περιγραφή"}).json()
    assert card["name_el"] == "Κάρτα μόνιτορ" and card["alt_el"] == "Δική μου περιγραφή" and not card["has_people"] and card["consent_state"]["k"] == "na"
    lca = login(LCA)  # a hospital contributor cannot draw from another unit's photo
    assert lca.post("/api/cards", json=body).status_code in (403, 404) or photo["unit"] == "lca"


def test_spokesperson_role(login):
    sp, vw, ed = login(SPOKES), login(VIEWER), login(EDITOR)
    perms = sp.get("/api/meta").json()["me"]["perms"]
    assert perms.get("spokes.edit") and perms.get("stats.view") and not perms.get("post.edit") and not perms.get("inbox.view") and not perms.get("lib.upload")
    assert sp.get("/api/inbox").status_code == 403 and sp.get("/api/inbox?view=listen").status_code == 200
    assert sp.post("/api/posts", json={"text_el": "x", "accounts": [1]}).status_code == 403
    body = {"said_on": date.today().isoformat(), "channel": "radio", "topic": "Εφημερίες", "text": "Οι εφημερίες καλύπτονται κανονικά."}
    s = sp.post("/api/statements", json=body)
    assert s.status_code == 201 and vw.get("/api/statements?q=εφημεριες").json()["items"] and vw.post("/api/statements", json=body).status_code == 403
    assert login(ADMIN).get("/api/spokes/summary").status_code == 200  # this test admin is also an approver
    assert login(LCA).get("/api/spokes/summary").status_code == 403
    d = vw.get("/api/spokes/summary?days=7").json()
    assert d["enquiries"] is None and not d["can_edit"] and d["now"]["total"] >= 0 and set(d["now"]["tone"]) == {"neg", "neu", "pos", ""}
    # the items behind each box: their count per tone matches the number in the box
    assert len(d["items"]) == min(d["now"]["total"], 300)
    assert all(sum(1 for r in d["items"] if r["tone"] == k) == n for k, n in d["now"]["tone"].items()) or d["now"]["total"] > 300
    assert sp.get("/api/spokes/summary?days=7").json()["enquiries"]["open"] >= 0 and vw.get("/api/spokes/summary?days=3").status_code == 422
    assert sp.delete(f"/api/statements/{s.json()['id']}").status_code == 204 and ed.get("/api/meta").status_code == 200


def test_questions_and_answers(login):
    sp, vw = login(SPOKES), login(VIEWER)
    body = {"topic": "Λίστες αναμονής", "question": "Γιατί αυξήθηκαν οι λίστες;", "answer": "Ο Οργανισμός προσλαμβάνει προσωπικό και επεκτείνει τα απογευματινά ιατρεία."}
    assert vw.post("/api/qa", json=body).status_code == 403 and sp.post("/api/qa", json=body | {"answer": ""}).status_code == 422
    q = sp.post("/api/qa", json=body).json()
    assert q["updated_by"] == SPOKES
    lst = vw.get("/api/qa?q=αυξηθηκαν οι λιστες").json()
    assert [x["id"] for x in lst["items"]] == [q["id"]] and lst["items"][0]["template"] is False and not lst["can_edit"] and "Λίστες αναμονής" in lst["topics"]
    assert sp.put(f"/api/qa/{q['id']}", json=body | {"answer": "Νέα απάντηση μετά την ανακοίνωση."}).json()["answer"].startswith("Νέα")
    assert vw.delete(f"/api/qa/{q['id']}").status_code == 403 and sp.delete(f"/api/qa/{q['id']}").status_code == 204
    assert vw.get("/api/qa?q=αυξηθηκαν οι λιστες").json()["items"] == []


def test_enquiries_and_deadlines(login, db, monkeypatch):
    sp, vw = login(SPOKES), login(VIEWER)
    soon = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()
    late = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    body = {"journalist": "Α. Δοκιμαστής", "outlet": "Εφημερίδα Χ", "contact": "99000000", "topic": "Απεργία νοσηλευτών", "question": "Πώς θα λειτουργήσουν τα ΤΑΕΠ;", "deadline": soon}
    assert vw.get("/api/enquiries").status_code == 403 and vw.post("/api/enquiries", json=body).status_code == 403  # contact details: the desk only
    a = sp.post("/api/enquiries", json=body).json()
    b = sp.post("/api/enquiries", json=body | {"topic": "Εκπρόθεσμο θέμα", "deadline": late}).json()
    assert not a["overdue"] and b["overdue"]
    lst = sp.get("/api/enquiries").json()
    assert lst["overdue"] >= 1 and lst["due_24h"] >= 1 and [x["id"] for x in lst["items"] if x["id"] in (a["id"], b["id"])] == [b["id"], a["id"]]  # most urgent first
    assert sp.put(f"/api/enquiries/{a['id']}", json=body | {"status": "answered"}).status_code == 422  # say what was answered
    done = sp.put(f"/api/enquiries/{a['id']}", json=body | {"status": "answered", "answer": "Τα ΤΑΕΠ λειτουργούν με προσωπικό ασφαλείας."}).json()
    assert done["status"] == "answered" and done["closed_by"] == SPOKES and not done["overdue"]
    assert a["id"] not in [x["id"] for x in sp.get("/api/enquiries").json()["items"]] and sp.get("/api/enquiries?status=answered&q=ταεπ").json()["items"]
    # the daily brief names what is waiting, without the journalist or the phone number
    db.expire_all()
    lines = spokes.enquiry_lines(db)
    assert "Εκπρόθεσμο θέμα" in lines and "ΕΚΠΡΟΘΕΣΜΟ" in lines and "99000000" not in lines and "Δοκιμαστής" not in lines
    # after the retention period a closed enquiry loses the name and the contact; an open one keeps them
    e = db.get(Enquiry, a["id"])
    e.closed_at = now() - timedelta(days=30 * settings.inbox_keep_months + 2)
    db.commit()
    assert spokes.purge(db) == 1
    db.commit()
    db.expire_all()
    assert db.get(Enquiry, a["id"]).contact == "" and db.get(Enquiry, a["id"]).journalist == "" and db.get(Enquiry, b["id"]).contact == "99000000"
    assert sp.delete(f"/api/enquiries/{b['id']}").status_code == 204


def test_weekly_summary(login, db, monkeypatch):
    for k, v in (("weekly_summary", True), ("weekly_summary_to", ""), ("brief_hour", 8), ("listen_topics", "απεργία, ΓεΣΥ")):
        monkeypatch.setattr(settings, k, v)
    at = now().astimezone(inbox.TZ)
    monday = (at - timedelta(days=at.weekday()) + timedelta(days=7 if at.weekday() else 0)).replace(hour=9, minute=0)  # the Monday after today; today, when run on a Monday
    # the items are dated from that Monday back, so that they fall in its week on whichever day the test runs
    for i, tone in enumerate(("neg", "neg", "pos")):
        db.add(InboxItem(kind="news", source="feed", network="web", external_id=f"wk-{i}-{now().timestamp()}", author="Εφημερίδα Ψ", text=f"Απεργία στον ΟΚΥπΥ, είδηση {i}",
                         url="https://news.example.cy/w", received_at=monday - timedelta(days=1 + i), status="open", tone=tone))
    db.add(InboxItem(kind="news", source="feed", network="web", external_id=f"wk-old-{now().timestamp()}", author="Εφημερίδα Ψ", text="Παλιά είδηση", url="https://news.example.cy/o",
                     received_at=monday - timedelta(days=10), status="open", tone="neg"))
    db.commit()
    assert spokes.send_weekly(db, at=monday) is None  # nobody to send to
    assert login(EDITOR).post("/api/spokes/weekly").status_code == 409
    monkeypatch.setattr(settings, "weekly_summary_to", "ceo@example.org, board@example.org, ceo@example.org")
    assert spokes.send_weekly(db, at=monday + timedelta(days=1)) is None  # Tuesday
    assert spokes.send_weekly(db, at=monday.replace(hour=7)) is None  # before the hour
    assert spokes.send_weekly(db, at=monday) == 2 and spokes.send_weekly(db, at=monday) is None  # once, to each address once
    mail = db.scalars(select(EmailOutbox).where(EmailOutbox.to == "board@example.org")).all()[-1]
    assert "εβδομαδιαία σύνοψη" in mail.subject and "Αρνητικές:" in mail.body and "απεργία (" in mail.body and "Εφημερίδα Ψ" in mail.body and "/#/spokes" in mail.body
    s = spokes.summary(db, 7, monday)
    assert s["now"]["total"] >= 0 and "rows" not in s["now"]
    db.commit()
    assert login(VIEWER).post("/api/spokes/weekly").status_code == 403
    assert login(INBOX).post("/api/spokes/weekly").json() == {"sent_to": 2}
    assert "Εβδομάδα" in login(VIEWER).get("/api/spokes/weekly").json()["body"]
    monkeypatch.setattr(settings, "weekly_summary", False)
    assert spokes.send_weekly(db, at=monday + timedelta(days=7)) is None
