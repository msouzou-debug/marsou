"""The spokesperson's screen: the media picture, prepared questions and answers, journalists' enquiries."""
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import ai, audit, auth, faq, inbox, mailfile, rules, spokes
from . import library
from ..common import TZ, iso
from ..config import settings
from ..db import get_db, now
from ..models import Enquiry, Event, InboxItem, QaItem, Statement, User, UserRole

router = APIRouter(prefix="/api", tags=["spokes"])
view, edit = auth.require("spokes.view"), auth.require("spokes.edit")


@router.get("/spokes/summary")
def summary(days: int = 1, user: User = Depends(view), db: Session = Depends(get_db)):
    if days not in (1, 7, 30):
        raise HTTPException(422, "days: 1, 7 or 30")
    s = spokes.summary(db, days)
    can = bool(auth.grant(user, "spokes.edit"))
    at = now()
    day = s if days == 1 else spokes.summary(db, 1)
    # What needs the spokesperson today, whatever period is shown: enquiries overdue or due within 24 hours (no journalist details),
    # the negative items of the last 24 hours, and what was said since yesterday.
    due = [e for e in spokes.enquiry_counts(db, at, at, at)["rows"] if e.deadline and e.deadline < at + timedelta(hours=24)] if can else []
    since = (at - timedelta(days=1)).date()
    today = {"due": [{"id": e.id, "topic": e.topic, "outlet": e.outlet, "deadline": iso(e.deadline), "overdue": e.deadline < at} for e in due[:20]],
             "negative": [{"id": r.id, "text": r.text[:240], "author": r.author, "received_at": iso(r.received_at)} for r in day["negative"][:5]], "negative_n": len(day["negative"]),
             "statements": [{"id": x.id, "said_on": x.said_on.isoformat(), "topic": x.topic, "outlet": x.outlet} for x in db.scalars(select(Statement).where(Statement.said_on >= since).order_by(Statement.said_on.desc()).limit(10))]}
    if auth.grant(user, "events.view"):   # the events of the next seven days, for those who work with events
        today["events"] = [{"id": e.id, "title": e.title, "starts_at": iso(e.starts_at), "place": e.place, "speaker": e.speaker}
                           for e in db.scalars(select(Event).where(Event.starts_at >= at - timedelta(hours=3), Event.starts_at < at + timedelta(days=7), Event.status != "cancelled").order_by(Event.starts_at).limit(10))]
    return {"days": days, "today": today, "from": iso(s["from"]), "to": iso(s["to"]), "now": s["now"], "before": s["before"],
            "negative": [{"id": r.id, "kind": r.kind, "text": r.text[:400], "author": r.author, "url": r.url, "received_at": iso(r.received_at)} for r in s["negative"]],
            # every item of the period, so that a click on a tone box lists what is behind the number
            "items": [{"id": r.id, "kind": r.kind, "tone": r.tone or "", "text": r.text[:400], "author": r.author, "url": r.url, "received_at": iso(r.received_at)} for r in s["items"]],
            "statements": [{"id": x.id, "said_on": x.said_on.isoformat(), "topic": x.topic, "outlet": x.outlet} for x in s["statements"][:10]],
            "enquiries": s["enquiries"] if can else None, "can_edit": can,
            "spokesperson": {"name": settings.spokesperson_name, "email": bool(settings.spokesperson_email), "brief": settings.brief_daily, "hour": settings.brief_hour,
                             "alert": settings.alert_negative, "weekly": settings.weekly_summary, "weekly_to": len(spokes.recipients())}}


@router.post("/spokes/weekly")
def weekly_now(user: User = Depends(edit), db: Session = Depends(get_db)):
    """Sends the weekly summary to management now. The Monday one still goes out."""
    if not spokes.recipients():
        raise HTTPException(409, "No addresses are set for the weekly summary")
    n = spokes.send_weekly(db, force=True)
    audit.log(db, user, "spokes.weekly", "spokes", None, None, {"sent_to": n})
    return {"sent_to": n}


@router.get("/spokes/weekly")
def weekly_preview(user: User = Depends(view), db: Session = Depends(get_db)):
    subject, body = spokes.weekly_text(db)
    return {"subject": subject, "body": body}


