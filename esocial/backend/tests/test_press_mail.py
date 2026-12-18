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
