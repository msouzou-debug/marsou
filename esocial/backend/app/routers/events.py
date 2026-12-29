"""Events the Organisation holds or takes part in: the register, what has to be done, who is invited and what came of it.
Owner, 21/12/2026: for the spokesperson and Marketing only. Invitations still go out from Outlook; this screen prepares the draft."""
import csv
import io
import mimetypes
import re
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit, auth, convert, mailer, mailfile, rules
from .. import inbox as listen
from ..common import TZ, asset_out, iso
from ..config import settings
from ..db import get_db, now
from ..models import Asset, Event, Folder, FolderItem, InboxItem, Post, Statement, Unit, User
from ..storage import new_key, store
from .assets import _thumb

router = APIRouter(prefix="/api", tags=["events"])
view, edit = auth.require("events.view"), auth.require("events.edit")

KINDS = ("inaug", "donation", "press", "seminar", "awareness", "visit", "other")
STATUSES = ("planned", "done", "cancelled")
GUEST = ("invited", "yes", "no", "came")
MAX_MAIL = 25 * 1024 * 1024
AFTER_DAYS = 14   # how long after the event its coverage is still counted

# What usually has to be done. Copied into the event when it is created; the team then adds, removes and ticks.
# The usual actions, in the sections the team's own checklists use. (section, Greek, English)
GROUPS = {"inv": ("Προσκλήσεις", "Invitations"), "promo": ("Προωθητικές ενέργειες", "Publicity"), "design": ("Σχεδιαστικά", "Design"),
          "equip": ("Εξοπλισμός και χώρος", "Equipment and venue"), "after": ("Μετά την εκδήλωση", "After the event")}
COMMON = [("inv", "Λίστα προσκεκλημένων", "Guest list"),
          ("inv", "Αποστολή προσκλήσεων", "Send the invitations"),
          ("inv", "Πρόσκληση ημερολογίου στο προσωπικό του Οργανισμού", "Calendar invitation to the Organisation's staff"),
          ("inv", "Επιβεβαιώσεις παρουσίας και υπενθύμιση", "Confirmations of attendance and a reminder"),
          ("promo", "Φωτογράφος ή βιντεολήπτης", "Photographer or video"),
          ("promo", "Συγκατάθεση για φωτογραφίες ασθενών και προσωπικού", "Consent for photos of patients and staff"),
          ("promo", "Πρόσκληση ΜΜΕ για κάλυψη", "Invite the media to cover the event"),
          ("promo", "Δελτίο Τύπου", "Press release"),
          ("promo", "Ομιλία ή σημεία ομιλίας για τον ομιλητή του Οργανισμού", "Speech or talking points for the Organisation's speaker"),
          ("promo", "Ανάρτηση πριν από την εκδήλωση", "Post before the event"),
          ("design", "Σχεδιασμός πρόσκλησης", "Design of the invitation"),
          ("design", "Ροή εκδήλωσης (πρόγραμμα και ομιλητές)", "Running order (programme and speakers)"),
          ("design", "Λογότυπα και υλικό με την ταυτότητα του Οργανισμού στον χώρο", "Logos and branded material at the venue"),
          ("equip", "Επιβεβαίωση ημερομηνίας, ώρας και χώρου", "Confirm date, time and venue"),
          ("equip", "Έγκριση δαπάνης και παραγγελίες", "Approval of the spend and orders"),
          ("equip", "Καρέκλες, μικροφωνική και δοκιμή ήχου", "Chairs, sound system and sound check"),
          ("equip", "Θέσεις προσκεκλημένων", "Seating plan"),
          ("equip", "Προσωπικό για επιτόπου συντονισμό", "Staff to coordinate on the day"),
          ("equip", "Στάθμευση και πρόσβαση προσκεκλημένων", "Parking and access for guests"),
          ("equip", "Καθαριότητα και επιμέλεια χώρων", "Cleaning and tidying of the venue"),
          ("after", "Ανάρτηση με φωτογραφίες μετά την εκδήλωση", "Post with photos after the event"),
          ("after", "Ευχαριστήριες επιστολές", "Thank-you letters")]
EXTRA = {"inaug": [("promo", "Σειρά προσφωνήσεων και εθιμοτυπία επισήμων", "Order of addresses and protocol for officials"),
                   ("equip", "Δίσκος, ψαλίδια, κορδέλα", "Tray, scissors, ribbon"), ("equip", "Αγιασμός", "Blessing"), ("equip", "Πλάκα εγκαινίων", "Inauguration plaque"),
                   ("equip", "Σημαίες (Κυπριακή και ΕΕ)", "Flags (Cyprus and EU)"), ("equip", "Catering", "Catering"),
                   ("equip", "Βάψιμο και μικροεπισκευές χώρων", "Painting and small repairs"), ("equip", "Πινακίδες σήμανσης", "Signs"),
                   ("equip", "Ενημέρωση της κλινικής και μέτρα για τους ασθενείς την ώρα της τελετής", "Tell the ward and protect patients during the ceremony")],
         "donation": [("promo", "Ευχαριστήρια επιστολή προς τον δωρητή", "Thank-you letter to the donor"), ("equip", "Αναμνηστικό ή πλακέτα για τον δωρητή", "Memento or plaque for the donor")],
         "press": [("promo", "Φάκελος για τους δημοσιογράφους", "Press pack"), ("promo", "Ερωτήσεις που αναμένονται και απαντήσεις", "Expected questions and answers")],
         "seminar": [("inv", "Εγγραφές συμμετεχόντων", "Registration of participants"), ("after", "Πιστοποιητικά παρακολούθησης", "Certificates of attendance"), ("equip", "Catering", "Catering")],
         "awareness": [("equip", "Φωταγώγηση κτιρίου: χρώμα και ώρες", "Building lighting: colour and hours")],
         "visit": [("equip", "Υποδοχή και συνοδεία των επισκεπτών", "Welcome and escort for the visitors")]}
