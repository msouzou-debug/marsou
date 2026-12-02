"""Hand-over of records to eArchive, by API push (eArchive ADR 0002, as described by the eArchive session on 01/12/2026).

Two kinds of record: each published post with its approval trail, and the audit log once a month.
Nothing is sent until EARCHIVE_INGEST_URL and EARCHIVE_TOKEN are set, and eArchive has added "eSocial" to its list of
sources. Category "Εγκύκλιοι" (eArchive keeps eSocial records 10 years, owner 02/12/2026) and site code "HQ" are the owner's decision and eArchive's instruction of 01/12/2026. Consent forms are NOT sent: only a reference (owner and DPO to decide).
Videos are not accepted by eArchive: the record names the file and keeps the link. The PDF is not PDF/A-2b yet.
NOT TESTED against the real eArchive: only against a stand-in in the tests.
"""
import csv
import hashlib
import html
import io
import json
import logging
from datetime import date, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import audit, rules
from .common import TZ, post_assets, today
from .config import settings
from .db import now
from .models import Approval, ArchiveOutbox, AuditLog, Post
from .storage import store

log = logging.getLogger("esocial.archive")
ACTIONS = {"submit": "Υποβολή", "approve": "Έγκριση", "changes": "Αίτημα αλλαγών", "reject": "Απόρριψη", "moved": "Αλλαγή ημερομηνίας",
           "edited": "Αλλαγή περιεχομένου", "extsent": "Αποστολή για εξωτερική έγκριση", "extok": "Εξωτερική έγκριση",
           "extchanges": "Εξωτερικό αίτημα αλλαγών", "published": "Δημοσίευση"}
MAX_ATTEMPTS = 10


def enabled() -> bool:
    return bool(settings.earchive_url and settings.earchive_token and settings.earchive_category and settings.earchive_site)


def _put(key: str, data: bytes, mime: str) -> dict:
    store().put(key, io.BytesIO(data), mime)
    return {"key": key, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "mime": mime}


def _read(key: str) -> bytes:
    return b"".join(store().stream(key))


