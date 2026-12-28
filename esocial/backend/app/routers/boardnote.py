"""The weekly note to the Board: list, draft, correct, take out as Word, PDF or an Outlook draft."""
from datetime import date, timedelta
from email.message import EmailMessage
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, auth, boardnote, mailer
from ..common import iso, today
from ..config import settings
from ..db import get_db, now
from ..models import BoardNote, User

router = APIRouter(prefix="/api", tags=["board-notes"])
view, edit = auth.require("spokes.view"), auth.require("spokes.edit")
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _out(n: BoardNote, full: bool = False) -> dict:
    d = {"id": n.id, "week_start": n.week_start.isoformat(), "week_end": n.week_end.isoformat(), "status": n.status, "count": len(n.items or []),
         "made_by": n.made_by, "edited": n.edited, "mailed_at": iso(n.mailed_at), "updated_by": n.updated_by, "updated_at": iso(n.updated_at)}
    if full:
        d.update(items=n.items or [], title=boardnote.title(n), cats=boardnote.CATS)
    return d


def _get(db: Session, nid: int) -> BoardNote:
    n = db.get(BoardNote, nid)
    if not n:
        raise HTTPException(404, "Note not found")
    boardnote.fill(db, n)   # outlet and publication time come from the press item, also on notes drafted before v1.48
    db.commit()
    return n


@router.get("/board-notes")
def list_notes(user: User = Depends(view), db: Session = Depends(get_db)):
    rows = db.scalars(select(BoardNote).order_by(BoardNote.week_end.desc()).limit(60)).all()
    return {"notes": [_out(n) for n in rows], "can_edit": bool(auth.grant(user, "spokes.edit")), "cats": boardnote.CATS, "assistant": bool(settings.gateway_url),
            "auto": settings.board_note, "day": settings.board_note_day, "hour": settings.board_note_hour, "mail": bool(settings.spokesperson_email), "today": today().isoformat()}


class MakeIn(BaseModel):
    end: Optional[date] = None
    replace: bool = False


@router.post("/board-notes")
def make(body: MakeIn, user: User = Depends(edit), db: Session = Depends(get_db)):
    """Drafts the note for the seven days that end on `end` (today when left out)."""
    end = body.end or today()
    if end > today() or end < today() - timedelta(days=400):
        raise HTTPException(422, {"code": "BAD_DATE"})
    there = db.scalar(select(BoardNote).where(BoardNote.week_end == end))
    if there and not body.replace:
        raise HTTPException(409, {"code": "EXISTS", "id": there.id, "edited": there.edited})
    n = boardnote.generate(db, end, user.name, replace=True)
    audit.log(db, user, "boardnote.draft", "board_note", n.id, None, {"week_end": end.isoformat(), "items": len(n.items), "by": n.made_by, "why": (boardnote.why or [""])[0][:200], "replaced": bool(there)})
    db.commit()
    return {**_out(n, True), "why": boardnote.why[0] if boardnote.why else ""}


@router.get("/board-notes/{nid}")
def get_note(nid: int, user: User = Depends(view), db: Session = Depends(get_db)):
    return _out(_get(db, nid), True)


class ItemIn(BaseModel):
    cat: int = Field(ge=1, le=5)
    title: str = Field(max_length=300)
    text: str = Field("", max_length=3000)
    url: str = Field("", max_length=800, pattern=r"^(https?://\S+)?$")
    outlet: str = Field("", max_length=200)
    at: str = Field("", max_length=40)
    next: str = Field("", max_length=600)
    when: str = Field("", max_length=300)
    src: list[int] = Field(default_factory=list, max_length=10)


class NoteIn(BaseModel):
    items: list[ItemIn] = Field(max_length=boardnote.MAX_ITEMS)
    status: str = Field("draft", pattern="^(draft|final)$")


@router.put("/board-notes/{nid}")
def save(nid: int, body: NoteIn, user: User = Depends(edit), db: Session = Depends(get_db)):
    n = _get(db, nid)
    before = {"items": len(n.items or []), "status": n.status}
    n.items = [i.model_dump() for i in body.items if i.title.strip() or i.text.strip()]
    boardnote.fill(db, n)
    n.status, n.edited, n.updated_by, n.updated_at = body.status, True, user.name, now()
    audit.log(db, user, "boardnote.edit", "board_note", n.id, before, {"items": len(n.items), "status": n.status})
    db.commit()
    return _out(n, True)


@router.delete("/board-notes/{nid}", status_code=204)
def delete(nid: int, user: User = Depends(edit), db: Session = Depends(get_db)):
    n = _get(db, nid)
    audit.log(db, user, "boardnote.delete", "board_note", n.id, {"week_end": n.week_end.isoformat(), "items": len(n.items or [])}, None)
    db.delete(n)
    db.commit()


def _file(name: str, data: bytes, mime: str) -> Response:
    return Response(data, media_type=mime, headers={"Content-Disposition": f"attachment; filename=\"simeioma.{name.rsplit('.', 1)[1]}\"; filename*=UTF-8''{quote(name)}"})


@router.get("/board-notes/{nid}/file.docx")
def as_word(nid: int, user: User = Depends(view), db: Session = Depends(get_db)):
    n = _get(db, nid)
    return _file(boardnote.file_name(n, "docx"), boardnote.docx(n), DOCX)


@router.get("/board-notes/{nid}/file.pdf")
def as_pdf(nid: int, user: User = Depends(view), db: Session = Depends(get_db)):
    n = _get(db, nid)
    return _file(boardnote.file_name(n, "pdf"), boardnote.pdf(n), "application/pdf")


@router.get("/board-notes/{nid}/draft.eml")
def as_mail(nid: int, user: User = Depends(view), db: Session = Depends(get_db)):
    """An unsent Outlook message with the note attached in Word. The spokesperson adds the recipients and sends it."""
    n = _get(db, nid)
    msg = EmailMessage()
    msg["Subject"] = f"{n.week_end.strftime('%d.%m.%Y')} Ενημερωτικό εβδομαδιαίο σημείωμα αναφορικά με τα σημαντικότερα ζητήματα που απασχόλησαν τον Οργανισμό"
    msg["X-Unsent"] = "1"
    msg.set_content("Καλημέρα σας,\n\nΕπισυνάπτεται το ενημερωτικό σημείωμα για τα σημαντικότερα ζητήματα που απασχόλησαν τον Οργανισμό κατά την εβδομάδα "
                    f"{boardnote.dmy(n.week_start)} – {boardnote.dmy(n.week_end)}.\n\nΜε εκτίμηση,\n", charset="utf-8")
    msg.add_attachment(boardnote.docx(n), maintype="application", subtype="vnd.openxmlformats-officedocument.wordprocessingml.document", filename=boardnote.file_name(n, "docx"))
    return Response(mailer.draft_bytes(msg), media_type="message/rfc822", headers={"Content-Disposition": f'attachment; filename="simeioma-{n.week_end.isoformat()}.eml"'})


@router.get("/board-notes/{nid}/candidates")
def more(nid: int, user: User = Depends(view), db: Session = Depends(get_db)):
    """The week's press items that are not in the note yet, to add by hand."""
    n = _get(db, nid)
    used = {s for i in n.items or [] for s in i.get("src", [])}
    out = []
    for it in boardnote.candidates(db, n.week_start, n.week_end, closed=True):
        if it.id not in used:
            head, where = boardnote.outlet(it)
            out.append({"id": it.id, "title": head, "outlet": where, "url": it.url, "tone": it.tone, "at": iso(it.received_at), "closed": it.status == "closed",
                        "draft": boardnote.by_rules([it])[0]})
    return out