# ---------------- questions and answers ----------------
class QaIn(BaseModel):
    topic: str = Field(min_length=2, max_length=200)
    question: str = Field(min_length=3, max_length=1000)
    answer: str = Field(min_length=3, max_length=6000)
    holding: bool = False                      # a holding line: what may be said until the full answer is ready
    approved_by: str = Field("", max_length=200)
    valid_until: Optional[date] = None


def expired(r: QaItem) -> bool:
    return bool(r.holding and r.valid_until and r.valid_until < now().astimezone(TZ).date())


def _qa(r: QaItem) -> dict:
    return {"id": r.id, "topic": r.topic, "question": r.question, "answer": r.answer, "template": bool(r.template), "updated_by": r.updated_by, "updated_at": iso(r.updated_at),
            "holding": bool(r.holding), "approved_by": r.approved_by or "", "valid_until": r.valid_until.isoformat() if r.valid_until else None, "expired": expired(r)}


def _qa_fill(r: QaItem, body: QaIn, user: User):
    if body.holding and len(body.approved_by.strip()) < 2:
        raise HTTPException(422, "A holding line needs the name of who approved it")
    r.topic, r.question, r.answer, r.updated_by, r.updated_at = body.topic.strip(), body.question.strip(), body.answer.strip(), user.email, now()
    r.holding, r.approved_by, r.valid_until = body.holding, body.approved_by.strip() if body.holding else "", body.valid_until if body.holding else None
    r.template = faq.GAP in r.answer   # saved by a person with no gap left: from now on it is the agreed answer


@router.get("/qa")
def qa_list(q: str = "", user: User = Depends(view), db: Session = Depends(get_db)):
    rows = db.scalars(select(QaItem).order_by(QaItem.topic, QaItem.id)).all()
    if q.strip():
        needle = inbox.fold(q.strip())
        rows = [r for r in rows if needle in inbox.fold(" ".join((r.topic, r.question, r.answer)))]
    return {"items": [_qa(r) for r in rows], "templates": sum(1 for r in rows if r.template), "expired": sum(1 for r in rows if expired(r)), "can_edit": bool(auth.grant(user, "spokes.edit")), "topics": sorted({r.topic for r in rows} | set(inbox.topics()))}


@router.post("/qa", status_code=201)
def qa_add(body: QaIn, user: User = Depends(edit), db: Session = Depends(get_db)):
    r = QaItem()
    _qa_fill(r, body, user)
    db.add(r)
    db.flush()
    audit.log(db, user, "qa.create", "qa", r.id, None, body.model_dump(mode="json"))
    return _qa(r)


@router.put("/qa/{qid}")
def qa_edit(qid: int, body: QaIn, user: User = Depends(edit), db: Session = Depends(get_db)):
    r = db.get(QaItem, qid)
    if not r:
        raise HTTPException(404, "Not found")
    before = _qa(r)
    _qa_fill(r, body, user)
    audit.log(db, user, "qa.update", "qa", r.id, before, body.model_dump(mode="json"))
    return _qa(r)


@router.delete("/qa/{qid}", status_code=204)
def qa_delete(qid: int, user: User = Depends(edit), db: Session = Depends(get_db)):
    r = db.get(QaItem, qid)
    if not r:
        raise HTTPException(404, "Not found")
    audit.log(db, user, "qa.delete", "qa", r.id, _qa(r), None)
    db.delete(r)


# ---------------- journalists' enquiries ----------------
class EnquiryIn(BaseModel):
    journalist: str = Field("", max_length=200)
    outlet: str = Field("", max_length=200)
    contact: str = Field("", max_length=200)
    topic: str = Field(min_length=2, max_length=200)
    question: str = Field(min_length=3, max_length=4000)
    deadline: Optional[datetime] = None
    status: str = "open"
    answer: str = Field("", max_length=6000)
    draft: str = Field("", max_length=8000)
    received_at: Optional[datetime] = None   # from an imported e-mail; otherwise the time of logging
    tone: Optional[str] = Field(None, pattern="^(pos|neu|neg|)$")   # None: leave as it is
    owner_id: Optional[int] = None   # None: leave as it is; 0: nobody


class NoteIn(BaseModel):
    text: str = Field(min_length=2, max_length=2000)