def post_pdf(db: Session, post: Post, steps: list[Approval]) -> bytes:
    """The post as published: text, accounts, date, attachments with their descriptions, and the approval trail."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from .reports import _pdf_font

    reg, bold = _pdf_font()
    blue = colors.HexColor("#1B75BB")
    P = lambda n, **k: ParagraphStyle(n, fontName=k.pop("font", reg), **k)  # noqa: E731
    h1, h2, body, small = P("h1", font=bold, fontSize=15, leading=19, textColor=blue), P("h2", font=bold, fontSize=11, leading=15, textColor=blue, spaceBefore=10, spaceAfter=3), P("b", fontSize=10, leading=14), P("s", fontSize=8.5, leading=11)
    esc = lambda t: html.escape(t or "").replace("\n", "<br/>")  # noqa: E731
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
                            title=f"eSocial: ανάρτηση #{post.id}", author="eSocial, ΟΚΥπΥ", lang="el")
    when = post.scheduled_at.astimezone(TZ).strftime("%d/%m/%Y %H:%M") if post.scheduled_at else ""
    story = [Paragraph(f"Ανάρτηση #{post.id}, έκδοση {post.version}", h1),
             Paragraph(esc(f"Ημερομηνία: {when} · Συντάκτης: {post.owner.name}"), small), Spacer(1, 6),
             Paragraph("Λογαριασμοί", h2), Paragraph(esc(", ".join(f"{rules.NETS[a.network]['n']}: {a.name_el}" for a in post.accounts)), body),
             Paragraph("Κείμενο στα ελληνικά", h2), Paragraph(esc(post.text_el), body)]
    if post.text_en:
        story += [Paragraph("Κείμενο στα αγγλικά", h2), Paragraph(esc(post.text_en), body)]
    assets = post_assets(db, post)
    if assets:
        story.append(Paragraph("Συνημμένα", h2))
        for a in assets:
            consent = f" · Συγκατάθεση: {a.consent.person_ref or 'υπάρχει'}, ισχύει έως {a.consent.valid_to.strftime('%d/%m/%Y')}" if a.consent else ""
            story.append(Paragraph(esc(f"{a.name_el} ({a.filename}). Περιγραφή: {a.alt_el}{consent}"), body))
            if a.thumb_key:
                try:
                    story.append(Image(io.BytesIO(_read(a.thumb_key)), width=70 * mm, height=45 * mm, kind="proportional", hAlign="LEFT"))
                except Exception:
                    pass
    rows = [["Ενέργεια", "Ποιος", "Πότε", "Έκδοση", "Σχόλιο"]] + [
        [ACTIONS.get(s.action, s.action), Paragraph(esc(s.actor), small), s.created_at.astimezone(TZ).strftime("%d/%m/%Y %H:%M"), str(s.version), Paragraph(esc(s.comment), small)] for s in steps]
    t = Table(rows, colWidths=[38 * mm, 42 * mm, 30 * mm, 15 * mm, 45 * mm], repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), blue), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTNAME", (0, 0), (-1, 0), bold),
                           ("FONTNAME", (0, 1), (-1, -1), reg), ("FONTSIZE", (0, 0), (-1, -1), 8.5), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#DDE3E9"))]))
    story += [Paragraph("Ιστορικό εγκρίσεων", h2), t]
    doc.build(story)
    return buf.getvalue()


def queue_post(db: Session, post: Post) -> ArchiveOutbox | None:
    """Called when a post is marked as published. The files are fingerprinted now."""
    if not enabled():
        return None
    ref = f"post:{post.id}:v{post.version}"
    if db.scalar(select(ArchiveOutbox.id).where(ArchiveOutbox.source_ref == ref)):
        return None
    steps = db.scalars(select(Approval).where(Approval.post_id == post.id).order_by(Approval.id)).all()
    files = [{"kind": "MAIN", "part_name": "main", "filename": f"eSocial ανάρτηση {post.id}.pdf", "origin": "GENERATED",
              **_put(f"archive/post_{post.id}_v{post.version}.pdf", post_pdf(db, post, steps), "application/pdf")}]
    videos = []
    for i, a in enumerate(post_assets(db, post), 1):
        if a.kind == "video":
            videos.append(a.filename)  # eArchive takes no video: the original stays in eSocial
            continue
        key = a.rendition_key or a.storage_key
        data = _read(key)
        files.append({"kind": "ATTACHMENT", "part_name": f"file{i}", "filename": a.filename if not a.rendition_key else a.filename.rsplit(".", 1)[0] + ".jpg",
                      "mime": a.rendition_mime if a.rendition_key else a.mime, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "origin": "RECEIVED", "key": key})
    pub = next((s for s in reversed(steps) if s.action == "published"), None)
    at = (pub.created_at if pub else now()).astimezone(TZ)
    attrs = {"platform": ",".join(dict.fromkeys(rules.NETS[a.network]["n"] for a in post.accounts)), "published_at": at.isoformat(timespec="seconds"),
             "version": str(post.version), "esocial_post": str(post.id)}
    if videos:
        attrs["video_kept_in_esocial"] = ", ".join(videos)[:200]
    consents = [a.consent.person_ref for a in post_assets(db, post) if a.consent and a.consent.person_ref]
    if consents:
        attrs["consent_refs"] = ", ".join(consents)[:200]  # the signed forms stay in eSocial
    meta = {"schema_version": 1, "source_system": "eSocial", "source_module": "published_post", "source_ref": ref,
            "doc_type": "Ανάρτηση σε μέσα κοινωνικής δικτύωσης", "subject": (post.text_el.strip() or f"Ανάρτηση {post.id}")[:500], "direction": "INTERNAL",
            "sender_name": settings.earchive_sender, "letter_date": at.date().isoformat(), "category": settings.earchive_category,
            "classification": "PUBLIC", "personal_data": False, "folder_hints": [{"hospital": settings.earchive_site}],
            "approvals": [{"actor_name": s.actor, "role": "", "action": ACTIONS.get(s.action, s.action), "at": s.created_at.astimezone(TZ).isoformat(timespec="seconds"), "comment": s.comment or ""} for s in steps],
            "attributes": attrs, "source_url": f"{settings.public_url}/#/compose/{post.id}"}
    prev = db.scalars(select(ArchiveOutbox).where(ArchiveOutbox.post_id == post.id).order_by(ArchiveOutbox.id.desc())).first()
    if prev:
        meta["related"] = [{"source_ref": prev.source_ref, "relation": "SUPERSEDES"}]
    row = ArchiveOutbox(module="published_post", source_ref=ref, meta=meta, files=files[:20], post_id=post.id)
    db.add(row)
    return row


def queue_audit_month(db: Session, on: date | None = None) -> ArchiveOutbox | None:
    """One record per month: the audit log of the month before, as CSV."""
    if not enabled():
        return None
    end = (on or today()).replace(day=1) - timedelta(days=1)
    ref = f"audit:{end.strftime('%Y-%m')}"
    if db.scalar(select(ArchiveOutbox.id).where(ArchiveOutbox.source_ref == ref)):
        return None
    rows = [r for r in db.scalars(select(AuditLog).order_by(AuditLog.id)) if r.at.astimezone(TZ).strftime("%Y-%m") == end.strftime("%Y-%m")]
    if not rows:
        return None
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["id", "at_utc", "actor", "action", "entity", "entity_id", "before", "after"])
    for r in rows:
        cells = [r.id, r.at.isoformat(), r.actor, r.action, r.entity, r.entity_id or "", json.dumps(r.before, ensure_ascii=False) if r.before else "", json.dumps(r.after, ensure_ascii=False) if r.after else ""]
        w.writerow(["'" + c if isinstance(c, str) and c[:1] in "=+-@" else c for c in cells])
    f = {"kind": "MAIN", "part_name": "main", "filename": f"eSocial ημερολόγιο ελέγχου {end.strftime('%Y-%m')}.csv", "origin": "GENERATED",
         **_put(f"archive/audit_{end.strftime('%Y_%m')}.csv", ("﻿" + buf.getvalue()).encode("utf-8"), "text/csv")}
    meta = {"schema_version": 1, "source_system": "eSocial", "source_module": "audit_log", "source_ref": ref, "doc_type": "Ημερολόγιο ελέγχου",
            "subject": f"eSocial: ημερολόγιο ελέγχου {end.strftime('%m/%Y')}", "direction": "INTERNAL", "sender_name": settings.earchive_sender,
            "letter_date": end.isoformat(), "category": settings.earchive_category, "classification": "BUSINESS",
            "personal_data": True, "personal_data_category": "Στοιχεία ταυτοποίησης",  # it names the users who acted
            "folder_hints": [{"hospital": settings.earchive_site}], "attributes": {"month": end.strftime("%Y-%m"), "entries": str(len(rows))}}
    row = ArchiveOutbox(module="audit_log", source_ref=ref, meta=meta, files=[f])
    db.add(row)
    return row


def send_pending(db: Session, limit: int = 20) -> int:
    """Sends the waiting records one at a time. A changed file stops the send. A rejected record waits for a person."""
    if not enabled():
        return 0
    sent = 0
    for row in db.scalars(select(ArchiveOutbox).where(ArchiveOutbox.status == "pending", ArchiveOutbox.attempts < MAX_ATTEMPTS).order_by(ArchiveOutbox.id).limit(limit)).all():
        row.attempts += 1
        try:
            parts = {"meta": (None, "", "application/json")}
            for f in row.files:
                data = _read(f["key"])
                if hashlib.sha256(data).hexdigest() != f["sha256"]:
                    raise ValueError(f"file changed since the event: {f['filename']}")
                parts[f["part_name"]] = (f["filename"], data, f["mime"])
            meta = dict(row.meta) | {"outbox_id": row.id, "sent_at": now().astimezone(TZ).isoformat(timespec="seconds"),
                                    "files": [{k: f[k] for k in ("kind", "part_name", "filename", "mime", "size", "sha256", "origin")} for f in row.files]}
            parts["meta"] = (None, json.dumps(meta, ensure_ascii=False), "application/json")
            r = httpx.post(settings.earchive_url, files=parts, timeout=60, trust_env=False,  # loopback: never through a proxy
                           headers={"Authorization": "Bearer " + settings.earchive_token, "Idempotency-Key": f"eSocial:{row.id}"})
            if r.status_code == 201:
                j = r.json()
                row.status, row.sent_at, row.protocol_number, row.last_error = "sent", now(), str(j.get("protocol_number") or j.get("protocol_id") or ""), None
                audit.log(db, None, "archive.sent", row.module, row.source_ref, None, {"protocol_number": row.protocol_number}, actor="eSocial")
                sent += 1
            elif r.status_code == 409 and "DUPLICATE_SOURCE_REF" in r.text:
                # already filed by an earlier send whose answer was lost: take the number eArchive gives back
                try:
                    j = r.json()
                except Exception:
                    j = {}
                row.status, row.sent_at, row.protocol_number, row.last_error = "sent", now(), str(j.get("protocol_number") or j.get("protocol_id") or ""), None
                audit.log(db, None, "archive.sent", row.module, row.source_ref, None, {"protocol_number": row.protocol_number, "note": "already filed"}, actor="eSocial")
                sent += 1
            elif r.status_code >= 500:
                row.last_error = f"HTTP {r.status_code}: {r.text[:300]}"  # eArchive in trouble: try again on the next run
            else:
                # 400 schema, 401 token, 403 source, 409 idempotency, 413 size, 415 type, 422 PDF/A: sending the same thing
                # again would never work, so the record waits for a person
                row.status, row.last_error = "failed", f"HTTP {r.status_code}: {r.text[:400]}"
                audit.log(db, None, "archive.refused", row.module, row.source_ref, None, {"error": row.last_error[:200]}, actor="eSocial")
        except ValueError as e:
            row.status, row.last_error = "failed", str(e)
        except Exception as e:
            row.last_error = str(e)[:500]  # eArchive not answering: try again on the next run
        db.commit()
    return sent