GUESS = [("press", r"δημοσιογραφικ|συνεντευξη τυπου|press conf"), ("inaug", r"εγκαινι|inaugur"), ("donation", r"δωρε|donat"),
         ("seminar", r"ημεριδ|σεμιναρ|συνεδρι|seminar|conference"), ("awareness", r"παγκοσμια ημερα|φωταγωγ|world .*day"), ("visit", r"επισκεψ|visit")]
DAYS = {"el": ["Δευτέρα", "Τρίτη", "Τετάρτη", "Πέμπτη", "Παρασκευή", "Σάββατο", "Κυριακή"], "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]}


def default_checklist(kind: str, db: Optional[Session] = None) -> list[dict]:
    """The usual actions for this kind of event, section by section. Who was responsible for the same action at the latest event is filled in, to be checked."""
    rows = COMMON + EXTRA.get(kind, [])
    rows = sorted(rows, key=lambda r: list(GROUPS).index(r[0]))   # the extra actions go into their sections
    last: dict[str, dict] = {}
    if db is not None:
        for e in db.scalars(select(Event).order_by(Event.starts_at.desc()).limit(30)):
            for i in e.checklist or []:
                if i.get("owner") and _label(i) not in last:
                    last[_label(i)] = i
    return [{"g": g, "el": el, "en": en, "done": False, "by": "", "at": None, "owner": last.get(el, {}).get("owner", ""), "owner_email": last.get(el, {}).get("owner_email", ""), "org": last.get(el, {}).get("org", ""), "due": ""} for g, el, en in rows]


def guess_kind(title: str) -> str:
    t = listen.fold(title)
    return next((k for k, rx in GUESS if re.search(rx, t)), "other")


class Item(BaseModel):
    el: str = Field("", max_length=200)
    en: str = Field("", max_length=200)
    text: str = Field("", max_length=200)   # an item the team added: one wording, as typed
    done: bool = False
    g: str = Field("", pattern="^(inv|promo|design|equip|after)?$")   # the section of a usual action
    group: str = Field("", max_length=80)    # the section of an action read from the team's own list
    owner: str = Field("", max_length=120)   # the person responsible
    owner_email: str = Field("", max_length=200, pattern=r"^(|[^@\s]+@[^@\s]+\.[^@\s]+)$")
    org: str = Field("", max_length=120)     # their organisation or service
    due: str = Field("", pattern=r"^(|\d{4}-\d{2}-\d{2})$")   # the date the action has to be done by


class Guest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    org: str = Field("", max_length=200)
    email: str = Field("", max_length=200, pattern=r"^(\S+@\S+\.\S+)?$")
    status: str = Field("invited", pattern="^(invited|yes|no|came)$")


class EventIn(BaseModel):
    title: str = Field("", max_length=300)
    kind: str = "other"
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    place: str = Field("", max_length=300)
    unit_key: str = "shso"
    organiser: str = Field("", max_length=200)
    speaker: str = Field("", max_length=200)
    notes: str = Field("", max_length=6000)
    status: str = "planned"
    keywords: str = Field("", max_length=300)
    summary: str = Field("", max_length=6000)
    checklist: Optional[list[Item]] = Field(None, max_length=80)
    attendees: Optional[list[Guest]] = Field(None, max_length=1000)


def _today() -> str:
    return now().astimezone(TZ).strftime("%Y-%m-%d")


def _late(i: dict) -> bool:
    return bool(i.get("due")) and not i.get("done") and i["due"] < _today()


def _text(i: dict, lang: str) -> str:
    return i.get("text") or (i.get("en") if lang == "en" else "") or i.get("el") or ""


def _sec(i: dict, lang: str) -> str:
    return GROUPS[i["g"]][lang == "en"] if i.get("g") in GROUPS else (i.get("group") or "")


def _dmy(d: str) -> str:
    return f"{d[8:10]}/{d[5:7]}/{d[0:4]}" if d else ""


def _is(i: dict, name: str, email: str) -> bool:
    """Whether this person is responsible for the action: by e-mail where there is one, otherwise by name."""
    m = (i.get("owner_email") or "").lower()
    return bool(i.get("owner")) and (m == email.lower() if m and email else i["owner"] == name)


def _label(i: dict) -> str:
    return i.get("el") or i.get("text") or ""


def _out(e: Event, full: bool = True, posts: int = 0) -> dict:
    cl, at = e.checklist or [], e.attendees or []
    d = {"id": e.id, "title": e.title, "kind": e.kind, "starts_at": iso(e.starts_at), "ends_at": iso(e.ends_at), "place": e.place, "unit_key": e.unit_key,
         "organiser": e.organiser, "speaker": e.speaker, "status": e.status, "done": sum(1 for i in cl if i.get("done")), "todo": len(cl), "late": sum(1 for i in cl if _late(i)),
         "guests": len(at), "coming": sum(1 for a in at if a.get("status") in ("yes", "came")), "posts": posts}
    d["folder_id"] = e.folder_id
    if full:
        d.update({"notes": e.notes, "keywords": e.keywords, "summary": e.summary, "checklist": cl, "attendees": at, "created_by": e.created_by, "created_at": iso(e.created_at)})
    return d


def _get(db: Session, eid: int) -> Event:
    e = db.get(Event, eid)
    if not e:
        raise HTTPException(404, "Event not found")
    return e


def _fill(db: Session, e: Event, body: EventIn, user: User, new: bool):
    sent = body.model_fields_set
    if new or "title" in sent:
        if len(body.title.strip()) < 3:
            raise HTTPException(422, "title: at least 3 characters")
        e.title = body.title.strip()
    if new or "starts_at" in sent:
        if not body.starts_at:
            raise HTTPException(422, "starts_at is required")
        e.starts_at = body.starts_at
    if "ends_at" in sent:
        e.ends_at = body.ends_at
    if e.ends_at and e.ends_at < e.starts_at:
        raise HTTPException(422, "The event ends before it starts")
    if "kind" in sent:
        if body.kind not in KINDS:
            raise HTTPException(422, "Unknown kind")
        e.kind = body.kind
    if "status" in sent:
        if body.status not in STATUSES:
            raise HTTPException(422, "Unknown status")
        e.status = body.status
    if "unit_key" in sent:
        if not db.get(Unit, body.unit_key):
            raise HTTPException(422, "Unknown unit")
        e.unit_key = body.unit_key
    for f in ("place", "organiser", "speaker", "notes", "keywords", "summary"):
        if f in sent:
            setattr(e, f, getattr(body, f).strip())
    if body.attendees is not None:
        # the date an invitation draft was made for a guest is kept by the server, not taken from the screen
        gkey = lambda a: (a.get("email") or a.get("name") or "").lower()  # noqa: E731
        mailed = {gkey(a): a["mailed"] for a in (e.attendees or []) if a.get("mailed")}
        e.attendees = [{**g.model_dump(), **({"mailed": mailed[gkey(g.model_dump())]} if gkey(g.model_dump()) in mailed else {})} for g in body.attendees]
    if body.checklist is not None:
        was = {_label(i): i for i in (e.checklist or [])}
        rows = []
        for it in body.checklist:
            i = it.model_dump()
            if not _label(i).strip():
                continue
            old = was.get(_label(i), {})
            # who ticked an item and when is set here, not by the browser
            i["by"], i["at"] = (old.get("by") or user.name, old.get("at") or iso(now())) if i["done"] and old.get("done") else ((user.name, iso(now())) if i["done"] else ("", None))
            rows.append(i)
        e.checklist = rows
    elif new:
        e.checklist = default_checklist(e.kind, db)


@router.get("/events")
def list_events(when: str = "upcoming", start: Optional[date] = None, end: Optional[date] = None, user: User = Depends(view), db: Session = Depends(get_db)):
    """The register. Upcoming events soonest first, past ones newest first; start and end give the events of a period, for the calendar."""
    q = select(Event)
    midnight = datetime.combine(datetime.now(TZ).date(), datetime.min.time(), TZ)
    if start or end:
        if start:
            q = q.where(Event.starts_at >= datetime.combine(start, datetime.min.time(), TZ))
        if end:
            q = q.where(Event.starts_at < datetime.combine(end + timedelta(days=1), datetime.min.time(), TZ))
        q = q.order_by(Event.starts_at)
    elif when == "past":
        q = q.where(Event.starts_at < midnight).order_by(Event.starts_at.desc())
    elif when == "upcoming":
        q = q.where(Event.starts_at >= midnight).order_by(Event.starts_at)
    else:
        raise HTTPException(422, "when: upcoming or past")
    rows = db.scalars(q.limit(500)).all()
    n = dict(db.execute(select(Post.event_id, func.count()).where(Post.event_id.in_([e.id for e in rows])).group_by(Post.event_id)).all()) if rows else {}
    return [_out(e, False, n.get(e.id, 0)) for e in rows]


@router.post("/events", status_code=201)
def add_event(body: EventIn, user: User = Depends(edit), db: Session = Depends(get_db)):
    e = Event(created_by=user.email)
    _fill(db, e, body, user, True)
    db.add(e)
    db.flush()
    audit.log(db, user, "event.create", "event", e.id, None, {"title": e.title, "starts_at": iso(e.starts_at), "guests": len(e.attendees or [])})   # no names of guests
    db.commit()
    return _out(e)


@router.post("/events/mail")
async def from_mail(file: UploadFile = File(...), user: User = Depends(edit), db: Session = Depends(get_db)):
    """Reads an invitation dragged from Outlook (.msg, or .eml) and returns the fields of a new event. Nothing is stored: the person checks the form and saves."""
    data = await file.read(MAX_MAIL + 1)
    if len(data) > MAX_MAIL:
        raise HTTPException(413, "The file is larger than 25 MB")
    try:
        try:
            m = mailfile.meeting(data)
        except mailfile.NotMail:
            m = {**mailfile.parse(data, file.filename or ""), "place": "", "starts_at": None, "ends_at": None, "invited": [], "is_meeting": False}
    except mailfile.NotMail:
        raise HTTPException(422, "NOT_MAIL")
    title = re.sub(r"^\s*((re|fw|fwd|απ|πρθ|προωθ)\s*:\s*)+", "", m["subject"] or "", flags=re.I).strip()
    body = (m.get("body") or "").replace("\r", "")
    cut = body.find("Το περιεχόμενο αυτής")   # the Organisation's e-mail disclaimer
    notes = re.sub(r"\n\s*\n+", "\n\n", body[:cut] if cut >= 0 else body).strip()
    seen, guests = set(), []
    for p in m["invited"]:
        key = (p["email"] or p["name"]).lower()
        if p["name"] and key not in seen:
            seen.add(key)
            who = re.fullmatch(r"(.+?)\s*\((.+)\)", p["name"])   # the address book writes "Name (Office)"
            guests.append({"name": who.group(1) if who else p["name"], "org": who.group(2) if who else "", "email": p["email"] if re.fullmatch(r"\S+@\S+\.\S+", p["email"] or "") else "", "status": "invited"})
    audit.log(db, user, "event.mail", "event", None, None, {"bytes": len(data), "meeting": bool(m["is_meeting"]), "guests": len(guests)})   # no names, no text
    db.commit()
    return {"title": title[:300], "kind": guess_kind(title), "starts_at": iso(m["starts_at"]), "ends_at": iso(m["ends_at"]), "place": (m["place"] or "")[:300],
            "organiser": (m.get("from_name") or "")[:200], "notes": notes[:6000], "attendees": guests, "is_meeting": bool(m["is_meeting"])}


@router.get("/events/folders")
def event_folders(user: User = Depends(auth.require("lib.view")), db: Session = Depends(get_db)):
    """For the media library: the folders inside the team folder "Events", newest event first, each with its date and a picture to show."""
    top = db.scalar(select(Folder).where(Folder.shared.is_(True), Folder.parent_id.is_(None), Folder.shelf == "", Folder.name == TEAM_FOLDER[0]))
    if not top:
        return {"top": None, "events": []}
    subs = db.scalars(select(Folder).where(Folder.parent_id == top.id)).all()
    by_folder = {e.folder_id: e for e in db.scalars(select(Event).where(Event.folder_id.in_([f.id for f in subs] or [0])))}
    files: dict[int, list] = {}
    for fid, a in db.execute(select(FolderItem.folder_id, Asset).join(Asset, Asset.id == FolderItem.asset_id)
                             .where(FolderItem.folder_id.in_([f.id for f in subs] or [0]), Asset.deleted_at.is_(None)).order_by(Asset.id)):
        files.setdefault(fid, []).append(a)
    out = []
    for f in subs:
        e, mine = by_folder.get(f.id), files.get(f.id, [])
        m = re.match(r"(\d{4}-\d{2}-\d{2}) (.*)", f.name)
        day = e.starts_at.astimezone(TZ).strftime("%Y-%m-%d") if e else (m.group(1) if m else "")
        pic = next((a.id for a in mine if a.kind == "image" and a.thumb_key), None)   # the poster or invitation picture
        out.append({"folder_id": f.id, "event_id": e.id if e else None, "title": e.title if e else (m.group(2) if m else f.name), "day": day, "files": len(mine), "thumb": pic})
    return {"top": top.id, "events": sorted(out, key=lambda x: x["day"], reverse=True)}


@router.get("/events/my-actions")
def my_actions(user: User = Depends(view), db: Session = Depends(get_db)):
    """The open actions of the signed-in user across all events that are not cancelled: overdue first, then by date due, then by event."""
    out = []
    for e in db.scalars(select(Event).where(Event.status != "cancelled", Event.starts_at >= now() - timedelta(days=60)).order_by(Event.starts_at)):
        for i in e.checklist or []:
            if not i.get("done") and _is(i, user.name, user.email):
                out.append({"event_id": e.id, "title": e.title, "starts_at": iso(e.starts_at), "el": _text(i, "el"), "en": _text(i, "en"), "due": i.get("due", ""), "late": _late(i)})
    return sorted(out, key=lambda a: (a["due"] or "9999", a["starts_at"]))[:100]


@router.get("/events/people")
def people(user: User = Depends(edit), db: Session = Depends(get_db)):
    """Everyone who has been a guest at an event in the register, most often invited first: the list to pick guests from."""
    seen: dict[str, dict] = {}
    for e in db.scalars(select(Event).order_by(Event.starts_at.desc()).limit(500)):
        for a in e.attendees or []:
            key = (a.get("email") or a.get("name") or "").strip().lower()
            if not key:
                continue
            p = seen.setdefault(key, {"name": a.get("name", ""), "org": a.get("org", ""), "email": a.get("email", ""), "events": 0})   # the newest event's spelling wins
            p["events"] += 1
    return sorted(seen.values(), key=lambda p: (-p["events"], listen.fold(p["name"])))[:1000]


def _team(db: Session, user: User) -> dict:
    """Who can be made responsible for an action: the people who use eSocial, then others the team has named before, with their e-mail."""
    team = [{"name": u.name, "email": u.email} for u in db.scalars(select(User).where(User.active.is_(True)).order_by(User.name))]
    have, others = {t["email"].lower() for t in team}, {}
    for e in db.scalars(select(Event).order_by(Event.starts_at.desc()).limit(60)):
        for i in e.checklist or []:
            m = (i.get("owner_email") or "").lower()
            if i.get("owner") and m and m not in have and m not in others:
                others[m] = {"name": i["owner"], "email": i["owner_email"], "org": i.get("org", "")}
    return {"team": team, "others": sorted(others.values(), key=lambda p: listen.fold(p["name"])), "me": {"name": user.name, "email": user.email}}


@router.get("/events/{eid}")
def get_event(eid: int, user: User = Depends(view), db: Session = Depends(get_db)):
    e = _get(db, eid)
    # the event's material: what sits in its library folder. A file deleted from the library does not count.
    g = auth.grant(user, "lib.view")
    rows = db.scalars(select(Asset).join(FolderItem, FolderItem.asset_id == Asset.id).where(FolderItem.folder_id == e.folder_id, Asset.deleted_at.is_(None)).order_by(Asset.id)).all() if e.folder_id else []
    material = [asset_out(a) for a in rows if g and (g.full or a.unit_key in g.units | rules.SHARED_UNITS)]
    return {**_out(e, True, db.scalar(select(func.count()).select_from(Post).where(Post.event_id == e.id)) or 0), "files": len(material), "material": material,
            "staff_domains": settings.staff_domains, **_team(db, user),
            "mail": (lambda t: {"files": len(t[0]), "size": sum(a.size or 0 for a in t[0]), "left_out": t[1]})(_mail_files(db, e)),
            "can_edit": bool(auth.grant(user, "events.edit")), "can_library": bool(auth.grant(user, "lib.view"))}


@router.put("/events/{eid}")
def edit_event(eid: int, body: EventIn, user: User = Depends(edit), db: Session = Depends(get_db)):
    e = _get(db, eid)
    before = {"title": e.title, "starts_at": iso(e.starts_at), "status": e.status, "guests": len(e.attendees or []), "done": sum(1 for i in (e.checklist or []) if i.get("done"))}
    _fill(db, e, body, user, False)
    audit.log(db, user, "event.update", "event", e.id, before,
              {"title": e.title, "starts_at": iso(e.starts_at), "status": e.status, "guests": len(e.attendees or []), "done": sum(1 for i in (e.checklist or []) if i.get("done"))})
    db.commit()
    return _out(e)


@router.delete("/events/{eid}", status_code=204)
def delete_event(eid: int, user: User = Depends(edit), db: Session = Depends(get_db)):
    """Removes the event with its checklist and guest list. Posts and statements stay; they only lose the link."""
    e = _get(db, eid)
    audit.log(db, user, "event.delete", "event", e.id, {"title": e.title, "starts_at": iso(e.starts_at)}, None)
    for model in (Post, Statement):
        for row in db.scalars(select(model).where(model.event_id == e.id)):
            row.event_id = None
    db.delete(e)
    db.commit()


@router.get("/events/{eid}/coverage")
def coverage(eid: int, user: User = Depends(view), db: Session = Depends(get_db)):
    """What came of the event: its posts, what was said, and the listening items that name it, from the day before to two weeks after."""
    e = _get(db, eid)
    start, end = e.starts_at - timedelta(days=1), e.starts_at + timedelta(days=AFTER_DAYS + 1)
    posts = db.scalars(select(Post).where(Post.event_id == e.id).order_by(Post.scheduled_at)).all()
    linked = db.scalars(select(Statement).where(Statement.event_id == e.id).order_by(Statement.said_on)).all()
    near = db.scalars(select(Statement).where(Statement.event_id.is_(None), Statement.said_on >= start.astimezone(TZ).date(), Statement.said_on <= end.astimezone(TZ).date())
                      .order_by(Statement.said_on.desc()).limit(50)).all()
    words = [listen.fold(w.strip()) for w in e.keywords.split(",") if len(w.strip()) >= 3]
    hits = []
    if words:
        for r in db.scalars(select(InboxItem).where(InboxItem.kind.in_(("mention", "news")), InboxItem.status != "closed", InboxItem.received_at >= start, InboxItem.received_at < end)
                            .order_by(InboxItem.received_at.desc()).limit(3000)):
            t = listen.fold(r.text or "")
            if any(w in t for w in words):
                hits.append(r)
    tone = {k: sum(1 for r in hits if (r.tone or "") == k) for k in ("pos", "neu", "neg", "")}
    st = lambda s: {"id": s.id, "said_on": s.said_on.isoformat(), "topic": s.topic, "outlet": s.outlet, "channel": s.channel}  # noqa: E731
    return {"from": iso(start), "to": iso(end), "has_keywords": bool(words),
            "posts": [{"id": p.id, "text": (p.text_el or p.text_en)[:200], "status": p.status, "scheduled_at": iso(p.scheduled_at)} for p in posts],
            "statements": [st(s) for s in linked], "near": [st(s) for s in near],
            "mentions": {"n": len(hits), "pos": tone["pos"], "neu": tone["neu"], "neg": tone["neg"], "none": tone[""],
                         "rows": [{"id": r.id, "kind": r.kind, "tone": r.tone or "", "text": (r.text or "")[:300], "author": r.author, "url": r.url, "received_at": iso(r.received_at)} for r in hits[:50]]}}


@router.put("/events/{eid}/statements/{sid}")
def link_statement(eid: int, sid: int, on: bool = True, user: User = Depends(edit), db: Session = Depends(get_db)):
    e, s = _get(db, eid), db.get(Statement, sid)
    if not s or (not on and s.event_id != e.id):
        raise HTTPException(404, "Statement not found")
    s.event_id = e.id if on else None
    db.commit()
    return {"ok": True}


TEAM_FOLDER = ("Εκδηλώσεις", "Events")
MAX_FILE = 100 * 1024 * 1024
MAIL_MAX = 20 * 1024 * 1024   # the material attached to an invitation draft: mail servers usually stop at 20 to 25 MB


def _mail_files(db: Session, e: Event) -> tuple[list[Asset], int]:
    """The event's material that goes with the invitation draft, and how many files were left out because the message would be too large."""
    rows = db.scalars(select(Asset).join(FolderItem, FolderItem.asset_id == Asset.id).where(FolderItem.folder_id == e.folder_id, Asset.deleted_at.is_(None)).order_by(Asset.id)).all() if e.folder_id else []
    take, total = [], 0
    for a in rows:
        if a.kind != "video" and total + (a.size or 0) <= MAIL_MAX:
            take.append(a)
            total += a.size or 0
    return take, len(rows) - len(take)


def _folder(db: Session, e: Event) -> Folder:
    """The event's own folder in the library, under the team folder "Events". Made the first time a file is added."""
    f = db.get(Folder, e.folder_id) if e.folder_id else None
    if f:
        return f
    top = db.scalar(select(Folder).where(Folder.shared.is_(True), Folder.parent_id.is_(None), Folder.shelf == "", Folder.name == TEAM_FOLDER[0]))
    if not top:
        top = Folder(owner_id=None, parent_id=None, name=TEAM_FOLDER[0], name_en=TEAM_FOLDER[1], shared=True)
        db.add(top)
        db.flush()
    f = Folder(owner_id=None, parent_id=top.id, name=f"{e.starts_at.astimezone(TZ).strftime('%Y-%m-%d')} {e.title}"[:80], shared=True)
    db.add(f)
    db.flush()
    e.folder_id = f.id
    return f


class FromLibrary(BaseModel):
    asset_ids: list[int] = Field(min_length=1, max_length=50)


@router.post("/events/{eid}/library")
def add_from_library(eid: int, body: FromLibrary, user: User = Depends(edit), db: Session = Depends(get_db)):
    """Puts files that are already in the media library into the event's folder. The files are not copied."""
    e = _get(db, eid)
    g = auth.grant(user, "lib.view")
    if not g:
        raise HTTPException(403, "Needs the right to see the media library")
    folder, added, skipped = None, 0, 0
    for aid in dict.fromkeys(body.asset_ids):
        a = db.get(Asset, aid)
        if not a or a.deleted_at or not (g.full or a.unit_key in g.units | rules.SHARED_UNITS):
            raise HTTPException(404, "File not found")
        folder = folder or _folder(db, e)
        if db.get(FolderItem, (folder.id, a.id)):
            skipped += 1
            continue
        db.add(FolderItem(folder_id=folder.id, asset_id=a.id))
        added += 1
    if added:
        audit.log(db, user, "event.library", "event", e.id, None, {"files": added, "folder_id": folder.id})
    return {"added": added, "skipped": skipped, "folder_id": folder.id if folder else e.folder_id}


@router.delete("/events/{eid}/library/{asset_id}", status_code=204)
def take_from_event(eid: int, asset_id: int, user: User = Depends(edit), db: Session = Depends(get_db)):
    """Takes a file out of the event's folder. The file stays in the library."""
    e = _get(db, eid)
    it = db.get(FolderItem, (e.folder_id, asset_id)) if e.folder_id else None
    if not it:
        raise HTTPException(404, "File not found")
    db.delete(it)
    audit.log(db, user, "event.library_remove", "event", e.id, {"asset_id": asset_id}, None)


@router.post("/events/{eid}/checklist/file")
async def checklist_from_word(eid: int, file: UploadFile = File(...), user: User = Depends(edit), db: Session = Depends(get_db)):
    """Reads the team's checklist from a Word document: a table with the action, the organisation or service and the person responsible.
    A row with nothing but the first cell is the heading of a section. It becomes the event's checklist; ticks on actions with the same wording stay."""
    e = _get(db, eid)
    data = await file.read(10 * 1024 * 1024 + 1)
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, "The file is larger than 10 MB")
    try:
        tables = mailfile.docx_tables(data)
    except mailfile.NotMail:
        raise HTTPException(422, "NOT_WORD")
    was = {_label(i): i for i in (e.checklist or [])}
    rows, group = [], ""
    for cells in (r for t in tables for r in t):
        cells = [" ".join(c.split()) for c in cells] + ["", "", ""]
        action, org, owner = cells[0][:200], cells[1][:120], cells[2][:120]
        if not action or listen.fold(action).replace("ς", "σ") in ("δρασεισ", "δραση", "ενεργειεσ", "ενεργεια", "actions", "action"):   # the heading row of the table
            continue
        if not org and not owner:
            group = action[:80]
            continue
        old = was.get(action, {})
        rows.append({"el": "", "en": "", "text": action, "g": "", "group": group, "owner": owner, "owner_email": old.get("owner_email", "") if old.get("owner") == owner else "", "org": org, "due": old.get("due", ""), "done": bool(old.get("done")), "by": old.get("by", ""), "at": old.get("at")})
    if not rows:
        raise HTTPException(422, "NO_ROWS")
    e.checklist = rows[:80]
    audit.log(db, user, "event.checklist_import", "event", e.id, None, {"rows": len(e.checklist)})   # no names
    return {"rows": len(e.checklist)}


