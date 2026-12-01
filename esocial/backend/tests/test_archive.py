"""Hand-over to eArchive, against a stand-in for its ingest API."""
import hashlib
import json
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app import archive
from app.config import settings
from app.models import ArchiveOutbox

from .conftest import APPROVER, EDITOR
from .test_workflow import OK, PNG, TEXT, upload


class Resp:
    def __init__(self, status, payload=None, text=""):
        self.status_code, self._p, self.text = status, payload or {}, text

    def json(self):
        return self._p


def _publish(ed, ap, **kw):
    a = upload(ed).json()
    p = ed.post("/api/posts", json={"text_el": TEXT, "accounts": [1, 2], "asset_ids": [a["id"]], "checks": OK,
                                    "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=4)).isoformat(), **kw}).json()
    ed.post(f"/api/posts/{p['id']}/submit")
    ap.post(f"/api/posts/{p['id']}/decision", json={"decision": "approve"})
    assert ed.post(f"/api/posts/{p['id']}/published").json()["status"] == "published"
    return p["id"]


def test_nothing_is_queued_while_switched_off(login, db):
    pid = _publish(login(EDITOR), login(APPROVER))
    assert db.scalar(select(ArchiveOutbox).where(ArchiveOutbox.post_id == pid)) is None and archive.send_pending(db) == 0
    assert settings.earchive_category == "Εγκύκλιοι" and settings.earchive_site == "HQ"


def test_published_post_goes_to_earchive(login, db, monkeypatch):
    for k, v in (("earchive_url", "http://127.0.0.1:5011/api/v1/ingest/documents"), ("earchive_token", "T"), ("earchive_category", "Εγκύκλιοι"), ("earchive_site", "HQ")):
        monkeypatch.setattr(settings, k, v)
    ed = login(EDITOR)
    pid = _publish(ed, login(APPROVER))
    db.expire_all()
    row = db.scalar(select(ArchiveOutbox).where(ArchiveOutbox.post_id == pid))
    assert row.status == "pending" and row.source_ref == f"post:{pid}:v1" and [f["kind"] for f in row.files] == ["MAIN", "ATTACHMENT"]
    calls = []

    def post(url, **kw):
        calls.append((url, kw))
        return Resp(201, {"protocol_id": 7, "protocol_number": "ΚΔ/2026/000123"})

    monkeypatch.setattr(archive.httpx, "post", post)
    assert archive.send_pending(db) == 1
    url, kw = calls[0]
    assert url.endswith("/ingest/documents") and kw["headers"] == {"Authorization": "Bearer T", "Idempotency-Key": f"eSocial:{row.id}"} and kw["trust_env"] is False
    meta = json.loads(kw["files"]["meta"][1])
    for field in ("schema_version", "outbox_id", "sent_at", "source_system", "source_module", "source_ref", "doc_type", "subject", "direction", "sender_name",
                  "letter_date", "category", "classification", "personal_data", "folder_hints", "files"):
        assert field in meta, field
    assert meta["source_system"] == "eSocial" and meta["classification"] == "PUBLIC" and meta["personal_data"] is False and len(meta["doc_type"]) <= 60
    assert [a["action"] for a in meta["approvals"]] == ["Υποβολή", "Έγκριση", "Δημοσίευση"] and meta["attributes"]["platform"] == "Facebook,Instagram"
    main = kw["files"]["main"]
    assert main[1][:5] == b"%PDF-" and hashlib.sha256(main[1]).hexdigest() == meta["files"][0]["sha256"] and "key" not in meta["files"][0]
    assert kw["files"]["file1"][1] == PNG and meta["files"][1]["sha256"] == hashlib.sha256(PNG).hexdigest()
    db.expire_all()
    assert db.get(ArchiveOutbox, row.id).status == "sent"
    assert ed.get(f"/api/posts/{pid}").json()["archive"] == {"status": "sent", "protocol_number": "ΚΔ/2026/000123", "sent_at": ed.get(f"/api/posts/{pid}").json()["archive"]["sent_at"]}
    assert archive.send_pending(db) == 0                                    # sent once


def test_refused_record_waits_and_outage_retries(login, db, monkeypatch):
    for k, v in (("earchive_url", "http://127.0.0.1:5011/x"), ("earchive_token", "T"), ("earchive_category", "Εγκύκλιοι"), ("earchive_site", "HQ")):
        monkeypatch.setattr(settings, k, v)
    ed, ap = login(EDITOR), login(APPROVER)
    p1, p2 = _publish(ed, ap), _publish(ed, ap)
    answers = iter([Resp(503, text="down"), Resp(400, text="SCHEMA_INVALID: category")])
    monkeypatch.setattr(archive.httpx, "post", lambda url, **kw: next(answers))
    archive.send_pending(db)
    db.expire_all()
    r1, r2 = (db.scalar(select(ArchiveOutbox).where(ArchiveOutbox.post_id == p)) for p in (p1, p2))
    assert r1.status == "pending" and "503" in r1.last_error            # eArchive down: tried again next run
    assert r2.status == "failed" and "SCHEMA_INVALID" in r2.last_error   # refused: waits for a person
    monkeypatch.setattr(archive.httpx, "post", lambda url, **kw: Resp(409, {"protocol_number": "ΚΔ/2026/000200"}, text="DUPLICATE_SOURCE_REF"))
    assert archive.send_pending(db) == 1                                 # already filed earlier: marked sent with eArchive's number
    db.expire_all()
    assert db.get(ArchiveOutbox, r1.id).protocol_number == "ΚΔ/2026/000200"
    p3 = _publish(ed, ap)
    monkeypatch.setattr(archive.httpx, "post", lambda url, **kw: Resp(401, text="bad token"))
    archive.send_pending(db)
    db.expire_all()
    assert db.scalar(select(ArchiveOutbox).where(ArchiveOutbox.post_id == p3)).status == "failed"   # a token problem is not retried for ever
    month = archive.queue_audit_month(db, date.today().replace(day=1) + timedelta(days=32))   # "next month": this month's log
    db.commit()
    assert month.source_ref == "audit:" + date.today().strftime("%Y-%m") and month.meta["personal_data"] is True and month.files[0]["mime"] == "text/csv"
    assert archive.queue_audit_month(db, date.today().replace(day=1) + timedelta(days=32)) is None     # once per month
