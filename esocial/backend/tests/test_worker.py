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
    assert "communications.head@shso.org.cy" in to and "e.charalambous@shso.org.cy" in to and not mails(later["id"])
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