@router.post("/events/{eid}/files")
async def add_files(eid: int, file: UploadFile = File(...), user: User = Depends(edit), db: Session = Depends(get_db)):
    """Files the event's material in the library, in the event's folder: a poster, the invitation, the programme, photos.
    From an Outlook invitation (.msg) its attachments are filed, not the message. Video goes through the library, where captions are asked for."""
    e = _get(db, eid)
    data = await file.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise HTTPException(413, "The file is larger than 100 MB")
    name = (file.filename or "file").replace("\\", "/").rsplit("/", 1)[-1]
    if name.lower().endswith(".msg"):
        try:
            items = mailfile.attachments(data)
        except mailfile.NotMail:
            raise HTTPException(422, "NOT_MAIL")
    else:
        items = [{"name": name, "data": data}]
    folder, added, skipped = None, 0, 0
    for it in items:
        kind = rules.kind_of(it["name"])
        if not it["data"] or kind == "video":
            skipped += 1
            continue
        folder = folder or _folder(db, e)
        same = db.scalar(select(Asset.id).join(FolderItem, FolderItem.asset_id == Asset.id).where(FolderItem.folder_id == folder.id, Asset.filename == it["name"], Asset.size == len(it["data"])))
        if same:   # the same invitation dropped a second time
            skipped += 1
            continue
        key = new_key(e.unit_key, it["name"])
        thumb_key = None
        if kind == "image":
            t = _thumb(it["data"])
            if t:
                thumb_key = key.rsplit(".", 1)[0] + "_thumb.jpg"
                store().put(thumb_key, io.BytesIO(t), "image/jpeg")
        mime = {"pdf": "application/pdf"}.get(kind) or mimetypes.guess_type(it["name"])[0] or "application/octet-stream"
        store().put(key, io.BytesIO(it["data"]), mime)
        title = it["name"].rsplit(".", 1)[0][:300]
        a = Asset(name_el=title, storage_key=key, thumb_key=thumb_key, filename=it["name"], mime=mime, kind=kind, size=len(it["data"]), source="pc", tags=["εκδήλωση"],
                  unit_key=e.unit_key, alt_el=f"Υλικό της εκδήλωσης «{e.title}»"[:500], alt_en=f"Material of the event \"{e.title}\""[:500], has_people=False, uploaded_by=user.id,
                  convert_status="pending" if convert.needed(it["name"], kind) else "none")
        db.add(a)
        db.flush()
        db.add(FolderItem(folder_id=folder.id, asset_id=a.id))
        audit.log(db, user, "asset.upload", "asset", a.id, None, {"name": a.name_el, "file": a.filename, "size": a.size, "unit": a.unit_key, "event": e.id})
        added += 1
    db.commit()
    return {"added": added, "skipped": skipped, "folder_id": e.folder_id}


