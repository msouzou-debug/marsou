"""The spokesperson's desk: the media picture for a period, the weekly summary for management, and what the daily
brief says about journalists' enquiries. Statements, questions and answers and enquiries are typed by people; nothing
here is sent to a network or to a journalist."""
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from . import audit, inbox
from .common import TZ
from .config import settings
from .db import now
from .models import AppSetting, Enquiry, InboxItem, Statement

WEEK_KEY = "_weekly_day"


def _dmy(d: datetime) -> str:
    return d.astimezone(TZ).strftime("%d/%m/%Y")


def _count(db: Session, start: datetime, end: datetime) -> dict:
    rows = db.scalars(select(InboxItem).where(InboxItem.kind.in_(("mention", "news")), InboxItem.status != "closed", InboxItem.received_at >= start, InboxItem.received_at < end)).all()
    tone = {k: sum(1 for r in rows if (r.tone or "") == k) for k in ("neg", "neu", "pos", "")}
    topics = [{"topic": t, "n": n} for t, n in ((t, sum(1 for r in rows if inbox.needle(t) in inbox.fold(r.text))) for t in inbox.topics()) if n]
    src: dict[str, int] = {}
    for r in rows:
        k = (r.author or "").strip() or (r.network or "") or "—"
        src[k] = src.get(k, 0) + 1
    return {"total": len(rows), "tone": tone, "topics": sorted(topics, key=lambda x: -x["n"]),
            "sources": [{"name": k, "n": v} for k, v in sorted(src.items(), key=lambda x: -x[1])[:8]], "rows": rows}


def enquiry_counts(db: Session, start: datetime, end: datetime, at: datetime | None = None) -> dict:
    at = at or now()
    open_rows = db.scalars(select(Enquiry).where(Enquiry.status == "open").order_by(Enquiry.deadline.is_(None), Enquiry.deadline)).all()
    return {"received": len(db.scalars(select(Enquiry.id).where(Enquiry.received_at >= start, Enquiry.received_at < end)).all()),
            "answered": len(db.scalars(select(Enquiry.id).where(Enquiry.status == "answered", Enquiry.closed_at >= start, Enquiry.closed_at < end)).all()),
            "open": len(open_rows), "overdue": sum(1 for e in open_rows if e.deadline and e.deadline < at),
            "due_24h": sum(1 for e in open_rows if e.deadline and at <= e.deadline < at + timedelta(hours=24)), "rows": open_rows}


def summary(db: Session, days: int = 7, at: datetime | None = None) -> dict:
    """The period that ends now and the one before it, side by side."""
    at = at or now()
    start, prev = at - timedelta(days=days), at - timedelta(days=2 * days)
    cur, old = _count(db, start, at), _count(db, prev, start)
    rows = sorted(cur.pop("rows"), key=lambda r: r.received_at, reverse=True)
    neg = [r for r in rows if r.tone == "neg"]
    old.pop("rows")
    sts = db.scalars(select(Statement).where(Statement.said_on >= start.astimezone(TZ).date()).order_by(Statement.said_on.desc(), Statement.id.desc())).all()
    enq = enquiry_counts(db, start, at, at)
    enq.pop("rows")
    return {"days": days, "from": start, "to": at, "now": cur, "before": {"total": old["total"], "tone": old["tone"]},
            "negative": neg[:20], "items": rows[:300], "statements": sts, "enquiries": enq}


def enquiry_lines(db: Session, at: datetime | None = None) -> str:
    """For the daily brief: what journalists are waiting for, most urgent first. No contact details go in the e-mail."""
    at = at or now()
    rows = enquiry_counts(db, at, at, at)["rows"]
    if not rows:
        return ""
    out = [f"Ανοιχτά ερωτήματα δημοσιογράφων: {len(rows)}."]
    for e in rows[:15]:
        due = "χωρίς προθεσμία" if not e.deadline else ("ΕΚΠΡΟΘΕΣΜΟ, " if e.deadline < at else "") + "έως " + e.deadline.astimezone(TZ).strftime("%d/%m/%Y %H:%M")
        out.append(f"- {e.topic} ({e.outlet or 'μέσο δεν δηλώθηκε'}), {due}")
    return "\n".join(out)


def _diff(a: int, b: int) -> str:
    d = a - b
    return f"{a} ({'+' if d > 0 else ''}{d} σε σχέση με την προηγούμενη εβδομάδα)"


