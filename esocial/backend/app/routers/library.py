"""Folders in the library, and the brand guidelines.

A folder is a user's own or a team folder everyone sees (owner, 21/12/2026: groups inside Logos, and folders the
administrator adds). It only groups files. The files stay in the library with their description and consent, so
the same file can sit in several folders. Deleting a folder never deletes a file.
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
    name_en: str = Field(default="", max_length=80)
    parent_id: Optional[int] = None
    shared: bool = False          # a team folder at the top; inside a folder the parent decides
    shelf: str = ""               # "logo": a group inside Logos


class FolderName(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    name_en: Optional[str] = Field(default=None, max_length=80)   # left out: stays as it is


def _admin(user: User) -> bool:
    return bool(auth.grant(user, "admin.settings"))


def _mine(db: Session, user: User) -> list[Folder]:
    return list(db.scalars(select(Folder).where(Folder.owner_id == user.id, Folder.shared.is_(False)).order_by(Folder.name, Folder.id)))


def _team(db: Session) -> list[Folder]:
    return list(db.scalars(select(Folder).where(Folder.shared.is_(True)).order_by(Folder.name, Folder.id)))


def _see(db: Session, fid: int, user: User) -> Folder:
    """A folder the user may open: a team folder, or one of their own."""
    f = db.get(Folder, fid)
    if not f or not (f.shared or f.owner_id == user.id):   # another user's folder does not exist as far as this user can tell
        raise HTTPException(404, "Folder not found")
    return f


def _can_change(f: Folder, user: User) -> bool:
    """Rename or delete. Own folders: the owner. Team folders: the administrator, or whoever made a subfolder."""
    if not f.shared:
        return f.owner_id == user.id
    return _admin(user) or (f.parent_id is not None and f.owner_id == user.id)


def _change(db: Session, fid: int, user: User) -> Folder:
    f = _see(db, fid, user)
    if not _can_change(f, user):
        raise HTTPException(403, "Only the administrator or whoever made this folder can change it")
    return f


def _file(db: Session, fid: int, user: User) -> Folder:
    """Put a file in or take it out. Team folders: whoever may upload to the library."""
    f = _see(db, fid, user)
    if f.shared and not auth.grant(user, "lib.upload"):
        raise HTTPException(403, "Filing in the team folders needs the right to upload")
    return f


def _depth(db: Session, f: Optional[Folder]) -> int:
    n = 0
    while f:
        n, f = n + 1, db.get(Folder, f.parent_id) if f.parent_id else None
    return n


def _name(pool: list[Folder], name: str, parent_id: Optional[int], shelf: str = "", skip: int = 0) -> str:
    name = " ".join(name.split())
    if not name:
        raise HTTPException(422, "Give the folder a name")
    for f in pool:
        if f.id != skip and f.parent_id == parent_id and f.shelf == shelf and f.name.lower() == name.lower():
            raise HTTPException(409, "A folder with this name is already there")
    return name


def _below(pool: list[Folder], fid: int) -> set[int]:
    """The folder and every folder inside it."""
    ids = {fid}
    while True:
        more = {f.id for f in pool if f.parent_id in ids} - ids
        if not more:
            return ids
        ids |= more


def _out(f: Folder, user: User, count: int = 0) -> dict:
    return {"id": f.id, "parent_id": f.parent_id, "name": f.name, "name_en": f.name_en, "count": count, "shared": f.shared, "shelf": f.shelf, "can_edit": _can_change(f, user)}


@router.get("/folders")
def folders(user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    """The user's own folders and the team folders. The count is the files in the folder and in the folders inside it."""
    pool = _mine(db, user) + _team(db)
    held: dict[int, set[int]] = {}
    for fid, aid in db.execute(select(FolderItem.folder_id, FolderItem.asset_id).join(Asset, Asset.id == FolderItem.asset_id).where(Asset.deleted_at.is_(None))):
        held.setdefault(fid, set()).add(aid)
    return [_out(f, user, len(set().union(*(held.get(i, set()) for i in _below(pool, f.id))))) for f in pool]


@router.post("/folders", status_code=201)
def folder_add(body: FolderIn, user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    parent = _see(db, body.parent_id, user) if body.parent_id else None
    shared = parent.shared if parent else body.shared
    shelf = parent.shelf if parent else (body.shelf if shared else "")
    if shelf not in ("", "logo"):
        raise HTTPException(422, "Unknown library folder")
    if shared and not parent and not _admin(user):
        raise HTTPException(403, "The administrator adds team folders. Anyone who uploads can add a subfolder inside one.")
    if shared and parent and not auth.grant(user, "lib.upload"):
        raise HTTPException(403, "A subfolder in a team folder needs the right to upload")
    if _depth(db, parent) >= MAX_DEPTH:
        raise HTTPException(422, f"Folders go {MAX_DEPTH} levels deep at most")
    pool = _team(db) if shared else _mine(db, user)
    if len(pool) >= MAX_FOLDERS:
        raise HTTPException(422, f"At most {MAX_FOLDERS} folders")
    f = Folder(owner_id=user.id, parent_id=parent.id if parent else None, shared=shared, shelf=shelf, name_en=" ".join(body.name_en.split()),
               name=_name(pool, body.name, parent.id if parent else None, shelf))
    db.add(f)
    db.flush()
    if shared:
        audit.log(db, user, "folder.add", "folder", f.id, None, {"name": f.name, "parent_id": f.parent_id, "shelf": f.shelf})
    return _out(f, user)


@router.put("/folders/{fid}")
def folder_rename(fid: int, body: FolderName, user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    f = _change(db, fid, user)
    before = f.name
    f.name = _name(_team(db) if f.shared else _mine(db, user), body.name, f.parent_id, f.shelf, skip=f.id)
    if body.name_en is not None:
        f.name_en = " ".join(body.name_en.split())
    if f.shared:
        audit.log(db, user, "folder.rename", "folder", f.id, {"name": before}, {"name": f.name})
    return _out(f, user)


@router.delete("/folders/{fid}", status_code=204)
def folder_delete(fid: int, user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    """Removes the folder and the folders inside it. The files stay in the library."""
    f = _change(db, fid, user)
    pool = _team(db) if f.shared else _mine(db, user)
    ids = _below(pool, fid)
    if f.shared:
        audit.log(db, user, "folder.delete", "folder", f.id, {"name": f.name, "folders": len(ids)}, None)
    db.execute(delete(FolderItem).where(FolderItem.folder_id.in_(ids)))
    for x in sorted((x for x in pool if x.id in ids), key=lambda x: -x.id):   # children first
        db.delete(x)
        db.flush()


def _asset(db: Session, asset_id: int, user: User) -> Asset:
    a, g = db.get(Asset, asset_id), auth.grant(user, "lib.view")
    if not a or a.deleted_at or not (g.full or a.unit_key in g.units | rules.SHARED_UNITS):
        raise HTTPException(404, "File not found")
    return a


@router.put("/folders/{fid}/assets/{asset_id}", status_code=204)
def folder_put(fid: int, asset_id: int, user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    _file(db, fid, user)
    _asset(db, asset_id, user)
    if not db.get(FolderItem, (fid, asset_id)):
        db.add(FolderItem(folder_id=fid, asset_id=asset_id))


@router.delete("/folders/{fid}/assets/{asset_id}", status_code=204)
def folder_take(fid: int, asset_id: int, user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    _file(db, fid, user)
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
