"""An enquiry started from a saved e-mail, and the draft reply built on the agreed answers."""
from email.message import EmailMessage

from app import ai, mailfile
from app.config import settings
from .conftest import VIEWER
from .test_cards_desk import SPOKES


def _eml(subject="RE: ΑΠ: Χρόνοι αναμονής στα ΤΑΕΠ Λευκωσίας", sender="Μαρία Δοκιμαστή <m.dokimasti@efimerida-x.example>") -> bytes:
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = subject, sender, "press@shso.example"
    m["Date"] = "Mon, 14 Dec 2026 09:30:00 +0200"
    m.set_content("Καλημέρα σας,\n\nΠόσος είναι ο μέσος χρόνος αναμονής στα ΤΑΕΠ Λευκωσίας;\nΧρειάζομαι απάντηση μέχρι αύριο.\n\nΜαρία\n\nFrom: Γραφείο Τύπου\nSent: Friday, 11 December 2026 10:00\nSubject: Παλιό μήνυμα\n\nΠαλιό κείμενο")
    m.add_attachment(b"%PDF-1.4 not read", maintype="application", subtype="pdf", filename="erotiseis.pdf")
    return m.as_bytes()


def test_mail_reader():
    m = mailfile.parse(_eml())
    assert m["from_name"] == "Μαρία Δοκιμαστή" and m["from_email"] == "m.dokimasti@efimerida-x.example"
    assert "χρόνος αναμονής" in m["body"] and "PDF" not in m["body"] and m["date"].tzinfo is not None
    for junk in (b"", b"hello", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600, b"PK\x03\x04" + b"\0" * 100):
        try:
            mailfile.parse(junk)
            assert False, junk[:8]
        except mailfile.NotMail:
            pass


def test_enquiry_from_mail_and_draft(login, monkeypatch):
    sp, vw = login(SPOKES), login(VIEWER)
    f = {"file": ("erotisi.eml", _eml(), "message/rfc822")}
    assert vw.post("/api/spokes/mail", files=f).status_code == 403
    assert sp.post("/api/spokes/mail", files={"file": ("x.msg", b"not a mail at all", "application/octet-stream")}).status_code == 422
    r = sp.post("/api/spokes/mail", files=f)
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["topic"] == "Χρόνοι αναμονής στα ΤΑΕΠ Λευκωσίας" and got["journalist"] == "Μαρία Δοκιμαστή"
    assert got["contact"].endswith("@efimerida-x.example") and got["outlet"] == "efimerida-x.example" and got["received_at"].startswith("2026-12-14T09:30")
    assert got["ask"] == "Πόσος είναι ο μέσος χρόνος αναμονής στα ΤΑΕΠ Λευκωσίας;" and "Παλιό" not in got["question"]
    assert sp.post("/api/spokes/mail", files={"file": ("g.eml", _eml(sender="A B <ab@gmail.com>"), "message/rfc822")}).json()["outlet"] == ""
    # nothing was stored by reading; the person saves the form, with the date of the e-mail
    e = sp.post("/api/enquiries", json={k: got[k] for k in ("journalist", "outlet", "contact", "topic", "question", "received_at")} | {"draft": "πρόχειρο"})
    assert e.status_code == 201, e.text
    e = e.json()
    assert e["draft"] == "πρόχειρο" and e["received_at"].startswith("2026-12-14")

    agreed = "Ο μέσος χρόνος αναμονής στα ΤΑΕΠ Λευκωσίας ήταν 47 λεπτά τον Νοέμβριο 2026."
    qa = sp.post("/api/qa", json={"topic": "Χρόνοι αναμονής ΤΑΕΠ", "question": "Πόσος είναι ο χρόνος αναμονής στα ΤΑΕΠ Λευκωσίας;", "answer": agreed}).json()
    body = {"topic": got["topic"], "question": got["question"]}
    assert vw.post("/api/spokes/draft", json=body).status_code == 403
    d = sp.post("/api/spokes/draft", json=body).json()
    assert d["stub"] is True and d["qa"] >= 1 and agreed in d["text"]

    sent = {}

    class R:
        def raise_for_status(self): pass
        def json(self): return {"content": [{"type": "text", "text": "Αγαπητέ/ή κύριε/κυρία, ..."}]}

    def fake(url, **kw):
        sent.update(kw["json"])
        return R()

    monkeypatch.setattr(settings, "gateway_url", "https://gateway.test")
    monkeypatch.setattr(ai.httpx, "post", fake)
    d = sp.post("/api/spokes/draft", json=body).json()
    assert d["stub"] is False and d["text"].startswith("Αγαπητέ")
    said = sent["messages"][0]["content"]
    assert agreed in said and "Never invent" in sent["system"] and "Monotonic" in sent["system"]
    assert "Δοκιμαστή" not in said.replace(got["question"], "") and "efimerida" not in said   # who asked stays in eSocial
    assert sp.delete(f"/api/qa/{qa['id']}").status_code == 204 and sp.delete(f"/api/enquiries/{e['id']}").status_code == 204


