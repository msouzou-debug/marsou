"""Posts, calendar and the approval workflow (brief 4.1 to 4.3)."""
import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import archive, audit, auth, mailer, rules
from ..common import asset_out, iso, post_assets, post_blockers, post_out, post_units, today
from ..config import settings
from ..db import get_db, now
from ..models import (Account, Approval, ArchiveOutbox, Asset, Campaign, ExternalReview, Post, PostAsset, PostComment,
                      PostVersion, User, UserRole)

router = APIRouter(prefix="/api/posts", tags=["posts"])


class PostIn(BaseModel):
    text_el: Optional[str] = None
    text_en: Optional[str] = None
    accounts: Optional[list[int]] = None
    asset_ids: Optional[list[int]] = None
    formats: Optional[dict[str, str]] = None
    checks: Optional[dict[str, bool]] = None
    sensitive: Optional[bool] = None
    scheduled_at: Optional[datetime] = None
    campaign_id: Optional[int] = None


def _load(db: Session, post_id: int, user: User, perm: str = "post.view") -> Post:
    post = db.get(Post, post_id)
    if not post or not auth.grant(user, perm).allows(post_units(post), post.owner_id == user.id):
        raise HTTPException(404, "Post not found")  # 404, not 403: other hospitals' posts stay invisible
    return post


def _snapshot(db: Session, post: Post) -> dict:
    return {"text_el": post.text_el, "text_en": post.text_en, "accounts": [a.id for a in post.accounts],
            "asset_ids": [l.asset_id for l in post.asset_links], "formats": post.formats, "sensitive": post.sensitive,
            "scheduled_at": iso(post.scheduled_at), "campaign_id": post.campaign_id}


def _step(db: Session, post: Post, action: str, user: User | None, comment: str = "", actor: str | None = None, stage: int = 1):
    db.add(Approval(post_id=post.id, version=post.version, stage=stage, action=action,
                    user_id=user.id if user else None, actor=actor or user.name, comment=comment))


def _apply(db: Session, post: Post, body: PostIn, user: User) -> tuple[bool, dict]:
    """Copy the sent fields onto the post. Returns (changed, snapshot before)."""
    before = _snapshot(db, post)
    sent = body.model_fields_set
    for f in ("text_el", "text_en", "formats", "sensitive", "scheduled_at"):
        if f in sent and getattr(body, f) is not None:
            setattr(post, f, getattr(body, f))
    if "checks" in sent and body.checks is not None:
        post.checks = body.checks
    if "campaign_id" in sent:
        if body.campaign_id and not db.get(Campaign, body.campaign_id):
            raise HTTPException(422, "Unknown campaign")
        post.campaign_id = body.campaign_id
    edit = auth.grant(user, "post.edit")
    if "accounts" in sent and body.accounts is not None:
        accs = db.scalars(select(Account).where(Account.id.in_(body.accounts))).all()
        if len(accs) != len(set(body.accounts)):
            raise HTTPException(422, "Unknown account")
        if any(not a.active for a in accs if a not in post.accounts):
            raise HTTPException(422, "This account is switched off")
        if not edit.full and any(a.unit_key not in edit.units for a in accs):
            raise HTTPException(403, "You can only post to your own hospital's accounts")
        post.accounts = sorted(accs, key=lambda a: a.id)
    if "asset_ids" in sent and body.asset_ids is not None:
        ids = list(dict.fromkeys(body.asset_ids))
        found = {a.id: a for a in db.scalars(select(Asset).where(Asset.id.in_(ids), Asset.deleted_at.is_(None)))}
        lib = auth.grant(user, "lib.view")
        for i in ids:
            a = found.get(i)
            if not a or not (lib.full or a.unit_key in lib.units | {"central"}):
                raise HTTPException(422, "Unknown file")
        post.asset_links = [PostAsset(asset_id=i, position=n) for n, i in enumerate(ids)]
    db.flush()
    return _snapshot(db, post) != before, before