def _when(e: Event, lang: str) -> tuple[str, str]:
    a = e.starts_at.astimezone(TZ)
    day = f"{DAYS[lang][a.weekday()]} {a.strftime('%d/%m/%Y')}"
    hours = a.strftime("%H:%M") + (f" - {e.ends_at.astimezone(TZ).strftime('%H:%M')}" if e.ends_at else "")
    return day, hours


@router.get("/events/{eid}/invitation")
def invitation(eid: int, lang: str = "el", only: str = "", attach: bool = True, user: User = Depends(edit), db: Session = Depends(get_db)):
    """An unsent e-mail (.eml) that Outlook opens as a draft: the guests in Bcc, the subject and a first text. eSocial sends nothing."""
    e = _get(db, eid)
    lang = "en" if lang == "en" else "el"
    # only=new: the guests added since the last draft, so that nobody is invited twice
    to = sorted({a["email"] for a in (e.attendees or []) if a.get("email") and a.get("status") != "no" and not (only == "new" and a.get("mailed"))})
    if not to:
        raise HTTPException(409, "NO_ADDRESSES")
    day, hours = _when(e, lang)
    if lang == "el":
        subject = f"Πρόσκληση: {e.title}"
        text = (f"Αγαπητή κυρία, αγαπητέ κύριε,\n\nΟ Οργανισμός Κρατικών Υπηρεσιών Υγείας σάς προσκαλεί στην εκδήλωση «{e.title}».\n\n"
                f"Ημερομηνία: {day}\nΏρα: {hours}\nΧώρος: {e.place or '[συμπληρώστε]'}\n\n"
                "Παρακαλούμε να επιβεβαιώσετε την παρουσία σας με απάντηση σε αυτό το μήνυμα.\n\nΜε εκτίμηση,\n")
    else:
        subject = f"Invitation: {e.title}"
        text = (f"Dear Madam, dear Sir,\n\nThe State Health Services Organisation invites you to the event \"{e.title}\".\n\n"
                f"Date: {day}\nTime: {hours}\nVenue: {e.place or '[to be completed]'}\n\n"
                "Please reply to this message to confirm that you will attend.\n\nYours faithfully,\n")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["Bcc"] = ", ".join(to)   # guests do not see each other's addresses
    msg["X-Unsent"] = "1"        # Outlook opens the file as a message to be sent, not as one received
    msg.set_content(text, charset="utf-8")
    # the calendar file goes with the invitation, so that a guest adds the event to their calendar with one click
    msg.add_attachment(_ics(e, lang), maintype="text", subtype="calendar", filename="event.ics" if lang == "en" else "ekdilosi.ics")
    files = _mail_files(db, e)[0] if attach else []
    for a in files:   # the event's material goes with the invitation
        main, _, sub = (a.mime or "application/octet-stream").partition("/")
        msg.add_attachment(b"".join(store().stream(a.storage_key)), maintype=main or "application", subtype=sub or "octet-stream", filename=a.filename or a.name_el)
    today = now().astimezone(TZ).strftime("%Y-%m-%d")
    e.attendees = [{**a, "mailed": a.get("mailed") or today} if a.get("email") in to else a for a in (e.attendees or [])]   # a new list, so that the change is saved
    audit.log(db, user, "event.invitation", "event", e.id, None, {"addresses": len(to), "lang": lang, "only_new": only == "new", "files": len(files)})
    db.commit()
    return Response(mailer.draft_bytes(msg), media_type="message/rfc822", headers={"Content-Disposition": f'attachment; filename="invitation-{e.id}.eml"'})


