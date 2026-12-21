"""Shared helpers: today's date in Cyprus time and JSON shapes used by several routers."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import auth, rules
from .config import settings
from .models import Account, Asset, Post, User

TZ = ZoneInfo(settings.timezone)


def today() -> date:
    return datetime.now(TZ).date()


def iso(dt) -> str | None:
    return dt.isoformat().replace("+00:00", "Z") if dt else None


SHELVES = ("photo", "video", "doc", "card", "design", "logo", "guide")


def shelf(a: Asset) -> str:
    """The shared library folder a file sits in. One folder per file: what it is for comes before what kind of file it is."""
    if a.guide:
        return "guide"
    if a.brand:
        return "logo"
    if a.design:
        return "design"
    if a.source == "card":
        return "card"
    return {"image": "photo", "video": "video"}.get(a.kind, "doc")


def asset_out(a: Asset) -> dict:
    c = a.consent
    return {
        "id": a.id, "name_el": a.name_el, "name_en": a.name_en, "filename": a.filename, "mime": a.mime,
        "kind": a.kind, "shelf": shelf(a), "size": a.size, "source": a.source, "tags": a.tags or [], "unit": a.unit_key,
        "alt_el": a.alt_el, "alt_en": a.alt_en, "has_people": a.has_people, "captions": a.captions,
        "uploaded_by": a.uploaded_by, "created_at": iso(a.created_at), "has_thumb": bool(a.thumb_key),
        "brand": a.brand, "design": a.design, "guide": a.guide, "convert_status": a.convert_status, "has_rendition": bool(a.rendition_key),
        "consent": None if not c else {"valid_from": c.valid_from.isoformat() if c.valid_from else None,
                                       "valid_to": c.valid_to.isoformat(), "scope": c.scope,
                                       "person_ref": c.person_ref, "form_filename": c.form_filename},
        "consent_state": rules.consent_state(a.has_people, c.valid_to if c else None, today(), a.staff),
        "staff": a.staff, "staff_by": a.staff_by, "made_from": a.made_from,
        "compat": rules.COMPAT[a.kind],
    }


def post_assets(db: Session, post: Post) -> list[Asset]:
    ids = [l.asset_id for l in post.asset_links]
    if not ids:
        return []
    by_id = {a.id: a for a in db.scalars(select(Asset).where(Asset.id.in_(ids)))}
    return [by_id[i] for i in ids if i in by_id]


def post_blockers(post: Post, assets: list[Asset]) -> list[dict]:
    files = [{"name": a.name_el, "kind": a.kind, "has_people": a.has_people,
              "valid_to": a.consent.valid_to if a.consent else None, "staff": a.staff, "alt": a.alt_el, "captions": a.captions}
             for a in assets]
    return rules.blockers(post.text_el, [a.network for a in post.accounts], files, post.formats, post.checks, today())


def post_units(post: Post) -> set[str]:
    return {a.unit_key for a in post.accounts}


def post_out(db: Session, post: Post, user: User, detail: bool = False) -> dict:
    units, mine = post_units(post), post.owner_id == user.id
    can = lambda p: auth.grant(user, p).allows(units, mine)  # noqa: E731
    open_ = post.status != "published"
    out = {
        "id": post.id, "text_el": post.text_el, "text_en": post.text_en, "accounts": [a.id for a in post.accounts],
        "formats": post.formats or {}, "checks": post.checks or {}, "sensitive": post.sensitive,
        "scheduled_at": iso(post.scheduled_at), "status": post.status, "version": post.version,
        "owner": {"id": post.owner.id, "name": post.owner.name}, "campaign_id": post.campaign_id, "health_day_id": post.health_day_id, "event_id": post.event_id,
        "asset_ids": [l.asset_id for l in post.asset_links],
        "can": {
            "edit": open_ and can("post.edit"),
            "approve": post.status == "review" and bool(auth.grant(user, "post.approve"))
            and user.id not in (post.owner_id, post.submitted_by),
            "delete": open_ and can("post.delete"),
            "publish": post.status in ("approved", "scheduled") and can("post.edit"),
        },
    }
    if detail:
        assets = post_assets(db, post)
        out["assets"] = [asset_out(a) for a in assets]
        out["blockers"] = post_blockers(post, assets)
    return out


def visible_accounts(db: Session, user: User, perm: str = "post.view") -> list[Account]:
    g = auth.grant(user, perm)
    rows = db.scalars(select(Account).order_by(Account.id)).all()
    return rows if g.full else [a for a in rows if a.unit_key in g.units]
