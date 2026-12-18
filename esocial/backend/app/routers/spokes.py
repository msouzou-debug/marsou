"""The spokesperson's screen: the media picture, prepared questions and answers, journalists' enquiries."""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, auth, inbox, spokes
from ..common import iso
from ..config import settings
from ..db import get_db, now
from ..models import Enquiry, QaItem, User

router = APIRouter(prefix="/api", tags=["spokes"])
view, edit = auth.require("spokes.view"), auth.require("spokes.edit")


@router.get("/spokes/summary")
def summary(days: int = 1, user: User = Depends(view), db: Session = Depends(get_db)):
    if days not in (1, 7, 30):
        raise HTTPException(422, "days: 1, 7 or 30")
    s = spokes.summary(db, days)
    can = bool(auth.grant(user, "spokes.edit"))
    return {"days": days, "from": iso(s["from"]), "to": iso(s["to"]), "now": s["now"], "before": s["before"],
            "negative": [{"id": r.id, "kind": r.kind, "text": r.text[:400], "author": r.author, "url": r.url, "received_at": iso(r.received_at)} for r in s["negative"]],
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
    return {"id": r.id, "topic": r.topic, "question": r.question, "answer": r.answer, "updated_by": r.updated_by, "updated_at": iso(r.updated_at)}


@router.get("/qa")
def qa_list(q: str = "", user: User = Depends(view), db: Session = Depends(get_db)):
    rows = db.scalars(select(QaItem).order_by(QaItem.topic, QaItem.id)).all()
    if q.strip():
        needle = inbox.fold(q.strip())
        rows = [r for r in rows if needle in inbox.fold(" ".join((r.topic, r.question, r.answer)))]
    return {"items": [_qa(r) for r in rows], "can_edit": bool(auth.grant(user, "spokes.edit")), "topics": sorted({r.topic for r in rows} | set(inbox.topics()))}


@router.post("/qa", status_code=201)
def qa_add(body: QaIn, user: User = Depends(edit), db: Session = Depends(get_db)):
    r = QaItem(topic=body.topic.strip(), question=body.question.strip(), answer=body.answer.strip(), updated_by=user.email)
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


def _enq(e: Enquiry, at: datetime) -> dict:
    return {"id": e.id, "received_at": iso(e.received_at), "journalist": e.journalist, "outlet": e.outlet, "contact": e.contact, "topic": e.topic,
            "question": e.question, "deadline": iso(e.deadline) if e.deadline else None, "status": e.status, "answer": e.answer,
            "closed_at": iso(e.closed_at) if e.closed_at else None, "closed_by": e.closed_by, "created_by": e.created_by,
            "overdue": bool(e.status == "open" and e.deadline and e.deadline < at)}


def _enq_fill(e: Enquiry, body: EnquiryIn, user: User):
    if body.status not in ("open", "answered", "declined"):
        raise HTTPException(422, "Unknown status")
    if body.status == "answered" and len(body.answer.strip()) < 3:
        raise HTTPException(422, "Write what was answered")
    if body.deadline and body.deadline.tzinfo is None:
        raise HTTPException(422, "The deadline needs a time zone")
    was = e.status
    for k in ("journalist", "outlet", "contact", "topic", "question", "answer"):
        setattr(e, k, getattr(body, k).strip())
    e.deadline, e.status = body.deadline, body.status
    if body.status != "open" and was in (None, "open"):
        e.closed_at, e.closed_by = now(), user.email
    elif body.status == "open":
        e.closed_at, e.closed_by = None, ""


@router.get("/enquiries")
def enquiries(status: str = "open", q: str = "", user: User = Depends(edit), db: Session = Depends(get_db)):
    """Journalists' names and contact details are here, so only those who work the desk see the log."""
    sel = select(Enquiry)
    if status in ("open", "answered", "declined"):
        sel = sel.where(Enquiry.status == status)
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
    e = Enquiry(created_by=user.email, received_at=now())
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
