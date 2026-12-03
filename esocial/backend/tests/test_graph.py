"""Microsoft Graph mail and the OneDrive file source, against a stand-in for Graph (no tenant was available)."""
import io

import httpx
import pytest
from sqlalchemy import select

from app import graph, mailer, seed
from app.config import settings
from app.db import Base, SessionLocal
from app.models import EmailOutbox, User, UserToken

from .conftest import EDITOR, VIEWER


class FakeResp:
    def __init__(self, status=200, payload=None):
        self.status_code, self._p = status, payload or {}

    def json(self):
        return self._p

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("x", request=None, response=None)


def test_graph_mail(monkeypatch, db):
    calls = []

    def post(url, **kw):
        calls.append((url, kw))
        return FakeResp(200, {"access_token": "app-token", "expires_in": 3600}) if "oauth2" in url else FakeResp(202)

    monkeypatch.setattr(graph.httpx, "post", post)
    monkeypatch.setattr(settings, "mail_mode", "graph")
    monkeypatch.setattr(settings, "graph_send_from", "esocial@shso.org.cy")
    graph._app_token.clear()
    mailer.send(db, "someone@example.org", "Δοκιμή", "Κείμενο", [("r.pdf", b"%PDF-1.4", "application/pdf"), ("big.pptx", b"x" * 3_100_000, "application/zip")])
    db.commit()
    token_call, mail_call = calls
    assert token_call[1]["data"]["grant_type"] == "client_credentials" and token_call[1]["data"]["scope"].endswith("/.default")
    assert mail_call[0].endswith("/users/esocial@shso.org.cy/sendMail") and mail_call[1]["headers"]["Authorization"] == "Bearer app-token"
    assert mail_call[1]["headers"]["Content-Type"] == "text/plain" and mail_call[1]["trust_env"] is False     # raw MIME, as eFinance; no proxy
    import base64
    from email import message_from_bytes
    msg = message_from_bytes(base64.b64decode(mail_call[1]["content"]))
    assert msg["To"] == "someone@example.org" and msg["From"] == "esocial@shso.org.cy"
    names = [p.get_filename() for p in msg.walk() if p.get_filename()]
    text = next(p for p in msg.walk() if p.get_content_type() == "text/plain").get_payload(decode=True).decode()
    assert names == ["r.pdf"] and "big.pptx" in text                                                          # oversize file left out and said so
    row = db.scalars(select(EmailOutbox).where(EmailOutbox.to == "someone@example.org")).first()
    assert row.sent_at is not None and row.error is None
    monkeypatch.setattr(graph.httpx, "post", lambda url, **kw: FakeResp(500))                                 # Graph down: recorded, workflow goes on
    graph._app_token.clear()
    mailer.send(db, "other@example.org", "Δοκιμή", "Κείμενο")
    db.commit()
    assert db.scalars(select(EmailOutbox).where(EmailOutbox.to == "other@example.org")).first().error


def test_user_tokens_are_encrypted_and_refreshed(monkeypatch, db):
    u = db.scalar(select(User).where(User.email == EDITOR))
    graph.save_user_tokens(db, u, {"access_token": "AT-1", "refresh_token": "RT-1", "expires_in": 3600})
    db.commit()
    row = db.get(UserToken, u.id)
    assert "AT-1" not in row.access_enc and "RT-1" not in row.refresh_enc
    assert graph.user_token(db, u) == "AT-1"
    from datetime import timedelta

    from app.db import now
    row.expires_at = now() - timedelta(minutes=1)
    db.commit()
    monkeypatch.setattr(graph.httpx, "post", lambda url, **kw: FakeResp(200, {"access_token": "AT-2", "refresh_token": "RT-2", "expires_in": 3600}))
    assert graph.user_token(db, u) == "AT-2"
    db.commit()


def test_pick_a_file_from_onedrive(monkeypatch, login, db):
    ed = login(EDITOR)
    assert ed.get("/api/assets/cloud/list").status_code == 404                     # switched off unless CLOUD_FILES and Entra sign-in
    monkeypatch.setattr(settings, "cloud_files", True)
    assert login(VIEWER).get("/api/assets/cloud/list").status_code == 403
    u = db.scalar(select(User).where(User.email == EDITOR))
    graph.save_user_tokens(db, u, {"access_token": "AT-9", "expires_in": 3600})
    db.commit()
    listing = {"value": [{"id": "F1", "name": "Φωτογραφίες", "folder": {}, "parentReference": {"driveId": "D1"}},
                         {"id": "I1", "name": "aimodosia.png", "size": 68, "file": {"mimeType": "image/png"}, "parentReference": {"driveId": "D1"}}]}
    monkeypatch.setattr(graph.httpx, "get", lambda url, **kw: FakeResp(200, listing if "children" in url else {"name": "aimodosia.png", "size": 68, "file": {"mimeType": "image/png"}}))
    rows = ed.get("/api/assets/cloud/list").json()
    assert [r["name"] for r in rows] == ["Φωτογραφίες", "aimodosia.png"] and rows[0]["folder"] and rows[1]["drive"] == "D1"

    from .test_workflow import PNG

    class Stream:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def raise_for_status(self): pass
        def iter_bytes(self, n): yield PNG

    monkeypatch.setattr(graph.httpx, "stream", lambda *a, **kw: Stream())
    r = ed.post("/api/assets", data={"cloud_item": "I1", "cloud_drive": "D1", "name_el": "Αιμοδοσία", "alt_el": "Αφίσα αιμοδοσίας"})
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["source"] == "onedrive" and a["kind"] == "image" and a["filename"] == "aimodosia.png"
    assert ed.get(f"/api/assets/{a['id']}/file").content == PNG
    # the same checks as a file from the device: people without a consent form are refused
    assert ed.post("/api/assets", data={"cloud_item": "I1", "cloud_drive": "D1", "name_el": "x", "alt_el": "y", "has_people": "true"}).status_code == 422
    assert ed.post("/api/assets", data={"name_el": "x", "alt_el": "y"}).status_code == 422       # neither a file nor a cloud item


def test_production_data_has_no_hospital_accounts(tmp_path):
    """SHSO has eight head-office accounts (seven networks and the podcast) and no hospital-specific ones: the sample pages never reach production."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.models import Account
    eng = create_engine(f"sqlite:///{tmp_path}/ref.db")
    Base.metadata.create_all(eng)
    with sessionmaker(eng)() as s:
        seed.reference(s)
        s.commit()
        accs = s.scalars(select(Account)).all()
        assert len(accs) == 8 and {a.unit_key for a in accs} == {"central"} and all(a.status == "manual" and a.url for a in accs)
        assert sorted(a.network for a in accs) == ["fb", "ig", "li", "sp", "th", "tt", "x", "yt"]
        # a database installed before the podcast was added gets that one account, once, and nothing else
        pod = next(a for a in accs if a.network == "sp")
        s.delete(pod)
        s.get(Account, accs[0].id).name_el = "Άλλαξε από τον διαχειριστή"
        s.commit()
        seed.reference(s)
        seed.reference(s)
        s.commit()
        again = s.scalars(select(Account)).all()
        assert len(again) == 8 and sum(a.network == "sp" for a in again) == 1 and any(a.name_el == "Άλλαξε από τον διαχειριστή" for a in again)