def _enq(e: Enquiry, at: datetime) -> dict:
    return {"id": e.id, "received_at": iso(e.received_at), "journalist": e.journalist, "outlet": e.outlet, "contact": e.contact, "topic": e.topic,
            "question": e.question, "tone": e.tone or "", "tone_by": e.tone_by or "", "deadline": iso(e.deadline) if e.deadline else None, "status": e.status, "answer": e.answer, "draft": e.draft or "",
            "closed_at": iso(e.closed_at) if e.closed_at else None, "closed_by": e.closed_by, "created_by": e.created_by,
            "overdue": bool(e.status == "open" and e.deadline and e.deadline < at),
            "owner": {"id": e.owner.id, "name": e.owner.name} if e.owner else None, "notes": e.notes or []}


def desk(db: Session) -> list[User]:
    """The people who may work an enquiry, to pick an owner from."""
    roles = [r for r, v in rules.PMAP["spokes.edit"].items() if v == "y"]
    return list(db.scalars(select(User).join(UserRole).where(UserRole.role.in_(roles), User.active).order_by(User.name)).unique())


def set_tone(r, tone: Optional[str], text_changed: bool):
    """A tone picked by a person stays. Clearing it, or changing the text of a record the assistant rated, sends it to be rated again."""
    if tone is not None and tone != (r.tone or ""):
        r.tone, r.tone_by = tone, "user" if tone else ""
    elif text_changed and r.tone_by in ("ai", "tried"):
        r.tone, r.tone_by = "", ""


def _enq_fill(e: Enquiry, body: EnquiryIn, user: User, db: Session):
    if body.owner_id is not None:
        who = db.get(User, body.owner_id) if body.owner_id else None
        if body.owner_id and (not who or not who.active or not auth.grant(who, "spokes.edit")):
            raise HTTPException(422, "This person cannot work enquiries")
        e.owner_id, e.owner = (who.id if who else None), who
    if body.status not in ("open", "answered", "declined"):
        raise HTTPException(422, "Unknown status")
    if body.status == "answered" and len(body.answer.strip()) < 3:
        raise HTTPException(422, "Write what was answered")
    if body.deadline and body.deadline.tzinfo is None:
        raise HTTPException(422, "The deadline needs a time zone")
    was = e.status
    set_tone(e, body.tone, body.question.strip() != (e.question or ""))
    for k in ("journalist", "outlet", "contact", "topic", "question", "answer", "draft"):
        setattr(e, k, getattr(body, k).strip())
    e.deadline, e.status = body.deadline, body.status
    if body.status != "open" and was in (None, "open"):
        e.closed_at, e.closed_by = now(), user.email
    elif body.status == "open":
        e.closed_at, e.closed_by = None, ""


@router.get("/enquiries")
def enquiries(status: str = "open", q: str = "", tone: str = "", mine: bool = False, user: User = Depends(edit), db: Session = Depends(get_db)):
    """Journalists' names and contact details are here, so only those who work the desk see the log."""
    sel = select(Enquiry)
    if status in ("open", "answered", "declined"):
        sel = sel.where(Enquiry.status == status)
    if tone in ("pos", "neu", "neg", "none"):
        sel = sel.where(Enquiry.tone == ("" if tone == "none" else tone))
    if mine:
        sel = sel.where(Enquiry.owner_id == user.id)
    rows = db.scalars(sel.order_by(Enquiry.received_at.desc()).limit(500)).all()
    if status == "open":
        rows.sort(key=lambda e: (e.deadline is None, e.deadline or e.received_at))
    if q.strip():
        needle = inbox.fold(q.strip())
        rows = [r for r in rows if needle in inbox.fold(" ".join((r.topic, r.question, r.outlet, r.journalist, r.answer)))]
    at = now()
    c = spokes.enquiry_counts(db, at, at, at)
    return {"items": [_enq(e, at) for e in rows], "open": c["open"], "overdue": c["overdue"], "due_24h": c["due_24h"],
            "desk": [{"id": u.id, "name": u.name} for u in desk(db)], "me": user.id}


