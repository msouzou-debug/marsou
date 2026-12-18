"""Inbox: public comments under SHSO posts (phase 2b). Listening: mentions and news (phase 3).

The reply is written on the network. eSocial keeps who handles each item, its status, the referral to the Patient
Rights Office and internal notes. The assistant only suggests a reply; nothing is ever sent from here.
"""
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import ai, audit, auth, inbox, mailer, rules, runtime
from ..common import TZ, iso, today
from ..config import settings
from ..db import get_db, now
from ..models import Account, InboxItem, Statement, User, UserRole

router = APIRouter(prefix="/api", tags=["inbox"])
STATUSES = ("new", "progress", "answered", "referred", "closed")
CATEGORIES = ("", "question", "complaint", "clinical", "praise", "spam", "other")
LISTEN = ("mention", "news")


def _view_perm(kind: str) -> str:
    return "inbox.view" if kind == "comment" else "stats.view"


def _can(user: User, perm: str, it: InboxItem) -> bool:
    return auth.grant(user, perm).allows([it.unit_key])


def out(it: InboxItem, user: User) -> dict:
    return {"id": it.id, "kind": it.kind, "source": it.source, "network": it.network, "account_id": it.account_id, "url": it.url,
            "author": it.author, "text": it.text, "received_at": iso(it.received_at), "status": it.status, "category": it.category,
            "assignee": {"id": it.assignee.id, "name": it.assignee.name} if it.assignee else None, "notes": it.notes or [],
            "referred_at": iso(it.referred_at), "referral_note": it.referral_note, "answered_at": iso(it.answered_at), "answered_by": it.answered_by,
            "tone": it.tone, "tone_by": it.tone_by,
            "can": {"act": _can(user, "inbox.reply", it), "assign": _can(user, "inbox.assign", it)}}


def _visible(db: Session, user: User, listen: bool):
    """Query for the items this user may see on one of the two screens, or None when the screen is closed to them."""
    g = auth.grant(user, "stats.view" if listen else "inbox.view")
    if not g:
        return None
    q = select(InboxItem).where(InboxItem.kind.in_(LISTEN) if listen else InboxItem.kind == "comment")
    return q if g.full else q.where(InboxItem.unit_key.in_(g.units))


def _get(db: Session, user: User, iid: int, perm: str | None = None) -> InboxItem:
    it = db.get(InboxItem, iid)
    if not it or not _can(user, _view_perm(it.kind), it):
        raise HTTPException(404, "Item not found")  # the same answer whether it is missing or closed to this user
    if perm and not _can(user, perm, it):
        raise HTTPException(403, f"Missing permission: {perm}")
    return it