@router.get("")
def list_posts(start: Optional[datetime] = None, end: Optional[datetime] = None, status: Optional[str] = None,
               network: Optional[str] = None, campaign_id: Optional[int] = None, mine: bool = False,
               unit: Optional[str] = None, owner_id: Optional[int] = None, account_id: Optional[int] = None,
               user: User = Depends(auth.require("post.view")), db: Session = Depends(get_db)):
    q = select(Post).order_by(Post.scheduled_at.is_(None), Post.scheduled_at, Post.id)
    if start:
        q = q.where(Post.scheduled_at >= start)
    if end:
        q = q.where(Post.scheduled_at < end)
    if status:
        q = q.where(Post.status == status)
    if campaign_id:
        q = q.where(Post.campaign_id == campaign_id)
    if mine:
        q = q.where(Post.owner_id == user.id)
    if owner_id:
        q = q.where(Post.owner_id == owner_id)
    g = auth.grant(user, "post.view")
    out = []
    for p in db.scalars(q).unique():
        if not (g.full or post_units(p) & g.units):
            continue
        if network and network not in {a.network for a in p.accounts}:
            continue
        if unit and unit not in post_units(p):
            continue
        if account_id and account_id not in [a.id for a in p.accounts]:
            continue
        out.append(post_out(db, p, user))
    return out


@router.post("/blockers")
def blockers(body: PostIn, user: User = Depends(auth.require("post.edit")), db: Session = Depends(get_db)):
    """Live check while the editor types. Same function the submit step uses."""
    accs = db.scalars(select(Account).where(Account.id.in_(body.accounts or []))).all()
    ids = body.asset_ids or []
    by_id = {a.id: a for a in db.scalars(select(Asset).where(Asset.id.in_(ids)))}
    files = [{"name": a.name_el, "kind": a.kind, "has_people": a.has_people,
              "valid_to": a.consent.valid_to if a.consent else None, "alt": a.alt_el, "captions": a.captions}
             for a in (by_id[i] for i in ids if i in by_id)]
    return rules.blockers(body.text_el or "", [a.network for a in accs], files, body.formats or {}, body.checks or {}, today())


@router.post("", status_code=201)
def create_post(body: PostIn, user: User = Depends(auth.require("post.edit")), db: Session = Depends(get_db)):
    post = Post(owner_id=user.id, text_el="", text_en="", formats={}, checks={})
    db.add(post)
    db.flush()
    db.refresh(post)
    _apply(db, post, body, user)
    audit.log(db, user, "post.create", "post", post.id, None, _snapshot(db, post))
    return post_out(db, post, user, detail=True)


@router.get("/{post_id}")
def get_post(post_id: int, user: User = Depends(auth.require("post.view")), db: Session = Depends(get_db)):
    post = _load(db, post_id, user)
    out = post_out(db, post, user, detail=True)
    out["history"] = [{"action": a.action, "actor": a.actor, "comment": a.comment, "version": a.version,
                       "stage": a.stage, "at": iso(a.created_at)}
                      for a in db.scalars(select(Approval).where(Approval.post_id == post.id).order_by(Approval.id))]
    out["comments"] = [{"id": c.id, "user": c.user.name, "text": c.text, "at": iso(c.created_at)}
                       for c in db.scalars(select(PostComment).where(PostComment.post_id == post.id).order_by(PostComment.id))]
    prev = db.scalars(select(PostVersion).where(PostVersion.post_id == post.id, PostVersion.version < post.version)
                      .order_by(PostVersion.version.desc())).first()
    out["previous"] = prev.snapshot if prev else None  # lets the approver see what changed
    ext = db.scalars(select(ExternalReview).where(ExternalReview.post_id == post.id).order_by(ExternalReview.id.desc())).first()
    arch = db.scalars(select(ArchiveOutbox).where(ArchiveOutbox.post_id == post.id).order_by(ArchiveOutbox.id.desc())).first()
    out["archive"] = None if not arch else {"status": arch.status, "protocol_number": arch.protocol_number, "sent_at": iso(arch.sent_at)}
    out["external"] = None if not ext else {"email": ext.email, "role": ext.role, "expires_at": iso(ext.expires_at),
                                            "decision": ext.decision, "version": ext.version}
    return out


