"""Background jobs: file conversion and the 24-hour reminder."""
import io
import shutil
import subprocess
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app import convert, worker
from app.models import Asset, EmailOutbox

from .conftest import APPROVER, EDITOR, LCA
from .test_workflow import OK, TEXT


def _upload(c, name, data, mime, **extra):
    return c.post("/api/assets", data={"name_el": "Δοκιμή μετατροπής", "alt_el": "Περιγραφή", **extra}, files={"file": (name, io.BytesIO(data), mime)})


def test_heic_photo_becomes_jpg(login, db):
    import pillow_heif
    from PIL import Image

    pillow_heif.register_heif_opener()
    buf = io.BytesIO()
    Image.new("RGB", (320, 200), "#1B75BB").save(buf, "HEIF")
    ed = login(EDITOR)
    a = _upload(ed, "IMG_0042.HEIC", buf.getvalue(), "image/heic").json()
    assert a["kind"] == "image" and a["convert_status"] == "pending" and not a["has_rendition"]
    assert convert.run_pending(db, limit=50) >= 1
    got = next(x for x in ed.get("/api/assets").json() if x["id"] == a["id"])
    assert got["convert_status"] == "done" and got["has_rendition"] and got["has_thumb"]
    shown = ed.get(f"/api/assets/{a['id']}/file")
    assert shown.headers["content-type"] == "image/jpeg" and shown.content[:3] == b"\xff\xd8\xff"
    original = ed.get(f"/api/assets/{a['id']}/file?original=1")
    assert original.content == buf.getvalue()                                   # the original is kept as uploaded


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_avi_video_becomes_mp4_with_thumbnail(login, db, tmp_path):
    src = tmp_path / "clip.avi"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=2:size=320x240:rate=10", "-f", "lavfi", "-i", "sine=duration=2",
                    "-c:v", "mpeg4", "-c:a", "mp2", str(src)], check=True)
    ed = login(EDITOR)
    a = _upload(ed, "clip.avi", src.read_bytes(), "video/x-msvideo", captions="true").json()
    assert a["convert_status"] == "pending"
    convert.run_pending(db, limit=50)
    got = next(x for x in ed.get("/api/assets").json() if x["id"] == a["id"])
    assert got["convert_status"] == "done" and got["has_rendition"] and got["has_thumb"]
    out = tmp_path / "out.mp4"
    out.write_bytes(ed.get(f"/api/assets/{a['id']}/file").content)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.split()
    assert probe == ["h264", "aac"]
    mp4 = _upload(ed, "ready.mp4", out.read_bytes(), "video/mp4", captions="true").json()   # MP4 stays as it is, only gets a thumbnail
    convert.run_pending(db, limit=50)
    got = next(x for x in ed.get("/api/assets").json() if x["id"] == mp4["id"])
    assert got["convert_status"] == "done" and not got["has_rendition"] and got["has_thumb"]


def test_broken_file_fails_cleanly(login, db):
    ed = login(EDITOR)
    a = _upload(ed, "broken.heic", b"not a photo", "image/heic").json()
    convert.run_pending(db, limit=50)
    row = db.get(Asset, a["id"])
    db.refresh(row)
    assert row.convert_status == "failed" and row.convert_error
    assert ed.get(f"/api/assets/{a['id']}/file").content == b"not a photo"     # still downloadable


