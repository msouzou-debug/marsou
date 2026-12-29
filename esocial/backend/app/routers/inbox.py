"""Inbox: public comments under SHSO posts (phase 2b). Listening: mentions and news (phase 3).

The reply is written on the network. eSocial keeps who handles each item, its status, the referral to the Patient
Rights Office and internal notes. The assistant only suggests a reply; nothing is ever sent from here.
"""
from datetime import date, datetime, timedelta
from typing import Optional

import hashlib
import io
import re

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import ai, audit, auth, inbox, mailer, mailfile, rules, runtime, spokes
from ..storage import new_key, store
from . import library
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
def list_items(view: str = "inbox", status: str = "open", mine: bool = False, q: str = "", tone: str = "", topic: str = "", since: Optional[date] = None, until: Optional[date] = None, user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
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
    # dates are Cyprus days, both ends included
    if since:
        sel = sel.where(InboxItem.received_at >= datetime.combine(since, datetime.min.time(), TZ))
    if until:
        sel = sel.where(InboxItem.received_at < datetime.combine(until + timedelta(days=1), datetime.min.time(), TZ))
    rows = db.scalars(sel.order_by(InboxItem.received_at.desc()).limit(300)).unique().all()
    if q.strip():
        needle = inbox.fold(q.strip())
        rows = [r for r in rows if needle in inbox.fold(r.text + " " + r.author)]
    if topic.strip():
        needle = inbox.needle(topic.strip())
        rows = [r for r in rows if needle in inbox.fold(r.text)]
    res = {"items": [out(r, user) for r in rows], "counts": counts, "can_add": bool(auth.grant(user, "inbox.reply")), "can_air": listen and _air_ok(user)}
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
    if auth.grant(user, "spokes.edit"):   # enquiries that are overdue or due within a day, for the spokesperson's badge
        c = spokes.enquiry_counts(db, now(), now())
        res["enq"] = c["overdue"] + c["due_24h"]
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
        by_src.setdefault(r.source if r.source in inbox.AIR else "news" if r.kind == "news" else (r.network or "other"), zero())[i] += 1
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


class AirIn(BaseModel):
    medium: str = Field(pattern="^(tv|radio)$")
    channel: str = Field(min_length=2, max_length=80)
    programme: str = Field("", max_length=100)
    heard_at: datetime
    text: str = Field(min_length=5, max_length=4000)
    tone: str = Field("", pattern="^(pos|neu|neg|)$")
    url: str = Field("", max_length=800, pattern=r"^(https://\S+)?$")


def _air_ok(user: User) -> bool:
    return bool(auth.grant(user, "inbox.reply").allows(["central"]) or auth.grant(user, "spokes.edit"))


@router.post("/inbox/broadcast", status_code=201)
def add_broadcast(body: AirIn, user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    """A mention heard on television or radio, logged by hand. It is listed with the news, counts in the tone figures and
    is offered to the weekly Board note. The time is when it was aired, not when it was typed."""
    if not _air_ok(user):
        raise HTTPException(403, "Missing permission: inbox.reply")
    at = body.heard_at if body.heard_at.tzinfo else body.heard_at.replace(tzinfo=TZ)
    if at > now() + timedelta(hours=1) or at < now() - timedelta(days=366):
        raise HTTPException(422, "BAD_DATE")
    who = body.channel.strip() + (" · " + body.programme.strip() if body.programme.strip() else "")
    it = inbox.add(db, kind="news", source=body.medium, external_id=None, text=body.text, url=body.url, author=who, received_at=at)
    if body.tone:
        it.tone, it.tone_by = body.tone, "user"
    audit.log(db, user, "inbox.add", "inbox", it.id, None, {"kind": "news", "medium": body.medium, "channel": body.channel[:80]})
    db.flush()
    db.refresh(it)
    return out(it, user)


@router.get("/inbox/channels")
def channels(user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    """Channels and programmes typed before, to pick from."""
    if not _air_ok(user):
        raise HTTPException(403, "Missing permission")
    seen = db.scalars(select(InboxItem.author).where(InboxItem.source.in_(inbox.AIR)).order_by(InboxItem.id.desc()).limit(300)).all()
    split = [a.split(" · ", 1) for a in seen if a]
    return {"channels": list(dict.fromkeys(s[0] for s in split))[:40], "programmes": list(dict.fromkeys(s[1] for s in split if len(s) > 1))[:40]}


# ---------------- what the listening looks for: kept here so the spokesperson can change it without the Settings screen ----------------
def _words_ok(user: User) -> bool:
    return any(auth.grant(user, p) for p in ("spokes.edit", "inbox.assign", "admin.settings"))


def _split(value: str) -> list[str]:
    return list(dict.fromkeys(w.strip() for w in value.split(",") if w.strip()))


def _words(user: User) -> dict:
    return {"keywords": _split(settings.listen_keywords), "topics": _split(settings.listen_topics), "max_keywords": inbox.MAX_SEARCHES, "max_topics": 40,
            "cyprus_only": settings.listen_cyprus_only, "places": list(inbox.CYPRUS), "can_edit": _words_ok(user)}


@router.get("/inbox/words")
def get_words(user: User = Depends(auth.require("stats.view"))):
    return _words(user)


class WordsIn(BaseModel):
    keywords: list[str] = Field(max_length=inbox.MAX_SEARCHES)
    topics: list[str] = Field(max_length=40)


@router.put("/inbox/words")
def put_words(body: WordsIn, user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    if not _words_ok(user):
        raise HTTPException(403, "Missing permission")
    lists = {}
    for name, words in (("listen_keywords", body.keywords), ("listen_topics", body.topics)):
        clean: dict[str, str] = {}
        for w in words:
            w = re.sub(r"\s+", " ", w).strip()
            if not 3 <= len(w) <= 80 or "," in w:
                raise HTTPException(422, {"code": "BAD_WORD", "word": w[:80]})
            clean.setdefault(inbox.fold(w), w)
        lists[name] = list(clean.values())
    if not lists["listen_keywords"]:
        raise HTTPException(422, {"code": "NO_WORDS"})
    before = {"listen_keywords": _split(settings.listen_keywords), "listen_topics": _split(settings.listen_topics)}
    try:
        runtime.save(db, {k: ", ".join(v) for k, v in lists.items()}, [], user.name)
    except ValueError as e:
        raise HTTPException(422, str(e))
    audit.log(db, user, "inbox.words", "settings", None, None,
              {k: {"added": [w for w in v if w not in before[k]], "removed": [w for w in before[k] if w not in v]} for k, v in lists.items()})
    return _words(user)


class LinkIn(BaseModel):
    url: str = Field(max_length=800, pattern=r"^https://\S+$")
    save: bool = False


@router.post("/inbox/link")
def check_link(body: LinkIn, user: User = Depends(auth.require("stats.view")), db: Session = Depends(get_db)):
    """Reads one article and says which listening keywords it holds. With save, files it under the listening."""
    try:
        host = inbox.check_url(body.url)
        title, text = inbox.read_page(body.url)
    except ValueError as e:
        raise HTTPException(422, {"code": "BAD_LINK", "why": str(e)})
    except Exception as e:
        raise HTTPException(502, {"code": "NOT_READ", "why": type(e).__name__})
    words = _split(settings.listen_keywords) + ([settings.spokesperson_name.strip()] if settings.spokesperson_name.strip() else [])
    hit = inbox.found(title + ". " + text, words)
    key = "rss:" + hashlib.sha256(body.url.split("#")[0].encode()).hexdigest()[:40]
    known = db.scalar(select(InboxItem.id).where(InboxItem.url == body.url[:800]).limit(1))
    if not known and title:
        same = inbox.twin(db, title, inbox.now())   # found earlier by a search, under the search service's link
        known = same.id if same else None
    res = {"title": title, "host": host, "found": hit, "chars": len(text), "extract": inbox.around(text, hit[0]) if hit else text[:320], "known": known, "saved": None,
           "searches": [inbox.search_query(w) for w in hit][:5]}
    if body.save and not known:
        if not auth.grant(user, "inbox.reply").allows(["central"]):
            raise HTTPException(403, "Missing permission: inbox.reply")
        it = inbox.add(db, kind="news", source="manual", external_id=key, text=(title or host) + ". " + res["extract"], url=body.url, author=host)
        if it:
            audit.log(db, user, "inbox.add", "inbox", it.id, None, {"kind": "news", "url": body.url[:300], "by": "link"})
            res["saved"] = it.id
    return res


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
        r = ai.run("reply", it.text, brand=library.brand_rules(db))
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
def brief_now(user: User = Depends(auth.require("spokes.edit")), db: Session = Depends(get_db)):
    """Sends the media brief now, as a test or on a busy day. The daily one still goes out at its hour."""
    if not settings.spokesperson_email:
        raise HTTPException(409, "No spokesperson e-mail is set in the settings")
    n = inbox.send_brief(db, force=True)
    audit.log(db, user, "listen.brief", "inbox", None, None, {"items": n})
    return {"items": n}


def _st_out(s: Statement) -> dict:
    return {"id": s.id, "said_on": s.said_on.isoformat(), "channel": s.channel, "outlet": s.outlet, "topic": s.topic, "text": s.text,
            "url": s.url, "speaker": s.speaker, "tone": s.tone or "", "tone_by": s.tone_by or "", "inbox_item_id": s.inbox_item_id, "file_name": s.file_name or "", "created_by": s.created_by, "created_at": iso(s.created_at)}


class StatementIn(BaseModel):
    said_on: date
    channel: str = "press"
    outlet: str = Field("", max_length=200)
    topic: str = Field(min_length=2, max_length=200)
    text: str = Field(min_length=5, max_length=6000)
    url: str = Field("", max_length=500, pattern=r"^(https?://\S+)?$")
    speaker: str = Field("", max_length=200)
    inbox_item_id: Optional[int] = None
    tone: Optional[str] = Field(None, pattern="^(pos|neu|neg|)$")   # None: leave as it is


def _st_fill(db: Session, s: Statement, body: StatementIn):
    if body.channel not in CHANNELS:
        raise HTTPException(422, "Unknown channel")
    if body.said_on > today():
        raise HTTPException(422, "The date is in the future")
    if body.inbox_item_id and not db.get(InboxItem, body.inbox_item_id):
        raise HTTPException(422, "Unknown item")
    from .spokes import set_tone
    set_tone(s, body.tone, body.text.strip() != (s.text or ""))
    for k, v in body.model_dump(exclude={"tone"}).items():
        setattr(s, k, v.strip() if isinstance(v, str) else v)
    s.speaker = s.speaker or settings.spokesperson_name


@router.get("/statements")
def statements(q: str = "", tone: str = "", user: User = Depends(auth.require("spokes.view")), db: Session = Depends(get_db)):
    sel = select(Statement)
    if tone in ("pos", "neu", "neg", "none"):
        sel = sel.where(Statement.tone == ("" if tone == "none" else tone))
    rows = db.scalars(sel.order_by(Statement.said_on.desc(), Statement.id.desc()).limit(500)).all()
    if q.strip():
        needle = inbox.fold(q.strip())
        rows = [r for r in rows if needle in inbox.fold(" ".join((r.topic, r.text, r.outlet, r.speaker)))]
    return {"items": [_st_out(r) for r in rows], "can_edit": bool(auth.grant(user, "spokes.edit")), "channels": CHANNELS,
            "speaker": settings.spokesperson_name}


def _st_editor(user: User = Depends(auth.require("spokes.edit"))) -> User:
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
    if s.file_key:
        _drop(s.file_key)
    db.delete(s)


# ---------------- the statement as a document ----------------
MONTHS = ["ιανουαρ", "φεβρουαρ", "μαρτ", "απριλ", "μα", "ιουν", "ιουλ", "αυγουστ", "σεπτεμβρ", "οκτωβρ", "νοεμβρ", "δεκεμβρ"]
DOC_TYPES = {b"%PDF-": ("pdf", "application/pdf"), b"PK\x03\x04": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
MAX_DOC = 25 * 1024 * 1024


def _drop(key: str) -> None:
    try:
        store().delete(key)
    except Exception:   # a file that is already gone must not stop the record from being changed
        pass


def _doc_date(text: str) -> Optional[date]:
    """The first date written in the document that is not in the future: 18/12/2026, 18.12.2026 or 18 Δεκεμβρίου 2026."""
    found = []
    for m in re.finditer(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](20\d\d)\b", text[:3000]):
        found.append((m.start(), int(m.group(1)), int(m.group(2)), int(m.group(3))))
    for m in re.finditer(r"\b(\d{1,2})\s+([^\W\d_]+)\s+(20\d\d)\b", text[:3000]):
        w = inbox.fold(m.group(2))
        hit = [i for i, stem in enumerate(MONTHS, 1) if w.startswith(stem) and (stem != "μα" or w in ("μαιου", "μαιος", "μαη"))]
        if hit:
            found.append((m.start(), int(m.group(1)), hit[0], int(m.group(3))))
    for _, d, mo, y in sorted(found):
        try:
            got = date(y, mo, d)
        except ValueError:
            continue
        if got <= today():
            return got
    return None


async def _doc(file: UploadFile) -> tuple[bytes, str, str]:
    data = await file.read(MAX_DOC + 1)
    if len(data) > MAX_DOC:
        raise HTTPException(413, "The file is larger than 25 MB")
    kind = next((v for k, v in DOC_TYPES.items() if data.startswith(k)), None)
    if not kind:
        raise HTTPException(422, "OLD_DOC" if data[:8] == mailfile.CFB else "NOT_DOC")
    return data, kind[0], kind[1]


@router.post("/statements/read")
async def read_statement(file: UploadFile = File(...), user: User = Depends(_st_editor), db: Session = Depends(get_db)):
    """Reads a statement or press release (Word .docx or PDF) and returns the fields of the form. Nothing is stored here."""
    data, _, _ = await _doc(file)
    try:
        m = mailfile.parse(data, file.filename or "")
    except mailfile.NotMail as e:
        raise HTTPException(422, str(e) if str(e) in ("NO_TEXT", "LOCKED", "NO_PDF_READER") else "NOT_DOC")
    lines = [ln.strip() for ln in m["body"].splitlines()]
    generic = ("δελτιο τυπου", "ανακοινωση", "ανακοινωση τυπου", "δηλωση", "press release", "statement")
    title = next((ln for ln in lines if len(ln) >= 4 and inbox.fold(ln).strip(" :.-") not in generic and not _doc_date(ln)), "")
    if title and len(title) <= 200:
        m["subject"] = title   # the headline, not the words "Press release" above it
    body = "\n".join(lines[lines.index(m["subject"]) + 1:]).strip() if m["subject"] in lines else m["body"]
    press = bool(re.search(r"δελτιο τυπου|ανακοινωση|press release", inbox.fold(m["body"][:400])))
    got = _doc_date(m["body"])
    audit.log(db, user, "statement.read", "statement", None, None, {"bytes": len(data), "chars": len(m["body"])})
    return {"topic": m["subject"][:200], "text": (body or m["body"])[:6000], "cut": len(body or m["body"]) > 6000,
            "said_on": got.isoformat() if got else None, "channel": "release" if press else None}


@router.put("/statements/{sid}/file")
async def attach_statement(sid: int, file: UploadFile = File(...), user: User = Depends(_st_editor), db: Session = Depends(get_db)):
    """Keeps the document with the record. A new document replaces the one before it."""
    s = db.get(Statement, sid)
    if not s:
        raise HTTPException(404, "Not found")
    data, ext, mime = await _doc(file)
    name = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()[:190] or f"statement.{ext}"
    key = new_key("statements", "x." + ext, prefix="desk")
    store().put(key, io.BytesIO(data), mime)
    if s.file_key:
        _drop(s.file_key)
    s.file_key, s.file_name, s.file_mime = key, name, mime
    audit.log(db, user, "statement.file", "statement", s.id, None, {"name": name, "bytes": len(data)})
    return _st_out(s)


@router.delete("/statements/{sid}/file", status_code=204)
def detach_statement(sid: int, user: User = Depends(_st_editor), db: Session = Depends(get_db)):
    s = db.get(Statement, sid)
    if not s or not s.file_key:
        raise HTTPException(404, "Not found")
    audit.log(db, user, "statement.file", "statement", s.id, {"name": s.file_name}, None)
    _drop(s.file_key)
    s.file_key = s.file_name = s.file_mime = ""


@router.get("/statements/{sid}/file")
def statement_file(sid: int, user: User = Depends(auth.require("spokes.view")), db: Session = Depends(get_db)):
    s = db.get(Statement, sid)
    if not s or not s.file_key:
        raise HTTPException(404, "Not found")
    safe = s.file_name.encode("ascii", "ignore").decode().replace('"', "").strip() or "statement." + s.file_key.rsplit(".", 1)[-1]
    from urllib.parse import quote
    return StreamingResponse(store().stream(s.file_key), media_type=s.file_mime or "application/octet-stream", headers={
        "Content-Disposition": f"attachment; filename=\"{safe}\"; filename*=UTF-8''{quote(s.file_name)}", "X-Content-Type-Options": "nosniff"})
