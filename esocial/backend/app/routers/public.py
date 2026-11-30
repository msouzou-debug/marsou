"""External approval: one post, opened from a secure link with a one-time code (brief 4.3).

No eSocial account. The reviewer sees the post text, accounts, date and attachments only:
no internal comments, no history, no other posts.
"""
import hashlib
import hmac
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, mailer
from ..common import iso, post_assets
from ..config import settings
from ..db import get_db, now
from ..models import Approval, ExternalReview, Post
from ..storage import store

router = APIRouter(prefix="/api/public/review", tags=["public"])
_signer = URLSafeTimedSerializer(settings.secret_key, salt="external-review")
SESSION_SECONDS, OTP_MINUTES, MAX_ATTEMPTS = 1800, 10, 5


def _h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _review(db: Session, token: str) -> ExternalReview:
    r = db.scalar(select(ExternalReview).where(ExternalReview.token_hash == _h(token)))
    if not r or r.expires_at < now():
        raise HTTPException(404, "This link is not valid or has expired")
    return r


def _session(db: Session, token: str, session: str | None) -> ExternalReview:
    r = _review(db, token)
    try:
        if not session or _signer.loads(session, max_age=SESSION_SECONDS) != r.id:
            raise BadSignature("")
    except BadSignature:
        raise HTTPException(401, "Enter the one-time code")
    return r


@router.post("/{token}/code")
def send_code(token: str, db: Session = Depends(get_db)):
    r = _review(db, token)
    if r.decision:
        raise HTTPException(409, "You have already answered")
    if r.otp_expires and r.otp_expires - timedelta(minutes=OTP_MINUTES) > now() - timedelta(seconds=60):
        raise HTTPException(429, "A code was just sent. Wait a minute before asking again")
    code = f"{secrets.randbelow(1_000_000):06d}"
    r.otp_hash, r.otp_expires, r.otp_attempts = _h(code + r.token_hash), now() + timedelta(minutes=OTP_MINUTES), 0
    mailer.send(db, r.email, "ΟΚΥπΥ eSocial: κωδικός μίας χρήσης / one-time code",
                f"Κωδικός / Code: {code}\nΙσχύει για {OTP_MINUTES} λεπτά. Valid for {OTP_MINUTES} minutes.")
    masked = r.email[0] + "•••@" + r.email.split("@")[1]
    return {"sent_to": masked}


class Code(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


@router.post("/{token}/verify")
def verify(token: str, body: Code, db: Session = Depends(get_db)):
    r = _review(db, token)
    if not r.otp_hash or not r.otp_expires or r.otp_expires < now():
        raise HTTPException(401, "Ask for a new code")
    if r.otp_attempts >= MAX_ATTEMPTS:
        raise HTTPException(429, "Too many wrong codes. Ask for a new code")
    if not hmac.compare_digest(r.otp_hash, _h(body.code + r.token_hash)):
        r.otp_attempts += 1
        db.commit()
        raise HTTPException(401, "Wrong code")
    r.otp_hash = None  # one use only
    audit.log(db, None, "external.open", "post", r.post_id, None, {"email": r.email}, actor=f"{r.role} ({r.email})")
    return {"session": _signer.dumps(r.id)}


def _view(db: Session, r: ExternalReview) -> dict:
    post = db.get(Post, r.post_id)
    return {
        "post_id": post.id, "role": r.role, "text_el": post.text_el, "text_en": post.text_en,
        "scheduled_at": iso(post.scheduled_at), "accounts": [{"network": a.network, "name_el": a.name_el, "name_en": a.name_en} for a in post.accounts],
        "assets": [{"id": a.id, "name_el": a.name_el, "name_en": a.name_en, "kind": a.kind, "alt_el": a.alt_el,
                    "alt_en": a.alt_en, "filename": a.filename} for a in post_assets(db, post)],
        "decision": r.decision, "stale": post.version != r.version or post.status != "review",
        "expires_at": iso(r.expires_at),
    }


@router.get("/{token}")
def view(token: str, x_review_session: str | None = Header(None), db: Session = Depends(get_db)):
    return _view(db, _session(db, token, x_review_session))


@router.get("/{token}/asset/{asset_id}")
def asset(token: str, asset_id: int, s: str = "", db: Session = Depends(get_db)):
    r = _session(db, token, s)
    a = next((a for a in post_assets(db, db.get(Post, r.post_id)) if a.id == asset_id), None)
    if not a or a.deleted_at:
        raise HTTPException(404)
    return StreamingResponse(store().stream(a.rendition_key or a.storage_key), media_type=(a.rendition_mime if a.rendition_key else a.mime),
                             headers={"Content-Disposition": "inline", "X-Content-Type-Options": "nosniff"})


class ExtDecision(BaseModel):
    decision: str = Field(pattern="^(approve|changes)$")
    comment: str = Field("", max_length=4000)


@router.post("/{token}/decision")
def decision(token: str, body: ExtDecision, x_review_session: str | None = Header(None), db: Session = Depends(get_db)):
    r = _session(db, token, x_review_session)
    post = db.get(Post, r.post_id)
    if r.decision:
        raise HTTPException(409, "You have already answered")
    if post.version != r.version or post.status != "review":
        raise HTTPException(409, "The post has changed since this link was sent. Ask for a new link")
    if body.decision == "changes" and not body.comment.strip():
        raise HTTPException(422, "Say what needs to change")
    actor = f"{r.role} ({r.email})"
    r.decision, r.comment, r.decided_at = body.decision, body.comment, now()
    if body.decision == "approve":
        db.add(Approval(post_id=post.id, version=post.version, stage=2, action="extok", actor=actor, comment=body.comment))
        db.flush()
        # the external answer is a second signature. An SHSO approver must also have approved.
        internal = db.scalar(select(Approval.id).where(Approval.post_id == post.id, Approval.version == post.version, Approval.action == "approve"))
        if internal:
            post.status = "approved"
    else:
        db.add(Approval(post_id=post.id, version=post.version, stage=2, action="extchanges", actor=actor, comment=body.comment))
        post.status = "changes"
    audit.log(db, None, "external." + body.decision, "post", post.id, None, {"comment": body.comment, "status": post.status}, actor=actor)
    mailer.send(db, post.owner.email, f"eSocial: εξωτερική απάντηση για την ανάρτηση #{post.id} / external answer, post #{post.id}",
                f"{actor}: {body.decision}\n{body.comment}\n\n{settings.public_url}/#/compose/{post.id}")
    return _view(db, r)
