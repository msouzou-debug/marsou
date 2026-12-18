"""The user's own folders in the library, and the brand guidelines.

A folder belongs to one user and only groups files for that user. The files stay in the shared library with their
description and consent, so the same file can sit in several people's folders. Deleting a folder never deletes a file.
The brand guidelines are documents in the library marked as such, plus a short text of rules that the writing
assistant follows (owner, 18/12/2026).
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import audit, auth, rules
from ..common import asset_out
from ..db import get_db, now
from ..models import AppSetting, Asset, Folder, FolderItem, User

router = APIRouter(prefix="/api", tags=["library"])
MAX_DEPTH, MAX_FOLDERS, RULES_KEY, RULES_MAX = 4, 200, "_brand_rules", 4000


class FolderIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    parent_id: Optional[int] = None


class FolderName(BaseModel):
    name: str = Field(min_length=1, max_length=80)


def _mine(db: Session, user: User) -> list[Folder]:
    return list(db.scalars(select(Folder).where(Folder.owner_id == user.id).order_by(Folder.name, Folder.id)))


def _own(db: Session, fid: int, user: User) -> Folder:
    f = db.get(Folder, fid)
    if not f or f.owner_id != user.id:   # another user's folder does not exist as far as this user can tell
        raise HTTPException(404, "Folder not found")
    return f


def _depth(db: Session, f: Optional[Folder]) -> int:
    n = 0
    while f:
        n, f = n + 1, db.get(Folder, f.parent_id) if f.parent_id else None
    return n


def _name(db: Session, user: User, name: str, parent_id: Optional[int], skip: int = 0) -> str:
    name = " ".join(name.split())
    if not name:
        raise HTTPException(422, "Give the folder a name")
    for f in _mine(db, user):
        if f.id != skip and f.parent_id == parent_id and f.name.lower() == name.lower():
            raise HTTPException(409, "A folder with this name is already there")
    return name


@router.get("/folders")
def folders(user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    counts = dict(db.execute(select(FolderItem.folder_id, func.count()).join(Asset, Asset.id == FolderItem.asset_id)
                             .where(Asset.deleted_at.is_(None)).group_by(FolderItem.folder_id)).all())
    return [{"id": f.id, "parent_id": f.parent_id, "name": f.name, "count": counts.get(f.id, 0)} for f in _mine(db, user)]


@router.post("/folders", status_code=201)
def folder_add(body: FolderIn, user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    parent = _own(db, body.parent_id, user) if body.parent_id else None
    if _depth(db, parent) >= MAX_DEPTH:
        raise HTTPException(422, f"Folders go {MAX_DEPTH} levels deep at most")
    if len(_mine(db, user)) >= MAX_FOLDERS:
        raise HTTPException(422, f"At most {MAX_FOLDERS} folders")
    f = Folder(owner_id=user.id, parent_id=parent.id if parent else None, name=_name(db, user, body.name, parent.id if parent else None))
    db.add(f)
    db.flush()
    return {"id": f.id, "parent_id": f.parent_id, "name": f.name, "count": 0}


@router.put("/folders/{fid}")
def folder_rename(fid: int, body: FolderName, user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    f = _own(db, fid, user)
    f.name = _name(db, user, body.name, f.parent_id, skip=f.id)
    return {"id": f.id, "parent_id": f.parent_id, "name": f.name}


@router.delete("/folders/{fid}", status_code=204)
def folder_delete(fid: int, user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    """Removes the folder and the folders inside it. The files stay in the library."""
    _own(db, fid, user)
    mine, ids = _mine(db, user), {fid}
    while True:
        more = {f.id for f in mine if f.parent_id in ids} - ids
        if not more:
            break
        ids |= more
    db.execute(delete(FolderItem).where(FolderItem.folder_id.in_(ids)))
    for f in sorted((f for f in mine if f.id in ids), key=lambda f: -f.id):   # children first
        db.delete(f)
        db.flush()


def _asset(db: Session, asset_id: int, user: User) -> Asset:
    a, g = db.get(Asset, asset_id), auth.grant(user, "lib.view")
    if not a or a.deleted_at or not (g.full or a.unit_key in g.units | rules.SHARED_UNITS):
        raise HTTPException(404, "File not found")
    return a


@router.put("/folders/{fid}/assets/{asset_id}", status_code=204)
def folder_put(fid: int, asset_id: int, user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    _own(db, fid, user)
    _asset(db, asset_id, user)
    if not db.get(FolderItem, (fid, asset_id)):
        db.add(FolderItem(folder_id=fid, asset_id=asset_id))


@router.delete("/folders/{fid}/assets/{asset_id}", status_code=204)
def folder_take(fid: int, asset_id: int, user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    _own(db, fid, user)
    db.execute(delete(FolderItem).where(FolderItem.folder_id == fid, FolderItem.asset_id == asset_id))


# ---- brand guidelines ----

def brand_rules(db: Session) -> str:
    row = db.get(AppSetting, RULES_KEY)
    return row.value if row else ""


def _can_write(user: User) -> bool:
    return auth.grant(user, "post.approve").full or auth.grant(user, "admin.settings").full


class RulesIn(BaseModel):
    rules: str = Field(max_length=RULES_MAX)


@router.get("/brand")
def brand(user: User = Depends(auth.require("post.view")), db: Session = Depends(get_db)):
    """The guideline documents and the rules the assistant follows. Open to everyone who sees posts."""
    row = db.get(AppSetting, RULES_KEY)
    docs = [asset_out(a) for a in db.scalars(select(Asset).where(Asset.deleted_at.is_(None), Asset.guide.is_(True)).order_by(Asset.id.desc()))]
    return {"rules": row.value if row else "", "updated_by": row.updated_by if row else "", "updated_at": row.updated_at if row else None,
            "docs": docs, "can_edit": _can_write(user), "max": RULES_MAX}


@router.put("/brand")
def brand_put(body: RulesIn, user: User = Depends(auth.require("post.view")), db: Session = Depends(get_db)):
    if not _can_write(user):
        raise HTTPException(403, "Only an approver or the administrator changes the brand rules")
    text, row = body.rules.strip(), db.get(AppSetting, RULES_KEY)
    before = row.value if row else ""
    if row:
        row.value, row.updated_by, row.updated_at = text, user.name, now()
    else:
        db.add(AppSetting(key=RULES_KEY, value=text, updated_by=user.name))
    audit.log(db, user, "brand.rules", "setting", RULES_KEY, {"chars": len(before)}, {"chars": len(text)})
    return {"rules": text}