@router.get("/events/{eid}/reminder")
def reminder(eid: int, who: str, lang: str = "el", user: User = Depends(edit), db: Session = Depends(get_db)):
    """An unsent e-mail (.eml) to one responsible person, with the actions they still have open for this event. eSocial sends nothing."""
    e = _get(db, eid)
    lang = "en" if lang == "en" else "el"
    mine = [i for i in (e.checklist or []) if not i.get("done") and (i.get("owner_email") or "").lower() == who.strip().lower() and i.get("owner")]
    if not mine:
        raise HTTPException(409, "NO_OPEN")
    day, hours = _when(e, lang)
    mine.sort(key=lambda i: i.get("due") or "9999")
    if lang == "el":
        lines = [f"- {_text(i, lang)}" + (f" (έως {_dmy(i['due'])}{', έχει λήξει' if _late(i) else ''})" if i.get("due") else "") for i in mine]
        subject = f"Εκκρεμείς ενέργειες: {e.title}"
        text = (f"Καλημέρα,\n\nΓια την εκδήλωση «{e.title}» ({day}, {hours}{', ' + e.place if e.place else ''}) εκκρεμούν οι πιο κάτω ενέργειες με υπεύθυνο εσάς:\n\n"
                + "\n".join(lines) + "\n\nΠαρακαλώ ενημερώστε με μόλις ολοκληρωθούν ή αν χρειάζεστε κάτι.\n\nΕυχαριστώ,\n")
    else:
        lines = [f"- {_text(i, lang)}" + (f" (by {_dmy(i['due'])}{', overdue' if _late(i) else ''})" if i.get("due") else "") for i in mine]
        subject = f"Open actions: {e.title}"
        text = (f"Good morning,\n\nFor the event \"{e.title}\" ({day}, {hours}{', ' + e.place if e.place else ''}) the actions below are still open in your name:\n\n"
                + "\n".join(lines) + "\n\nPlease let me know when they are done or if you need anything.\n\nThank you,\n")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["To"] = mine[0]["owner_email"]
    msg["X-Unsent"] = "1"
    msg.set_content(text, charset="utf-8")
    audit.log(db, user, "event.reminder", "event", e.id, None, {"actions": len(mine), "lang": lang})   # no names
    db.commit()
    return Response(mailer.draft_bytes(msg), media_type="message/rfc822", headers={"Content-Disposition": f'attachment; filename="reminder-{e.id}.eml"'})


