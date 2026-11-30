"""Conversions the networks need (brief 4.2): videos that are not MP4/MOV become MP4 (H.264 + AAC),
HEIC/HEIF photos become JPG. The original is kept. Videos also get a still frame as thumbnail.
Runs in the worker (app/worker.py), not in the web request: a 4 GB video takes minutes."""
import io
import os
import shutil
import subprocess
import tempfile

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Asset
from .storage import store

NATIVE_VIDEO = ("mp4", "mov")
HEIC = ("heic", "heif")


def _ext(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def needed(filename: str, kind: str) -> bool:
    e = _ext(filename)
    return (kind == "video" and e not in NATIVE_VIDEO) or (kind == "image" and e in HEIC)


def _fetch(key: str, path: str) -> None:
    with open(path, "wb") as f:
        for chunk in store().stream(key):
            f.write(chunk)


def _ffmpeg(args: list[str], timeout: int) -> None:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *args], capture_output=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode("utf-8", "replace")[-400:] or "ffmpeg failed")


def convert_asset(db: Session, a: Asset) -> None:
    """Converts one file. Any failure is recorded on the asset; the original stays usable."""
    tmp = tempfile.mkdtemp(prefix="esocial_conv_")
    base = a.storage_key.rsplit(".", 1)[0]
    try:
        src = os.path.join(tmp, "in." + (_ext(a.filename) or "bin"))
        _fetch(a.storage_key, src)
        if a.kind == "image":
            import pillow_heif
            from PIL import Image

            pillow_heif.register_heif_opener()
            im = Image.open(src).convert("RGB")
            full, th = io.BytesIO(), io.BytesIO()
            im.save(full, "JPEG", quality=90)
            im.thumbnail((640, 640))
            im.save(th, "JPEG", quality=80)
            full.seek(0), th.seek(0)
            a.rendition_key, a.rendition_mime = base + "_web.jpg", "image/jpeg"
            store().put(a.rendition_key, full, "image/jpeg")
            if not a.thumb_key:
                a.thumb_key = base + "_thumb.jpg"
                store().put(a.thumb_key, th, "image/jpeg")
        else:
            if not shutil.which("ffmpeg"):
                raise RuntimeError("ffmpeg is not installed on the server")
            if needed(a.filename, "video"):
                out = os.path.join(tmp, "out.mp4")
                _ffmpeg(["-i", src, "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
                         "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out], timeout=6 * 3600)
                a.rendition_key, a.rendition_mime = base + "_web.mp4", "video/mp4"
                with open(out, "rb") as f:
                    store().put(a.rendition_key, f, "video/mp4")
            if not a.thumb_key:
                frame = os.path.join(tmp, "frame.jpg")
                try:  # a still from the first second; a video without one still works
                    _ffmpeg(["-ss", "1", "-i", src, "-frames:v", "1", "-vf", "scale=640:-2", frame], timeout=300)
                    if not os.path.exists(frame):
                        _ffmpeg(["-i", src, "-frames:v", "1", "-vf", "scale=640:-2", frame], timeout=300)
                    a.thumb_key = base + "_thumb.jpg"
                    with open(frame, "rb") as f:
                        store().put(a.thumb_key, f, "image/jpeg")
                except Exception:
                    a.thumb_key = None
        a.convert_status, a.convert_error = "done", None
    except Exception as e:
        a.convert_status, a.convert_error = "failed", str(e)[:500]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run_pending(db: Session, limit: int = 5) -> int:
    rows = db.scalars(select(Asset).where(Asset.convert_status == "pending", Asset.deleted_at.is_(None)).order_by(Asset.id).limit(limit)).all()
    for a in rows:
        convert_asset(db, a)
        db.commit()
    return len(rows)
