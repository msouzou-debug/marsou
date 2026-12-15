"""Statistics from the networks' CSV exports, and report downloads (brief 4.7)."""
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import audit, auth, csvimport, reports
from ..common import TZ, iso, today
from ..db import get_db
from pydantic import BaseModel, Field

from ..models import Account, Campaign, Metric, Post, ReportSchedule, StatImport, User, UserRole
from .. import mailer

router = APIRouter(prefix="/api/stats", tags=["stats"])
SUMS = ("reach", "impressions", "eng", "clicks")


def _accounts(db: Session, user: User) -> list[Account]:
    g = auth.grant(user, "stats.view")
    return [a for a in db.scalars(select(Account).order_by(Account.id)) if g.full or a.unit_key in g.units]


def stats_data(db: Session, user: Optional[User], start: date, end: date, account_id: Optional[int] = None) -> dict:
    """Totals per account for [start, end], the same period before it, weekly series and top posts.

    Per account and metric, post-level rows are used when the period has any; otherwise day-level
    rows. The two are never added together, so nothing is counted twice.
    """
    pool = _accounts(db, user) if user else [a for a in db.scalars(select(Account).order_by(Account.id)) if a.active]  # no user = scheduled report
    accounts = [a for a in pool if not account_id or a.id == account_id]
    if account_id and not accounts:
        raise HTTPException(404, "Account not found")
    ids = [a.id for a in accounts]
    span = (end - start).days + 1
    p_start, p_end = start - timedelta(days=span), start - timedelta(days=1)
    rows = db.scalars(select(Metric).where(Metric.account_id.in_(ids), Metric.date >= p_start, Metric.date <= end)).all() if ids else []

    def totals(lo: date, hi: date):
        per = {i: {m: 0.0 for m in SUMS} | {"posts": 0, "followers": None} for i in ids}
        for i in ids:
            mine = [r for r in rows if r.account_id == i and lo <= r.date <= hi]
            for m in SUMS:
                post_rows = [r for r in mine if r.metric == m and r.level == "post"]
                per[i][m] = sum(r.value for r in (post_rows or [r for r in mine if r.metric == m and r.level == "day"]))
            per[i]["posts"] = len({(r.ext_id or r.label or r.id, r.date) for r in mine if r.level == "post"})
            f = sorted((r for r in mine if r.metric == "followers"), key=lambda r: r.date)
            per[i]["followers"] = f[-1].value if f else None
        return per

    cur, prev = totals(start, end), totals(p_start, p_end)
    add = lambda per: {m: sum(v[m] for v in per.values()) for m in SUMS} | {  # noqa: E731
        "posts": sum(v["posts"] for v in per.values()), "followers": sum(v["followers"] or 0 for v in per.values())}
    # weekly series, weeks start on Monday
    first = start - timedelta(days=start.weekday())
    weeks = [first + timedelta(days=7 * i) for i in range(((end - first).days // 7) + 1)]
    series = {w: {m: 0.0 for m in SUMS} for w in weeks}
    for i in ids:
        for m in SUMS:
            mine = [r for r in rows if r.account_id == i and r.metric == m and start <= r.date <= end]
            for r in ([x for x in mine if x.level == "post"] or [x for x in mine if x.level == "day"]):
                series[r.date - timedelta(days=r.date.weekday())][m] += r.value
    posts: dict = {}
    for r in rows:
        if r.level == "post" and start <= r.date <= end:
            p = posts.setdefault((r.account_id, r.ext_id or r.label or r.id, r.date),
                                 {"account_id": r.account_id, "date": r.date.isoformat(), "label": r.label or "", "post_id": r.post_id, "reach": 0, "impressions": 0, "eng": 0, "clicks": 0})
            if r.metric in SUMS:
                p[r.metric] += r.value
    top = sorted(posts.values(), key=lambda p: -p["eng"])[:10]
    return {
        "start": start.isoformat(), "end": end.isoformat(), "prev_start": p_start.isoformat(), "prev_end": p_end.isoformat(),
        "accounts": [{"id": a.id, "network": a.network, "name_el": a.name_el, "name_en": a.name_en or a.name_el, **cur[a.id]} for a in accounts],
        "totals": add(cur), "prev": add(prev),
        "weeks": [{"week": w.isoformat(), **series[w]} for w in weeks], "top": top,
        "has_data": any(start <= r.date <= end for r in rows),
    }


def _period(start: Optional[date], end: Optional[date]) -> tuple[date, date]:
    end = end or today()
    start = start or end - timedelta(days=27)
    if start > end or (end - start).days > 731:
        raise HTTPException(422, "Choose a period of up to two years, with the start before the end")
    return start, end


@router.get("")
def get_stats(start: Optional[date] = None, end: Optional[date] = None, account_id: Optional[int] = None,
              user: User = Depends(auth.require("stats.view")), db: Session = Depends(get_db)):
    return stats_data(db, user, *_period(start, end), account_id)


@router.get("/imports")
def imports(user: User = Depends(auth.require("stats.view")), db: Session = Depends(get_db)):
    ids = {a.id for a in _accounts(db, user)}
    rows = db.scalars(select(StatImport).order_by(StatImport.id.desc()).limit(50)).all()
    return [{"id": r.id, "account_id": r.account_id, "filename": r.filename, "level": r.level, "rows": r.rows,
             "date_from": r.date_from.isoformat(), "date_to": r.date_to.isoformat(), "totals": r.totals, "at": iso(r.created_at)}
            for r in rows if r.account_id in ids]


@router.post("/import")
def import_csv(file: UploadFile = File(...), account_id: int = Form(...), date_format: str = Form("auto"), commit: bool = Form(False),
               user: User = Depends(auth.require("stats.import")), db: Session = Depends(get_db)):
    """Takes a CSV, an Excel workbook or a zip of CSV files, as the network gives it. commit=false returns a preview
    (period, totals, columns used) for each part of the file: the figures per day and, when the file has them, the
    figures per post. commit=true stores them. Loading the same account, level and dates again replaces the earlier figures."""
    acc = db.get(Account, account_id)
    if not acc:
        raise HTTPException(422, "Unknown account")
    if date_format not in ("auto", "dmy", "mdy"):
        raise HTTPException(422, "Unknown date format")
    raw = file.file.read(20_000_001)
    if len(raw) > 20_000_000:
        raise HTTPException(413, "The file is over 20 MB")
    name = (file.filename or "file.csv")[:300]
    try:
        parsed = csvimport.parse_file(raw, name, date_format, today())
    except csvimport.CsvError as e:
        raise HTTPException(422, str(e))

    def show(p):
        return {"level": p["level"], "rows": len(p["rows"]), "date_from": p["date_from"].isoformat(), "date_to": p["date_to"].isoformat(),
                "totals": p["totals"], "used": p["used"], "ignored": p["ignored"], "skipped": p["skipped"], "date_format": p["date_format"],
                "sheets": p["sheets"], "notes": p["notes"]}

    parts = [show(p) for p in parsed["parts"]]
    # the first part's fields are repeated at the top, as before the file could hold several parts
    preview = parts[0] | {"parts": parts, "skipped_sheets": parsed["skipped_sheets"], "committed": False, "linked": 0}
    if not commit:
        return preview
    linked = 0
    for p in parsed["parts"]:
        db.execute(delete(Metric).where(Metric.account_id == acc.id, Metric.source == "csv", Metric.level == p["level"],
                                        Metric.date >= p["date_from"], Metric.date <= p["date_to"]))
        imp = StatImport(account_id=acc.id, filename=name, level=p["level"], rows=len(p["rows"]),
                         date_from=p["date_from"], date_to=p["date_to"], totals=p["totals"], user_id=user.id)
        db.add(imp)
        db.flush()
        # link a row to an eSocial post when exactly one published post went to this account that day
        by_day: dict = {}
        if p["level"] == "post":
            for post in db.scalars(select(Post).where(Post.status == "published", Post.scheduled_at.is_not(None))).unique():
                if acc.id in [a.id for a in post.accounts]:
                    by_day.setdefault(post.scheduled_at.astimezone(TZ).date(), []).append(post.id)
        for r in p["rows"]:
            cand = by_day.get(r["date"], [])
            pid = cand[0] if len(cand) == 1 else None
            linked += 1 if pid else 0
            for m, v in r["metrics"].items():
                db.add(Metric(account_id=acc.id, post_id=pid, network=acc.network, date=r["date"], metric=m, value=v, source="csv",
                              level=p["level"], ext_id=r["ext_id"], label=r["label"], import_id=imp.id))
        audit.log(db, user, "stats.import", "account", acc.id, None, {"file": imp.filename, "rows": imp.rows, "level": imp.level,
                                                                     "from": p["date_from"].isoformat(), "to": p["date_to"].isoformat(), "totals": p["totals"]})
    return preview | {"committed": True, "linked": linked}


MIME = {"xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "pdf": "application/pdf",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation", "html": "text/html; charset=utf-8"}


@router.get("/export")
def export(format: str, scope: str = "stats", start: Optional[date] = None, end: Optional[date] = None, account_id: Optional[int] = None,
           campaign_id: Optional[int] = None, lang: str = "el", user: User = Depends(auth.require("stats.export")), db: Session = Depends(get_db)):
    if format not in MIME or lang not in ("el", "en") or scope not in ("stats", "campaign"):
        raise HTTPException(422, "Unknown format, language or scope")
    if scope == "campaign":
        from .campaigns import _visible, camp_out
        c = db.get(Campaign, campaign_id or 0)
        if not c or not _visible(user, c):
            raise HTTPException(404, "Campaign not found")
        model = reports.campaign_model(camp_out(db, c), {a.id: a for a in db.scalars(select(Account))}, lang, today())
        name = f"eSocial_campaign_{c.id}_{today().isoformat()}"
    else:
        s, e = _period(start, end)
        model = reports.stats_model(stats_data(db, user, s, e, account_id), lang, today())
        name = f"eSocial_statistics_{s.isoformat()}_{e.isoformat()}"
    data = reports.RENDER[format](model)
    audit.log(db, user, "report.export", scope, campaign_id if scope == "campaign" else account_id, None, {"format": format, "lang": lang})
    return Response(data, media_type=MIME[format], headers={"Content-Disposition": f'attachment; filename="{name}.{format}"'})


# ---------------- reports by e-mail ----------------
def due_period(frequency: str, on: date) -> tuple[date, date]:
    """The last complete week (Monday to Sunday) or calendar month before the given day."""
    if frequency == "weekly":
        end = on - timedelta(days=on.weekday() + 1)
        return end - timedelta(days=6), end
    end = on.replace(day=1) - timedelta(days=1)
    return end.replace(day=1), end


def schedule_recipients(db: Session, sc: ReportSchedule) -> list[str]:
    out = []
    if sc.include_team:
        team = db.scalars(select(User).join(UserRole).where(UserRole.role.in_(("editor", "approver", "admin")), User.active)).unique()
        out += [u.email for u in team]
    out += sc.recipients or []
    return list(dict.fromkeys(e.lower() for e in out))


def send_schedule(db: Session, sc: ReportSchedule, on: date) -> int:
    start, end = due_period(sc.frequency, on)
    data = stats_data(db, None, start, end)
    model = reports.stats_model(data, sc.lang, on)
    files = [(f"eSocial_{start.isoformat()}_{end.isoformat()}.{f}", reports.RENDER[f](model), MIME[f]) for f in sc.formats]
    period = f"{reports.dmy(start)} – {reports.dmy(end)}"
    subject = f"eSocial: στατιστικά {period}" if sc.lang == "el" else f"eSocial: statistics {period}"
    body = "\n".join(model["summary"]) + ("\n\nΗ αναφορά είναι συνημμένη." if sc.lang == "el" else "\n\nThe report is attached.")
    to = schedule_recipients(db, sc)
    for addr in to:
        mailer.send(db, addr, subject, body, files)
    sc.last_period_end = end
    audit.log(db, None, "report.sent", "report_schedule", sc.id, None, {"period": period, "recipients": len(to), "formats": sc.formats}, actor="eSocial")
    return len(to)


def _sched_out(db: Session, sc: ReportSchedule) -> dict:
    return {"id": sc.id, "name": sc.name, "frequency": sc.frequency, "formats": sc.formats, "lang": sc.lang, "include_team": sc.include_team,
            "recipients": sc.recipients or [], "active": sc.active, "last_period_end": sc.last_period_end.isoformat() if sc.last_period_end else None,
            "all_recipients": schedule_recipients(db, sc)}


class ScheduleIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    frequency: str = Field(pattern="^(weekly|monthly)$")
    formats: list[str] = Field(min_length=1)
    lang: str = Field("el", pattern="^(el|en)$")
    include_team: bool = True
    recipients: list[str] = []
    active: bool = True


def _sched_fill(sc: ReportSchedule, body: ScheduleIn):
    import re
    if any(f not in MIME for f in body.formats):
        raise HTTPException(422, "Unknown format")
    emails = list(dict.fromkeys(e.strip().lower() for e in body.recipients if e.strip()))
    if any(not re.fullmatch(r"[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+", e) for e in emails) or len(emails) > 50:
        raise HTTPException(422, "One of the e-mail addresses is not valid")
    if not body.include_team and not emails:
        raise HTTPException(422, "Add at least one recipient")
    sc.name, sc.frequency, sc.formats, sc.lang = body.name.strip(), body.frequency, list(dict.fromkeys(body.formats)), body.lang
    sc.include_team, sc.recipients, sc.active = body.include_team, emails, body.active


@router.get("/schedules")
def list_schedules(user: User = Depends(auth.require("stats.share")), db: Session = Depends(get_db)):
    return [_sched_out(db, sc) for sc in db.scalars(select(ReportSchedule).order_by(ReportSchedule.id))]


@router.post("/schedules", status_code=201)
def add_schedule(body: ScheduleIn, user: User = Depends(auth.require("stats.share")), db: Session = Depends(get_db)):
    sc = ReportSchedule(created_by=user.id)
    _sched_fill(sc, body)
    db.add(sc)
    db.flush()
    audit.log(db, user, "schedule.create", "report_schedule", sc.id, None, body.model_dump())
    return _sched_out(db, sc)


@router.put("/schedules/{sid}")
def edit_schedule(sid: int, body: ScheduleIn, user: User = Depends(auth.require("stats.share")), db: Session = Depends(get_db)):
    sc = db.get(ReportSchedule, sid)
    if not sc:
        raise HTTPException(404, "Not found")
    before = _sched_out(db, sc)
    _sched_fill(sc, body)
    audit.log(db, user, "schedule.update", "report_schedule", sc.id, {k: before[k] for k in ("frequency", "formats", "include_team", "recipients", "active")}, body.model_dump())
    return _sched_out(db, sc)


@router.delete("/schedules/{sid}", status_code=204)
def delete_schedule(sid: int, user: User = Depends(auth.require("stats.share")), db: Session = Depends(get_db)):
    sc = db.get(ReportSchedule, sid)
    if not sc:
        raise HTTPException(404, "Not found")
    audit.log(db, user, "schedule.delete", "report_schedule", sc.id, _sched_out(db, sc), None)
    db.delete(sc)


@router.post("/schedules/{sid}/send")
def send_now(sid: int, user: User = Depends(auth.require("stats.share")), db: Session = Depends(get_db)):
    """Sends the last complete period straight away, e.g. to check that the recipients receive it."""
    sc = db.get(ReportSchedule, sid)
    if not sc:
        raise HTTPException(404, "Not found")
    return {"sent": send_schedule(db, sc, today())}