def weekly_text(db: Session, at: datetime | None = None) -> tuple[str, str]:
    s = summary(db, 7, at)
    n, b, e = s["now"], s["before"], s["enquiries"]
    lines = [f"Εβδομάδα {_dmy(s['from'])} έως {_dmy(s['to'])}.", "",
             f"Αναφορές και ειδήσεις για τον ΟΚΥπΥ: {_diff(n['total'], b['total'])}.",
             f"Αρνητικές: {_diff(n['tone']['neg'], b['tone']['neg'])}. Ουδέτερες: {n['tone']['neu']}. Θετικές: {n['tone']['pos']}. Χωρίς εκτίμηση: {n['tone']['']}."]
    if n["topics"]:
        lines += ["", "Θέματα που ακούστηκαν περισσότερο: " + ", ".join(f"{t['topic']} ({t['n']})" for t in n["topics"][:6]) + "."]
    if n["sources"]:
        lines += ["Πηγές με τις περισσότερες αναφορές: " + ", ".join(f"{x['name']} ({x['n']})" for x in n["sources"][:5]) + "."]
    lines += ["", f"Δηλώσεις του Οργανισμού: {len(s['statements'])}."]
    lines += [f"- {x.said_on.strftime('%d/%m/%Y')}, {x.topic}" + (f" ({x.outlet})" if x.outlet else "") for x in s["statements"][:10]]
    lines += ["", f"Ερωτήματα δημοσιογράφων: ήρθαν {e['received']}, απαντήθηκαν {e['answered']}, ανοιχτά {e['open']}, εκπρόθεσμα {e['overdue']}."]
    if s["negative"]:
        lines += ["", "Οι πιο πρόσφατες αρνητικές αναφορές:", inbox._lines(s["negative"][:5])]
    lines += ["", "Ο τόνος είναι εκτίμηση του βοηθού και δείχνει τάση, δεν είναι μέτρηση.", f"Περισσότερα: {settings.public_url}/#/spokes"]
    return f"eSocial: εβδομαδιαία σύνοψη για τα μέσα, {_dmy(s['from'])} έως {_dmy(s['to'])}", "\n".join(lines)


def recipients() -> list[str]:
    return list(dict.fromkeys(a.strip() for a in settings.weekly_summary_to.split(",") if a.strip()))


def send_weekly(db: Session, at: datetime | None = None, force: bool = False) -> int | None:
    """Mondays, at or after the brief hour (Cyprus time), once. Returns how many addresses it went to."""
    from . import mailer

    at = at or now()
    local, to = at.astimezone(TZ), recipients()
    if not to or (not force and not (settings.weekly_summary and local.weekday() == 0 and local.hour >= settings.brief_hour)):
        return None
    mark, day = db.get(AppSetting, WEEK_KEY), local.date().isoformat()
    if not force and mark and mark.value == day:
        return None
    subject, body = weekly_text(db, at)
    for a in to:
        mailer.send(db, a, subject, body)
    if not force:
        if mark:
            mark.value, mark.updated_at = day, now()
        else:
            db.add(AppSetting(key=WEEK_KEY, value=day, updated_by="eSocial"))
    db.flush()
    return len(to)


def rate(db: Session, batch: int = 20) -> int:
    """The assistant rates the tone of enquiries and statements nobody has rated. Only the subject and the text are sent,
    never the journalist's name, outlet or contact details. A tone set by a person is left alone."""
    n = 0
    for model, action, text_of in ((Enquiry, "tone_enquiry", lambda r: r.topic + ". " + r.question), (Statement, "tone_statement", lambda r: r.topic + ". " + r.text)):
        rows = db.scalars(select(model).where(model.tone == "", model.tone_by == "").order_by(model.id.desc()).limit(batch)).all()
        n += inbox.rate_rows(db, rows, action, text_of)
    return n


def purge(db: Session) -> int:
    """A journalist's name and contact details are blanked once the enquiry has been closed for the retention period."""
    limit = now() - timedelta(days=30 * settings.inbox_keep_months)
    n = db.execute(update(Enquiry).where(Enquiry.status != "open", Enquiry.closed_at < limit, (Enquiry.contact != "") | (Enquiry.journalist != ""))
                   .values(contact="", journalist="")).rowcount
    if n:
        audit.log(db, None, "enquiry.purge", "enquiry", None, None, {"blanked": n, "months": settings.inbox_keep_months}, actor="eSocial")
    return n
