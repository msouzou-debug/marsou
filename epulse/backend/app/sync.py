"""Bringing data in: one run per source, logged in sync_runs. The nightly timer calls `python -m app.sync`.

    python -m app.sync                      every source that has its settings, recent days
    python -m app.sync --connector ga4 --days 430
"""
import argparse
import csv
import io
import re
from datetime import date, timedelta

from sqlalchemy import delete, func, select

from . import audit
from . import catalog as C
from . import demo, vault
from .common import today
from .config import settings
from .connectors import google, meta, site
from .db import SessionLocal, now
from .models import (FACTS, AdStat, ChannelMonth, EventStat, HourStat, Page, PageStat, SearchStat, SiteSearch, SyncRun, TechStat, Totals,
                     Traffic, UxCheck)

# key: (function, settings it needs, tables it feeds, days re-read every night, Greek, English)
CONNECTORS = {
    "ga4": (google.sync_ga4, ["google_sa_json", "ga4_property"], [Totals, Traffic, PageStat, EventStat, HourStat, TechStat], 5, "Google Analytics 4", "Google Analytics 4"),
    "gsc": (google.sync_gsc, ["google_sa_json", "gsc_site"], [SearchStat], 10, "Google Search Console", "Google Search Console"),
    "gads": (google.sync_gads, ["google_sa_json", "gads_customer"], [AdStat], 7, "Google Ads", "Google Ads"),
    "meta": (meta.sync_meta, ["meta_account", "meta_token"], [AdStat], 7, "Meta Ads (Facebook, Instagram)", "Meta Ads (Facebook, Instagram)"),
    "catalogue": (site.sync_catalogue, [], [], 0, "Κατάλογος σελίδων (WordPress)", "Page catalogue (WordPress)"),
    "check": (site.sync_check, [], [], 0, "Έλεγχος ιστοσελίδας", "Website check"),
}
FIRST_DAYS = 430  # first run: 14 months, so the same month last year can be compared
WEEKLY = ("catalogue", "check")
CSV_TABLES = {"site_search": SiteSearch, "ad_stats": AdStat, "event_stats": EventStat}


def ready(db, name: str) -> bool:
    return all(vault.get(db, k) for k in CONNECTORS[name][1])


def ensure_pages(db) -> int:
    """Every path that has figures gets a catalogue row, classified by the path rules, unless one exists already."""
    known = set(db.scalars(select(Page.path)))
    new = [p for p in db.scalars(select(PageStat.path).distinct()) if p not in known]
    db.add_all(Page(path=p, origin="rules", **C.classify(p)) for p in new)
    return len(new)


def run(name: str, start: date | None = None, end: date | None = None, actor: str = "schedule") -> int:
    """Runs one source in its own transaction and returns the id of its sync_runs row. Never raises."""
    fn, _, tables, recent, *_ = CONNECTORS[name]
    with SessionLocal() as db:
        r = SyncRun(connector=name, actor=actor)
        db.add(r)
        db.commit()
        rid = r.id
    with SessionLocal() as db:
        r = db.get(SyncRun, rid)
        try:
            if not ready(db, name):
                raise RuntimeError("settings are missing")
            end = end or today() - timedelta(days=1)
            if not start:
                first = not any(db.scalar(select(t.id).where(t.origin == name).limit(1)) for t in tables)
                start = end - timedelta(days=(FIRST_DAYS if first else recent) - 1)
            rows, note = fn(db, start, end)
            if rows and tables:
                for t in tables:  # real figures have arrived: the invented ones for the same tables go
                    cond = [t.origin == "demo"]
                    if t is AdStat:
                        cond.append(AdStat.platform == "google" if name == "gads" else AdStat.platform != "google")
                    db.execute(delete(t).where(*cond))
            if name == "ga4" and rows:
                db.execute(delete(Page).where(Page.origin == "demo"))
                ensure_pages(db)
            if name == "check":
                db.execute(delete(UxCheck).where(UxCheck.origin == "demo"))
            r.status, r.rows, r.message = "ok", rows, (note or "")[:600]
        except Exception as e:  # shown on the Data sources screen
            db.rollback()
            r = db.get(SyncRun, rid)
            body = getattr(getattr(e, "response", None), "text", "") or ""
            r.status, r.message = "error", f"{type(e).__name__}: {e} {body[:300]}"[:600]
        r.finished = now()
        audit.log(db, None, "sync." + r.status, "source", name, {"rows": r.rows}, actor=actor)
        db.commit()
        return rid


def purge(db) -> int:
    if not settings.retention_months:
        return 0
    limit = today() - timedelta(days=settings.retention_months * 30.44)
    n = sum(db.execute(delete(m).where(m.date < limit)).rowcount for m in (*FACTS.values(), ChannelMonth))
    if n:
        audit.log(db, None, "retention.purge", "facts", None, {"before": limit.isoformat(), "rows": n}, actor="schedule")
    return n


