"""Key calendar dates (the health days of the calendar): which ones are coming with no post planned, the reminder
e-mail to editors and approvers, and a proposed text for the post."""
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import audit
from .common import TZ, today
from .config import settings
from .models import AppSetting, HealthDay, Post, User, UserRole

SENT_KEY = "_keydays_day"
HOUR = 8  # Cyprus time; the e-mail goes with the first worker tick after this hour
GAP = "[να συμπληρωθεί"


def leads() -> list[int]:
    """Days ahead on which the e-mail goes out, longest first. Bad input falls back to 7 and 2."""
    try:
        got = sorted({int(x) for x in settings.keydate_days.split(",") if x.strip()}, reverse=True)
    except ValueError:
        got = []
    return [n for n in got if 0 <= n <= 60][:4] or [7, 2]


def _next(h: HealthDay, t: date) -> date | None:
    for year in (t.year, t.year + 1):
        try:
            d = date(year, h.month, h.day)
        except ValueError:  # 29 February in a common year
            continue
        if d >= t:
            return d
    return None


def upcoming(db: Session, t: date | None = None) -> list[dict]:
    """Calendar dates within the longest lead time that have no post made for them. A post counts once it is linked to
    the date (the tick on the post's screen) and scheduled in the 30 days up to it."""
    t = t or today()
    horizon = max(leads())
    out = []
    for h in db.scalars(select(HealthDay)):
        d = _next(h, t)
        if d is None or (d - t).days > horizon:
            continue
        end = datetime(d.year, d.month, d.day, tzinfo=TZ) + timedelta(days=1)
        planned = db.scalar(select(Post.id).where(Post.health_day_id == h.id, Post.scheduled_at >= end - timedelta(days=31), Post.scheduled_at < end).limit(1))
        if not planned:
            out.append({"id": h.id, "name_el": h.name_el, "name_en": h.name_en, "date": d.isoformat(), "days": (d - t).days})
    return sorted(out, key=lambda x: (x["days"], x["name_el"]))


def when(days: int, el: bool = True) -> str:
    if days == 0:
        return "Σήμερα" if el else "Today"
    if days == 1:
        return "Αύριο" if el else "Tomorrow"
    return f"Σε {days} ημέρες" if el else f"In {days} days"


def send(db: Session, at: datetime | None = None) -> int | None:
    """Once a day: one e-mail to every active editor and approver listing the dates that are exactly a lead time away and
    still have no post. Returns how many dates were listed, or None when switched off, too early, or done today."""
    from . import mailer

    local = (at or datetime.now(TZ)).astimezone(TZ)
    if not settings.keydate_remind or local.hour < HOUR:
        return None
    mark = db.get(AppSetting, SENT_KEY)
    if mark and mark.value == local.date().isoformat():
        return None
    rows = [r for r in upcoming(db, local.date()) if r["days"] in leads()]
    if rows:
        people = db.scalars(select(User).join(UserRole).where(UserRole.role.in_(("editor", "approver")), User.active)).unique().all()
        dmy = lambda s: f"{s[8:10]}/{s[5:7]}/{s[:4]}"  # noqa: E731
        subject = "eSocial: ημέρες του ημερολογίου χωρίς ανάρτηση / calendar dates with no post yet"
        body = ("Οι ημέρες αυτές πλησιάζουν και δεν έχει προγραμματιστεί ανάρτηση:\n\n"
                + "\n".join(f"- {dmy(r['date'])}, {when(r['days']).lower()}: {r['name_el']}" for r in rows)
                + "\n\nΣτην Επισκόπηση του eSocial, το «Προτεινόμενη ανάρτηση» ανοίγει πρόχειρο με την ημερομηνία και ένα κείμενο για έλεγχο.\n\n"
                + "These dates are coming up and no post is planned:\n\n"
                + "\n".join(f"- {dmy(r['date'])}, {when(r['days'], False).lower()}: {r['name_en'] or r['name_el']}" for r in rows)
                + f"\n\n{settings.public_url}/#/overview")
        for u in {u.email: u for u in people if u.email}.values():
            mailer.send(db, u.email, subject, body)
        audit.log(db, None, "keydate.reminder", "health_day", None, None, {"dates": [r["date"] for r in rows], "to": len(people)}, actor="eSocial")
    if mark:
        mark.value = local.date().isoformat()
    else:
        db.add(AppSetting(key=SENT_KEY, value=local.date().isoformat()))
    db.flush()
    return len(rows)


def proposal(db: Session, h: HealthDay, brand: str = "") -> dict:
    """A first text for the post. With the assistant connected it writes one; otherwise a starter line with a gap to fill."""
    from . import ai

    d = _next(h, today())
    if settings.gateway_url:
        topic = (f"{h.name_el} ({d.strftime('%d/%m/%Y') if d else ''}). An awareness post from a public healthcare provider: say what the day is about in one "
                 f"sentence and give one practical piece of advice for the public. Do not state figures, statistics or the name of any service or "
                 f"hospital; where one would be needed, write {GAP}: …] so that the editor fills it in.")
        out = ai.run("draft", topic, brand=brand, lang="Greek")
        return {"text": out["text"], "stub": False}
    return {"text": f"{h.name_el}.\n\n{GAP}: το μήνυμα του ΟΚΥπΥ για την ημέρα και πού μπορεί να απευθυνθεί ο πολίτης]", "stub": True}