def _docx(text: str) -> bytes:
    import io
    import zipfile
    b = io.BytesIO()
    paras = "".join(f'<w:p><w:r><w:t xml:space="preserve">{t}</w:t></w:r></w:p>' for t in text.split("\n"))
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{paras}</w:body></w:document>')
    return b.getvalue()


def _pdf(lines: list[str]) -> bytes:
    import io
    import os
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas
    import app
    pdfmetrics.registerFont(TTFont("T", os.path.join(os.path.dirname(app.__file__), "fonts", "LiberationSans-Regular.ttf")))
    b = io.BytesIO()
    c = canvas.Canvas(b)
    c.setFont("T", 12)
    for i, ln in enumerate(lines):
        c.drawString(60, 780 - 20 * i, ln)
    c.save()
    return b.getvalue()


def test_questions_from_word_and_pdf(login):
    sp = login(SPOKES)
    text = "Ερωτήσεις για το ρεπορτάζ της Κυριακής\nΠόσες κλίνες εντατικής έχει το Γενικό Νοσοκομείο Λεμεσού;\nΠότε ανοίγει η νέα πτέρυγα;"
    r = sp.post("/api/spokes/mail", files={"file": ("erotiseis.docx", _docx(text), "application/octet-stream")})
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["kind"] == "doc" and got["topic"] == "Ερωτήσεις για το ρεπορτάζ της Κυριακής" and got["journalist"] == "" and got["received_at"] is None
    assert "νέα πτέρυγα" in got["question"] and got["ask"].startswith("Πόσες κλίνες")
    r = sp.post("/api/spokes/mail", files={"file": ("Ερωτήσεις_ΤΑΕΠ.pdf", _pdf(["Πόσος είναι ο χρόνος αναμονής στα ΤΑΕΠ;"]), "application/pdf")})
    assert r.status_code == 200, r.text
    assert "χρόνος αναμονής" in r.json()["question"] and r.json()["kind"] == "doc"
    blank = sp.post("/api/spokes/mail", files={"file": ("scan.pdf", _pdf([]), "application/pdf")})
    assert blank.status_code == 422 and blank.json()["detail"] == "NO_TEXT"
    old = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600 + "WordDocument".encode("utf-16-le")
    assert sp.post("/api/spokes/mail", files={"file": ("old.doc", old, "application/msword")}).json()["detail"] == "OLD_DOC"


def test_administrator_reaches_the_desk(login):
    from .conftest import ADMIN
    ad = login(ADMIN)
    assert ad.get("/api/spokes/summary?days=7").status_code == 200 and ad.get("/api/enquiries").status_code == 200


def test_starter_questions_are_not_agreed_answers(login, db):
    from sqlalchemy import select
    from app import faq
    from app.models import QaItem
    from app.routers.spokes import _facts
    sp = login(SPOKES)
    assert all(faq.GAP in a or "δεν" in a for _, _, a in faq.STARTER) and len({(t, q) for t, q, _ in faq.STARTER}) == len(faq.STARTER)
    r = QaItem(topic="Εξοπλισμός δοκιμής", question="Πότε θα επισκευαστεί ο μαγνητικός τομογράφος δοκιμής;", answer=faq.STARTER[10][2], template=True, updated_by="eSocial")
    db.add(r)
    db.commit()
    lst = sp.get("/api/qa").json()
    assert lst["templates"] >= 1 and next(x for x in lst["items"] if x["id"] == r.id)["template"] is True
    ask = ("Εξοπλισμός δοκιμής", "Πότε θα επισκευαστεί ο μαγνητικός τομογράφος δοκιμής;")
    assert _facts(db, *ask)[1] == 0                                   # a starter text is never fed to a draft reply
    body = {"topic": r.topic, "question": r.question, "answer": r.answer}
    assert sp.put(f"/api/qa/{r.id}", json=body).json()["template"] is True    # saved with the gap still in it
    done = sp.put(f"/api/qa/{r.id}", json=body | {"answer": "Ο μαγνητικός τομογράφος δοκιμής λειτουργεί ξανά από τις 14 Δεκεμβρίου 2026."}).json()
    assert done["template"] is False
    db.expire_all()
    assert _facts(db, *ask)[1] == 1
    assert sp.delete(f"/api/qa/{r.id}").status_code == 204