def nightly() -> None:
    with SessionLocal() as db:
        names = [n for n in CONNECTORS if ready(db, n) and (n not in WEEKLY or today().weekday() == 6)]
        real = bool(db.scalar(select(Page.path).where(Page.origin != "demo").limit(1)))
    for n in names:
        if n in WEEKLY and not real and n == "check":
            continue
        run(n)
    with SessionLocal() as db:
        purge(db)
        db.commit()
    from . import schedules  # after the data run, so a report leaves the first night its figures are in
    schedules.run_due()


def import_csv(db, table: str, content: bytes) -> tuple[int, str]:
    """A CSV with a `date` column (YYYY-MM-DD) and the column names of the table. Rows of the same dates that came
    from an earlier file, or demo rows, are replaced. Aggregated counts only: a file with personal columns is refused."""
    M = CSV_TABLES[table]
    cols = {c.name: c.type.python_type for c in M.__table__.columns if c.name not in ("id", "origin")}
    rd = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    head = [h.strip().lower() for h in rd.fieldnames or []]
    banned = [h for h in head if any(w in h for w in ("name", "email", "phone", "patient", "id_number", "ταυτ", "ονομ", "τηλ", "birth"))]
    if banned:
        raise ValueError("Columns that look personal are not accepted: " + ", ".join(banned))
    unknown = [h for h in head if h not in cols]
    if "date" not in head or unknown:
        raise ValueError(f"Columns must be among: {', '.join(cols)}" + (f". Not recognised: {', '.join(unknown)}" if unknown else ". 'date' is required"))
    rows = []
    for i, raw in enumerate(rd, 2):
        try:
            row = {k.strip().lower(): (v or "").strip() for k, v in raw.items()}
            rows.append({k: (date.fromisoformat(v) if cols[k] is date else cols[k](v.replace(",", ".")) if cols[k] in (int, float) else v) for k, v in row.items() if v != ""})
        except Exception:
            raise ValueError(f"Line {i} cannot be read")
        if table == "event_stats" and rows[-1].get("event") not in C.EVENTS:
            raise ValueError(f"Line {i}: unknown event. Use one of: {', '.join(C.EVENTS)}")
    if not rows:
        raise ValueError("The file has no rows")
    lo, hi = min(r["date"] for r in rows), max(r["date"] for r in rows)
    cond = [M.date >= lo, M.date <= hi, M.origin.in_(("demo", "file"))]
    if table == "event_stats":
        cond.append(EventStat.event.in_({r["event"] for r in rows}))
    db.execute(delete(M).where(*cond))
    db.execute(delete(M).where(M.origin == "demo", *( [EventStat.event.in_({r["event"] for r in rows})] if table == "event_stats" else [])))
    db.add_all(M(origin="file", **r) for r in rows)
    return len(rows), f"{lo.isoformat()} – {hi.isoformat()}"


GA4_MONTH = ("year month", "yearmonth", "month")


def _month_end(d: date) -> date:
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def _ga4_file(content: bytes):
    """Opens a CSV downloaded from Google Analytics 4. Returns the period in its heading, the column names in lower
    case, the data rows, and a function that gives the month of a row.

    A file for one whole calendar month needs nothing more. A longer file must carry a "Month" or "Year month" column
    (added in GA4 as a second dimension), so that each row belongs to one month: a yearly total cannot be split into
    months without inventing figures, so it is refused."""
    lines = content.decode("utf-8-sig").splitlines()
    span = {}
    for ln in lines[:30]:
        m = re.match(r"#\s*(Start|End) date:\s*(\d{4})(\d{2})(\d{2})", ln)
        if m:
            span[m[1]] = date(int(m[2]), int(m[3]), int(m[4]))
        m = re.match(r"#\s*(\d{4})(\d{2})(\d{2})\s*-\s*(\d{4})(\d{2})(\d{2})\s*$", ln)  # the heading of an Explore download
        if m:
            span = {"Start": date(int(m[1]), int(m[2]), int(m[3])), "End": date(int(m[4]), int(m[5]), int(m[6]))}
    if len(span) != 2:
        raise ValueError("This is not a CSV downloaded from Google Analytics 4: the lines '# Start date' and '# End date' are missing")
    lo, hi = span["Start"], span["End"]
    rd = csv.reader(ln for ln in lines if ln.strip() and not ln.startswith("#"))
    head = [h.strip().lower() for h in next(rd, [])]
    im = next((i for i, h in enumerate(head) if h in GA4_MONTH), None)
    iy = head.index("year") if "year" in head else None
    if im is None:
        if lo.day != 1 or hi != _month_end(lo):
            raise ValueError(f"The file covers {lo.isoformat()} to {hi.isoformat()} as one total. Download one whole calendar month, "
                             "or add 'Month' as a second dimension in Google Analytics so that the file has a line per month")
        return lo, hi, head, rd, lambda row: lo

    def month(row):
        v = row[im].strip() if im < len(row) else ""
        m = re.fullmatch(r"(\d{4})-?(\d{2})", v)
        if m and 1 <= int(m[2]) <= 12:
            return date(int(m[1]), int(m[2]), 1)
        if re.fullmatch(r"\d{1,2}", v) and 1 <= int(v) <= 12:
            if iy is None and lo.year != hi.year:
                raise ValueError("The file covers more than one year: use the dimension 'Year month', not 'Month'")
            return date(int(row[iy]) if iy is not None else lo.year, int(v), 1)
        return None  # totals lines
    return lo, hi, head, rd, month


