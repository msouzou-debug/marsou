"""The spokesperson's screen: the media picture, prepared questions and answers, journalists' enquiries."""
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import ai, audit, auth, faq, inbox, mailfile, spokes
from . import library
from ..common import iso
from ..config import settings
from ..db import get_db, now
from ..models import Enquiry, QaItem, Statement, User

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


def _qa(r: QaItem) -> dict:
    return {"id": r.id, "topic": r.topic, "question": r.question, "answer": r.answer, "template": bool(r.template), "updated_by": r.updated_by, "updated_at": iso(r.updated_at)}


@router.get("/qa")
def qa_list(q: str = "", user: User = Depends(view), db: Session = Depends(get_db)):
    rows = db.scalars(select(QaItem).order_by(QaItem.topic, QaItem.id)).all()
    if q.strip():
        needle = inbox.fold(q.strip())
        rows = [r for r in rows if needle in inbox.fold(" ".join((r.topic, r.question, r.answer)))]
    return {"items": [_qa(r) for r in rows], "templates": sum(1 for r in rows if r.template), "can_edit": bool(auth.grant(user, "spokes.edit")), "topics": sorted({r.topic for r in rows} | set(inbox.topics()))}


@router.post("/qa", status_code=201)
def qa_add(body: QaIn, user: User = Depends(edit), db: Session = Depends(get_db)):
    r = QaItem(topic=body.topic.strip(), question=body.question.strip(), answer=body.answer.strip(), updated_by=user.email, template=faq.GAP in body.answer)
    db.add(r)
    db.flush()
    audit.log(db, user, "qa.create", "qa", r.id, None, body.model_dump())
    return _qa(r)


@router.put("/qa/{qid}")
def qa_edit(qid: int, body: QaIn, user: User = Depends(edit), db: Session = Depends(get_db)):
    r = db.get(QaItem, qid)
    if not r:
        raise HTTPException(404, "Not found")
    before = _qa(r)
    r.topic, r.question, r.answer, r.updated_by, r.updated_at = body.topic.strip(), body.question.strip(), body.answer.strip(), user.email, now()
    r.template = faq.GAP in r.answer   # saved by a person with no gap left: from now on it is the agreed answer
    audit.log(db, user, "qa.update", "qa", r.id, before, body.model_dump())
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


def _enq(e: Enquiry, at: datetime) -> dict:
    return {"id": e.id, "received_at": iso(e.received_at), "journalist": e.journalist, "outlet": e.outlet, "contact": e.contact, "topic": e.topic,
            "question": e.question, "tone": e.tone or "", "tone_by": e.tone_by or "", "deadline": iso(e.deadline) if e.deadline else None, "status": e.status, "answer": e.answer, "draft": e.draft or "",
            "closed_at": iso(e.closed_at) if e.closed_at else None, "closed_by": e.closed_by, "created_by": e.created_by,
            "overdue": bool(e.status == "open" and e.deadline and e.deadline < at)}


def set_tone(r, tone: Optional[str], text_changed: bool):
    """A tone picked by a person stays. Clearing it, or changing the text of a record the assistant rated, sends it to be rated again."""
    if tone is not None and tone != (r.tone or ""):
        r.tone, r.tone_by = tone, "user" if tone else ""
    elif text_changed and r.tone_by in ("ai", "tried"):
        r.tone, r.tone_by = "", ""


def _enq_fill(e: Enquiry, body: EnquiryIn, user: User):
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
def enquiries(status: str = "open", q: str = "", tone: str = "", user: User = Depends(edit), db: Session = Depends(get_db)):
    """Journalists' names and contact details are here, so only those who work the desk see the log."""
    sel = select(Enquiry)
    if status in ("open", "answered", "declined"):
        sel = sel.where(Enquiry.status == status)
    if tone in ("pos", "neu", "neg", "none"):
        sel = sel.where(Enquiry.tone == ("" if tone == "none" else tone))
    rows = db.scalars(sel.order_by(Enquiry.received_at.desc()).limit(500)).all()
    if status == "open":
        rows.sort(key=lambda e: (e.deadline is None, e.deadline or e.received_at))
    if q.strip():
        needle = inbox.fold(q.strip())
        rows = [r for r in rows if needle in inbox.fold(" ".join((r.topic, r.question, r.outlet, r.journalist, r.answer)))]
    at = now()
    c = spokes.enquiry_counts(db, at, at, at)
    return {"items": [_enq(e, at) for e in rows], "open": c["open"], "overdue": c["overdue"], "due_24h": c["due_24h"]}


@router.post("/enquiries", status_code=201)
def enquiry_add(body: EnquiryIn, user: User = Depends(edit), db: Session = Depends(get_db)):
    got = body.received_at if body.received_at and body.received_at.tzinfo and body.received_at <= now() else None
    e = Enquiry(created_by=user.email, received_at=got or now())
    _enq_fill(e, body, user)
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
    _enq_fill(e, body, user)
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

    qa = sorted(((near(r.topic, r.question), r) for r in db.scalars(select(QaItem).where(QaItem.template.is_(False)))), key=lambda x: -x[0])
    sts = sorted(((near(s.topic, s.text), s) for s in db.scalars(select(Statement).order_by(Statement.said_on.desc()).limit(300))), key=lambda x: -x[0])
    return [r for n, r in qa if n >= 2][:8], [s for n, s in sts if n >= 2][:5]


def _facts(db: Session, topic: str, question: str) -> tuple[str, int, int, str]:
    """What has been agreed or said on this subject: the material a draft reply may use."""
    qa, sts = _related(db, topic, question)
    parts = ["AGREED ANSWERS (questions and answers sheet):"] + ([f"- Θέμα: {r.topic}\n  Ερώτηση: {r.question}\n  Απάντηση: {r.answer}" for r in qa] or ["- none"])
    parts += ["", "EARLIER STATEMENTS of the organisation:"] + ([f"- {s.said_on.strftime('%d/%m/%Y')}, {s.topic}: {s.text[:1200]}" for s in sts] or ["- none"])
    return "\n".join(parts), len(qa), len(sts), (qa[0].answer if qa else "")


@router.get("/enquiries/{eid}/related")
def enquiry_related(eid: int, user: User = Depends(edit), db: Session = Depends(get_db)):
    """What the desk already holds on the subject of an enquiry, to read beside it and copy from."""
    e = db.get(Enquiry, eid)
    if not e:
        raise HTTPException(404, "Not found")
    qa, sts = _related(db, e.topic, e.question)
    return {"qa": [{"id": r.id, "topic": r.topic, "question": r.question, "answer": r.answer} for r in qa[:4]],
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
