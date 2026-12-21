"""Media library with consent records (brief 4.4)."""
import io
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import common, audit, auth, convert, rules
from ..common import asset_out, today
from ..config import settings
from ..db import get_db, now
from ..models import Approval, Asset, Consent, Folder, FolderItem, Post, PostAsset, Unit, User
from ..storage import new_key, store

router = APIRouter(prefix="/api/assets", tags=["assets"])
SOURCES = ("pc", "onedrive", "sharepoint", "gdrive", "dropbox", "canva")


def _can_see(user: User, a: Asset) -> bool:
    g = auth.grant(user, "lib.view")
    return g.full or a.unit_key in g.units | rules.SHARED_UNITS  # head-office files are shared with every hospital


def _load(db: Session, asset_id: int, user: User) -> Asset:
    a = db.get(Asset, asset_id)
    if not a or a.deleted_at or not _can_see(user, a):
        raise HTTPException(404, "File not found")
    return a


@router.get("/shelves")
def shelves(user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    """How many files the caller can see in each shared folder of the library."""
    n = dict.fromkeys(common.SHELVES, 0)
    for a in db.scalars(select(Asset).where(Asset.deleted_at.is_(None))):
        if _can_see(user, a):
            n[common.shelf(a)] += 1
    return {"all": sum(n.values()), **n}


@router.get("")
def list_assets(q: str = "", kind: str = "", shelf: str = "", unit: str = "", brand: bool = False, guide: bool = False, folder: int = 0, user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    rows = db.scalars(select(Asset).where(Asset.deleted_at.is_(None)).order_by(Asset.id.desc())).all()
    ql = q.strip().lower()
    out = []
    # the user's own folders and the team folders: which of them each file sits in
    mine, pool = {}, {}
    for fid, parent, aid in db.execute(select(Folder.id, Folder.parent_id, FolderItem.asset_id).join(FolderItem, Folder.id == FolderItem.folder_id, isouter=True)
                                       .where(or_(Folder.owner_id == user.id, Folder.shared.is_(True)))):
        pool[fid] = parent
        if aid:
            mine.setdefault(aid, []).append(fid)
    inside = {folder} if folder in pool else set()   # an open folder shows the files of the folders inside it too
    while True:
        more = {f for f, p in pool.items() if p in inside} - inside
        if not more:
            break
        inside |= more
    for a in rows:
        if not _can_see(user, a) or (kind and a.kind != kind) or (unit and a.unit_key != unit) or (brand and not a.brand) or (guide and not a.guide):
            continue
        if shelf and common.shelf(a) != shelf:
            continue
        if folder and not inside.intersection(mine.get(a.id, ())):
            continue
        if ql and ql not in " ".join([a.name_el, a.name_en, a.filename, a.alt_el, a.alt_en, *(a.tags or [])]).lower():
            continue
        o = asset_out(a)
        o["can_edit"] = auth.grant(user, "lib.edit").allows((), a.uploaded_by == user.id)
        o["folders"] = sorted(mine.get(a.id, ()))
        out.append(o)
    return out


def _thumb(data: bytes) -> bytes | None:
    try:
        from PIL import Image

        im = Image.open(io.BytesIO(data))
        im.thumbnail((640, 640))
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "JPEG", quality=80)
        return buf.getvalue()
    except Exception:
        return None  # SVG, HEIC without a codec, damaged file: the library shows a file-type tile instead


@router.post("", status_code=201)
def upload(
    file: Optional[UploadFile] = File(None), cloud_item: str = Form(""), cloud_drive: str = Form(""), name_el: str = Form(...), name_en: str = Form(""), alt_el: str = Form(...),
    alt_en: str = Form(""), unit: str = Form("central"), tags: str = Form(""), source: str = Form("pc"),
    has_people: bool = Form(False), staff: bool = Form(False), brand: bool = Form(False), design: bool = Form(False), guide: bool = Form(False), consent_form: Optional[UploadFile] = File(None),
    consent_valid_to: Optional[date] = Form(None), consent_valid_from: Optional[date] = Form(None),
    consent_scope: str = Form(""), person_ref: str = Form(""),
    captions: bool = Form(False), captions_file: Optional[UploadFile] = File(None),
    user: User = Depends(auth.require("lib.upload")), db: Session = Depends(get_db),
):
    if not db.get(Unit, unit):
        raise HTTPException(422, "Unknown hospital")
    auth.check(user, "lib.upload", (unit,))
    if cloud_item:  # picked from OneDrive / SharePoint: the server fetches it with the user's own Microsoft token
        from .. import graph

        token = graph.user_token(db, user) if settings.cloud_files else None
        if not token:
            raise HTTPException(409, "Sign in again to use OneDrive")
        try:
            fobj, fname, fmime, size = graph.download(token, cloud_drive, cloud_item, settings.max_file_bytes)
        except OverflowError:
            raise HTTPException(413, "The file is over the 4 GB limit")
        except Exception:
            raise HTTPException(502, "The file could not be read from OneDrive")
        source = "onedrive"
    elif file is not None and file.filename:
        fobj, fname, fmime, size = file.file, file.filename, file.content_type or "", file.size or 0
    else:
        raise HTTPException(422, "Choose a file")
    if size == 0:
        raise HTTPException(422, "The file is empty")
    if size > settings.max_file_bytes:
        raise HTTPException(413, "The file is over the 4 GB limit")
    if source not in SOURCES:
        raise HTTPException(422, "Unknown source")
    if not name_el.strip() or not alt_el.strip():
        raise HTTPException(422, "A title and a Greek description are required")
    kind = rules.kind_of(fname or "", fmime or "")
    consent = None
    staff = staff and has_people
    if has_people and not staff:
        if not consent_form or not consent_form.filename or not consent_valid_to:
            raise HTTPException(422, "People appear in this file: attach the signed consent form and its expiry date")
        if consent_valid_to < today():
            raise HTTPException(422, "The consent has already expired")
        ckey = new_key(unit, consent_form.filename, "consents")
        store().put(ckey, consent_form.file, consent_form.content_type or "")
        consent = Consent(person_ref=person_ref, form_key=ckey, form_filename=consent_form.filename,
                          scope=consent_scope, valid_from=consent_valid_from, valid_to=consent_valid_to)
        db.add(consent)
        db.flush()
    cap_key = None
    if kind == "video":
        if captions_file and captions_file.filename:
            if captions_file.filename.rsplit(".", 1)[-1].lower() not in ("srt", "vtt"):
                raise HTTPException(422, "Captions must be a .srt or .vtt file")
            cap_key = new_key(unit, captions_file.filename, "captions")
            store().put(cap_key, captions_file.file, "text/plain")
        elif not captions:
            raise HTTPException(422, "A video needs captions: built in, or a .srt / .vtt file")
    key = new_key(unit, fname or "file")
    thumb_key = None
    if kind == "image" and size <= 60_000_000:
        t = _thumb(fobj.read())
        fobj.seek(0)
        if t:
            thumb_key = key.rsplit(".", 1)[0] + "_thumb.jpg"
            store().put(thumb_key, io.BytesIO(t), "image/jpeg")
    store().put(key, fobj, fmime or "")
    a = Asset(name_el=name_el.strip(), name_en=name_en.strip(), storage_key=key, thumb_key=thumb_key,
              filename=fname or "file", mime=fmime or "application/octet-stream", kind=kind,
              size=size, source=source, tags=[t.strip() for t in tags.split(",") if t.strip()], unit_key=unit,
              alt_el=alt_el.strip(), alt_en=alt_en.strip(), has_people=has_people, staff=staff, staff_by=user.email if staff else "", brand=brand, design=design and not brand and not guide, guide=guide,
              captions=bool(cap_key) or (captions and kind == "video"), captions_key=cap_key,
              consent_id=consent.id if consent else None, uploaded_by=user.id,
              convert_status="pending" if convert.needed(fname or "", kind) or kind == "video" else "none")
    db.add(a)
    db.flush()
    db.refresh(a)
    audit.log(db, user, "asset.upload", "asset", a.id, None,
              {"name": a.name_el, "file": a.filename, "size": size, "unit": unit, "has_people": has_people, "staff": staff,
               "consent_to": consent_valid_to.isoformat() if consent else None})
    return asset_out(a)


class AssetEdit(BaseModel):
    name_el: Optional[str] = None
    name_en: Optional[str] = None
    alt_el: Optional[str] = None
    alt_en: Optional[str] = None
    tags: Optional[list[str]] = None
    captions: Optional[bool] = None
    brand: Optional[bool] = None
    design: Optional[bool] = None
    guide: Optional[bool] = None
    consent_valid_to: Optional[date] = None
    consent_scope: Optional[str] = None
    has_people: Optional[bool] = None
    staff: Optional[bool] = None


@router.put("/{asset_id}")
def edit(asset_id: int, body: AssetEdit, user: User = Depends(auth.require("lib.edit")), db: Session = Depends(get_db)):
    a = _load(db, asset_id, user)
    auth.check(user, "lib.edit", (), a.uploaded_by == user.id)
    before = asset_out(a)
    for f in ("name_el", "name_en", "alt_el", "alt_en", "tags", "captions", "brand", "design", "guide"):
        v = getattr(body, f)
        if v is not None:
            setattr(a, f, v.strip() if isinstance(v, str) else v)
    if not a.name_el or not a.alt_el:
        raise HTTPException(422, "A title and a Greek description are required")
    # A photo of SHSO staff: the tick stands in for the form. It can be set on a file already in the library, and taken
    # back only while a signed form is on file, so a photo of a person never ends up with no consent record at all.
    if body.staff is not None and body.staff != a.staff:
        if body.staff:
            a.has_people, a.staff, a.staff_by = True, True, user.email
        elif not a.consent:
            raise HTTPException(422, "Without the staff tick this file needs a signed consent form: upload it again with the form")
        else:
            a.staff, a.staff_by = False, ""
    if a.consent and body.consent_valid_to:
        a.consent.valid_to = body.consent_valid_to
    if a.consent and body.consent_scope is not None:
        a.consent.scope = body.consent_scope
    db.flush()
    after = asset_out(a)
    audit.log(db, user, "asset.update", "asset", a.id, {k: before[k] for k in before if before[k] != after[k]},
              {k: after[k] for k in after if before[k] != after[k]})
    return after


@router.delete("/{asset_id}", status_code=204)
def delete(asset_id: int, user: User = Depends(auth.require("lib.delete")), db: Session = Depends(get_db)):
    """Used when consent is withdrawn: the file itself is removed, the record stays for the log.
    Unpublished posts that carry it lose it and go back to the editor."""
    a = _load(db, asset_id, user)
    affected = []
    for link in db.scalars(select(PostAsset).where(PostAsset.asset_id == a.id)).all():
        post = db.get(Post, link.post_id)
        if post.status == "published":
            continue
        post.asset_links = [l for l in post.asset_links if l.asset_id != a.id]
        if post.status in ("review", "approved", "scheduled"):
            post.version += 1
            post.status = "changes"
            db.add(Approval(post_id=post.id, version=post.version, action="changes", actor="eSocial",
                            comment=f"Το αρχείο «{a.name_el}» διαγράφηκε από τη βιβλιοθήκη. / The file was deleted from the library."))
        affected.append(post.id)
    for k in (a.storage_key, a.thumb_key, a.captions_key, a.rendition_key):
        if k:
            store().delete(k)
    a.deleted_at = now()
    audit.log(db, user, "asset.delete", "asset", a.id, {"name": a.name_el, "file": a.filename}, {"posts_affected": affected})
    # cards drawn from this photo show the same person: they go with it
    for card in db.scalars(select(Asset).where(Asset.made_from == a.id, Asset.deleted_at.is_(None))).all():
        delete(card.id, user, db)


def _send(key: str, mime: str, filename: str, inline: bool):
    disp = "inline" if inline else "attachment"
    safe = filename.encode("ascii", "ignore").decode().replace('"', "") or "file"
    return StreamingResponse(store().stream(key), media_type=mime, headers={
        "Content-Disposition": f'{disp}; filename="{safe}"', "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"})


@router.get("/{asset_id}/file")
def get_file(asset_id: int, original: bool = False, user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    """Serves the converted copy when there is one (browsers can't show HEIC or AVI); ?original=1 gives the file as uploaded."""
    a = _load(db, asset_id, user)
    if a.rendition_key and not original:
        ext = ".mp4" if a.kind == "video" else ".jpg"
        return _send(a.rendition_key, a.rendition_mime or "application/octet-stream", a.filename.rsplit(".", 1)[0] + ext, True)
    return _send(a.storage_key, a.mime, a.filename, a.kind in ("image", "video", "pdf"))


@router.get("/{asset_id}/thumb")
def get_thumb(asset_id: int, user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    a = _load(db, asset_id, user)
    if not a.thumb_key:
        raise HTTPException(404)
    return _send(a.thumb_key, "image/jpeg", "thumb.jpg", True)


@router.get("/{asset_id}/consent-form")
def get_consent_form(asset_id: int, user: User = Depends(auth.require("lib.edit")), db: Session = Depends(get_db)):
    a = _load(db, asset_id, user)
    auth.check(user, "lib.edit", (), a.uploaded_by == user.id)
    if not a.consent or not a.consent.form_key:
        raise HTTPException(404)
    audit.log(db, user, "consent.view", "asset", a.id)
    return _send(a.consent.form_key, "application/octet-stream", a.consent.form_filename or "consent", False)


@router.get("/cloud/list")
def cloud_list(where: str = "mine", folder: str = "", drive: str = "", q: str = "", user: User = Depends(auth.require("lib.upload")), db: Session = Depends(get_db)):
    """Browse the signed-in user's OneDrive, or files shared with them (SharePoint included)."""
    from .. import graph

    if not settings.cloud_files:
        raise HTTPException(404, "Not enabled")
    token = graph.user_token(db, user)
    if not token:
        raise HTTPException(409, "Sign in again to use OneDrive")
    try:
        return graph.list_files(token, where if where in ("mine", "shared") else "mine", folder, drive, q.strip()[:80])
    except Exception:
        raise HTTPException(502, "OneDrive did not answer")
