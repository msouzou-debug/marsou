"""Reports that ePulse builds and e-mails by itself. The nightly run (python -m app.sync) calls run_due() after the
data run, so a report goes out the first night its figures are in. Recipients are ePulse users only.

A schedule never sends a period twice and never sends an empty report: it waits, and says on screen what it waits for."""
import json
from datetime import date, timedelta

from sqlalchemy import select

from . import ai, analytics, audit, insights, mail, reports
from .common import today
from .db import SessionLocal, now
from .models import Report, ReportSchedule, Totals, User

KINDS = {"monthly": ("Μηνιαία αναφορά", "Monthly report"), "weekly": ("Εβδομαδιαία αναφορά", "Weekly report"),
         "quarterly": ("Τριμηνιαία αναφορά", "Quarterly report")}
ROBOT = "ePulse (αυτόματη αποστολή)"


def period(freq: str, ref: date) -> tuple[date, date]:
    """The latest closed period before `ref`: last calendar month, or last Monday-to-Sunday week."""
    if freq == "weekly":
        end = ref - timedelta(days=ref.weekday() + 1)
        return end - timedelta(days=6), end
    end = ref.replace(day=1) - timedelta(days=1)
    return end.replace(day=1), end


def due(s: ReportSchedule, ref: date) -> bool:
    """From the chosen day on, until the period has been sent."""
    reached = ref.weekday() >= s.day if s.freq == "weekly" else ref.day >= s.day
    return reached and (s.sent_end is None or s.sent_end < period(s.freq, ref)[1])


def data_state(db, freq: str, start: date, end: date) -> str:
    """ok | wait_data | wait_daily. Real figures only: a schedule never sends demo data."""
    real = Totals.origin != "demo"
    if db.scalar(select(Totals.id).where(Totals.grain == "day", Totals.date == end, real).limit(1)):
        return "ok"
    if freq == "weekly":
        return "wait_daily"
    return "ok" if db.scalar(select(Totals.id).where(Totals.grain == "month", Totals.date == start, real).limit(1)) else "wait_data"


def recipients(db, s: ReportSchedule) -> list[User]:
    ids = [int(i) for i in (s.user_ids or [])][:200]
    return [u for u in db.scalars(select(User).where(User.id.in_(ids), User.active).order_by(User.name)) if "@" in u.email and not u.email.endswith(".invalid")]


def deliver(db, r: Report, to: list[User], sent_by: str) -> int:
    """E-mails a saved report as a PDF. Raises when the mail server refuses."""
    el = r.lang == "el"
    fd = lambda d: d.strftime("%d/%m/%Y")  # noqa: E731
    kind = KINDS.get(r.kind, ("Αναφορά", "Report"))[0 if el else 1]
    demo = ("ΔΟΚΙΜΑΣΤΙΚΑ ΔΕΔΟΜΕΝΑ · " if el else "DEMO DATA · ") if r.demo else ""
    subject = f"{demo}ePulse: {kind} {'ιστοσελίδας' if el else 'for the website'} {fd(r.start)} – {fd(r.end)}"
    text = ((f"Επισυνάπτεται η {kind.lower()} του ePulse για την ιστοσελίδα www.shso.org.cy, περίοδος {fd(r.start)} – {fd(r.end)}.\nΤην έστειλε: {sent_by}."
             + ("\n\nΠΡΟΣΟΧΗ: η αναφορά βασίζεται σε δοκιμαστικά δεδομένα. Δεν είναι μετρήσεις της ιστοσελίδας." if r.demo else ""))
            if el else
            (f"Attached is the ePulse {kind.lower()} for the website www.shso.org.cy, period {fd(r.start)} – {fd(r.end)}.\nSent by: {sent_by}."
             + ("\n\nNOTE: this report is based on demo data. These are not measurements of the website." if r.demo else ""))) + mail.FOOT[r.lang]
    pdf = reports.bi_report_pdf(r.payload["insights"], r.payload["narrative"], r.lang, r.kind, r.created_by)
    return mail.send(db, [u.email for u in to], subject, text, [(f"ePulse_report_{r.start}_{r.end}_{r.lang}.pdf", pdf, "application/pdf")])


def build(db, kind: str, start: date, end: date, lang: str, use_ai: bool, by: str) -> Report:
    payload = insights.build(db, analytics.F(start, end, ui=lang))
    narrative = ai.narrate(db, payload, lang) if use_ai else {"engine": "rules", "summary": payload["summary"][lang], "implications": {}, "rejected": []}
    r = Report(kind=kind, start=start, end=end, lang=lang, engine=narrative["engine"], demo=payload["demo"],
               payload=json.loads(json.dumps({"insights": payload, "narrative": narrative}, default=str)), created_by=by)
    db.add(r)
    db.flush()
    return r


def run_one(db, s: ReportSchedule, ref: date | None = None, actor: str = "schedule") -> str:
    """Checks one schedule for its latest closed period and sends it when everything is in place. Returns the status.
    The caller commits. Nothing is saved unless the e-mail left."""
    start, end = period(s.freq, ref or today())
    s.checked_at = now()
    fd = lambda d: d.strftime("%d/%m/%Y")  # noqa: E731
    span = f"{fd(start)} – {fd(end)}"
    to = recipients(db, s)
    state = data_state(db, s.freq, start, end)
    if not to:
        s.status, s.message = "no_people", ""
    elif state != "ok":
        s.status, s.message = state, span
    elif not mail.configured(db):
        s.status, s.message = "wait_mail", span
    else:
        sp = db.begin_nested()
        try:
            r = build(db, s.freq, start, end, s.lang, s.use_ai, ROBOT)
            n = deliver(db, r, to, f"{ROBOT}: {s.name}")
            sp.commit()
            s.sent_end, s.status, s.message = end, "sent", f"{span} · {n}"
            audit.log(db, None, "schedule.sent", "report_schedule", s.id, {"report": r.id, "start": str(start), "end": str(end), "to_user_ids": sorted(u.id for u in to), "sent": n}, actor=actor)
        except Exception as e:  # the report is not kept, so the next night tries again
            sp.rollback()
            s.status, s.message = "error", f"{span} · {type(e).__name__}: {e}"[:400]
            audit.log(db, None, "schedule.error", "report_schedule", s.id, {"error": s.message}, actor=actor)
    return s.status


def run_due(ref: date | None = None) -> int:
    """Every active schedule whose day has come. One transaction each, so one failure does not stop the rest."""
    ref = ref or today()
    with SessionLocal() as db:
        ids = [s.id for s in db.scalars(select(ReportSchedule).where(ReportSchedule.active)) if due(s, ref)]
    sent = 0
    for i in ids:
        with SessionLocal() as db:
            s = db.get(ReportSchedule, i)
            try:
                sent += run_one(db, s, ref) == "sent"
                db.commit()
            except Exception:
                db.rollback()
    return sent