@router.get("/inbox")
def list_items(view: str = "inbox", status: str = "open", mine: bool = False, q: str = "", tone: str = "", topic: str = "", user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    listen = view == "listen"
    base = _visible(db, user, listen)
    if base is None:
        raise HTTPException(403, "Missing permission")
    counts = {s: 0 for s in STATUSES}
    for s, n in db.execute(select(InboxItem.status, func.count()).where(InboxItem.id.in_(base.with_only_columns(InboxItem.id))).group_by(InboxItem.status)):
        counts[s] = n
    sel = base
    if status == "open":
        sel = sel.where(InboxItem.status.in_(inbox.OPEN))
    elif status in STATUSES:
        sel = sel.where(InboxItem.status == status)
    if mine:
        sel = sel.where(InboxItem.assignee_id == user.id)
    if tone in ("pos", "neu", "neg", "none"):
        sel = sel.where(InboxItem.tone == ("" if tone == "none" else tone))
    rows = db.scalars(sel.order_by(InboxItem.received_at.desc()).limit(300)).unique().all()
    if q.strip():
        needle = inbox.fold(q.strip())
        rows = [r for r in rows if needle in inbox.fold(r.text + " " + r.author)]
    if topic.strip():
        needle = inbox.fold(topic.strip())
        rows = [r for r in rows if needle in inbox.fold(r.text)]
    res = {"items": [out(r, user) for r in rows], "counts": counts, "can_add": bool(auth.grant(user, "inbox.reply"))}
    if listen:
        res.update(run=inbox.last_run(db), keywords=", ".join(x for x in (settings.listen_keywords, settings.spokesperson_name.strip()) if x),
                   meta_collect=settings.meta_collect, topics=inbox.topics(),
                   spokesperson={"name": settings.spokesperson_name, "email": bool(settings.spokesperson_email), "brief": settings.brief_daily,
                                 "hour": settings.brief_hour, "alert": settings.alert_negative})
    return res


@router.get("/inbox/count")
def count(user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    """New items, for the badges in the menu."""
    res = {}
    for name, listen in (("inbox", False), ("listen", True)):
        base = _visible(db, user, listen)
        res[name] = 0 if base is None else db.scalar(select(func.count()).select_from(base.where(InboxItem.status == "new").subquery()))
    return res


@router.get("/inbox/trends")
def trends(view: str = "inbox", weeks: int = 12, user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    """Counts per week (Monday to Sunday, Cyprus time) for the items this user may see: by tone and by network or source,
    totals by category, and how fast comments were answered."""
    listen = view == "listen"
    base = _visible(db, user, listen)
    if base is None:
        raise HTTPException(403, "Missing permission")
    weeks = min(max(weeks, 4), 52)
    this_monday = today() - timedelta(days=today().weekday())
    starts = [this_monday - timedelta(weeks=weeks - 1 - i) for i in range(weeks)]
    first = datetime.combine(starts[0], datetime.min.time(), TZ)
    rows = db.scalars(base.where(InboxItem.received_at >= first)).unique().all()
    idx = {d: i for i, d in enumerate(starts)}
    zero = lambda: [0] * weeks  # noqa: E731
    by_tone = {k: zero() for k in ("pos", "neu", "neg", "")}
    by_src: dict[str, list[int]] = {}
    cats: dict[str, int] = {}
    hours: list[list[float]] = [[] for _ in starts]
    for r in rows:
        day = r.received_at.astimezone(TZ).date()
        i = idx.get(day - timedelta(days=day.weekday()))
        if i is None:
            continue
        by_tone[r.tone if r.tone in by_tone else ""][i] += 1
        by_src.setdefault("news" if r.kind == "news" else (r.network or "other"), zero())[i] += 1
        cats[r.category] = cats.get(r.category, 0) + 1
        if r.answered_at:
            hours[i].append((r.answered_at - r.received_at).total_seconds() / 3600)
    answered = [h for w in hours for h in w]
    med = lambda xs: round(sorted(xs)[len(xs) // 2] if len(xs) % 2 else sum(sorted(xs)[len(xs) // 2 - 1:len(xs) // 2 + 1]) / 2, 1) if xs else None  # noqa: E731
    return {"weeks": [d.isoformat() for d in starts], "total": len(rows), "tone": by_tone, "source": by_src, "category": cats,
            "response": {"median_hours": [med(w) for w in hours], "answered": len(answered), "median_all": med(answered),
                         "within_24h": sum(1 for h in answered if h <= 24)}}


@router.get("/inbox/agents")
def agents(user: User = Depends(auth.require("inbox.assign")), db: Session = Depends(get_db)):
    roles = [r for r, v in rules.PMAP["inbox.reply"].items() if v == "y"]
    rows = db.scalars(select(User).join(UserRole).where(UserRole.role.in_(roles), User.active).order_by(User.name)).unique().all()
    return [{"id": u.id, "name": u.name} for u in rows]


class ItemIn(BaseModel):
    kind: str = Field("comment", pattern="^(comment|mention|news)$")
    account_id: Optional[int] = None
    url: str = Field(max_length=800, pattern=r"^https://\S+$")
    author: str = Field("", max_length=200)
    text: str = Field(min_length=2, max_length=4000)
    received_at: Optional[datetime] = None


@router.post("/inbox", status_code=201)
def add_item(body: ItemIn, user: User = Depends(auth.require("inbox.reply")), db: Session = Depends(get_db)):
    """An agent records by hand a comment or a mention seen on a network that is not connected."""
    acc = db.get(Account, body.account_id) if body.account_id else None
    if body.account_id and not acc:
        raise HTTPException(422, "Unknown account")
    if body.kind == "comment" and not acc:
        raise HTTPException(422, "A comment needs the account it was written under")
    if not auth.grant(user, "inbox.reply").allows([acc.unit_key if acc else "central"]):
        raise HTTPException(403, "Missing permission: inbox.reply")
    it = inbox.add(db, kind=body.kind, source="manual", external_id=None, text=body.text, url=body.url, author=body.author,
                   network=acc.network if acc else None, account=acc, received_at=body.received_at)
    audit.log(db, user, "inbox.add", "inbox", it.id, None, {"kind": it.kind, "network": it.network, "url": it.url})
    db.refresh(it)
    return out(it, user)


class ItemEdit(BaseModel):
    status: Optional[str] = Field(None, pattern="^(new|progress|answered|closed)$")
    category: Optional[str] = None
    assignee_id: Optional[int] = None  # 0 = nobody
    note: Optional[str] = Field(None, max_length=2000)
    tone: Optional[str] = Field(None, pattern="^(pos|neu|neg|)$")


@router.put("/inbox/{iid}")
def edit_item(iid: int, body: ItemEdit, user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    it = _get(db, user, iid, "inbox.reply")
    before = {"status": it.status, "category": it.category, "assignee": it.assignee_id, "tone": it.tone}
    if body.category is not None:
        if body.category not in CATEGORIES:
            raise HTTPException(422, "Unknown category")
        it.category = body.category
    if body.tone is not None:
        it.tone, it.tone_by = body.tone, "user" if body.tone else ""
    if body.assignee_id is not None:
        if not _can(user, "inbox.assign", it):
            raise HTTPException(403, "Missing permission: inbox.assign")
        who = db.get(User, body.assignee_id) if body.assignee_id else None
        if body.assignee_id and (not who or not who.active or not auth.grant(who, "inbox.reply")):
            raise HTTPException(422, "This user cannot handle inbox items")
        it.assignee_id = who.id if who else None
        if who and it.status == "new":
            it.status = "progress"
    if body.status:
        it.status = body.status
        if body.status == "answered":
            it.answered_at, it.answered_by = now(), user.name
        if body.status in ("progress", "answered") and not it.assignee_id:
            it.assignee_id = user.id
    if body.note and body.note.strip():
        it.notes = [*(it.notes or []), {"at": iso(now()), "by": user.name, "text": body.note.strip()}]
    db.flush()
    audit.log(db, user, "inbox.update", "inbox", it.id, before, {"status": it.status, "category": it.category, "assignee": it.assignee_id, "tone": it.tone, "note": bool(body.note)})
    db.refresh(it)
    return out(it, user)


class ReferIn(BaseModel):
    note: str = Field(min_length=5, max_length=2000)


@router.post("/inbox/{iid}/refer")
def refer(iid: int, body: ReferIn, user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    """Hands the case to the Patient Rights Office. The e-mail carries links and the agent's note, not the comment."""
    it = _get(db, user, iid, "inbox.assign")
    runtime.refresh(db)
    before = it.status
    it.status, it.referred_at, it.referral_note = "referred", now(), body.note.strip()
    it.notes = [*(it.notes or []), {"at": iso(now()), "by": user.name, "text": "Παραπομπή / Referral: " + body.note.strip()}]
    to = settings.patient_rights_email
    if to:
        mailer.send(db, to, f"eSocial: παραπομπή από τα κοινωνικά δίκτυα #{it.id} / referral from social media #{it.id}",
                    f"{user.name}\n\n{body.note.strip()}\n\nΤο σχόλιο στο δίκτυο / The comment on the network:\n{it.url or '-'}\n\n"
                    f"Η υπόθεση στο eSocial / The case in eSocial:\n{settings.public_url}/#/inbox/{it.id}")
    db.flush()
    audit.log(db, user, "inbox.refer", "inbox", it.id, {"status": before}, {"status": "referred", "mailed": bool(to)})
    db.refresh(it)
    return {**out(it, user), "mailed": bool(to)}


@router.post("/inbox/{iid}/suggest")
def suggest(iid: int, user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    """A reply the agent may copy to the network. Only the comment's text goes to the assistant, never the author's name."""
    it = _get(db, user, iid, "inbox.reply")
    if it.kind == "news":
        raise HTTPException(422, "A news item is not answered")
    runtime.refresh(db)
    try:
        r = ai.run("reply", it.text)
    except Exception:
        raise HTTPException(502, "The assistant did not answer")
    audit.log(db, user, "ai.reply", "inbox", it.id, None, {"chars": len(it.text), "stub": r["stub"]})
    return r


@router.post("/inbox/collect")
def collect_now(user: User = Depends(auth.require("inbox.assign")), db: Session = Depends(get_db)):
    runtime.refresh(db, force=True)
    res = inbox.collect(db)
    audit.log(db, user, "inbox.collect", "inbox", None, None, {k: (v or {}).get("added") for k, v in res.items() if k != "at"})
    return res


# ---------------- the spokesperson ----------------
CHANNELS = ("tv", "radio", "press", "online", "social", "release", "other")


@router.post("/inbox/brief")
def brief_now(user: User = Depends(auth.require("inbox.assign")), db: Session = Depends(get_db)):
    """Sends the media brief now, as a test or on a busy day. The daily one still goes out at its hour."""
    if not settings.spokesperson_email:
        raise HTTPException(409, "No spokesperson e-mail is set in the settings")
    n = inbox.send_brief(db, force=True)
    audit.log(db, user, "listen.brief", "inbox", None, None, {"items": n})
    return {"items": n}


def _st_out(s: Statement) -> dict:
    return {"id": s.id, "said_on": s.said_on.isoformat(), "channel": s.channel, "outlet": s.outlet, "topic": s.topic, "text": s.text,
            "url": s.url, "speaker": s.speaker, "inbox_item_id": s.inbox_item_id, "created_by": s.created_by, "created_at": iso(s.created_at)}


class StatementIn(BaseModel):
    said_on: date
    channel: str = "press"
    outlet: str = Field("", max_length=200)
    topic: str = Field(min_length=2, max_length=200)
    text: str = Field(min_length=5, max_length=6000)
    url: str = Field("", max_length=500, pattern=r"^(https?://\S+)?$")
    speaker: str = Field("", max_length=200)
    inbox_item_id: Optional[int] = None


def _st_fill(db: Session, s: Statement, body: StatementIn):
    if body.channel not in CHANNELS:
        raise HTTPException(422, "Unknown channel")
    if body.said_on > today():
        raise HTTPException(422, "The date is in the future")
    if body.inbox_item_id and not db.get(InboxItem, body.inbox_item_id):
        raise HTTPException(422, "Unknown item")
    for k, v in body.model_dump().items():
        setattr(s, k, v.strip() if isinstance(v, str) else v)
    s.speaker = s.speaker or settings.spokesperson_name


@router.get("/statements")
def statements(q: str = "", user: User = Depends(auth.require("stats.view")), db: Session = Depends(get_db)):
    rows = db.scalars(select(Statement).order_by(Statement.said_on.desc(), Statement.id.desc()).limit(500)).all()
    if q.strip():
        needle = inbox.fold(q.strip())
        rows = [r for r in rows if needle in inbox.fold(" ".join((r.topic, r.text, r.outlet, r.speaker)))]
    return {"items": [_st_out(r) for r in rows], "can_edit": bool(auth.grant(user, "inbox.reply").full), "channels": CHANNELS,
            "speaker": settings.spokesperson_name}


def _st_editor(user: User = Depends(auth.require("inbox.reply"))) -> User:
    if not auth.grant(user, "inbox.reply").full:
        raise HTTPException(403, "Missing permission")
    return user


@router.post("/statements", status_code=201)
def add_statement(body: StatementIn, user: User = Depends(_st_editor), db: Session = Depends(get_db)):
    s = Statement(created_by=user.email)
    _st_fill(db, s, body)
    db.add(s)
    db.flush()
    audit.log(db, user, "statement.create", "statement", s.id, None, body.model_dump(mode="json"))
    return _st_out(s)


@router.put("/statements/{sid}")
def edit_statement(sid: int, body: StatementIn, user: User = Depends(_st_editor), db: Session = Depends(get_db)):
    s = db.get(Statement, sid)
    if not s:
        raise HTTPException(404, "Not found")
    before = _st_out(s)
    _st_fill(db, s, body)
    audit.log(db, user, "statement.update", "statement", s.id, before, body.model_dump(mode="json"))
    return _st_out(s)


@router.delete("/statements/{sid}", status_code=204)
def delete_statement(sid: int, user: User = Depends(_st_editor), db: Session = Depends(get_db)):
    s = db.get(Statement, sid)
    if not s:
        raise HTTPException(404, "Not found")
    audit.log(db, user, "statement.delete", "statement", s.id, _st_out(s), None)
    db.delete(s)