def test_statement_from_a_document(login):
    sp, vw = login(SPOKES), login(VIEWER)
    text = "ΔΕΛΤΙΟ ΤΥΠΟΥ\nΝέος αξονικός τομογράφος στο Γενικό Νοσοκομείο Πάφου\nΛευκωσία, 14 Δεκεμβρίου 2026\nΟ νέος αξονικός τομογράφος λειτουργεί από σήμερα.\nΗ ανακοίνωση εκδόθηκε στις 20/12/2031."
    doc = _docx(text)
    f = lambda data=doc, name="Δελτίο Τύπου.docx": {"file": (name, data, "application/octet-stream")}
    assert vw.post("/api/statements/read", files=f()).status_code == 403
    assert sp.post("/api/statements/read", files=f(b"hello", "x.docx")).json()["detail"] == "NOT_DOC"
    got = sp.post("/api/statements/read", files=f())
    assert got.status_code == 200, got.text
    got = got.json()
    assert got["topic"] == "Νέος αξονικός τομογράφος στο Γενικό Νοσοκομείο Πάφου"
    assert got["said_on"] == "2026-12-14" and got["channel"] == "release" and "λειτουργεί από σήμερα" in got["text"]   # the future date is not taken
    pdf = sp.post("/api/statements/read", files=f(_pdf(["Δήλωση για τα ΤΑΕΠ", "Η αναμονή μειώθηκε. 03.11.2026"]), "d.pdf")).json()
    assert pdf["topic"] == "Δήλωση για τα ΤΑΕΠ" and pdf["said_on"] == "2026-11-03" and pdf["channel"] is None
    s = sp.post("/api/statements", json={"said_on": got["said_on"], "channel": "release", "topic": got["topic"], "text": got["text"]}).json()
    assert s["file_name"] == "" and vw.get(f"/api/statements/{s['id']}/file").status_code == 404
    assert vw.put(f"/api/statements/{s['id']}/file", files=f()).status_code == 403
    assert sp.put(f"/api/statements/{s['id']}/file", files=f(b"MZ not a document", "x.pdf")).status_code == 422
    assert sp.put(f"/api/statements/{s['id']}/file", files=f()).json()["file_name"] == "Δελτίο Τύπου.docx"
    r = vw.get(f"/api/statements/{s['id']}/file")
    assert r.status_code == 200 and r.content == doc and "attachment" in r.headers["content-disposition"]
    assert next(x for x in vw.get("/api/statements").json()["items"] if x["id"] == s["id"])["file_name"]
    assert sp.delete(f"/api/statements/{s['id']}/file").status_code == 204 and vw.get(f"/api/statements/{s['id']}/file").status_code == 404
    assert sp.delete(f"/api/statements/{s['id']}").status_code == 204


def test_tone_on_enquiries_and_statements(login, db, monkeypatch):
    from datetime import date

    from app import ai, spokes
    from app.config import settings

    sp = login(SPOKES)
    e = sp.post("/api/enquiries", json={"journalist": "Α. Δοκιμαστής", "outlet": "Εφημερίδα Χ", "topic": "Αναμονή στα ΤΑΕΠ", "question": "Γιατί οι ασθενείς περιμένουν ώρες;"}).json()
    s = sp.post("/api/statements", json={"said_on": date.today().isoformat(), "topic": "Νέος τομογράφος", "text": "Ο νέος αξονικός τομογράφος λειτουργεί από σήμερα."}).json()
    assert e["tone"] == "" and s["tone"] == "" and spokes.rate(db) == 0   # nothing is rated while the assistant is not connected
    sent = []

    def fake(action, text, **kw):
        sent.append((action, text))
        return {"text": "1: negative" if action == "tone_enquiry" else "1: positive", "stub": False}

    monkeypatch.setattr(settings, "gateway_url", "https://gateway.test")
    monkeypatch.setattr(ai, "run", fake)
    assert spokes.rate(db) == 2 and {a for a, _ in sent} == {"tone_enquiry", "tone_statement"}
    assert not any("Δοκιμαστής" in t or "Εφημερίδα Χ" in t for _, t in sent)   # who asked is not sent
    db.commit()
    got = sp.get("/api/enquiries?tone=neg").json()["items"]
    assert [x["id"] for x in got] == [e["id"]] and got[0]["tone_by"] == "ai" and not sp.get("/api/enquiries?tone=pos").json()["items"]
    st = [x for x in sp.get("/api/statements?tone=pos").json()["items"] if x["id"] == s["id"]]
    assert st and st[0]["tone_by"] == "ai"
    # a person's choice wins and is not rated again; saving without a tone leaves it alone
    body = {"topic": "Αναμονή στα ΤΑΕΠ", "question": "Γιατί οι ασθενείς περιμένουν ώρες;"}
    u = sp.put(f"/api/enquiries/{e['id']}", json=body | {"tone": "neu"}).json()
    assert (u["tone"], u["tone_by"]) == ("neu", "user") and spokes.rate(db) == 0
    db.commit()
    assert sp.put(f"/api/enquiries/{e['id']}", json=body | {"question": "Άλλη διατύπωση της ερώτησης;"}).json()["tone"] == "neu"
    assert sp.put(f"/api/enquiries/{e['id']}", json=body | {"tone": "bad"}).status_code == 422
    # a statement the assistant rated goes back to be rated when its text changes; clearing a tone does the same
    sb = {"said_on": date.today().isoformat(), "topic": "Νέος τομογράφος", "text": "Ο τομογράφος τέθηκε εκτός λειτουργίας λόγω βλάβης."}
    c = sp.put(f"/api/statements/{s['id']}", json=sb).json()
    assert (c["tone"], c["tone_by"]) == ("", "")
    assert sp.put(f"/api/enquiries/{e['id']}", json=body | {"tone": ""}).json()["tone_by"] == ""
    assert spokes.rate(db) == 2
    db.commit()
    assert sp.delete(f"/api/enquiries/{e['id']}").status_code == 204 and sp.delete(f"/api/statements/{s['id']}").status_code == 204