@router.get("/enquiries/journalists")
def journalists(user: User = Depends(edit), db: Session = Depends(get_db)):
    """Who has asked before, built from the enquiries log itself: nothing is stored twice, and a name blanked
    after the retention period drops out of this list too."""
    out: dict[tuple, dict] = {}
    at = now()
    for e in db.scalars(select(Enquiry).order_by(Enquiry.received_at.desc()).limit(2000)):
        if not (e.journalist or e.outlet):
            continue
        j = out.setdefault((inbox.fold(e.journalist), inbox.fold(e.outlet)), {"journalist": e.journalist, "outlet": e.outlet, "contact": "", "n": 0, "open": 0, "last": iso(e.received_at), "topics": []})
        j["n"] += 1
        j["open"] += e.status == "open"
        j["contact"] = j["contact"] or e.contact
        if len(j["topics"]) < 3 and e.topic not in j["topics"]:
            j["topics"].append(e.topic)
    return {"items": sorted(out.values(), key=lambda j: (-j["open"], inbox.fold(j["journalist"] or j["outlet"]))), "at": iso(at)}


@router.post("/enquiries/{eid}/notes", status_code=201)
def enquiry_note(eid: int, body: NoteIn, user: User = Depends(edit), db: Session = Depends(get_db)):
    """An internal note on how the answer is coming along. It is never part of what is sent."""
    e = db.get(Enquiry, eid)
    if not e:
        raise HTTPException(404, "Not found")
    e.notes = [*(e.notes or []), {"at": iso(now()), "by": user.name, "text": body.text.strip()}]
    audit.log(db, user, "enquiry.note", "enquiry", e.id, None, {"chars": len(body.text)})
    return _enq(e, now())


@router.post("/enquiries", status_code=201)
def enquiry_add(body: EnquiryIn, user: User = Depends(edit), db: Session = Depends(get_db)):
    got = body.received_at if body.received_at and body.received_at.tzinfo and body.received_at <= now() else None
    e = Enquiry(created_by=user.email, received_at=got or now())
    _enq_fill(e, body, user, db)
    db.add(e)
    db.flush()
    audit.log(db, user, "enquiry.create", "enquiry", e.id, None, {"topic": e.topic, "outlet": e.outlet, "deadline": iso(e.deadline) if e.deadline else None})
    return _enq(e, now())


@router.put("/enquiries/{eid}")
def enquiry_edit(eid: int, body: EnquiryIn, user: User = Depends(edit), db: Session = Depends(get_db)):
    e = db.get(Enquiry, eid)
    if not e:
        raise HTTPException(404, "Not found")
    before = {"status": e.status, "topic": e.topic, "deadline": iso(e.deadline) if e.deadline else None}
    _enq_fill(e, body, user, db)
    audit.log(db, user, "enquiry.update", "enquiry", e.id, before, {"status": e.status, "topic": e.topic, "deadline": iso(e.deadline) if e.deadline else None})
    return _enq(e, now())


@router.delete("/enquiries/{eid}", status_code=204)
def enquiry_delete(eid: int, user: User = Depends(edit), db: Session = Depends(get_db)):
    e = db.get(Enquiry, eid)
    if not e:
        raise HTTPException(404, "Not found")
    audit.log(db, user, "enquiry.delete", "enquiry", e.id, {"topic": e.topic, "outlet": e.outlet, "status": e.status}, None)
    db.delete(e)


# ---------------- from a saved e-mail, and a draft reply ----------------
FREE_MAIL = ("gmail.", "yahoo.", "hotmail.", "outlook.", "live.", "icloud.", "cytanet.", "primehome.", "proton", "msn.", "aol.")
MAX_MAIL = 25 * 1024 * 1024


class DraftIn(BaseModel):
    topic: str = Field(min_length=2, max_length=200)
    question: str = Field(min_length=3, max_length=6000)


def _subject(s: str) -> str:
    """The subject without the RE: and FW: that mail programs pile up in front."""
    import re
    return re.sub(r"^(\s*(re|fw|fwd|απ|πρθ|σχετ)\s*:\s*)+", "", s, flags=re.I).strip()


def _newest(body: str) -> str:
    """The message itself, without the older messages a reply carries below it."""
    import re
    m = re.search(r"^\s*(-{3,}\s*(original message|αρχικό μήνυμα)\s*-{3,}|(from|από|απο)\s*:.*\n\s*(sent|date|στάλθηκε|ημερομηνία|εστάλη)\s*:)", body, flags=re.I | re.M)
    top = body[:m.start()].strip() if m else ""
    return top if len(top) >= 20 else body


