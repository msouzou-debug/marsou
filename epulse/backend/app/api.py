"""Everything the screens call, apart from sign-in (auth.py)."""
import os
import threading
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import ai, analytics, audit, demo, insights, mail, reports, schedules, sync, vault
from . import catalog as C
from .auth import can, current_user, hash_password, require, user_out
from .common import iso, today
from .config import settings
from .db import get_db
from .models import AdStat, Annotation, AuditLog, Page, Report, ReportSchedule, SyncRun, Target, Totals, Traffic, User, UserRole
from .users import temp_password

router = APIRouter(prefix="/api")
VERSION = "1.6.0"
MODULES = {"a": ("Συνοπτική εικόνα", "Executive dashboard"), "b": ("Κοινό", "Audience"), "c": ("Υπηρεσίες υγείας", "Healthcare services"),
           "d": ("Ραντεβού και επικοινωνία", "Appointments and contact"), "e": ("Αναζήτηση Google", "Google search"),
           "f": ("Περιεχόμενο και επικοινωνία", "Content and communication"), "g": ("Διαφήμιση", "Advertising"),
           "h": ("Έσοδα και ευκαιρίες", "Revenue and opportunity"), "i": ("Εμπειρία χρήστη", "User experience")}
TARGET_KPIS = ["sessions", "users", "appointment_requests", "key_events", "conversion_rate", "engagement_rate", "ad_budget"]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _opts(table: dict) -> list[dict]:
    return [{"key": k, "el": v[0], "en": v[1]} for k, v in table.items()]


def filt(request: Request, user: User = Depends(require("view"))) -> analytics.F:
    p = request.query_params
    last = today().replace(day=1) - timedelta(days=1)  # default: the last whole month
    try:
        start = date.fromisoformat(p["start"]) if p.get("start") else last.replace(day=1)
        end = date.fromisoformat(p["end"]) if p.get("end") else last
    except ValueError:
        raise HTTPException(422, "Dates must be YYYY-MM-DD")
    if end < start or (end - start).days > 800:
        raise HTTPException(422, "The period must be between 1 and 800 days")
    f = analytics.F(start, end, compare=p.get("compare") if p.get("compare") in ("prev", "yoy", "none") else "prev", ui=p.get("ui") if p.get("ui") in ("el", "en") else user.lang)
    for k, table in (("category", C.CATEGORIES), ("hospital", C.HOSPITALS), ("health_centre", C.HEALTH_CENTRES), ("district", {**C.DISTRICTS, "abroad": 1, "unknown": 1}),
                     ("lang", C.LANGS), ("device", C.DEVICES), ("channel", C.CHANNELS)):
        if p.get(k):
            if p[k] not in table:
                raise HTTPException(422, f"Unknown {k}")
            setattr(f, k, p[k])
    f.campaign = (p.get("campaign") or "")[:160] or None
    return f


# ------------------------------------------------------------------ reference lists
@router.get("/meta")
def meta(user: User = Depends(require("view")), db: Session = Depends(get_db)):
    lo, hi = db.execute(select(func.min(Totals.date), func.max(Totals.date)).where(Totals.grain == "day")).one()
    fm = analytics.file_months(db)
    if fm:  # months loaded from a file count as whole months
        lo, hi = min(lo or fm[0], fm[0]), max(hi or fm[0], analytics.month_end(fm[-1]))
    camps = sorted({c for c in db.scalars(select(Traffic.campaign).distinct()) if c} | {c for c in db.scalars(select(AdStat.campaign).distinct()) if c})
    return {
        "version": VERSION, "env": settings.env, "site": settings.site_url,
        "bounds": {"from": lo.isoformat() if lo else None, "to": hi.isoformat() if hi else None},
        "demo": analytics.origins(db, Totals, Traffic), "file_months": [d.isoformat() for d in fm], "ai": ai.available(db), "mail": mail.configured(db),
        "modules": _opts(MODULES), "roles": _opts(C.ROLES), "target_kpis": TARGET_KPIS,
        "categories": [{"key": k, "el": v[0], "en": v[1], "group": v[2]} for k, v in C.CATEGORIES.items()],
        "hospitals": [{"key": k, "el": v[0], "en": v[1], "district": v[2]} for k, v in C.HOSPITALS.items()],
        "health_centres": [{"key": k, "el": v[0], "en": v[1], "district": v[2]} for k, v in C.HEALTH_CENTRES.items()],
        "districts": _opts(C.DISTRICTS) + [{"key": "abroad", "el": "Εξωτερικό", "en": "Abroad"}],
        "channels": _opts(C.CHANNELS), "devices": _opts(C.DEVICES), "langs": _opts(C.LANGS), "campaigns": camps,
        "events": [{"key": k, "el": v[0], "en": v[1], "ga4": v[2]} for k, v in C.EVENTS.items()],
        "ux_checks": _opts(C.UX_CHECKS), "kpi_labels": {k: {"el": v[0], "en": v[1]} for k, v in reports.KPI_LABELS.items()},
        "missing_labels": {k: {"el": v[0], "en": v[1]} for k, v in reports.MISSING.items()},
        "baseline": {**C.BASELINE, "source": {"el": C.BASELINE["source"][0], "en": C.BASELINE["source"][1]}},
    }