def test_today_block_related_material_and_badge(login, db):
    """The briefing's "today" block, what the desk holds on an enquiry's subject, and the count behind the phone badge."""
    from datetime import timedelta
    from app.db import now
    from app.models import Enquiry, QaItem, Statement
    at = now()
    db.add_all([Enquiry(created_by="x", received_at=at, topic="Χρόνοι αναμονής ΤΑΕΠ", question="Πόσο περιμένει ένας ασθενής στο ΤΑΕΠ Λευκωσίας;", journalist="Κρυφό Όνομα", status="open", deadline=at - timedelta(hours=2)),
                Enquiry(created_by="x", received_at=at, topic="Νέα πτέρυγα", question="Πότε ανοίγει η νέα πτέρυγα;", status="open", deadline=at + timedelta(hours=5)),
                Enquiry(created_by="x", received_at=at, topic="Προσλήψεις", question="Πόσες θέσεις νοσηλευτών;", status="open", deadline=at + timedelta(days=4)),
                QaItem(topic="Χρόνοι αναμονής ΤΑΕΠ", question="Πόσο περιμένει ένας ασθενής;", answer="Η διαλογή γίνεται με βάση τη βαρύτητα.", updated_by="x", template=False),
                QaItem(topic="Χρόνοι αναμονής ΤΑΕΠ", question="Πρότυπη ερώτηση", answer="[να συμπληρωθεί: θέση]", updated_by="x", template=True),
                Statement(said_on=at.date(), topic="Χρόνοι αναμονής ΤΑΕΠ", text="Ο Οργανισμός ενισχύει τα ΤΑΕΠ.", channel="press")])
    db.commit()
    client = login(SPOKES)
    t = client.get("/api/spokes/summary?days=7").json()["today"]
    assert [x["topic"] for x in t["due"]] == ["Χρόνοι αναμονής ΤΑΕΠ", "Νέα πτέρυγα"] and t["due"][0]["overdue"] and not t["due"][1]["overdue"]
    assert "journalist" not in t["due"][0] and "Κρυφό" not in str(t)
    assert any(s["topic"] == "Χρόνοι αναμονής ΤΑΕΠ" for s in t["statements"])
    eid = t["due"][0]["id"]
    r = client.get(f"/api/enquiries/{eid}/related").json()
    assert [q["answer"] for q in r["qa"]] == ["Η διαλογή γίνεται με βάση τη βαρύτητα."] and r["statements"][0]["text"].startswith("Ο Οργανισμός")
    assert client.get("/api/enquiries/999999/related").status_code == 404
    assert client.get("/api/inbox/count").json()["enq"] == 2
    client = login(VIEWER)
    assert client.get("/api/spokes/summary").json()["today"]["due"] == []
    assert client.get(f"/api/enquiries/{eid}/related").status_code == 403
    assert "enq" not in client.get("/api/inbox/count").json()
    for m in (Enquiry, QaItem, Statement):  # leave the shared test database as it was found
        db.query(m).filter(m.topic.in_(["Χρόνοι αναμονής ΤΑΕΠ", "Νέα πτέρυγα", "Προσλήψεις"])).delete(synchronize_session=False)
    db.commit()