@router.put("/{post_id}")
def update_post(post_id: int, body: PostIn, user: User = Depends(auth.require("post.edit")), db: Session = Depends(get_db)):
    post = _load(db, post_id, user, "post.edit")
    if post.status == "published":
        raise HTTPException(409, "A published post can't be changed")
    old_status = post.status
    changed, before = _apply(db, post, body, user)
    if changed and old_status in ("review", "approved", "scheduled"):
        # nothing stays approved after a change: new version, back to the approver (brief 4.1, 4.3)
        post.version += 1
        after = _snapshot(db, post)
        only_date = {k for k in after if after[k] != before[k]} == {"scheduled_at"}
        if post_blockers(post, post_assets(db, post)):
            post.status = "draft"
        else:
            post.status = "review"
            post.submitted_by = user.id
            db.add(PostVersion(post_id=post.id, version=post.version, snapshot=after, created_by=user.id))
            _step(db, post, "moved" if only_date else "edited", user)
    if changed:
        audit.log(db, user, "post.update", "post", post.id, before, _snapshot(db, post))
    return post_out(db, post, user, detail=True)


@router.post("/{post_id}/submit")
def submit(post_id: int, user: User = Depends(auth.require("post.edit")), db: Session = Depends(get_db)):
    post = _load(db, post_id, user, "post.edit")
    if post.status not in ("draft", "changes"):
        raise HTTPException(409, "Only a draft can be submitted")
    if not post.scheduled_at:
        raise HTTPException(422, detail={"blockers": [{"el": "Ορίστε ημερομηνία και ώρα.", "en": "Set a date and time."}]})
    b = post_blockers(post, post_assets(db, post))
    if b:
        raise HTTPException(422, detail={"blockers": b})
    if db.scalar(select(PostVersion.id).where(PostVersion.post_id == post.id, PostVersion.version == post.version)):
        post.version += 1
    post.status, post.submitted_by = "review", user.id
    db.add(PostVersion(post_id=post.id, version=post.version, snapshot=_snapshot(db, post), created_by=user.id))
    _step(db, post, "submit", user)
    audit.log(db, user, "post.submit", "post", post.id, None, {"version": post.version})
    approvers = db.scalars(select(User).join(UserRole).where(UserRole.role == "approver", User.active, User.id != user.id)).unique()
    for a in approvers:
        mailer.send(db, a.email, f"eSocial: ανάρτηση #{post.id} για έγκριση / post #{post.id} awaiting approval",
                    f"{user.name}\n\n{post.text_el[:500]}\n\n{settings.public_url}/#/approvals")
    mailer.teams(f"eSocial: ανάρτηση #{post.id} για έγκριση ({user.name}). {settings.public_url}/#/approvals")
    return post_out(db, post, user, detail=True)


def _approved_count(db: Session, post: Post) -> int:
    rows = db.scalars(select(Approval).where(Approval.post_id == post.id, Approval.version == post.version,
                                             Approval.action.in_(("approve", "extok")))).all()
    return len({(r.action, r.user_id or r.actor) for r in rows})


class Decision(BaseModel):
    decision: str = Field(pattern="^(approve|changes|reject)$")
    comment: str = ""


@router.post("/{post_id}/decision")
def decide(post_id: int, body: Decision, user: User = Depends(auth.require("post.approve")), db: Session = Depends(get_db)):
    post = _load(db, post_id, user)
    if post.status != "review":
        raise HTTPException(409, "This post is not waiting for approval")
    if user.id in (post.owner_id, post.submitted_by):
        raise HTTPException(403, "You can't approve your own post")  # segregation of duties
    if body.decision == "approve":
        if db.scalar(select(Approval.id).where(Approval.post_id == post.id, Approval.version == post.version,
                                               Approval.action == "approve", Approval.user_id == user.id)):
            raise HTTPException(409, "You have already approved this version")
        b = post_blockers(post, post_assets(db, post))
        if b:  # e.g. consent expired while the post was waiting
            raise HTTPException(422, detail={"blockers": b})
        stage = _approved_count(db, post) + 1
        _step(db, post, "approve", user, body.comment, stage=stage)
        db.flush()
        # a sensitive post needs a second approval: another approver or the external reviewer
        if not post.sensitive or _approved_count(db, post) >= 2:
            post.status = "approved"
    else:
        if not body.comment.strip():
            raise HTTPException(422, "Say what needs to change")
        post.status = "changes"
        _step(db, post, body.decision, user, body.comment)
    audit.log(db, user, "post." + body.decision, "post", post.id, None, {"version": post.version, "status": post.status, "comment": body.comment})
    mailer.send(db, post.owner.email, f"eSocial: ανάρτηση #{post.id} / post #{post.id}: {post.status}",
                f"{user.name}: {body.decision}\n{body.comment}\n\n{settings.public_url}/#/compose/{post.id}")
    return post_out(db, post, user, detail=True)


class CommentIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@router.post("/{post_id}/comments", status_code=201)
def comment(post_id: int, body: CommentIn, user: User = Depends(auth.require("post.view")), db: Session = Depends(get_db)):
    post = _load(db, post_id, user)
    if not (auth.grant(user, "post.edit").allows(post_units(post)) or auth.grant(user, "post.approve")):
        raise HTTPException(403, "Missing permission: post.edit")
    db.add(PostComment(post_id=post.id, user_id=user.id, text=body.text))
    audit.log(db, user, "post.comment", "post", post.id, None, {"text": body.text})
    return {"ok": True}


class ExternalIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    role: str = Field(min_length=2, max_length=120)
    hours: int = 72


@router.post("/{post_id}/external", status_code=201)
def send_external(post_id: int, body: ExternalIn, user: User = Depends(auth.require("post.external")), db: Session = Depends(get_db)):
    post = _load(db, post_id, user)
    if post.status != "review":
        raise HTTPException(409, "Submit the post before sending it for external approval")
    if body.hours not in (24, 72, 168):
        raise HTTPException(422, "Expiry must be 24 hours, 72 hours or 7 days")
    token = secrets.token_urlsafe(32)
    db.add(ExternalReview(post_id=post.id, version=post.version, email=body.email.lower(), role=body.role,
                          token_hash=hashlib.sha256(token.encode()).hexdigest(),
                          expires_at=now() + timedelta(hours=body.hours), created_by=user.id))
    _step(db, post, "extsent", user, f"{body.role} ({body.email})")
    audit.log(db, user, "post.external", "post", post.id, None, {"email": body.email, "role": body.role, "hours": body.hours})
    link = f"{settings.public_url}/#/r/{token}"
    mailer.send(db, body.email, "ΟΚΥπΥ: ανάρτηση για έγκριση / SHSO: post for your approval",
                "Σας έχει σταλεί μια ανάρτηση του ΟΚΥπΥ για έγκριση. Ανοίξτε τον σύνδεσμο και ζητήστε κωδικό μίας χρήσης.\n"
                "SHSO has sent you a post to approve. Open the link and ask for a one-time code.\n\n" + link)
    return {"ok": True, "expires_at": iso(now() + timedelta(hours=body.hours))}


@router.post("/{post_id}/published")
def mark_published(post_id: int, user: User = Depends(auth.require("post.edit")), db: Session = Depends(get_db)):
    """v1 has no network connections: a person posts by hand and records it here."""
    post = _load(db, post_id, user, "post.edit")
    if post.status not in ("approved", "scheduled"):
        raise HTTPException(409, "Only an approved post can be marked as published")
    post.status = "published"
    _step(db, post, "published", user)
    audit.log(db, user, "post.published", "post", post.id, None, {"version": post.version})
    db.flush()
    archive.queue_post(db, post)  # hand-over to eArchive, when it is switched on
    return post_out(db, post, user, detail=True)


@router.delete("/{post_id}", status_code=204)
def delete_post(post_id: int, user: User = Depends(auth.require("post.delete")), db: Session = Depends(get_db)):
    post = _load(db, post_id, user)
    auth.check(user, "post.delete", post_units(post) if auth.grant(user, "post.delete").full else (), post.owner_id == user.id)
    if post.status == "published":
        raise HTTPException(409, "A published post is a record and can't be deleted")
    audit.log(db, user, "post.delete", "post", post.id, _snapshot(db, post), None)
    db.delete(post)