def test_reminder_once_per_version(login, db):
    ed = login(EDITOR)
    soon = (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat()
    far = (datetime.now(timezone.utc) + timedelta(days=6)).isoformat()
    due = ed.post("/api/posts", json={"text_el": TEXT, "accounts": [1], "checks": OK, "scheduled_at": soon}).json()
    later = ed.post("/api/posts", json={"text_el": TEXT, "accounts": [1], "checks": OK, "scheduled_at": far}).json()
    for p in (due, later):
        assert ed.post(f"/api/posts/{p['id']}/submit").status_code == 200
    worker.send_reminders(db)
    mails = lambda pid: db.scalars(select(EmailOutbox).where(EmailOutbox.subject.contains(f"#{pid} βγαίνει"))).all()  # noqa: E731
    got = mails(due["id"])
    to = {m.to for m in got}
    assert "approver@shso.org.cy" in to and "editor1@shso.org.cy" in to and not mails(later["id"])
    n = len(got)
    worker.send_reminders(db)
    db.expire_all()
    assert len(mails(due["id"])) == n                                           # not sent twice
    ed.put(f"/api/posts/{due['id']}", json={"text_el": TEXT + " Νέα έκδοση."})   # new version, still due
    worker.send_reminders(db)
    db.expire_all()
    assert len(mails(due["id"])) == 2 * n
    login(APPROVER).post(f"/api/posts/{due['id']}/decision", json={"decision": "approve"})
    worker.send_reminders(db)
    db.expire_all()
    assert len(mails(due["id"])) == 2 * n                                       # approved: nothing more


def test_calendar_filters(login):
    ed = login(EDITOR)
    lca_only = ed.get("/api/posts?unit=lca").json()
    assert lca_only and all(7 in p["accounts"] for p in lca_only)
    me = ed.get("/api/meta").json()["me"]["id"]
    assert all(p["owner"]["id"] == me for p in ed.get(f"/api/posts?owner_id={me}").json())
    assert login(LCA).get("/api/posts?unit=lim").json() == []


def test_templates_and_unfilled_brackets(login):
    from .conftest import ADMIN
    ed, admin = login(EDITOR), login(ADMIN)
    tpls = ed.get("/api/templates").json()
    assert len(tpls) >= 8 and all("[" in t["text_el"] for t in tpls)
    p = ed.post("/api/posts", json={"text_el": tpls[0]["text_el"], "accounts": [1], "checks": OK,
                                    "scheduled_at": (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()}).json()
    assert any("square brackets" in b["en"] for b in p["blockers"])
    assert ed.post(f"/api/posts/{p['id']}/submit").status_code == 422
    assert ed.put(f"/api/posts/{p['id']}", json={"text_el": "Αιμοδοσία την Τρίτη 8 Δεκεμβρίου, 09:00–13:00, στο ΓΝ Λευκωσίας."}).json()["blockers"] == []
    body = {"name_el": "Διακοπή υπηρεσίας", "name_en": "Service interruption", "text_el": "Η υπηρεσία [υπηρεσία] δεν θα λειτουργεί [πότε]."}
    # whoever writes posts keeps the templates (owner, 18/12/2026); a read-only user and a hospital contributor do not
    from .conftest import LCA, VIEWER
    assert login(VIEWER).post("/api/templates", json=body).status_code == 403 and login(LCA).post("/api/templates", json=body).status_code == 403
    tid = ed.post("/api/templates", json=body).json()["id"]
    assert ed.put(f"/api/templates/{tid}", json=body | {"active": False}).json()["active"] is False
    assert admin.put(f"/api/admin/templates/{tid}", json=body).json()["active"] is True  # the administrator's screen still works
    assert ed.delete(f"/api/templates/{tid}").status_code == 204
    names = {t["name_el"] for t in tpls}
    assert "Προφίλ γιατρού" in names and any(n.startswith("Νέος εξοπλισμός: «Χτίζουμε") for n in names)


def test_scheduled_report_goes_once_per_period(login, db):
    from datetime import date

    from app.models import ReportSchedule
    from app.routers.stats import due_period
    from .conftest import VIEWER
    assert due_period("weekly", date(2026, 12, 2)) == (date(2026, 11, 23), date(2026, 11, 29))
    assert due_period("monthly", date(2026, 12, 2)) == (date(2026, 11, 1), date(2026, 11, 30))
    ed = login(EDITOR)
    assert login(VIEWER).get("/api/stats/schedules").status_code == 403
    body = {"name": "Εβδομαδιαία αναφορά", "frequency": "weekly", "formats": ["pdf", "xlsx"], "lang": "el", "include_team": True, "recipients": ["ceo.office@example.org", "not-an-email"]}
    assert ed.post("/api/stats/schedules", json=body).status_code == 422
    body["recipients"] = ["CEO.Office@example.org"]
    sc = ed.post("/api/stats/schedules", json=body).json()
    assert "ceo.office@example.org" in sc["all_recipients"] and "editor1@shso.org.cy" in sc["all_recipients"] and "viewer@shso.org.cy" not in sc["all_recipients"]
    count = lambda: len(db.scalars(select(EmailOutbox).where(EmailOutbox.to == "ceo.office@example.org")).all())  # noqa: E731
    for row in db.scalars(select(ReportSchedule).where(ReportSchedule.id != sc["id"])):   # leave only this schedule due
        row.active = False
    db.commit()
    assert worker.send_reports(db, date(2026, 12, 2)) == 1 and count() == 1
    assert worker.send_reports(db, date(2026, 12, 4)) == 0 and count() == 1            # same week: not again
    assert worker.send_reports(db, date(2026, 12, 7)) == 1 and count() == 2            # next Monday: next period
    db.expire_all()
    mail = db.scalars(select(EmailOutbox).where(EmailOutbox.to == "ceo.office@example.org").order_by(EmailOutbox.id.desc())).first()
    assert "30/11/2026 – 06/12/2026" in mail.subject and ".pdf]" in mail.body and ".xlsx]" in mail.body and "Αυτόματο μήνυμα από το eSocial" in mail.body
    assert ed.post(f"/api/stats/schedules/{sc['id']}/send").json()["sent"] == len(sc["all_recipients"])
    assert ed.put(f"/api/stats/schedules/{sc['id']}", json=body | {"include_team": False, "recipients": []}).status_code == 422
    assert sc["compare"] == "prev" and ed.put(f"/api/stats/schedules/{sc['id']}", json=body | {"compare": "custom"}).status_code == 422
    assert ed.put(f"/api/stats/schedules/{sc['id']}", json=body | {"compare": "year"}).json()["compare"] == "year"
    assert ed.post(f"/api/stats/schedules/{sc['id']}/send").status_code == 200
    db.expire_all()
    mail = db.scalars(select(EmailOutbox).where(EmailOutbox.to == "ceo.office@example.org").order_by(EmailOutbox.id.desc())).first()
    assert "την ίδια περίοδο πέρσι" in mail.body
    assert ed.delete(f"/api/stats/schedules/{sc['id']}").status_code == 204


def test_inactive_flag_at_60_days(login, db):
    from app.models import User
    from .conftest import ADMIN
    u = db.scalar(select(User).where(User.email == "contributor.lim@shso.org.cy"))
    u.last_login = datetime.now(timezone.utc) - timedelta(days=61)
    db.commit()
    rows = {r["email"]: r for r in login(ADMIN).get("/api/admin/users").json()}
    assert rows["contributor.lim@shso.org.cy"]["inactive"] and not rows["admin@shso.org.cy"]["inactive"]
    assert rows["former.user@shso.org.cy"]["inactive"] is False            # already switched off: not flagged again