def _span_note(lo: date, hi: date, months: set, partial: set, skipped: int = 0) -> str:
    fmt = lambda ms: ", ".join(f"{m.month:02d}/{m.year}" for m in sorted(ms))  # noqa: E731
    note = (f"{lo.isoformat()} – {hi.isoformat()}" if len(months) == 1 and not partial else f"months {fmt(months)}")
    if partial:
        note += f". Left out because the month is not complete in the file: {fmt(partial)}"
    if skipped:
        note += f". {skipped} lines without a page path or a month skipped"
    return note


def _whole(months: set, lo: date, hi: date) -> tuple[set, set]:
    ok = {m for m in months if m >= lo and _month_end(m) <= hi}
    if not ok:
        raise ValueError("The file holds no complete calendar month")
    return ok, months - ok


def import_ga4_pages(db, content: bytes) -> tuple[int, str]:
    """The "Pages and screens" report downloaded from Google Analytics 4 as CSV: one whole calendar month, or several
    months with a "Month" column.

    The file has one total per page for each month: views, users and engagement time. It has no daily figures, sessions,
    channels or devices, so rows are stored on the first day of the month with origin "file" and analytics.py shows
    everything the file does not hold as not measured. English paths (/en/...) are kept as language "en" of the Greek
    path. Loading a real month removes every demo row, so real and invented figures never share a screen."""
    lo, hi, head, rd, month = _ga4_file(content)

    def col(*words):
        hit = [i for i, h in enumerate(head) if all(w in h for w in words)]
        return hit[0] if hit else None
    ci = {"path": col("page path"), "views": head.index("views") if "views" in head else None, "users": col("active users"), "eng": col("engagement time")}
    if None in (ci["path"], ci["views"], ci["users"]):
        raise ValueError("Columns needed: 'Page path and screen class', 'Views', 'Active users'. Found: " + ", ".join(head))
    agg, skipped = {}, 0
    for i, row in enumerate(rd, 1):
        try:
            raw, mo = row[ci["path"]].strip(), month(row)
            if not raw.startswith("/") or mo is None:  # "(not set)", totals lines
                skipped += 1
                continue
            v, u = int(float(row[ci["views"]])), int(float(row[ci["users"]]))
            e = float(row[ci["eng"]]) * u if ci["eng"] is not None and row[ci["eng"]] else 0.0
        except IndexError:
            raise ValueError(f"Data line {i} cannot be read")
        except ValueError as x:
            raise x if "year" in str(x) else ValueError(f"Data line {i} cannot be read")
        a = agg.setdefault((mo,) + C.normalise(raw), [0, 0, 0.0])
        a[0], a[1], a[2] = a[0] + v, a[1] + u, a[2] + e
    if not agg:
        raise ValueError("The file has no page rows")
    months, partial = _whole({k[0] for k in agg}, lo, hi)
    if db.scalar(select(PageStat.id).where(PageStat.date.in_(months), PageStat.origin.notin_(("demo", "file"))).limit(1)):
        raise ValueError("A month in the file already has figures from the Google Analytics connection. The file is not loaded on top of them")
    demo.clear(db)
    db.execute(delete(PageStat).where(PageStat.date.in_(months), PageStat.origin == "file"))
    db.execute(delete(Totals).where(Totals.grain == "month", Totals.date.in_(months), Totals.origin == "file"))
    db.flush()
    rows = [dict(origin="file", date=mo, path=p, lang=lang, device="", channel="", views=v, users=u, engagement_sec=round(e, 1))
            for (mo, p, lang), (v, u, e) in agg.items() if mo in months]
    for j in range(0, len(rows), 5000):
        db.execute(PageStat.__table__.insert(), rows[j:j + 5000])
    have = set(db.scalars(select(Totals.date).where(Totals.grain == "month", Totals.date.in_(months))))
    db.add_all(Totals(origin="file", grain="month", date=mo, views=sum(r["views"] for r in rows if r["date"] == mo)) for mo in months - have)
    db.flush()
    ensure_pages(db)
    return len(rows), _span_note(lo, hi, months, partial, skipped)