def _ask(body: str) -> str:
    """The first line that is a question, for the one-line question of the questions and answers sheet."""
    import re
    for line in body.splitlines():
        line = re.sub(r"^\s*(\d+[.)]|[-•*])\s*", "", line).strip()
        if len(line) >= 8 and line[-1] in ";?\u037e":
            return line[:1000]
    return ""


@router.post("/spokes/mail")
async def from_mail(file: UploadFile = File(...), user: User = Depends(edit), db: Session = Depends(get_db)):
    """Reads a saved e-mail (.msg from classic Outlook, or .eml), a Word document (.docx) or a PDF with a text layer, and returns the fields for a new enquiry or question.
    Nothing is stored: the person checks the form and saves. Attachments are not read."""
    data = await file.read(MAX_MAIL + 1)
    if len(data) > MAX_MAIL:
        raise HTTPException(413, "The e-mail is larger than 25 MB")
    try:
        m = mailfile.parse(data, file.filename or "")
    except mailfile.NotMail as e:
        raise HTTPException(422, str(e) if str(e) in ("NO_TEXT", "OLD_DOC", "LOCKED", "NO_PDF_READER") else "NOT_MAIL")
    body = _newest(m["body"]) if m["kind"] == "mail" else m["body"]
    addr = m["from_email"]
    domain = addr.split("@", 1)[1].lower() if "@" in addr else ""
    audit.log(db, user, "spokes.mail", "spokes", None, None, {"bytes": len(data), "chars": len(body)})   # no names, no text
    return {"journalist": m["from_name"][:200], "contact": addr[:200], "outlet": "" if not domain or domain.startswith(FREE_MAIL) else domain[:200],
            "topic": (_subject(m["subject"]) or m["subject"])[:200], "question": body[:4000], "cut": len(body) > 4000, "ask": _ask(body),
            "received_at": iso(m["date"]) if m["date"] else None, "kind": m["kind"]}


def _related(db: Session, topic: str, question: str) -> tuple[list[QaItem], list[Statement]]:
    """Agreed answers and earlier statements on the same subject, closest first. Starter answers with gaps are left out."""
    words = {w for w in inbox.fold(topic + " " + question).split() if len(w) > 3}
    tp = inbox.fold(topic)

    def near(*texts: str) -> int:
        hay = inbox.fold(" ".join(texts))
        return (5 if tp and (tp in hay or inbox.fold(texts[0]) in tp) else 0) + sum(1 for w in words if w in hay)

    qa = sorted(((near(r.topic, r.question), r) for r in db.scalars(select(QaItem).where(QaItem.template.is_(False))) if not expired(r)), key=lambda x: (-x[0], not x[1].holding))
    sts = sorted(((near(s.topic, s.text), s) for s in db.scalars(select(Statement).order_by(Statement.said_on.desc()).limit(300))), key=lambda x: -x[0])
    return [r for n, r in qa if n >= 2][:8], [s for n, s in sts if n >= 2][:5]


def _facts(db: Session, topic: str, question: str) -> tuple[str, int, int, str]:
    """What has been agreed or said on this subject: the material a draft reply may use."""
    qa, sts = _related(db, topic, question)
    parts = ["AGREED ANSWERS (questions and answers sheet; a HOLDING LINE is what may be said until the full answer is ready):"]
    parts += [f"- Θέμα: {r.topic}{' (HOLDING LINE)' if r.holding else ''}\n  Ερώτηση: {r.question}\n  Απάντηση: {r.answer}" for r in qa] or ["- none"]
    parts += ["", "EARLIER STATEMENTS of the organisation:"] + ([f"- {s.said_on.strftime('%d/%m/%Y')}, {s.topic}: {s.text[:1200]}" for s in sts] or ["- none"])
    return "\n".join(parts), len(qa), len(sts), (qa[0].answer if qa else "")


