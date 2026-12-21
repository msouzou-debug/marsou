"""Report share links, short links, the quarterly access review and the manuals inside the app."""
import csv
import hashlib
import io
import os
import secrets
from datetime import date, timedelta
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, RedirectResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, auth, changelog, reports
from ..common import iso, today
from ..config import settings
from ..db import get_db, now
from ..models import AccessReview, Account, Campaign, ShareLink, ShortLink, User
from .meta import INACTIVE_DAYS
from .stats import compare_period, stats_data

router = APIRouter(prefix="/api", tags=["extras"])
open_router = APIRouter(tags=["public"])  # no sign-in: the report page and the short-link redirect
DOCS_DIR = os.path.join(os.path.dirname(__file__), "..", "static", "docs")
DOCS = [  # file, Greek title, English title, who it is for
    ("eSocial_Manual_v1.21.pdf", "Οδηγός χρήστη (PDF)", "User guide (PDF)", "all"),
    ("eSocial_Manual_v1.21.docx", "Οδηγός χρήστη (Word)", "User guide (Word)", "all"),
    ("eSocial_UAT_v1.21.xlsx", "Έλεγχος αποδοχής από τους χρήστες, UAT (Excel)", "User acceptance tests, UAT (Excel)", "all"),
]


def _h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


# ---------------- version log ----------------
@router.get("/version")
def version(user: User = Depends(auth.current_user)):
    return {"version": changelog.VERSION, "build": changelog.build(), "log": changelog.LOG}


# ---------------- manuals ----------------
@router.get("/docs-list")
def docs_list(user: User = Depends(auth.current_user)):
    out = []
    for name, el, en, _ in DOCS:
        path = os.path.join(DOCS_DIR, name)
        if os.path.exists(path):
            out.append({"name": name, "title_el": el, "title_en": en, "size": os.path.getsize(path)})
    return out


@router.get("/docs-file/{name}")
def docs_file(name: str, user: User = Depends(auth.current_user)):
    if name not in [d[0] for d in DOCS] or not os.path.exists(os.path.join(DOCS_DIR, name)):
        raise HTTPException(404, "Not found")
    return FileResponse(os.path.join(DOCS_DIR, name), filename=name)


# ---------------- share link for a statistics report ----------------
class ShareIn(BaseModel):
    start: date
    end: date
    account_id: Optional[int] = None
    lang: str = Field("el", pattern="^(el|en)$")
    compare: str = Field("prev", pattern="^(prev|year|custom|none)$")
    compare_start: Optional[date] = None
    compare_end: Optional[date] = None
    days: int = Field(30, ge=1, le=90)


def _share_out(s: ShareLink) -> dict:
    return {"id": s.id, "params": s.params, "expires_at": iso(s.expires_at), "revoked": s.revoked, "views": s.views,
            "created_at": iso(s.created_at), "live": not s.revoked and s.expires_at > now()}


@router.get("/stats/shares")
def shares(user: User = Depends(auth.require("stats.share")), db: Session = Depends(get_db)):
    return [_share_out(s) for s in db.scalars(select(ShareLink).order_by(ShareLink.id.desc()).limit(50))]


@router.post("/stats/shares", status_code=201)
def create_share(body: ShareIn, user: User = Depends(auth.require("stats.share")), db: Session = Depends(get_db)):
    """The address is shown once, here. Only its fingerprint is stored."""
    if body.start > body.end or (body.end - body.start).days > 731:
        raise HTTPException(422, "Choose a period of up to two years, with the start before the end")
    if body.account_id and not db.get(Account, body.account_id):
        raise HTTPException(422, "Unknown account")
    compare_period(body.start, body.end, body.compare, body.compare_start, body.compare_end)  # refuses a chosen period without both dates
    token = secrets.token_urlsafe(32)
    s = ShareLink(token_hash=_h(token), params=body.model_dump(mode="json", exclude={"days"}),
                  expires_at=now() + timedelta(days=body.days), created_by=user.id)
    db.add(s)
    db.flush()
    audit.log(db, user, "share.create", "share_link", s.id, None, body.model_dump(mode="json"))
    return _share_out(s) | {"url": f"{settings.public_url}/api/public/report/{token}"}


@router.delete("/stats/shares/{sid}", status_code=204)
def revoke_share(sid: int, user: User = Depends(auth.require("stats.share")), db: Session = Depends(get_db)):
    s = db.get(ShareLink, sid)
    if not s:
        raise HTTPException(404, "Not found")
    s.revoked = True
    audit.log(db, user, "share.revoke", "share_link", s.id)


@open_router.get("/api/public/report/{token}")
def shared_report(token: str, db: Session = Depends(get_db)):
    s = db.scalar(select(ShareLink).where(ShareLink.token_hash == _h(token)))
    if not s or s.revoked or s.expires_at < now():
        raise HTTPException(404, "This link is not valid or has expired")
    p = s.params
    data = stats_data(db, None, date.fromisoformat(p["start"]), date.fromisoformat(p["end"]), p.get("account_id"), p.get("compare", "prev"),
                      *(date.fromisoformat(p[k]) if p.get(k) else None for k in ("compare_start", "compare_end")))
    s.views += 1
    page = reports.to_html(reports.stats_model(data, p.get("lang", "el"), today()))
    return Response(page, media_type="text/html; charset=utf-8", headers={
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:", "X-Robots-Tag": "noindex, nofollow"})


# ---------------- short links ----------------
class LinkIn(BaseModel):
    url: str = Field(min_length=10, max_length=1800, pattern=r"^https?://[^\s<>\"']+$")
    campaign_id: Optional[int] = None


@router.post("/links", status_code=201)
def create_link(body: LinkIn, user: User = Depends(auth.require("post.edit")), db: Session = Depends(get_db)):
    """Adds utm_medium=social and the campaign's utm_campaign, then gives a short address that counts clicks."""
    parts = urlsplit(body.url)
    q = dict(parse_qsl(parts.query, keep_blank_values=True))
    q.setdefault("utm_medium", "social")
    if body.campaign_id:
        c = db.get(Campaign, body.campaign_id)
        if not c:
            raise HTTPException(422, "Unknown campaign")
        if c.utm:
            q.setdefault("utm_campaign", c.utm)
    full = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(q), parts.fragment))
    link = ShortLink(code=secrets.token_urlsafe(5)[:7], url=full, campaign_id=body.campaign_id, created_by=user.id)
    db.add(link)
    db.flush()
    audit.log(db, user, "link.create", "short_link", link.id, None, {"url": full})
    return {"id": link.id, "short": f"{settings.public_url}/s/{link.code}", "url": full, "clicks": 0}