def import_ga4_channels(db, content: bytes) -> tuple[int, str]:
    """The channel reports of Google Analytics 4 as CSV, for one whole month or with a "Month" column.

    "User acquisition" (First user primary channel group) gives users, new and returning users per channel.
    "Traffic acquisition" (Session primary channel group) gives sessions and engaged sessions per channel. The two are
    kept side by side (ChannelMonth.basis), because the first counts people by the channel that first brought them and
    the second counts visits. Neither holds devices, places or days."""
    lo, hi, head, rd, month = _ga4_file(content)
    ich = next((i for i, h in enumerate(head) if "channel group" in h), None)
    basis = None if ich is None else "first_user" if head[ich].startswith("first user") else "session" if head[ich].startswith("session") else None
    if not basis:
        raise ValueError("This is not a channel report. The first column must be 'First user primary channel group' (User acquisition) "
                         "or 'Session primary channel group' (Traffic acquisition). Found: " + ", ".join(head))
    ix = lambda name: head.index(name) if name in head else None  # noqa: E731
    need = {"first_user": ("total users", "new users"), "session": ("sessions",)}[basis]
    if any(ix(n) is None for n in need):
        raise ValueError("Columns needed: " + ", ".join(f"'{n.capitalize()}'" for n in need) + ". Found: " + ", ".join(head))
    cols = {"users": ix("total users"), "new_users": ix("new users"), "returning_users": ix("returning users")} if basis == "first_user" else \
           {"sessions": ix("sessions"), "engaged_sessions": ix("engaged sessions")}
    ieng = ix("average engagement time per session") if basis == "session" else None
    agg, skipped = {}, 0
    for i, row in enumerate(rd, 1):
        try:
            name, mo = row[ich].strip(), month(row)
            if not name or mo is None or name.lower() in ("totals", "total", "grand total"):
                skipped += 1
                continue
            vals = {k: int(float(row[c])) if c is not None and row[c] else 0 for k, c in cols.items()}
            vals["engagement_sec"] = float(row[ieng]) * vals["sessions"] if ieng is not None and row[ieng] else 0.0
        except IndexError:
            raise ValueError(f"Data line {i} cannot be read")
        except ValueError as x:
            raise x if "year" in str(x) else ValueError(f"Data line {i} cannot be read")
        a = agg.setdefault((mo, google.CHANNEL.get(name, "other")), {})
        for k, v in vals.items():
            a[k] = a.get(k, 0) + v
    if not agg:
        raise ValueError("The file has no channel rows")
    months, partial = _whole({k[0] for k in agg}, lo, hi)
    if db.scalar(select(Traffic.id).where(Traffic.date >= min(months), Traffic.date <= _month_end(max(months)), Traffic.origin != "demo").limit(1)):
        raise ValueError("A month in the file already has figures from the Google Analytics connection. The file is not loaded on top of them")
    demo.clear(db)
    db.execute(delete(ChannelMonth).where(ChannelMonth.date.in_(months), ChannelMonth.basis == basis))
    rows = [ChannelMonth(origin="file", date=mo, basis=basis, channel=ch, **{k: (round(v, 1) if k == "engagement_sec" else v) for k, v in vals.items()})
            for (mo, ch), vals in agg.items() if mo in months]
    db.add_all(rows)
    db.flush()
    return len(rows), ("User acquisition, " if basis == "first_user" else "Traffic acquisition, ") + _span_note(lo, hi, months, partial)


def import_ga4(db, content: bytes) -> tuple[int, str]:
    """Any of the Google Analytics files ePulse reads: the kind is recognised from the column names, so several files
    of different kinds can be loaded in one go."""
    head = next((ln for ln in content.decode("utf-8-sig").splitlines() if ln.strip() and not ln.startswith("#")), "").lower()
    if "channel group" in head:
        return import_ga4_channels(db, content)
    n, note = import_ga4_pages(db, content)
    return n, "Pages and screens, " + note


def origin_counts(db) -> dict:
    out = {}
    for name, M in {**FACTS, "channel_months": ChannelMonth}.items():
        out[name] = {"by_origin": {o: n for o, n in db.execute(select(M.origin, func.count()).group_by(M.origin))},
                     "from": (db.scalar(select(func.min(M.date))) or None), "to": (db.scalar(select(func.max(M.date))) or None)}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="python -m app.sync")
    ap.add_argument("--connector", choices=list(CONNECTORS))
    ap.add_argument("--days", type=int)
    a = ap.parse_args()
    if a.connector:
        e = today() - timedelta(days=1)
        rid = run(a.connector, e - timedelta(days=a.days - 1) if a.days else None, e, actor="server command line")
        with SessionLocal() as s:
            r = s.get(SyncRun, rid)
            print(r.connector, r.status, r.rows, r.message)
    else:
        nightly()