@router.get("/enquiries/{eid}/related")
def enquiry_related(eid: int, user: User = Depends(edit), db: Session = Depends(get_db)):
    """What the desk already holds on the subject of an enquiry, to read beside it and copy from."""
    e = db.get(Enquiry, eid)
    if not e:
        raise HTTPException(404, "Not found")
    qa, sts = _related(db, e.topic, e.question)
    return {"qa": [{"id": r.id, "topic": r.topic, "question": r.question, "answer": r.answer, "holding": bool(r.holding), "approved_by": r.approved_by or "", "valid_until": r.valid_until.isoformat() if r.valid_until else None} for r in qa[:4]],
            "statements": [{"id": x.id, "said_on": x.said_on.isoformat(), "topic": x.topic, "outlet": x.outlet, "text": x.text[:1500]} for x in sts[:3]]}


@router.post("/spokes/draft")
def draft_reply(body: DraftIn, user: User = Depends(edit), db: Session = Depends(get_db)):
    """A draft reply to a journalist, built only on the agreed answers and earlier statements on the subject.
    The journalist's name and contact details are never sent to the assistant, only the subject and the question."""
    facts, n_qa, n_st, best = _facts(db, body.topic, body.question)
    prompt = f"SUBJECT: {body.topic.strip()}\n\nTHE JOURNALIST'S QUESTION:\n{body.question.strip()}\n\n{facts}\n\nWrite the draft reply now."
    try:
        out = ai.run("press_reply", prompt, brand=library.brand_rules(db), facts=best)
    except Exception:
        raise HTTPException(502, "The writing assistant is not available right now")
    audit.log(db, user, "ai.press_reply", "assistant", None, None, {"chars": len(body.question), "stub": out["stub"], "qa": n_qa, "statements": n_st})
    return {"text": out["text"], "stub": out["stub"], "qa": n_qa, "statements": n_st}


@router.get("/spokes/topic")
def topic_view(q: str, days: int = 30, user: User = Depends(view), db: Session = Depends(get_db)):
    """Everything held on one subject, on one screen: what is being said, what was asked, what was said and what is agreed.
    For the day a subject runs hot. Nothing is stored; it is a search across the four lists."""
    needle = inbox.fold(q.strip())
    if len(needle) < 2 or days not in (7, 30, 90):
        raise HTTPException(422, "Write at least two letters; days: 7, 30 or 90")
    can = bool(auth.grant(user, "spokes.edit"))
    at = now()
    since = at - timedelta(days=days)
    items = [r for r in db.scalars(select(InboxItem).where(InboxItem.received_at >= since).order_by(InboxItem.received_at.desc()).limit(3000)) if needle in inbox.fold(r.text or "") and not (r.status == "closed" and r.kind != "comment")]
    tone = {k: sum(1 for r in items if (r.tone or "") == k) for k in ("neg", "neu", "pos", "")}
    enq = [e for e in db.scalars(select(Enquiry).where((Enquiry.status == "open") | (Enquiry.received_at >= since)).order_by(Enquiry.received_at.desc()).limit(1000))
           if needle in inbox.fold(e.topic + " " + e.question)] if can else []
    sts = [s for s in db.scalars(select(Statement).order_by(Statement.said_on.desc()).limit(1000)) if needle in inbox.fold(s.topic + " " + s.text)]
    qa = [r for r in db.scalars(select(QaItem).order_by(QaItem.holding.desc(), QaItem.id)) if not r.template and not expired(r) and needle in inbox.fold(r.topic + " " + r.question + " " + r.answer)]
    return {"q": q.strip(), "days": days, "can_edit": can, "tone": tone, "total": len(items),
            "items": [{"id": r.id, "kind": r.kind, "tone": r.tone or "", "text": r.text[:400], "author": r.author, "url": r.url, "received_at": iso(r.received_at)} for r in items[:50]],
            "enquiries": [{"id": e.id, "topic": e.topic, "outlet": e.outlet, "status": e.status, "deadline": iso(e.deadline) if e.deadline else None,
                           "owner": e.owner.name if e.owner else "", "overdue": bool(e.status == "open" and e.deadline and e.deadline < at)} for e in enq[:30]],
            "statements": [{"id": x.id, "said_on": x.said_on.isoformat(), "topic": x.topic, "outlet": x.outlet, "speaker": x.speaker, "text": x.text[:1500]} for x in sts[:15]],
            "qa": [_qa(r) for r in qa[:15]], "topics": inbox.topics()}