@router.get("/events/{eid}/checklist.xlsx")
def checklist_xlsx(eid: int, lang: str = "el", user: User = Depends(view), db: Session = Depends(get_db)):
    """The checklist as an Excel file, for people who do not use eSocial. The totals are formulas over the rows."""
    import io
    from datetime import date as D

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    e = _get(db, eid)
    lang = "en" if lang == "en" else "el"
    T = (lambda el, en: en) if lang == "en" else (lambda el, en: el)
    yes, no = T("Ναι", "Yes"), T("Όχι", "No")
    wb = Workbook()
    ws = wb.active
    ws.title = T("Λίστα ελέγχου", "Checklist")
    F = lambda **k: Font(name="Arial", size=10, **k)  # noqa: E731
    line = Border(bottom=Side(style="thin", color="D0D7DE"))
    day, hours = _when(e, lang)
    ws["A1"], ws["A2"] = T("ΛΙΣΤΑ ΕΛΕΓΧΟΥ", "CHECKLIST"), e.title
    ws["A3"] = f"{day}, {hours}" + (f", {e.place}" if e.place else "")
    ws["A1"].font, ws["A2"].font, ws["A3"].font = Font(name="Arial", size=14, bold=True, color="1B75BB"), F(bold=True), F()
    head = [T("Ενότητα", "Section"), T("Δράση", "Action"), T("Οργανισμός / Υπηρεσία", "Organisation / Service"), T("Υπεύθυνο άτομο", "Person responsible"), "E-mail",
            T("Προθεσμία", "Due"), T("Έγινε", "Done"), T("Σημειώθηκε από", "Ticked by")]
    H, first = 10, 11
    for c, t in enumerate(head, 1):
        x = ws.cell(H, c, t)
        x.font, x.fill, x.alignment = F(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1B75BB"), Alignment(vertical="center", wrap_text=True)
    cl = e.checklist or []
    for r, i in enumerate(cl, first):
        vals = [_sec(i, lang), _text(i, lang), i.get("org", ""), i.get("owner", ""), i.get("owner_email", ""), D.fromisoformat(i["due"]) if i.get("due") else None, yes if i.get("done") else no, i.get("by", "")]
        for c, v in enumerate(vals, 1):
            x = ws.cell(r, c, v)
            x.font, x.border, x.alignment = F(), line, Alignment(vertical="top", wrap_text=True)
        ws.cell(r, 6).number_format = "DD/MM/YYYY"
    last = max(first, first + len(cl) - 1)
    rng = lambda col: f"{col}{first}:{col}{last}"  # noqa: E731
    # the totals are worked out by Excel from the rows, so they stay right when someone edits the file
    for r, (t, f) in enumerate([(T("Ενέργειες", "Actions"), f"=COUNTA({rng('B')})"), (T("Έγιναν", "Done"), f'=COUNTIF({rng("G")},"{yes}")'),
                                (T("Εκκρεμούν", "Open"), "=B5-B6"), (T("Εκπρόθεσμες σήμερα", "Overdue today"), f'=COUNTIFS({rng("G")},"{no}",{rng("F")},"<"&TODAY(),{rng("F")},"<>")')], 5):
        ws.cell(r, 1, t).font = F(bold=True)
        ws.cell(r, 2, f).font = F()
        ws.cell(r, 2).alignment = Alignment(horizontal="left")
    for col, w in zip("ABCDEFGH", (22, 46, 24, 26, 30, 13, 9, 22)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = ws.cell(first, 1)
    ws.auto_filter.ref = f"A{H}:H{last}"
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    buf = io.BytesIO()
    wb.save(buf)
    audit.log(db, user, "event.checklist_export", "event", e.id, None, {"rows": len(cl)})
    db.commit()
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="checklist-{e.id}.xlsx"'})


def _ics(e: Event, lang: str) -> bytes:
    """The event as a calendar file. Outlook opens it as an appointment, with date, time, place and text filled in."""
    esc = lambda t: (t or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")  # noqa: E731
    utc = lambda d: d.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")  # noqa: E731
    end = e.ends_at or e.starts_at + timedelta(hours=1)
    org = "Οργανισμός Κρατικών Υπηρεσιών Υγείας" if lang == "el" else "State Health Services Organisation"
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SHSO//eSocial//EL", "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "BEGIN:VEVENT",
             f"UID:esocial-event-{e.id}@{settings.staff_domains[0] if settings.staff_domains else 'esocial'}", f"DTSTAMP:{utc(now())}", f"DTSTART:{utc(e.starts_at)}", f"DTEND:{utc(end)}",
             f"SUMMARY:{esc(e.title)}", f"LOCATION:{esc(e.place)}", f"DESCRIPTION:{esc(org)}", "STATUS:CONFIRMED", "END:VEVENT", "END:VCALENDAR"]
    out = []
    for ln in lines:   # lines longer than 75 bytes are folded
        b = ln.encode("utf-8")
        while len(b) > 73:
            cut = 73
            while (b[cut] & 0xC0) == 0x80:
                cut -= 1
            out.append(b[:cut])
            b = b" " + b[cut:]
        out.append(b)
    return b"\r\n".join(out) + b"\r\n"


@router.get("/events/{eid}/calendar.ics")
def calendar_file(eid: int, lang: str = "el", user: User = Depends(edit), db: Session = Depends(get_db)):
    """The calendar file of the event, for the meeting invitation the user sends from Outlook to the Organisation's staff."""
    e = _get(db, eid)
    audit.log(db, user, "event.calendar", "event", e.id, None, None)
    db.commit()
    return Response(_ics(e, "en" if lang == "en" else "el"), media_type="text/calendar; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="event-{e.id}.ics"'})


@router.get("/events/{eid}/guests.csv")
def guests_csv(eid: int, lang: str = "el", user: User = Depends(view), db: Session = Depends(get_db)):
    """The guest list for the welcome desk, as a file Excel opens."""
    e = _get(db, eid)
    el = lang != "en"
    names = {"invited": ("Προσκλήθηκε", "Invited"), "yes": ("Θα έρθει", "Coming"), "no": ("Δεν θα έρθει", "Not coming"), "came": ("Παρευρέθηκε", "Attended")}
    safe = lambda v: ("'" + v) if v[:1] in "=+-@\t\r" else v  # noqa: E731  a cell that starts like a formula stays text
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Ονοματεπώνυμο", "Φορέας", "E-mail", "Κατάσταση"] if el else ["Name", "Organisation", "E-mail", "Status"])
    for a in sorted(e.attendees or [], key=lambda a: listen.fold(a.get("name", ""))):
        w.writerow([safe(a.get("name", "")), safe(a.get("org", "")), safe(a.get("email", "")), names.get(a.get("status", "invited"), names["invited"])[0 if el else 1]])
    audit.log(db, user, "event.guests_export", "event", e.id, None, {"rows": len(e.attendees or [])})
    db.commit()
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="guests-{e.id}.csv"'})