# ------------------------------------------------------------------ modules A to I
@router.get("/module/{key}")
def module(key: str, by: str = "category", f: analytics.F = Depends(filt), db: Session = Depends(get_db)):
    if key not in analytics.MODULES:
        raise HTTPException(404)
    kw = {"by": by if by in ("category", "hospital", "health_centre", "district") else "category"} if key == "c" else {}
    return analytics.run(db, key, f, **kw)


@router.get("/module/{key}/xlsx")
def module_xlsx(key: str, by: str = "category", f: analytics.F = Depends(filt), user: User = Depends(require("export")), db: Session = Depends(get_db)):
    if key not in analytics.MODULES:
        raise HTTPException(404)
    kw = {"by": by if by in ("category", "hospital", "health_centre", "district") else "category"} if key == "c" else {}
    data = analytics.run(db, key, f, **kw)
    title = MODULES[key][0 if f.ui == "el" else 1]
    body = reports.module_xlsx(key, data, f.ui, title, f.active(), user.name)
    audit.log(db, user, "export.xlsx", "module", key, {"start": f.start.isoformat(), "end": f.end.isoformat(), **f.active()})
    return Response(body, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="ePulse_{key.upper()}_{f.start}_{f.end}.xlsx"'})


# ------------------------------------------------------------------ J: findings and reports
@router.get("/insights")
def get_insights(f: analytics.F = Depends(filt), db: Session = Depends(get_db)):
    out = insights.build(db, f)
    out.pop("modules", None)  # the screen needs the findings, not every table again
    return out


class NewReport(BaseModel):
    kind: str = "monthly"   # monthly | quarterly | insights
    start: date
    end: date
    lang: str = "el"
    use_ai: bool = True


def _report_out(r: Report, full: bool = False) -> dict:
    out = {"id": r.id, "kind": r.kind, "start": r.start.isoformat(), "end": r.end.isoformat(), "lang": r.lang, "engine": r.engine, "demo": r.demo,
           "created_at": iso(r.created_at), "created_by": r.created_by}
    if full:
        p = r.payload
        out.update(sections=p["insights"]["sections"], plan=p["insights"]["plan"], narrative=p["narrative"], missing=p["insights"]["missing"],
                   kpis=p["insights"]["modules"]["a"]["kpis"])
    return out


@router.post("/reports")
def create_report(body: NewReport, user: User = Depends(require("report")), db: Session = Depends(get_db)):
    if body.kind not in ("monthly", "quarterly", "insights") or body.lang not in ("el", "en") or body.end < body.start:
        raise HTTPException(422, "Check the kind, language and dates")
    r = schedules.build(db, body.kind, body.start, body.end, body.lang, body.use_ai, user.name)
    audit.log(db, user, "report.create", "report", r.id, {"kind": r.kind, "start": str(r.start), "end": str(r.end), "engine": r.engine, "demo": r.demo})
    return _report_out(r, True)


@router.get("/reports")
def list_reports(user: User = Depends(require("view")), db: Session = Depends(get_db)):
    return [_report_out(r) for r in db.scalars(select(Report).order_by(Report.id.desc()).limit(200))]


@router.get("/reports/{rid}")
def get_report(rid: int, user: User = Depends(require("view")), db: Session = Depends(get_db)):
    r = db.get(Report, rid)
    if not r:
        raise HTTPException(404)
    return _report_out(r, True)


@router.get("/reports/{rid}/pdf")
def report_pdf(rid: int, user: User = Depends(require("export")), db: Session = Depends(get_db)):
    r = db.get(Report, rid)
    if not r:
        raise HTTPException(404)
    body = reports.bi_report_pdf(r.payload["insights"], r.payload["narrative"], r.lang, r.kind, r.created_by)
    audit.log(db, user, "export.pdf", "report", r.id)
    return Response(body, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="ePulse_report_{r.start}_{r.end}_{r.lang}.pdf"'})


class MailAsk(BaseModel):
    user_ids: list[int]


@router.get("/reports-recipients")
def report_recipients(user: User = Depends(require("export")), db: Session = Depends(get_db)):
    return [{"id": u.id, "name": u.name} for u in db.scalars(select(User).where(User.active).order_by(User.name)) if "@" in u.email and not u.email.endswith(".invalid")]


@router.post("/reports/{rid}/email")
def email_report(rid: int, body: MailAsk, user: User = Depends(require("export")), db: Session = Depends(get_db)):
    """Sends the PDF to ePulse users only: a report never leaves by e-mail to an address the administrator has not entered."""
    r = db.get(Report, rid)
    if not r:
        raise HTTPException(404)
    to = list(db.scalars(select(User).where(User.id.in_(body.user_ids[:200]), User.active)))
    if not to:
        raise HTTPException(422, "Choose at least one recipient")
    try:
        n = schedules.deliver(db, r, to, user.name)
    except Exception as e:
        raise HTTPException(502, f"The e-mail was not sent: {type(e).__name__}: {e}"[:300])
    audit.log(db, user, "report.email", "report", r.id, {"to_user_ids": sorted(u.id for u in to), "sent": n})
    return {"sent": n}


@router.delete("/reports/{rid}")
def delete_report(rid: int, user: User = Depends(require("report")), db: Session = Depends(get_db)):
    r = db.get(Report, rid)
    if not r:
        raise HTTPException(404)
    audit.log(db, user, "report.delete", "report", r.id, {"kind": r.kind, "start": str(r.start), "end": str(r.end)})
    db.delete(r)
    return {"ok": True}


# ------------------------------------------------------------------ reports sent by ePulse itself
class ScheduleIn(BaseModel):
    name: str
    freq: str = "monthly"
    day: int = 3
    lang: str = "el"
    use_ai: bool = True
    user_ids: list[int] = []
    active: bool = True


def _schedule_out(db: Session, s: ReportSchedule) -> dict:
    start, end = schedules.period(s.freq, today())
    return {"id": s.id, "name": s.name, "freq": s.freq, "day": s.day, "lang": s.lang, "use_ai": s.use_ai, "active": s.active, "user_ids": s.user_ids or [],
            "recipients": [u.name for u in schedules.recipients(db, s)], "status": s.status, "message": s.message, "checked_at": iso(s.checked_at),
            "sent_end": s.sent_end.isoformat() if s.sent_end else None, "next": {"start": start.isoformat(), "end": end.isoformat()},
            "created_by": s.created_by}


def _schedule_check(body: ScheduleIn) -> None:
    ok_day = 0 <= body.day <= 6 if body.freq == "weekly" else 1 <= body.day <= 28
    if body.freq not in ("weekly", "monthly") or not ok_day or body.lang not in ("el", "en") or not body.name.strip() or not body.user_ids:
        raise HTTPException(422, "Give a name, at least one recipient, and a day: Monday to Sunday for a weekly report, 1 to 28 for a monthly one")


@router.get("/report-schedules")
def list_schedules(user: User = Depends(require("view")), db: Session = Depends(get_db)):
    return [_schedule_out(db, s) for s in db.scalars(select(ReportSchedule).order_by(ReportSchedule.id))]


@router.post("/report-schedules")
def create_schedule(body: ScheduleIn, user: User = Depends(require("report")), db: Session = Depends(get_db)):
    _schedule_check(body)
    s = ReportSchedule(name=body.name.strip()[:120], freq=body.freq, day=body.day, lang=body.lang, use_ai=body.use_ai, user_ids=sorted(set(body.user_ids))[:200],
                       active=body.active, created_by=user.name)
    db.add(s)
    db.flush()
    audit.log(db, user, "schedule.create", "report_schedule", s.id, {"name": s.name, "freq": s.freq, "day": s.day, "to_user_ids": s.user_ids})
    return _schedule_out(db, s)


@router.put("/report-schedules/{sid}")
def update_schedule(sid: int, body: ScheduleIn, user: User = Depends(require("report")), db: Session = Depends(get_db)):
    s = db.get(ReportSchedule, sid)
    if not s:
        raise HTTPException(404)
    _schedule_check(body)
    if s.freq != body.freq:  # another rhythm is another series of periods
        s.sent_end, s.status, s.message = None, "new", ""
    s.name, s.freq, s.day, s.lang, s.use_ai, s.active = body.name.strip()[:120], body.freq, body.day, body.lang, body.use_ai, body.active
    s.user_ids = sorted(set(body.user_ids))[:200]
    audit.log(db, user, "schedule.update", "report_schedule", s.id, {"name": s.name, "freq": s.freq, "day": s.day, "active": s.active, "to_user_ids": s.user_ids})
    return _schedule_out(db, s)


@router.post("/report-schedules/{sid}/run")
def run_schedule(sid: int, user: User = Depends(require("report")), db: Session = Depends(get_db)):
    """Send now: the latest closed period, whatever the day, even if it was sent before. The same checks apply."""
    s = db.get(ReportSchedule, sid)
    if not s:
        raise HTTPException(404)
    schedules.run_one(db, s, actor=user.name)
    return _schedule_out(db, s)


@router.delete("/report-schedules/{sid}")
def delete_schedule(sid: int, user: User = Depends(require("report")), db: Session = Depends(get_db)):
    s = db.get(ReportSchedule, sid)
    if not s:
        raise HTTPException(404)
    audit.log(db, user, "schedule.delete", "report_schedule", s.id, {"name": s.name})
    db.delete(s)
    return {"ok": True}


# ------------------------------------------------------------------ notes on the charts and targets
class Note(BaseModel):
    date: date
    text: str


@router.post("/annotations")
def add_note(body: Note, user: User = Depends(require("annotate")), db: Session = Depends(get_db)):
    if not body.text.strip():
        raise HTTPException(422, "Write the note")
    a = Annotation(date=body.date, text=body.text.strip()[:300], created_by=user.name)
    db.add(a)
    db.flush()
    audit.log(db, user, "annotation.create", "annotation", a.id, {"date": str(a.date), "text": a.text})
    return {"id": a.id}


@router.delete("/annotations/{aid}")
def delete_note(aid: int, user: User = Depends(require("annotate")), db: Session = Depends(get_db)):
    a = db.get(Annotation, aid)
    if a:
        audit.log(db, user, "annotation.delete", "annotation", a.id, {"date": str(a.date), "text": a.text})
        db.delete(a)
    return {"ok": True}


@router.get("/targets")
def get_targets(user: User = Depends(require("view")), db: Session = Depends(get_db)):
    return {t.kpi: t.value for t in db.scalars(select(Target))}


@router.put("/targets")
def put_targets(body: dict[str, Optional[float]], user: User = Depends(require("annotate")), db: Session = Depends(get_db)):
    for k, v in body.items():
        if k not in TARGET_KPIS:
            raise HTTPException(422, f"Unknown indicator: {k}")
        t = db.get(Target, k)
        if v is None or v <= 0:
            if t:
                db.delete(t)
        elif t:
            t.value, t.updated_by = v, user.name
        else:
            db.add(Target(kpi=k, value=v, updated_by=user.name))
    audit.log(db, user, "targets.update", "targets", None, body)
    return {"ok": True}


# ------------------------------------------------------------------ data sources
# What each connection needs from whom. Shown on the Data sources screen and in docs/CONNECTIONS.md.
NEEDS = {
    "ga4": ("Ο διαχειριστής του GA4 (Action Global) προσθέτει το email του λογαριασμού υπηρεσίας ως Viewer στο property και δίνει το Property ID.",
            "The GA4 administrator (Action Global) adds the service account's e-mail as Viewer on the property and gives the Property ID."),
    "gsc": ("Ο ιδιοκτήτης του property στο Search Console προσθέτει το ίδιο email ως χρήστη με πλήρη ή περιορισμένη πρόσβαση.",
            "The owner of the Search Console property adds the same e-mail as a user with full or restricted access."),
    "gads": ("Ο διαχειριστής του Google Ads προσθέτει το ίδιο email ως χρήστη μόνο για ανάγνωση και δίνει το Customer ID. Το Google Ads API πρέπει να είναι ενεργό στο Cloud project του λογαριασμού υπηρεσίας. Το developer token είναι προαιρετικό.",
             "The Google Ads administrator adds the same e-mail as a read-only user and gives the Customer ID. The Google Ads API must be enabled on the service account's Cloud project. The developer token is optional."),
    "meta": ("Στο Meta Business ορίζεται system user με δικαίωμα ads_read στον διαφημιστικό λογαριασμό και εκδίδεται token.",
             "In Meta Business a system user with ads_read on the ad account is created and a token is issued."),
    "catalogue": ("Δεν χρειάζεται κωδικός: διαβάζει το δημόσιο WordPress REST της ιστοσελίδας. Ο διακομιστής πρέπει να φτάνει στο www.shso.org.cy.",
                  "No key needed: it reads the site's public WordPress REST. The server must be able to reach www.shso.org.cy."),
    "check": ("Δεν χρειάζεται κωδικός. Με κλειδί PageSpeed Insights μετρά και την ταχύτητα στο κινητό.",
              "No key needed. With a PageSpeed Insights key it also measures speed on mobile."),
}
# Sources ePulse cannot connect to today. Nothing is estimated in their place.
NOT_CONNECTED = [
    ("booking_system", "Σύστημα ραντεβού", "Booking system", "Ραντεβού που έκλεισαν πραγματικά. Χωρίς αυτό φαίνονται μόνο τα αιτήματα από την ιστοσελίδα. Μέχρι τότε, μηνιαία σύνολα μπορούν να ανεβαίνουν ως αρχείο CSV (συμβάν booking_complete).",
     "Appointments actually booked. Without it only requests made on the website are shown. Until then, monthly totals can be uploaded as a CSV file (event booking_complete)."),
    ("finance", "Οικονομικά στοιχεία", "Financial data", "Έσοδα από μη δικαιούχους ανά υπηρεσία και μήνα. Χωρίς αυτά δεν εμφανίζεται κανένα ποσό εσόδων.",
     "Non-beneficiary income per service and month. Without it no revenue amount is shown."),
    ("site_search", "Αναζήτηση μέσα στην ιστοσελίδα", "Search inside the website", "Χρειάζεται το συμβάν view_search_results στο GA4 ή εξαγωγή από το WordPress. Προς το παρόν ανεβαίνει ως αρχείο CSV.",
     "Needs the view_search_results event in GA4 or an export from WordPress. For now it is uploaded as a CSV file."),
    ("call_tracking", "Τηλεφωνικές κλήσεις", "Phone calls", "Μετριούνται μόνο τα πατήματα στον αριθμό τηλεφώνου, όχι οι κλήσεις που έγιναν.",
     "Only taps on the phone number are counted, not calls made."),
    ("competitors", "Σύγκριση με άλλους παρόχους", "Comparison with other providers", "Χρειάζεται εργαλείο επί πληρωμή (π.χ. Semrush, Ahrefs). Δεν γίνεται εκτίμηση.",
     "Needs a paid tool (e.g. Semrush, Ahrefs). No estimate is made."),
]


def _run_out(r: Optional[SyncRun]) -> Optional[dict]:
    return r and {"id": r.id, "connector": r.connector, "started": iso(r.started), "finished": iso(r.finished), "status": r.status, "rows": r.rows, "message": r.message, "actor": r.actor}


@router.get("/sources")
def sources(user: User = Depends(require("view")), db: Session = Depends(get_db)):
    admin = can(user, "sources")
    out = []
    for name, (_, keys, tables, _, el, en) in sync.CONNECTORS.items():
        last = db.scalar(select(SyncRun).where(SyncRun.connector == name).order_by(SyncRun.id.desc()).limit(1))
        ok = db.scalar(select(SyncRun).where(SyncRun.connector == name, SyncRun.status == "ok").order_by(SyncRun.id.desc()).limit(1))
        state = "connected" if ok and ok.rows else "error" if last and last.status == "error" else "ready" if sync.ready(db, name) and keys else "idle" if not keys else "missing"
        out.append({"key": name, "el": el, "en": en, "state": state, "needs": {"el": NEEDS[name][0], "en": NEEDS[name][1]}, "settings": keys,
                    "last": _run_out(last), "last_ok": _run_out(ok), "tested": False})
    return {"connectors": out, "not_connected": [{"key": k, "el": a, "en": b, "what": {"el": c, "en": d}} for k, a, b, c, d in NOT_CONNECTED],
            "settings": vault.state(db) if admin else {}, "counts": {k: {**v, "from": v["from"] and v["from"].isoformat(), "to": v["to"] and v["to"].isoformat()} for k, v in sync.origin_counts(db).items()},
            "csv_tables": {"ga4_pages": [],
                           **{k: [c.name for c in M.__table__.columns if c.name not in ("id", "origin")] for k, M in sync.CSV_TABLES.items()}},
            "proxy": bool(settings.https_proxy), "ai": ai.available(db), "retention_months": settings.retention_months}


@router.put("/sources/settings")
def put_settings(body: dict[str, str], user: User = Depends(require("sources")), db: Session = Depends(get_db)):
    for k, v in body.items():
        if k not in vault.KEYS:
            raise HTTPException(422, f"Unknown setting: {k}")
        v = v.strip()
        if k == "google_sa_json" and v:
            import json
            try:
                sa = json.loads(v)
                assert sa["client_email"] and sa["private_key"] and sa["token_uri"].startswith("https://")
            except Exception:
                raise HTTPException(422, "This is not a service-account key file (JSON with client_email and private_key)")
        if k == "mail_security" and v and v.lower() not in mail.SECURITY:
            raise HTTPException(422, "Mail encryption must be starttls, ssl or none")
        if k == "mail_port" and v and not (v.isdigit() and 0 < int(v) < 65536):
            raise HTTPException(422, "The mail port must be a number")
        if k == "mail_from" and v and "@" not in v:
            raise HTTPException(422, "The sender must be an e-mail address")
        vault.put(db, k, v, user.name)
    audit.log(db, user, "settings.update", "settings", None, {"keys": sorted(body)})  # names only, never values
    return vault.state(db)


class SyncAsk(BaseModel):
    start: Optional[date] = None
    end: Optional[date] = None


@router.post("/sources/{name}/sync")
def start_sync(name: str, body: SyncAsk, user: User = Depends(require("sync")), db: Session = Depends(get_db)):
    if name not in sync.CONNECTORS:
        raise HTTPException(404)
    if not sync.ready(db, name):
        raise HTTPException(409, "The settings of this source are not filled in")
    if db.scalar(select(SyncRun.id).where(SyncRun.connector == name, SyncRun.status == "running", SyncRun.started > sync.now() - timedelta(hours=2))):
        raise HTTPException(409, "A run of this source is already in progress")
    threading.Thread(target=sync.run, args=(name, body.start, body.end, user.name), daemon=True).start()
    return {"started": True}


@router.get("/sources/runs")
def runs(user: User = Depends(require("view")), db: Session = Depends(get_db)):
    return [_run_out(r) for r in db.scalars(select(SyncRun).order_by(SyncRun.id.desc()).limit(60))]


@router.post("/sources/ai-test")
def ai_test(user: User = Depends(require("sources")), db: Session = Depends(get_db)):
    try:
        return {"ok": True, "answer": ai.test(db)}
    except Exception as e:
        return {"ok": False, "answer": f"{type(e).__name__}: {e}"[:300]}


@router.post("/sources/mail-test")
def mail_test(user: User = Depends(require("sources")), db: Session = Depends(get_db)):
    el = user.lang == "el"
    try:
        mail.send(db, [user.email], "ePulse: δοκιμή email" if el else "ePulse: e-mail test",
                  ("Το ePulse μπορεί να στέλνει email." if el else "ePulse can send e-mail.") + mail.FOOT[user.lang if el else "en"])
        audit.log(db, user, "mail.test", "settings", None)
        return {"ok": True, "answer": user.email}
    except Exception as e:
        return {"ok": False, "answer": f"{type(e).__name__}: {e}"[:300]}


GA4_FILES = {"ga4_pages": sync.import_ga4, "ga4_channels": sync.import_ga4}  # either name takes either kind of file


@router.post("/sources/import/{table}")
async def import_file(table: str, file: UploadFile = File(...), user: User = Depends(require("sync")), db: Session = Depends(get_db)):
    if table not in sync.CSV_TABLES and table not in GA4_FILES:
        raise HTTPException(404)
    content = await file.read(5_000_001)
    if len(content) > 5_000_000:
        raise HTTPException(413, "The file is larger than 5 MB")
    try:
        n, span = GA4_FILES[table](db, content) if table in GA4_FILES else sync.import_csv(db, table, content)
    except (ValueError, UnicodeDecodeError) as e:
        raise HTTPException(422, str(e))
    db.add(SyncRun(connector="file", status="ok", rows=n, message=f"{table}: {span}", actor=user.name, finished=sync.now()))
    audit.log(db, user, "import.csv", "table", table, {"rows": n, "dates": span, "file": (file.filename or "")[:120]})
    return {"rows": n, "dates": span}


@router.delete("/sources/demo")
def clear_demo(user: User = Depends(require("sources")), db: Session = Depends(get_db)):
    demo.clear(db)
    audit.log(db, user, "demo.clear", "facts", None)
    return {"ok": True}


@router.post("/sources/demo")
def make_demo(user: User = Depends(require("sources")), db: Session = Depends(get_db)):
    if any("demo" not in v["by_origin"] and v["by_origin"] for k, v in sync.origin_counts(db).items() if k in ("totals", "traffic")):
        raise HTTPException(409, "Real figures are loaded. Demo data is not added next to them")
    out = demo.generate(db)
    audit.log(db, user, "demo.generate", "facts", None)
    return out


# ------------------------------------------------------------------ page catalogue
@router.get("/pages")
def pages(q: str = "", category: str = "", user: User = Depends(require("view")), db: Session = Depends(get_db)):
    st = select(Page).order_by(Page.path).limit(300)
    if q:
        st = st.where(Page.path.contains(q) | Page.title_el.contains(q) | Page.title_en.contains(q))
    if category:
        st = st.where(Page.category == category)
    return {"total": db.scalar(select(func.count()).select_from(Page)),
            "rows": [{"path": p.path, "title_el": p.title_el, "title_en": p.title_en, "category": p.category, "hospital": p.hospital, "health_centre": p.health_centre,
                      "district": p.district, "paid": p.paid, "origin": p.origin, "manual": p.manual} for p in db.scalars(st)]}


class PageEdit(BaseModel):
    path: str
    category: str
    hospital: Optional[str] = None
    health_centre: Optional[str] = None
    paid: bool = False


@router.put("/pages")
def edit_page(body: PageEdit, user: User = Depends(require("annotate")), db: Session = Depends(get_db)):
    p = db.get(Page, body.path)
    if not p or body.category not in C.CATEGORIES or (body.hospital and body.hospital not in C.HOSPITALS) or (body.health_centre and body.health_centre not in C.HEALTH_CENTRES):
        raise HTTPException(422, "Check the page and the values")
    p.category, p.hospital, p.health_centre, p.paid, p.manual = body.category, body.hospital or None, body.health_centre or None, body.paid, True
    p.district = (C.HOSPITALS[p.hospital][2] if p.hospital else C.HEALTH_CENTRES[p.health_centre][2] if p.health_centre else p.district)
    audit.log(db, user, "page.classify", "page", p.path, body.model_dump())
    return {"ok": True}


# ------------------------------------------------------------------ people
class NewUser(BaseModel):
    username: str
    name: str
    email: str
    role: str


class UserEdit(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    role: Optional[str] = None
    active: Optional[bool] = None


@router.get("/users")
def list_users(user: User = Depends(require("users")), db: Session = Depends(get_db)):
    return [{**user_out(u), "active": u.active, "last_login": iso(u.last_login), "locked": bool(u.locked_until and u.locked_until > sync.now())} for u in db.scalars(select(User).order_by(User.name))]


def _mail_password(db, u: User, pw: str) -> bool:
    """Mails the temporary password to its owner when e-mail is set up. The password must be changed at first sign-in,
    so the mailed one stops working then. A failure to send never blocks the reset: the administrator still sees it."""
    if not mail.configured(db):
        return False
    el = u.lang != "en"
    try:
        mail.send(db, [u.email], "ePulse: προσωρινός κωδικός" if el else "ePulse: temporary password",
                  ((f"Όνομα χρήστη: {u.username}\nΠροσωρινός κωδικός: {pw}\n\nΣύνδεση: {settings.public_url}\nΣτην πρώτη σύνδεση θα σας ζητηθεί νέος κωδικός. Αν δεν ζητήσατε εσείς αλλαγή, ενημερώστε τον διαχειριστή του ePulse."
                    if el else
                    f"User name: {u.username}\nTemporary password: {pw}\n\nSign in: {settings.public_url}\nYou will be asked for a new password at first sign-in. If you did not ask for this, tell the ePulse administrator.")
                   + mail.FOOT["el" if el else "en"]))
        return True
    except Exception:
        return False


@router.post("/users")
def add_user(body: NewUser, user: User = Depends(require("users")), db: Session = Depends(get_db)):
    name = body.username.strip().lower()
    if not name or not all(c.isalnum() or c in "._-" for c in name) or body.role not in C.ROLES or "@" not in body.email or not body.name.strip():
        raise HTTPException(422, "Check the user name, name, email and role")
    if db.scalar(select(User.id).where((User.username == name) | (User.email == body.email.strip().lower()))):
        raise HTTPException(409, "A user with this user name or email exists")
    pw = temp_password()
    u = User(username=name, name=body.name.strip(), email=body.email.strip().lower(), password_hash=hash_password(pw), must_change_password=True,
             roles=[UserRole(role=body.role, granted_by=user.name)])
    db.add(u)
    db.flush()
    audit.log(db, user, "user.create", "user", u.id, {"username": name, "role": body.role})
    return {"id": u.id, "temp_password": pw, "emailed": _mail_password(db, u, pw)}  # shown once; the person must change it at first sign-in


@router.put("/users/{uid}")
def edit_user(uid: int, body: UserEdit, user: User = Depends(require("users")), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404)
    if body.role and body.role not in C.ROLES:
        raise HTTPException(422, "Unknown role")
    losing_admin = (body.role and body.role != "admin" or body.active is False) and any(r.role == "admin" for r in u.roles)
    if losing_admin and db.scalar(select(func.count()).select_from(UserRole).join(User, User.id == UserRole.user_id).where(UserRole.role == "admin", User.active)) <= 1:
        raise HTTPException(409, "At least one active administrator must remain")
    if body.name:
        u.name = body.name.strip()
    if body.email:
        u.email = body.email.strip().lower()
    if body.active is not None:
        u.active = body.active
    if body.role:
        u.roles = [UserRole(role=body.role, granted_by=user.name)]
    audit.log(db, user, "user.update", "user", u.id, body.model_dump(exclude_none=True))
    return {"ok": True}


@router.post("/users/{uid}/reset")
def reset_password(uid: int, user: User = Depends(require("users")), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404)
    pw = temp_password()
    u.password_hash, u.must_change_password, u.failed_logins, u.locked_until = hash_password(pw), True, 0, None
    audit.log(db, user, "user.reset_password", "user", u.id)
    return {"temp_password": pw, "emailed": _mail_password(db, u, pw)}


@router.get("/audit")
def audit_log(action: str = "", limit: int = 200, user: User = Depends(require("audit")), db: Session = Depends(get_db)):
    st = select(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 1000))
    if action:
        st = st.where(AuditLog.action.startswith(action))
    return [{"id": a.id, "at": iso(a.at), "actor": a.actor, "action": a.action, "entity": a.entity, "entity_id": a.entity_id, "detail": a.detail} for a in db.scalars(st)]


# ---------------- manuals and the acceptance-test workbook ----------------
DOCS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "docs")
DOCS = [  # file, Greek title, English title. Built by docs/build_manual.py and docs/build_uat.py.
    ("ePulse_Manual_v1.1.pdf", "Οδηγός χρήστη και διαχειριστή (PDF)", "User and administrator guide (PDF)"),
    ("ePulse_Manual_v1.1.docx", "Οδηγός χρήστη και διαχειριστή (Word)", "User and administrator guide (Word)"),
    ("ePulse_UAT_v1.1.xlsx", "Έλεγχος αποδοχής από τους χρήστες, UAT (Excel)", "User acceptance tests, UAT (Excel)"),
]


@router.get("/docs-list")
def docs_list(user: User = Depends(current_user)):
    return [{"name": n, "el": el, "en": en, "size": os.path.getsize(os.path.join(DOCS_DIR, n))}
            for n, el, en in DOCS if os.path.exists(os.path.join(DOCS_DIR, n))]


@router.get("/docs-file/{name}")
def docs_file(name: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if name not in [d[0] for d in DOCS] or not os.path.exists(os.path.join(DOCS_DIR, name)):
        raise HTTPException(404, "Not found")
    audit.log(db, user, "manual.download", "doc", None, {"file": name})
    db.commit()
    return FileResponse(os.path.join(DOCS_DIR, name), filename=name)
