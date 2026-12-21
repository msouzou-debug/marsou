"""Reference data, the overview screen, the writing assistant and administration."""
import csv
import io
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import ai, audit, auth, keydays, rules, runtime
from . import library
from ..common import TZ, asset_out, iso, post_out, post_units, today, visible_accounts
from ..config import settings
from ..db import get_db
from ..db import now
from ..models import Account, Asset, AuditLog, EmailOutbox, HealthDay, Post, PostTemplate, Unit, User, UserRole

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/meta")
def meta(user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    return {
        "me": auth.user_out(user),
        "nets": rules.NETS, "formats": rules.FORMATS, "compat": rules.COMPAT, "best": rules.BEST, "statuses": rules.STATUSES,
        "perms": rules.PERMS, "rkeys": rules.RKEYS, "rnames": rules.RNAMES,
        "units": [{"key": u.key, "name_el": u.name_el, "name_en": u.name_en} for u in sorted(db.scalars(select(Unit)), key=lambda u: ({"shso": 0, "central": 1}.get(u.key, 2), u.key))],
        "accounts": [{"id": a.id, "network": a.network, "name_el": a.name_el, "name_en": a.name_en or a.name_el, "unit": a.unit_key,
                      "url": a.url, "active": a.active, "status": a.status}
                     for a in db.scalars(select(Account).order_by(Account.id))],
        "health_days": [{"id": h.id, "month": h.month, "day": h.day, "name_el": h.name_el, "name_en": h.name_en}
                        for h in db.scalars(select(HealthDay).order_by(HealthDay.month, HealthDay.day))],
        "max_file_bytes": settings.max_file_bytes, "auth_mode": settings.auth_mode, "ad_enabled": settings.ad_enabled, "pw_min": settings.password_min, "ai_stub": not settings.gateway_url, "cloud_files": settings.cloud_files,
        "env": settings.env, "today": today().isoformat(),
    }


@router.get("/overview")
def overview(user: User = Depends(auth.require("post.view")), db: Session = Depends(get_db)):
    g = auth.grant(user, "post.view")
    t = today()
    start = datetime(t.year, t.month, t.day, tzinfo=TZ)
    posts = [p for p in db.scalars(select(Post).order_by(Post.scheduled_at)).unique() if g.full or post_units(p) & g.units]
    week = [p for p in posts if p.scheduled_at and start <= p.scheduled_at < start + timedelta(days=7)]
    review = [p for p in posts if p.status == "review"]
    coming = [p for p in posts if p.scheduled_at and p.scheduled_at >= start and p.status != "published"][:8]
    lib = auth.grant(user, "lib.view")
    attention = []
    for a in db.scalars(select(Asset).where(Asset.deleted_at.is_(None), Asset.has_people)):
        if lib.full or a.unit_key in lib.units | rules.SHARED_UNITS:
            c = rules.consent_state(True, a.consent.valid_to if a.consent else None, t, a.staff)
            if c["k"] in ("expired", "none", "soon"):
                attention.append({"kind": "consent", "level": "warn" if c["k"] == "soon" else "err", "asset_id": a.id,
                                  "name_el": a.name_el, "name_en": a.name_en or a.name_el, "el": c["el"], "en": c["en"]})
    for p in posts:
        if p.status == "changes" and p.owner_id == user.id:
            attention.append({"kind": "changes", "level": "err", "post_id": p.id,
                              "el": f"Ζητήθηκαν αλλαγές στην ανάρτηση #{p.id}", "en": f"Changes requested on post #{p.id}"})
        if p.status == "review" and p.scheduled_at and p.scheduled_at < datetime.now(TZ) + timedelta(hours=24):
            attention.append({"kind": "due", "level": "warn", "post_id": p.id,
                              "el": f"Η ανάρτηση #{p.id} βγαίνει σε λιγότερο από 24 ώρες και δεν έχει εγκριθεί",
                              "en": f"Post #{p.id} is due within 24 hours and is not approved"})
    for k in keydays.upcoming(db, t) if settings.keydate_remind else []:
        d = f"{k['date'][8:10]}/{k['date'][5:7]}"
        attention.append({"kind": "keyday", "level": "warn" if k["days"] <= 2 else "info", "day": k,
                          "el": f"{keydays.when(k['days'])} ({d}): {k['name_el']}. Δεν έχει προγραμματιστεί ανάρτηση",
                          "en": f"{keydays.when(k['days'], False)} ({d}): {k['name_en'] or k['name_el']}. No post is planned"})
    busy = {p.scheduled_at.astimezone(TZ).date() for p in week}
    gaps = [(t + timedelta(days=i)).isoformat() for i in range(7) if t + timedelta(days=i) not in busy]
    return {
        "week_count": len(week), "week_accounts": len({a.id for p in week for a in p.accounts}),
        "review_count": len(review), "review_oldest": iso(min((p.updated_at for p in review), default=None)),
        "drafts_mine": sum(1 for p in posts if p.owner_id == user.id and p.status in ("draft", "changes")),
        "coming": [post_out(db, p, user) for p in coming], "attention": attention, "gaps": gaps,
    }


class AiIn(BaseModel):
    action: str = Field(pattern="^(draft|translate|shorten|hashtags|check|caption|check_images)$")
    text: str = Field(default="", max_length=20000)
    asset_ids: list[int] = Field(default=[], max_length=30)   # only read for the two actions that look at images
    target: str = "English"
    limit: int = 280
    lang: str = "Greek"
    campaign_id: Optional[int] = None   # a draft for a post of this campaign is written for its audience and key messages


def campaign_brief(c) -> str:
    """What the assistant is told about the campaign a draft belongs to. Empty when the campaign says nothing."""
    if not c or not ((c.audience or "").strip() or (c.messages or "").strip()):
        return ""
    return (f"\n\nThe post belongs to the campaign «{c.name_el}»."
            + (f"\nAudience: {c.audience.strip()}" if (c.audience or "").strip() else "")
            + (f"\nKey messages the post should carry (use what fits, do not list them):\n{c.messages.strip()}" if (c.messages or "").strip() else ""))


@router.post("/ai")
def assistant(body: AiIn, user: User = Depends(auth.require("post.edit")), db: Session = Depends(get_db)):
    images, skipped = [], 0
    if body.action in ai.IMAGE_ACTIONS:
        # Images leave SHSO only on this explicit request, never when recognisable people appear in them.
        from ..storage import store

        lib = auth.grant(user, "lib.view")
        found = {a.id: a for a in db.scalars(select(Asset).where(Asset.id.in_(body.asset_ids or [0]), Asset.deleted_at.is_(None)))}
        for i in dict.fromkeys(body.asset_ids):
            a = found.get(i)
            if not a or not (lib.full or a.unit_key in lib.units | rules.SHARED_UNITS):
                raise HTTPException(422, "Unknown file")
            if a.kind != "image":
                continue
            if a.has_people:
                skipped += 1
            elif len(images) < ai.MAX_IMAGES and a.size <= 60_000_000:
                images.append(b"".join(store().stream(a.rendition_key or a.storage_key)))
        if not images:
            raise HTTPException(422, "NO_IMAGES_PEOPLE" if skipped else "NO_IMAGES")
    elif not body.text.strip():
        raise HTTPException(422, "Write some text first")
    text, brief = body.text, ""
    if body.action == "draft" and body.campaign_id and auth.grant(user, "camp.view"):
        from ..models import Campaign
        brief = campaign_brief(db.get(Campaign, body.campaign_id))
        if settings.gateway_url:
            text += brief
    try:
        out = ai.run(body.action, text, images=images, brand=library.brand_rules(db), target=body.target, limit=body.limit, lang=body.lang)
    except Exception:
        raise HTTPException(502, "The writing assistant is not available right now")
    audit.log(db, user, "ai." + body.action, "assistant", None, None, {"chars": len(body.text), "stub": out["stub"], "images": len(images), "skipped_people": skipped, "campaign": bool(brief)})
    return {**out, "images": len(images), "skipped_people": skipped, "campaign": bool(brief)}


@router.post("/health-days/{hid}/proposal")
def keyday_proposal(hid: int, user: User = Depends(auth.require("post.edit")), db: Session = Depends(get_db)):
    """A first text for the post of a calendar date. Nothing is saved; the editor checks it on the new post's screen."""
    h = db.get(HealthDay, hid)
    if not h:
        raise HTTPException(404, "Not found")
    try:
        out = keydays.proposal(db, h, library.brand_rules(db))
    except Exception:
        raise HTTPException(502, "The writing assistant is not available right now")
    audit.log(db, user, "keydate.proposal", "health_day", h.id, None, {"stub": out["stub"]})
    return out


# ---------------- administration ----------------
INACTIVE_DAYS = 60  # decided 30/11/2026: flag only, the administrator decides


def _user_row(u: User) -> dict:
    idle = (now() - u.last_login).days if u.last_login else None
    return {"inactive": u.active and (idle is None or idle >= INACTIVE_DAYS), "idle_days": idle, "id": u.id, "username": u.username, "local": bool(u.password_hash), "must_change": u.must_change_password, "name": u.name, "email": u.email, "active": u.active, "last_login": iso(u.last_login),
            "roles": [{"role": r.role, "unit": r.unit_key, "granted_by": r.granted_by, "granted_at": iso(r.granted_at)} for r in u.roles]}


@router.get("/admin/users")
def users(user: User = Depends(auth.require("admin.users")), db: Session = Depends(get_db)):
    return [_user_row(u) for u in db.scalars(select(User).order_by(User.name)).unique()]


class NewUser(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z0-9._-]{2,100}$")
    name: str = Field(min_length=2, max_length=200)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    password: Optional[str] = Field(default=None, max_length=256)  # temporary; the person changes it at first sign-in


@router.post("/admin/users", status_code=201)
def add_user(body: NewUser, user: User = Depends(auth.require("admin.users")), db: Session = Depends(get_db)):
    """Adds a person. With a temporary password it is a local account: only the scrypt hash is kept and the person must
    choose their own password at first sign-in. Without one, the person signs in with the Windows password (needs
    AD_ENABLED=1). Roles are given afterwards with the edit screen."""
    if settings.auth_mode == "entra":
        raise HTTPException(409, "Users come from Entra ID")
    uname = body.username.lower()
    if db.scalar(select(User.id).where((User.username == uname) | (User.email == body.email.lower()))):
        raise HTTPException(409, "A user with this user name or e-mail already exists")
    if body.password and not auth.password_ok(body.password):
        raise HTTPException(422, f"The password needs {settings.password_min} characters or more")
    if not body.password and not settings.ad_enabled:
        raise HTTPException(422, "Give a temporary password: Active Directory sign-in is not switched on")
    u = User(username=uname, name=body.name.strip(), email=body.email.lower(),
             password_hash=auth.hash_password(body.password) if body.password else None, must_change_password=bool(body.password))
    db.add(u)
    db.flush()
    db.refresh(u)
    audit.log(db, user, "user.create", "user", u.id, None, {"username": uname, "email": u.email, "local": bool(body.password)})
    return _user_row(u)


class TempPassword(BaseModel):
    password: str = Field(max_length=256)


@router.put("/admin/users/{uid}/password")
def set_password(uid: int, body: TempPassword, user: User = Depends(auth.require("admin.users")), db: Session = Depends(get_db)):
    """The administrator gives a person a temporary password (forgotten password, or a first local account). It also
    lifts a lock. The person must change it at the next sign-in. For your own password use the change-password screen."""
    u = db.get(User, uid)
    if not u or not u.username or settings.auth_mode == "entra":
        raise HTTPException(404, "User not found")
    if u.id == user.id:
        raise HTTPException(409, "Change your own password from the menu")
    if not auth.password_ok(body.password):
        raise HTTPException(422, f"The password needs {settings.password_min} characters or more")
    u.password_hash, u.must_change_password, u.failed_logins, u.locked_until = auth.hash_password(body.password), True, 0, None
    audit.log(db, user, "user.password.reset", "user", u.id)
    return _user_row(u)


class RoleIn(BaseModel):
    role: str
    unit: Optional[str] = None


class UserEdit(BaseModel):
    active: Optional[bool] = None
    roles: Optional[list[RoleIn]] = None


@router.put("/admin/users/{uid}")
def edit_user(uid: int, body: UserEdit, user: User = Depends(auth.require("admin.users")), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    before = _user_row(u)
    if body.roles is not None:
        if settings.auth_mode == "entra":
            raise HTTPException(409, "Roles come from Entra ID groups. Change the group membership there")
        for r in body.roles:
            if r.role not in rules.RKEYS or (r.role == "contrib" and not (r.unit and db.get(Unit, r.unit))):
                raise HTTPException(422, "Unknown role, or a contributor without a hospital")
        pairs = list(dict.fromkeys((r.role, r.unit if r.role == "contrib" else None) for r in body.roles))
        if u.id == user.id and "admin" not in [p[0] for p in pairs]:
            raise HTTPException(409, "You can't remove your own administrator role")
        u.roles = []
        db.flush()
        u.roles = [UserRole(role=r, unit_key=k, granted_by=user.name) for r, k in pairs]
    if body.active is not None:
        if u.id == user.id and not body.active:
            raise HTTPException(409, "You can't disable yourself")
        u.active = body.active
    db.flush()
    after = _user_row(u)
    audit.log(db, user, "user.update", "user", u.id, {"active": before["active"], "roles": [(r["role"], r["unit"]) for r in before["roles"]]},
              {"active": after["active"], "roles": [(r["role"], r["unit"]) for r in after["roles"]]})
    return after


# ---------------- connection settings (administrator only) ----------------
class SettingsIn(BaseModel):
    values: dict = {}
    reset: list[str] = []


@router.get("/admin/settings")
def settings_get(user: User = Depends(auth.require("admin.settings")), db: Session = Depends(get_db)):
    return {"groups": runtime.GROUPS, "fields": runtime.describe(db), "refresh_seconds": runtime.REFRESH}


@router.put("/admin/settings")
def settings_put(body: SettingsIn, user: User = Depends(auth.require("admin.settings")), db: Session = Depends(get_db)):
    """Saves what changed. A key, secret or token is stored encrypted, is never returned and never enters the audit log."""
    try:
        changed = runtime.save(db, body.values, body.reset, user.name)
    except (ValueError, TypeError) as e:
        raise HTTPException(422, str(e))
    if changed:
        audit.log(db, user, "settings.update", "settings", None, {k: v[0] for k, v in changed.items()}, {k: v[1] for k, v in changed.items()})
    return {"changed": sorted(changed), "fields": runtime.describe(db)}


def _why(e: Exception) -> str:
    """A short reason an administrator can act on. Never the request itself, which may carry a key."""
    import httpx

    if isinstance(e, httpx.HTTPStatusError):
        try:
            j = e.response.json()
            err = j.get("error")
            msg = j.get("error_description") or (err.get("message") if isinstance(err, dict) else err) or ""
        except Exception:
            msg = ""
        return f"HTTP {e.response.status_code}. {str(msg)[:300]}".strip()
    return type(e).__name__ + ": " + str(e)[:200]


@router.post("/admin/settings/test/{what}")
def settings_test(what: str, user: User = Depends(auth.require("admin.settings")), db: Session = Depends(get_db)):
    """Tries a connection with the saved settings: a test message to the administrator, or one question to the assistant."""
    runtime.refresh(db, force=True)
    try:
        if what == "mail":
            if settings.mail_mode != "graph":
                return {"ok": False, "error": "outbox"}
            from .. import graph

            graph.send_mail(user.email, "eSocial: δοκιμή αποστολής / test message", "Το eSocial μπορεί να στέλνει email.\neSocial can send e-mail.")
            out = {"ok": True, "to": user.email}
        elif what == "networks":
            from .. import netstats

            out = netstats.meta_check()
        elif what == "assistant":
            r = ai.run("hashtags", "Παγκόσμια Ημέρα Υγείας")
            out = {"ok": not r["stub"], "error": "no_key" if r["stub"] else None, "text": r["text"][:200]}
        else:
            raise HTTPException(404)
    except HTTPException:
        raise
    except Exception as e:
        out = {"ok": False, "error": _why(e)}
    audit.log(db, user, "settings.test", "settings", what, None, {"ok": out["ok"]})
    return out


@router.get("/admin/audit")
def audit_list(limit: int = 200, offset: int = 0, q: str = "", user: User = Depends(auth.require("admin.audit")), db: Session = Depends(get_db)):
    stmt = select(AuditLog).order_by(AuditLog.id.desc())
    if q:
        like = f"%{q}%"
        stmt = stmt.where(AuditLog.actor.ilike(like) | AuditLog.action.ilike(like) | AuditLog.entity.ilike(like))
    rows = db.scalars(stmt.limit(min(limit, 1000)).offset(offset))
    return [{"id": r.id, "at": iso(r.at), "actor": r.actor, "action": r.action, "entity": r.entity,
             "entity_id": r.entity_id, "before": r.before, "after": r.after} for r in rows]


@router.get("/admin/audit.csv")
def audit_csv(user: User = Depends(auth.require("admin.audit")), db: Session = Depends(get_db)):
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["id", "at_utc", "actor", "action", "entity", "entity_id", "before", "after"])
    for r in db.scalars(select(AuditLog).order_by(AuditLog.id)):
        cells = [r.id, iso(r.at), r.actor, r.action, r.entity, r.entity_id or "", r.before or "", r.after or ""]
        # a leading = + - @ would run as a formula when the file is opened in Excel
        w.writerow(["'" + c if isinstance(c, str) and c[:1] in "=+-@" else c for c in map(lambda x: x if isinstance(x, int) else str(x), cells)])
    audit.log(db, user, "audit.export", "audit", None)
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="esocial_audit_{date.today().isoformat()}.csv"'})


class HealthDayIn(BaseModel):
    month: int = Field(ge=1, le=12)
    day: int = Field(ge=1, le=31)
    name_el: str = Field(min_length=2, max_length=200)
    name_en: str = Field(min_length=2, max_length=200)


@router.post("/admin/health-days", status_code=201)
def add_health_day(body: HealthDayIn, user: User = Depends(auth.require("admin.settings")), db: Session = Depends(get_db)):
    h = HealthDay(**body.model_dump())
    db.add(h)
    db.flush()
    audit.log(db, user, "healthday.create", "health_day", h.id, None, body.model_dump())
    return {"id": h.id, **body.model_dump()}


@router.delete("/admin/health-days/{hid}", status_code=204)
def delete_health_day(hid: int, user: User = Depends(auth.require("admin.settings")), db: Session = Depends(get_db)):
    h = db.get(HealthDay, hid)
    if not h:
        raise HTTPException(404)
    audit.log(db, user, "healthday.delete", "health_day", h.id, {"name_el": h.name_el, "month": h.month, "day": h.day}, None)
    db.delete(h)


class AccountIn(BaseModel):
    network: str
    name_el: str = Field(min_length=1, max_length=120)
    name_en: str = Field("", max_length=120)
    unit: str
    url: str = Field("", max_length=300, pattern=r"^(https://\S+)?$")
    active: bool = True
    status: str = Field("manual", pattern="^(manual|unconfirmed)$")


def _account_fill(db: Session, a: Account, body: AccountIn):
    if body.network not in rules.NETS or not db.get(Unit, body.unit):
        raise HTTPException(422, "Unknown network or hospital")
    a.network, a.name_el, a.name_en, a.unit_key = body.network, body.name_el.strip(), body.name_en.strip() or None, body.unit
    a.url, a.active, a.status = body.url or None, body.active, body.status


@router.post("/admin/accounts", status_code=201)
def add_account(body: AccountIn, user: User = Depends(auth.require("admin.accounts")), db: Session = Depends(get_db)):
    a = Account()
    _account_fill(db, a, body)
    db.add(a)
    db.flush()
    audit.log(db, user, "account.create", "account", a.id, None, body.model_dump())
    return {"id": a.id}


@router.put("/admin/accounts/{aid}")
def edit_account(aid: int, body: AccountIn, user: User = Depends(auth.require("admin.accounts")), db: Session = Depends(get_db)):
    """Accounts are never deleted (posts and statistics point to them): switch them off instead."""
    a = db.get(Account, aid)
    if not a:
        raise HTTPException(404, "Account not found")
    before = {"network": a.network, "name_el": a.name_el, "unit": a.unit_key, "url": a.url, "active": a.active, "status": a.status}
    _account_fill(db, a, body)
    audit.log(db, user, "account.update", "account", a.id, before, body.model_dump())
    return {"id": a.id}


class UnitIn(BaseModel):
    key: str = Field(pattern="^[a-z0-9]{2,20}$")
    name_el: str = Field(min_length=2, max_length=120)
    name_en: str = Field(min_length=2, max_length=120)


@router.post("/admin/units", status_code=201)
def add_unit(body: UnitIn, user: User = Depends(auth.require("admin.users")), db: Session = Depends(get_db)):
    if db.get(Unit, body.key):
        raise HTTPException(409, "This code is already in use")
    db.add(Unit(key=body.key, name_el=body.name_el, name_en=body.name_en))
    audit.log(db, user, "unit.create", "unit", body.key, None, body.model_dump())
    return body.model_dump()


def _tpl(t: PostTemplate) -> dict:
    return {"id": t.id, "name_el": t.name_el, "name_en": t.name_en or t.name_el, "text_el": t.text_el, "text_en": t.text_en, "active": t.active, "card": t.card or ""}


@router.get("/templates")
def templates(user: User = Depends(auth.require("post.view")), db: Session = Depends(get_db)):
    return [_tpl(t) for t in db.scalars(select(PostTemplate).order_by(PostTemplate.name_el))]


class TemplateIn(BaseModel):
    name_el: str = Field(min_length=2, max_length=120)
    name_en: str = Field("", max_length=120)
    text_el: str = Field(min_length=5, max_length=5000)
    text_en: str = Field("", max_length=5000)
    active: bool = True


def _tpl_editor(user: User = Depends(auth.current_user)) -> User:
    """Whoever writes posts keeps the templates (owner, 18/12/2026); the administrator still can."""
    if not (auth.grant(user, "post.edit").full or auth.grant(user, "admin.settings")):
        raise HTTPException(403, "Missing permission")
    return user


@router.post("/templates", status_code=201)
@router.post("/admin/templates", status_code=201, include_in_schema=False)
def add_template(body: TemplateIn, user: User = Depends(_tpl_editor), db: Session = Depends(get_db)):
    t = PostTemplate(**body.model_dump())
    db.add(t)
    db.flush()
    audit.log(db, user, "template.create", "post_template", t.id, None, {"name": t.name_el})
    return _tpl(t)


@router.put("/templates/{tid}")
@router.put("/admin/templates/{tid}", include_in_schema=False)
def edit_template(tid: int, body: TemplateIn, user: User = Depends(_tpl_editor), db: Session = Depends(get_db)):
    t = db.get(PostTemplate, tid)
    if not t:
        raise HTTPException(404, "Template not found")
    before = _tpl(t)
    for k, v in body.model_dump().items():
        setattr(t, k, v)
    audit.log(db, user, "template.update", "post_template", t.id, before, body.model_dump())
    return _tpl(t)


@router.delete("/templates/{tid}", status_code=204)
@router.delete("/admin/templates/{tid}", status_code=204, include_in_schema=False)
def delete_template(tid: int, user: User = Depends(_tpl_editor), db: Session = Depends(get_db)):
    t = db.get(PostTemplate, tid)
    if not t:
        raise HTTPException(404, "Template not found")
    audit.log(db, user, "template.delete", "post_template", t.id, _tpl(t), None)
    db.delete(t)


@router.get("/dev/outbox")
def outbox(user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    """Dev and QA only: read the e-mails the app would have sent (approval links, one-time codes)."""
    if settings.env == "prod" or settings.auth_mode != "dev":
        raise HTTPException(404)
    return [{"to": m.to, "subject": m.subject, "body": m.body, "at": iso(m.created_at)}
            for m in db.scalars(select(EmailOutbox).order_by(EmailOutbox.id.desc()).limit(30))]
