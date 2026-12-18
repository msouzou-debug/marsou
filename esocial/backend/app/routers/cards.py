"""Cards drawn from a library photo (doctor profile, equipment update). The card is saved to the library as a new
image that shares the photo's consent, so every rule on people in pictures applies to it unchanged."""
import io
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import audit, auth, cards
from ..common import asset_out
from ..db import get_db
from ..models import Asset, User
from ..storage import new_key, store
from .assets import _load, _thumb

router = APIRouter(prefix="/api/cards", tags=["cards"])
MAX_PHOTO = 60_000_000


class CardIn(BaseModel):
    kind: str
    photo_id: int
    logo_ids: list[int] = Field(default_factory=list, max_length=3)
    focus: str = ""
    cover: bool = False
    prefix: str = Field("Δρ.", max_length=20)
    name: str = Field("", max_length=80)
    specialty: str = Field("", max_length=120)
    hospital: str = Field("", max_length=120)
    website: str = Field("www.shso.org.cy", max_length=60)
    headline: str = Field("Χτίζουμε σήμερα\nτη φροντίδα του αύριο", max_length=120)
    caption_el: str = Field("", max_length=220)
    caption_en: str = Field("", max_length=220)
    title: str = Field("", max_length=300)
    alt_el: str = Field("", max_length=1000)


def _bytes(a: Asset) -> bytes:
    key = a.rendition_key or a.storage_key  # a HEIC photo is read from its JPG copy
    if a.size > MAX_PHOTO:
        raise HTTPException(422, "The picture is too large for a card")
    return b"".join(store().stream(key))


def _draw(body: CardIn, user: User, db: Session):
    if body.kind not in cards.KINDS:
        raise HTTPException(422, "Unknown card")
    if body.focus not in ("", *cards.FOCUS):
        raise HTTPException(422, "Unknown focus")
    photo = _load(db, body.photo_id, user)
    if photo.kind != "image" or photo.convert_status == "pending":
        raise HTTPException(422, "Choose a picture from the library")
    fields = {k: getattr(body, k).strip() if isinstance(getattr(body, k), str) else getattr(body, k)
              for k in ("prefix", "name", "specialty", "hospital", "website", "headline", "caption_el", "caption_en", "cover")}
    if body.kind == "doctor":
        if len(fields["name"]) < 2:
            raise HTTPException(422, "Write the doctor's name")
        if not photo.has_people:
            # the card shows a person: the photo must say so first, with the staff tick or a consent form
            raise HTTPException(422, "The photo is not marked as showing people: edit it in the library and tick SHSO staff, or upload it with a consent form")
    elif len(fields["caption_el"]) < 3:
        raise HTTPException(422, "Write the Greek caption")
    logos = []
    for lid in body.logo_ids:
        lg = _load(db, lid, user)
        if lg.kind != "image" or not lg.brand:
            raise HTTPException(422, "Partner logos come from the brand kit")
        logos.append(_bytes(lg))
    try:
        return cards.render(body.kind, _bytes(photo), fields, logos, body.focus), photo, fields
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "The picture could not be read. Upload it as JPG or PNG")


@router.post("/preview")
def preview(body: CardIn, user: User = Depends(auth.require("lib.upload")), db: Session = Depends(get_db)):
    im, _, _ = _draw(body, user, db)
    return Response(cards.jpeg(im), media_type="image/jpeg")


@router.post("", status_code=201)
def create(body: CardIn, user: User = Depends(auth.require("lib.upload")), db: Session = Depends(get_db)):
    im, photo, fields = _draw(body, user, db)
    auth.check(user, "lib.upload", (photo.unit_key,))
    data = cards.png(im)
    key = new_key(photo.unit_key, "card.png")
    thumb_key = key.rsplit(".", 1)[0] + "_thumb.jpg"
    store().put(thumb_key, io.BytesIO(_thumb(data)), "image/jpeg")
    store().put(key, io.BytesIO(data), "image/png")
    label = (fields["prefix"] + " " + fields["name"]).strip() if body.kind == "doctor" else fields["caption_el"][:120]
    title = body.title.strip() or ("Κάρτα προφίλ: " if body.kind == "doctor" else "Κάρτα εξοπλισμού: ") + label
    a = Asset(name_el=title[:300], name_en="", storage_key=key, thumb_key=thumb_key, filename=("profile" if body.kind == "doctor" else "equipment") + "-card.png",
              mime="image/png", kind="image", size=len(data), source="card", tags=["κάρτα", "προφίλ γιατρού" if body.kind == "doctor" else "εξοπλισμός"],
              unit_key=photo.unit_key, alt_el=body.alt_el.strip() or cards.alt_text(body.kind, fields), alt_en="",
              has_people=photo.has_people, staff=photo.staff, staff_by=photo.staff_by, consent_id=photo.consent_id, made_from=photo.id,
              uploaded_by=user.id, convert_status="none")
    db.add(a)
    db.flush()
    db.refresh(a)
    audit.log(db, user, "asset.card", "asset", a.id, None, {"kind": body.kind, "made_from": photo.id, "name": a.name_el, "has_people": a.has_people, "staff": a.staff})
    return asset_out(a)