@router.get("/links")
def list_links(campaign_id: Optional[int] = None, user: User = Depends(auth.require("post.view")), db: Session = Depends(get_db)):
    q = select(ShortLink).order_by(ShortLink.id.desc()).limit(100)
    if campaign_id:
        q = q.where(ShortLink.campaign_id == campaign_id)
    return [{"id": x.id, "short": f"{settings.public_url}/s/{x.code}", "url": x.url, "clicks": x.clicks, "created_at": iso(x.created_at)} for x in db.scalars(q)]


@open_router.get("/s/{code}")
def follow(code: str, db: Session = Depends(get_db)):
    """Only addresses a signed-in editor stored can be reached, so this is not an open redirect."""
    link = db.scalar(select(ShortLink).where(ShortLink.code == code))
    if not link:
        raise HTTPException(404, "Not found")
    link.clicks += 1
    return RedirectResponse(link.url, status_code=302)


# ---------------- quarterly access review ----------------
def _quarter(d: date) -> str:
    return f"{d.year}-Q{(d.month - 1) // 3 + 1}"


def _review_out(r: AccessReview, full: bool = False) -> dict:
    out = {"id": r.id, "quarter": r.quarter, "generated_at": iso(r.generated_at), "generated_by": r.generated_by,
           "count": len(r.users), "flagged": sum(1 for u in r.users if u["inactive"]), "signed_by": r.signed_by, "signed_at": iso(r.signed_at)}
    if full:
        out["users"] = r.users
    return out


@router.get("/admin/access-reviews")
def reviews(user: User = Depends(auth.require("admin.users")), db: Session = Depends(get_db)):
    return [_review_out(r) for r in db.scalars(select(AccessReview).order_by(AccessReview.id.desc()))]


@router.post("/admin/access-reviews", status_code=201)
def new_review(user: User = Depends(auth.require("admin.users")), db: Session = Depends(get_db)):
    """Freezes the list of active users, their roles and last sign-in. An unsigned list for the same quarter is replaced."""
    q = _quarter(today())
    old = db.scalar(select(AccessReview).where(AccessReview.quarter == q, AccessReview.signed_at.is_(None)))
    if old:
        db.delete(old)
    rows = []
    for u in db.scalars(select(User).where(User.active).order_by(User.name)).unique():
        idle = (now() - u.last_login).days if u.last_login else None
        rows.append({"name": u.name, "email": u.email, "roles": [r.role + (f":{r.unit_key}" if r.unit_key else "") for r in u.roles],
                     "last_login": iso(u.last_login), "idle_days": idle, "inactive": idle is None or idle >= INACTIVE_DAYS})
    r = AccessReview(quarter=q, generated_by=user.name, users=rows)
    db.add(r)
    db.flush()
    audit.log(db, user, "access_review.create", "access_review", r.id, None, {"quarter": q, "users": len(rows)})
    return _review_out(r, full=True)


@router.get("/admin/access-reviews/{rid}")
def get_review(rid: int, user: User = Depends(auth.require("admin.users")), db: Session = Depends(get_db)):
    r = db.get(AccessReview, rid)
    if not r:
        raise HTTPException(404, "Not found")
    return _review_out(r, full=True)


@router.post("/admin/access-reviews/{rid}/sign")
def sign_review(rid: int, user: User = Depends(auth.require("admin.users")), db: Session = Depends(get_db)):
    r = db.get(AccessReview, rid)
    if not r:
        raise HTTPException(404, "Not found")
    if r.signed_at:
        raise HTTPException(409, "This review is already confirmed")
    r.signed_by, r.signed_at = user.name, now()
    audit.log(db, user, "access_review.sign", "access_review", r.id, None, {"quarter": r.quarter})
    return _review_out(r, full=True)


@router.get("/admin/access-reviews/{rid}/csv")
def review_csv(rid: int, user: User = Depends(auth.require("admin.users")), db: Session = Depends(get_db)):
    r = db.get(AccessReview, rid)
    if not r:
        raise HTTPException(404, "Not found")
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["quarter", "name", "email", "roles", "last_sign_in_utc", "days_without_sign_in", "flagged"])
    for u in r.users:
        cells = [r.quarter, u["name"], u["email"], ", ".join(u["roles"]), u["last_login"] or "", "" if u["idle_days"] is None else u["idle_days"], "yes" if u["inactive"] else ""]
        w.writerow(["'" + c if isinstance(c, str) and c[:1] in "=+-@" else c for c in cells])
    w.writerow([])
    w.writerow(["confirmed_by", r.signed_by or "", iso(r.signed_at) or ""])
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="esocial_access_review_{r.quarter}.csv"'})
