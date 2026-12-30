"""The figures behind modules A to I. Everything is computed here, in code, from the stored daily aggregates;
the assistant never produces a number (see insights.py).

Rules kept throughout:
- a filter a table cannot apply is reported back in `ignored`, never silently dropped;
- a figure that is not measured comes back as None with a reason in `missing`, never as 0 or an estimate;
- `demo` is true when any row used is demo data.
"""
import math
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from statistics import median
from typing import Optional

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from . import catalog as C
from .models import (AdStat, Annotation, ChannelMonth, EventStat, HourStat, Page, PageStat, SearchStat, SiteSearch, Target, TechStat,
                     Totals, Traffic, UxCheck)

DIMS = ("device", "lang", "channel", "campaign", "district")
PAGE_DIMS = ("category", "hospital", "health_centre")


@dataclass
class F:
    start: date
    end: date
    compare: str = "prev"  # prev | yoy | none
    category: Optional[str] = None
    hospital: Optional[str] = None
    health_centre: Optional[str] = None
    district: Optional[str] = None
    lang: Optional[str] = None
    device: Optional[str] = None
    channel: Optional[str] = None
    campaign: Optional[str] = None
    ui: str = "el"
    ignored: set = field(default_factory=set)
    asked: Optional[tuple] = None  # the period on screen, when fit() moved this one to whole months
    fit: Optional[str] = None      # "months": moved to whole months; "none": the period holds no whole month with a file

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def other(self, how: Optional[str] = None) -> Optional["F"]:
        how = how or self.compare
        if how == "none":
            return None
        if how == "yoy":
            try:
                return replace(self, start=self.start.replace(year=self.start.year - 1), end=self.end.replace(year=self.end.year - 1), ignored=self.ignored)
            except ValueError:  # 29 February
                return replace(self, start=self.start - timedelta(days=365), end=self.end - timedelta(days=365), ignored=self.ignored)
        if self.whole_months:  # whole calendar months are compared with the same number of calendar months before
            n = (self.end.year - self.start.year) * 12 + self.end.month - self.start.month + 1
            y, m = divmod(self.start.year * 12 + self.start.month - 1 - n, 12)
            return replace(self, start=date(y, m + 1, 1), end=self.start - timedelta(days=1), ignored=self.ignored)
        return replace(self, start=self.start - timedelta(days=self.days), end=self.start - timedelta(days=1), ignored=self.ignored)

    @property
    def whole_months(self) -> bool:
        return self.start.day == 1 and (self.end + timedelta(days=1)).day == 1

    @property
    def page_filtered(self) -> bool:
        return any(getattr(self, k) for k in PAGE_DIMS)

    @property
    def dim_filtered(self) -> bool:
        return any(getattr(self, k) for k in DIMS)

    def active(self) -> dict:
        return {k: getattr(self, k) for k in DIMS + PAGE_DIMS if getattr(self, k)}


def L(table: dict, key) -> str:
    return C.label(table, key, _ui[0])


_ui = ["el"]  # set per request by run(); labels only, no data depends on it


def q(db: Session, M, f: F, group=(), metrics=(), where=(), order=None, limit=None, need_page=False) -> list[dict]:
    """Sum `metrics` of table M over the period, grouped by `group`, with every filter M can apply."""
    cols = list(group) + [func.coalesce(func.sum(getattr(M, m)), 0).label(m) for m in metrics]
    stmt = select(*cols).where(M.date >= f.start, M.date <= f.end, *where)
    for k in DIMS:
        v = getattr(f, k)
        if v:
            if hasattr(M, k):
                stmt = stmt.where(getattr(M, k) == v)
            else:
                f.ignored.add(k)
    join = need_page or any(getattr(g, "class_", None) is Page for g in group)
    for k in PAGE_DIMS:
        v = getattr(f, k)
        if v:
            if hasattr(M, "path"):
                join = True
                stmt = stmt.where(getattr(Page, k) == v)
            else:
                f.ignored.add(k)
    if join:
        stmt = stmt.join(Page, Page.path == M.path, isouter=True)
    if group:
        stmt = stmt.group_by(*group)
    if order is not None:
        stmt = stmt.order_by(order)
    if limit:
        stmt = stmt.limit(limit)
    names = [getattr(g, "key", None) or g.name for g in group] + list(metrics)
    return [dict(zip(names, r)) for r in db.execute(stmt)]


def one(db, M, f, metrics, where=()) -> dict:
    return q(db, M, f, metrics=metrics, where=where)[0]


def pct(a, b) -> Optional[float]:
    return None if not b or a is None else round((a - b) / b * 100, 1)


def rate(a, b, digits=1) -> Optional[float]:
    return None if not b or a is None else round(a / b * 100, digits)


def div(a, b, digits=2) -> Optional[float]:
    return None if not b or a is None else round(a / b, digits)


def origins(db: Session, *models) -> bool:
    return any(db.scalar(select(func.count()).select_from(m).where(m.origin == "demo").limit(1)) for m in models)


def has_rows(db: Session, M) -> bool:
    return bool(db.scalar(select(M.id).limit(1)))


def month_end(d: date) -> date:
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def file_months(db: Session) -> list[date]:
    """First day of every month whose figures came from a downloaded monthly file (sync.import_ga4_pages)."""
    return sorted(db.scalars(select(PageStat.date).where(PageStat.origin == "file").distinct()))


def fit(db: Session, f: F) -> F:
    """A period that only monthly files cover is moved to the whole months inside it that have a file. A monthly total
    cannot be split into days, so 'last 90 days' or 'year to date' would otherwise show nothing at all. A period with
    any daily figure (a connection, or demo data) is left as asked."""
    from .models import FACTS
    months = sorted(set(file_months(db)) | set(db.scalars(select(ChannelMonth.date).distinct())))
    if not months or f.asked or f.fit:
        return f
    for M in FACTS.values():
        if db.scalar(select(M.id).where(M.date >= f.start, M.date <= f.end, M.origin != "file").limit(1)):
            return f
    inside = [m for m in months if m >= f.start and month_end(m) <= f.end]
    if not inside:
        return replace(f, fit="none", ignored=f.ignored)
    s, e = inside[0], month_end(inside[-1])
    return f if (s, e) == (f.start, f.end) else replace(f, start=s, end=e, asked=(f.start, f.end), fit="months", ignored=f.ignored)


def coverage(db: Session, f: F) -> dict:
    """What the period can show. A monthly file holds views, users and engagement time per page and nothing else:
    `detail` is False when the period has no daily source, and then sessions, channels, devices and trends are not
    measured. `events` is False when no event was received in the period."""
    months = [m for m in file_months(db) if m <= f.end and month_end(m) >= f.start]

    def has(M, *where):
        return bool(db.scalar(select(M.id).where(M.date >= f.start, M.date <= f.end, *where).limit(1)))
    ch = sorted(db.scalars(select(ChannelMonth.date).where(ChannelMonth.date <= f.end, ChannelMonth.date >= f.start.replace(day=1)).distinct()))
    return {"file_months": [m.isoformat() for m in months], "channel_months": [m.isoformat() for m in ch],
            "file_partial": [m.isoformat() for m in months if m < f.start or month_end(m) > f.end],
            "detail": has(Traffic) or has(Totals, Totals.grain == "day") or has(PageStat, PageStat.origin != "file"),
            "events": has(EventStat)}


# Keys that need sessions, channels or devices (not in a monthly file), and keys that need events.
NEED_DETAIL = {"sessions", "engaged_sessions", "engagement_rate", "entrances", "exits", "exit_rate", "views_per_session", "interaction_rate",
               "conversion_rate", "new_users", "returning_users", "new", "returning", "abroad_sessions", "english_sessions", "abroad_share",
               "english_share", "overall_rate", "site_engagement_rate", "effectiveness", "paid_engagement", "enquiry_rate", "organic_share",
               "social", "referral", "social_share", "flag_low_interaction", "flag_low_visibility"}
NEED_EVENTS = {"appointment_interactions", "appointment_requests", "contact_interactions", "key_events", "conversion_rate", "contact_clicks",
               "appointment_clicks", "requests", "interactions", "interaction_rate", "paid_enquiries", "enquiry_rate", "overall_rate"}


def blank(node, keys: set):
    """Sets every figure named in `keys` to None, wherever it sits in a module's answer (rows, cards, totals)."""
    if isinstance(node, list):
        for x in node:
            blank(x, keys)
    elif isinstance(node, dict):
        if node.get("key") in keys and "value" in node:
            node.update({k: None for k in ("value", "prev", "delta", "yoy") if k in node})
        for k, v in node.items():
            if k in keys and not isinstance(v, (dict, list)):
                node[k] = None
            else:
                blank(v, keys)


# ---------------------------------------------------------------- channel files
CH_KEYS = {"first_user": ("users", "new_users", "returning_users"), "session": ("sessions", "engaged_sessions", "engagement_sec")}
# KPI cards that a channel file makes measurable, although the period has no daily source
CH_CARDS = {"first_user": {"new_users", "returning_users", "new", "returning"}, "session": {"sessions", "engaged_sessions", "engagement_rate", "views_per_session"}}


def channel_bases(db: Session, f: F) -> list[str]:
    """Which channel files cover every month of the period. Only for whole months without filters: the files hold
    one figure per channel and month, with no page, device or language."""
    if f.page_filtered or f.dim_filtered or not f.whole_months:
        return []
    n = (f.end.year - f.start.year) * 12 + f.end.month - f.start.month + 1
    got = dict(db.execute(select(ChannelMonth.basis, func.count(ChannelMonth.date.distinct())).where(ChannelMonth.date >= f.start, ChannelMonth.date <= f.end)
                          .group_by(ChannelMonth.basis)).all())
    return [b for b in ("session", "first_user") if got.get(b) == n]


def channel_sums(db: Session, f: F) -> dict:
    """Site figures for the period from the channel files: every visit and every user belongs to exactly one channel,
    so the channels of a month add up to the site. Months are added up as the monthly totals are."""
    out = {}
    for b in channel_bases(db, f):
        row = db.execute(select(*[func.sum(getattr(ChannelMonth, k)) for k in CH_KEYS[b]]).where(ChannelMonth.date >= f.start, ChannelMonth.date <= f.end, ChannelMonth.basis == b)).one()
        out.update(zip(CH_KEYS[b], row))
    return out


def file_channels(db: Session, f: F) -> tuple[list[dict], str]:
    """Channel shares from a file, for a period with no daily source. Visits when the Traffic acquisition file is
    there, otherwise users by the channel that first brought them."""
    bases = channel_bases(db, f)
    if not bases:
        return [], "sessions"
    b, metric = bases[0], "sessions" if bases[0] == "session" else "users"
    col = getattr(ChannelMonth, metric)
    rows = [{"channel": c, metric: v or 0} for c, v in db.execute(select(ChannelMonth.channel, func.sum(col)).where(ChannelMonth.date >= f.start, ChannelMonth.date <= f.end, ChannelMonth.basis == b)
                                                                      .group_by(ChannelMonth.channel))]
    return shares(rows, "channel", metric, C.CHANNELS), metric


# ---------------------------------------------------------------- site KPIs
SITE = ("users", "sessions", "engaged_sessions", "engagement_sec", "views")


def site_kpis(db: Session, f: F) -> dict:
    """Headline figures. Users cannot be added up across rows, so the basis is returned with them:
    month = exact monthly totals from the source; day_sum = daily users added up (a person visiting on two days counts
    twice); breakdown_sum = filtered rows added up (highest figure, same caveat)."""
    if f.page_filtered:
        r, basis = one(db, PageStat, f, SITE), "breakdown_sum"
        r["new_users"] = r["returning_users"] = None
    elif f.dim_filtered:
        r, basis = one(db, Traffic, f, SITE + ("new_users",)), "breakdown_sum"
        r["returning_users"] = None
        if not db.scalar(select(Traffic.id).where(Traffic.date >= f.start, Traffic.date <= f.end).limit(1)):
            r = {k: None for k in r}  # no source of traffic by device, language or channel in the period: not measured, never zero
    else:
        whole = f.whole_months
        cond = (Totals.grain == "month", Totals.date >= f.start, Totals.date <= f.end)
        months = db.execute(select(func.count(), *[func.sum(getattr(Totals, m)) for m in SITE + ("new_users", "returning_users")]).where(*cond)).one()
        n_months = (f.end.year - f.start.year) * 12 + f.end.month - f.start.month + 1
        if whole and months[0] == n_months:
            r, basis = dict(zip(SITE + ("new_users", "returning_users"), months[1:])), "month"
            if db.scalar(select(Totals.id).where(*cond, Totals.origin == "file").limit(1)):
                # a monthly file gives views only: site users cannot be added up from pages, and it has no sessions
                r, basis = {k: (v if k == "views" else None) for k, v in r.items()}, "file"
        else:
            r, basis = one(db, Totals, f, SITE + ("new_users", "returning_users"), where=(Totals.grain == "day",)), "day_sum"
            if not db.scalar(select(Totals.id).where(Totals.grain == "day", Totals.date >= f.start, Totals.date <= f.end).limit(1)):
                r = {k: None for k in r}
        if basis == "file" or all(v is None for v in r.values()):
            cs = channel_sums(db, f)
            if cs:
                r, basis = {**r, **cs}, "file"
    r = {k: (v or 0) if v is not None else None for k, v in r.items()}
    r["engagement_rate"] = rate(r["engaged_sessions"], r["sessions"])
    r["avg_engagement"] = div(r["engagement_sec"], r["users"], 0)
    r["views_per_session"] = div(r["views"], r["sessions"])
    r["users_basis"] = basis
    return r


def event_counts(db: Session, f: F, names=None) -> dict:
    where = (EventStat.event.in_(names),) if names else ()
    return {r["event"]: r["count"] for r in q(db, EventStat, f, group=(EventStat.event,), metrics=("count",), where=where)}


def series(db: Session, f: F, M=Totals, metrics=("sessions", "users", "views"), where=()) -> list[dict]:
    if M is Totals:
        if f.page_filtered:
            M = PageStat
        elif f.dim_filtered:
            M = Traffic
        else:
            where = (Totals.grain == "day",)
    rows = {r["date"]: r for r in q(db, M, f, group=(M.date,), metrics=metrics, where=where)}
    if not rows or (M is PageStat and not db.scalar(select(PageStat.id).where(PageStat.date >= f.start, PageStat.date <= f.end, PageStat.origin != "file").limit(1))):
        return []  # no daily figures: an empty chart, never a line of zeros
    out, d = [], f.start
    while d <= f.end:
        r = rows.get(d, {})
        out.append({"date": d.isoformat(), **{m: r.get(m, 0) for m in metrics}})
        d += timedelta(days=1)
    return out


def with_compare(db, f: F, fn) -> tuple[dict, Optional[dict]]:
    o = f.other()
    return fn(db, f), (fn(db, o) if o else None)


def kpi_cards(cur: dict, prev: Optional[dict], yoy: Optional[dict], keys) -> list[dict]:
    return [{"key": k, "value": cur.get(k), "prev": prev.get(k) if prev else None, "delta": pct(cur.get(k), prev.get(k)) if prev else None,
             "yoy": pct(cur.get(k), yoy.get(k)) if yoy else None} for k in keys]


def shares(rows: list[dict], key: str, metric: str, table: dict) -> list[dict]:
    tot = sum(r[metric] for r in rows) or 0
    out = [{"key": r[key] or "unknown", "label": L(table, r[key]) or (r[key] or "—"), "value": r[metric], "share": rate(r[metric], tot)} for r in rows]
    return sorted(out, key=lambda r: -r["value"])


def titles(db: Session, paths) -> dict:
    col = Page.title_el if _ui[0] == "el" else Page.title_en
    return dict(db.execute(select(Page.path, col).where(Page.path.in_(list(paths)))).all()) if paths else {}


def top_pages(db, f: F, metric="views", limit=10, where=()) -> list[dict]:
    rows = q(db, PageStat, f, group=(PageStat.path,), metrics=("views", "users", "sessions", "engaged_sessions", "engagement_sec", "entrances", "exits"),
             where=where, order=func.sum(getattr(PageStat, metric)).desc(), limit=limit, need_page=bool(where))
    t = titles(db, [r["path"] for r in rows])
    for r in rows:
        r["title"] = t.get(r["path"]) or r["path"]
        r["engagement_rate"], r["avg_engagement"] = rate(r["engaged_sessions"], r["sessions"]), div(r["engagement_sec"], r["users"], 0)
        r["exit_rate"] = rate(r["exits"], r["sessions"])
    return rows


# ---------------------------------------------------------------- A. Executive dashboard
def module_a(db: Session, f: F) -> dict:
    cur, prev = with_compare(db, f, site_kpis)
    yo = f.other("yoy")
    yoy = site_kpis(db, yo) if yo and db.scalar(select(Totals.id).where(Totals.date <= yo.end, Totals.date >= yo.start).limit(1)) else None
    ev, evp = event_counts(db, f), (event_counts(db, f.other()) if f.other() else {})
    evy = event_counts(db, yo) if yoy else {}
    for d, e in ((cur, ev), (prev, evp), (yoy, evy)):
        if d is not None:
            d["appointment_interactions"] = sum(e.get(k, 0) for k in C.APPOINTMENT_EVENTS)
            d["appointment_requests"] = e.get("appointment_submit", 0)
            d["contact_interactions"] = sum(e.get(k, 0) for k in C.CONTACT_EVENTS)
            d["key_events"] = sum(e.get(k, 0) for k in C.KEY_EVENTS)
            d["conversion_rate"] = rate(d["key_events"], d["sessions"], 2)
    services = q(db, PageStat, f, group=(Page.category,), metrics=("views", "users"), where=(Page.category.in_(C.SERVICE_KEYS),))
    o = f.other()
    monthly = [{"month": r.date.isoformat(), "sessions": None if r.origin == "file" else r.sessions, "users": None if r.origin == "file" else r.users, "views": r.views}
               for r in db.scalars(select(Totals).where(Totals.grain == "month").order_by(Totals.date.desc()).limit(13))][::-1]
    targets = {t.kpi: t.value for t in db.scalars(select(Target))}
    return {
        "kpis": kpi_cards(cur, prev, yoy, ("users", "new_users", "returning_users", "sessions", "views", "avg_engagement", "engagement_rate",
                                           "appointment_interactions", "appointment_requests", "contact_interactions", "conversion_rate")),
        "users_basis": cur["users_basis"],
        "series": series(db, f), "series_prev": series(db, o) if o else [],
        "channels": shares(q(db, Traffic, f, group=(Traffic.channel,), metrics=("sessions",)), "channel", "sessions", C.CHANNELS),
        "devices": shares(q(db, Traffic, f, group=(Traffic.device,), metrics=("sessions",)), "device", "sessions", C.DEVICES),
        "top_pages": top_pages(db, f, limit=10),
        "top_services": shares(services, "category", "views", C.CATEGORIES),
        "monthly": monthly, "targets": targets,
        "annotations": [{"date": a.date.isoformat(), "text": a.text, "id": a.id} for a in
                        db.scalars(select(Annotation).where(Annotation.date >= f.start, Annotation.date <= f.end).order_by(Annotation.date))],
        "demo": origins(db, Totals, Traffic, PageStat, EventStat),
    }


# ---------------------------------------------------------------- B. Audience intelligence
def module_b(db: Session, f: F) -> dict:
    tm = ("sessions", "users", "engaged_sessions", "engagement_sec")

    def eng(rows):
        for r in rows:
            r["engagement_rate"], r["avg_engagement"] = rate(r["engaged_sessions"], r["sessions"]), div(r["engagement_sec"], r["users"], 0)
        return rows
    districts = eng(q(db, Traffic, f, group=(Traffic.district,), metrics=tm))
    tot = sum(r["sessions"] for r in districts) or 0
    for r in districts:
        r["label"], r["share"] = L(C.DISTRICTS, r["district"]) or "—", rate(r["sessions"], tot)
    hours = q(db, HourStat, f, group=(HourStat.date, HourStat.hour), metrics=("sessions",))
    grid = [[0] * 24 for _ in range(7)]
    for r in hours:
        grid[r["date"].weekday()][r["hour"]] += r["sessions"]
    cats = eng(q(db, PageStat, f, group=(Page.category,), metrics=("views",) + tm))
    for r in cats:
        r["label"], r["group"] = L(C.CATEGORIES, r["category"] or "other"), C.CATEGORIES.get(r["category"] or "other", ("", "", "other"))[2]
    k = site_kpis(db, f)
    dev = eng(q(db, Traffic, f, group=(Traffic.device,), metrics=tm))
    for r in dev:
        r["label"] = L(C.DEVICES, r["device"])
    lang = eng(q(db, Traffic, f, group=(Traffic.lang,), metrics=tm))
    for r in lang:
        r["label"] = L(C.LANGS, r["lang"])
    return {
        "countries": shares(q(db, Traffic, f, group=(Traffic.country,), metrics=("sessions",)), "country", "sessions", {})[:8],
        "districts": sorted(districts, key=lambda r: -r["sessions"]),
        "district_note": "ga4_geo",  # GA4 places visitors by IP address at city level; small places are withheld. Read as a guide, not a count.
        "langs": sorted(lang, key=lambda r: -r["sessions"]), "devices": sorted(dev, key=lambda r: -r["sessions"]),
        "browsers": shares(q(db, TechStat, f, group=(TechStat.browser,), metrics=("users",)), "browser", "users", {}),
        "new_returning": {"new": k["new_users"], "returning": k["returning_users"], "basis": k["users_basis"]},
        "heatmap": grid,
        "categories": sorted(cats, key=lambda r: -r["views"]),
        "landing": top_pages(db, f, metric="entrances", limit=10), "exits": top_pages(db, f, metric="exits", limit=10),
        "demo": origins(db, Traffic, PageStat, HourStat, TechStat),
    }


# ---------------------------------------------------------------- C. Healthcare services performance
def _by(by: str):
    return {"category": Page.category, "hospital": Page.hospital, "health_centre": Page.health_centre, "page": Page.path}[by]


def service_rows(db: Session, f: F, by: str = "category", services_only: bool = True) -> list[dict]:
    g = _by(by)
    svc = (Page.category.in_(C.SERVICE_KEYS + ["doctors", "doctor_search"]),) if services_only and not f.category else ()
    notnull = (g.is_not(None),)
    pm = ("views", "users", "sessions", "engaged_sessions", "engagement_sec")
    rows = {r[g.key]: r for r in q(db, PageStat, f, group=(g,), metrics=pm, where=svc + notnull)}
    o = f.other()
    prev = {r[g.key]: r["views"] for r in q(db, PageStat, o, group=(g,), metrics=("views",), where=svc + notnull)} if o else {}
    org = {r[g.key]: r["views"] for r in q(db, PageStat, f, group=(g,), metrics=("views",), where=svc + notnull + (PageStat.channel == "organic_search",))}
    ev: dict = {}
    for r in q(db, EventStat, f, group=(g, EventStat.event), metrics=("count",), where=svc + notnull, need_page=True):
        ev.setdefault(r[g.key], {})[r["event"]] = r["count"]
    se = {r[g.key]: r for r in q(db, SearchStat, f, group=(g,), metrics=("clicks", "impressions", "position_sum"), where=svc + notnull, need_page=True)}
    t = titles(db, rows) if by == "page" else {}
    table = {"category": C.CATEGORIES, "hospital": C.HOSPITALS, "health_centre": C.HEALTH_CENTRES}.get(by, {})
    out = []
    for key, r in rows.items():
        e, s = ev.get(key, {}), se.get(key, {})
        appt = sum(e.get(k, 0) for k in ("appointment_click", "external_booking"))
        contact = sum(e.get(k, 0) for k in C.CONTACT_EVENTS)
        conv = sum(e.get(k, 0) for k in C.KEY_EVENTS)
        out.append({
            "key": key, "label": t.get(key) or L(table, key) or key, "views": r["views"], "users": r["users"], "sessions": r["sessions"],
            "engaged_sessions": r["engaged_sessions"], "engagement_sec": r["engagement_sec"],
            "engagement_rate": rate(r["engaged_sessions"], r["sessions"]), "avg_engagement": div(r["engagement_sec"], r["users"], 0),
            "organic_share": rate(org.get(key, 0), r["views"]), "impressions": s.get("impressions"), "clicks": s.get("clicks"),
            "position": div(s.get("position_sum", 0), s.get("impressions"), 1), "contact_clicks": contact, "appointment_clicks": appt,
            "requests": conv, "interaction_rate": rate(appt + contact, r["sessions"], 2), "conversion_rate": rate(conv, r["sessions"], 2),
            "trend": pct(r["views"], prev.get(key)),
        })
    out.sort(key=lambda r: -r["views"])
    # the two questions the module must answer
    big = [r for r in out if r["sessions"] >= 30]
    if len(big) >= 4:
        mv, mi = median(r["views"] for r in big), median(r["interaction_rate"] or 0 for r in big)
        imps = [r["impressions"] for r in big if r["impressions"]]
        mimp = median(imps) if imps else 0
        for r in big:
            r["flag_low_interaction"] = r["views"] >= mv and (r["interaction_rate"] or 0) < mi * .5
            r["flag_low_visibility"] = bool(r["impressions"] and r["impressions"] >= mimp and (r["position"] or 0) > 10)
    return out


def module_c(db: Session, f: F, by: str = "category") -> dict:
    rows = service_rows(db, f, by)
    weekly = {}
    g = _by(by)
    svc = (Page.category.in_(C.SERVICE_KEYS + ["doctors", "doctor_search"]),) if not f.category else ()
    for r in q(db, PageStat, f, group=(g, PageStat.date), metrics=("views",), where=svc + (g.is_not(None),)):
        weekly.setdefault(r[g.key], {}).setdefault((r["date"] - f.start).days // max(1, math.ceil(f.days / 12)), 0)
        weekly[r[g.key]][(r["date"] - f.start).days // max(1, math.ceil(f.days / 12))] += r["views"]
    for r in rows:
        w = weekly.get(r["key"], {})
        r["spark"] = [w.get(i, 0) for i in range(min(12, f.days))]
    return {"by": by, "rows": rows[:60], "demo": origins(db, PageStat, EventStat, SearchStat),
            "missing": [] if has_rows(db, SearchStat) else ["gsc"]}


# ---------------------------------------------------------------- D. Appointments and conversions
STAGES = [("search", ["doctor_search", "hospital_search", "hc_search"]), ("intent", ["appointment_click", "external_booking"]),
          ("start", ["appointment_start"]), ("submit", ["appointment_submit"]), ("complete", ["booking_complete"])]


def module_d(db: Session, f: F) -> dict:
    if not coverage(db, f)["events"]:
        return {"missing": ["events"], "demo": False}
    ev, o = event_counts(db, f), f.other()
    evp = event_counts(db, o) if o else {}
    complete_measured = bool(db.scalar(select(EventStat.id).where(EventStat.event == "booking_complete").limit(1)))
    funnel, last = [], None
    for key, names in STAGES:
        v = sum(ev.get(n, 0) for n in names)
        measured = key != "complete" or complete_measured
        funnel.append({"key": key, "value": v if measured else None, "prev": sum(evp.get(n, 0) for n in names) if o and measured else None,
                       "rate_from_previous": rate(v, last) if measured and last else None, "measured": measured})
        if measured:
            last = v
    sessions = site_kpis(db, f)["sessions"]
    by_dev = {}
    for r in q(db, EventStat, f, group=(EventStat.device, EventStat.event), metrics=("count",), where=(EventStat.event.in_(["appointment_click", "appointment_start", "appointment_submit"]),)):
        by_dev.setdefault(r["device"], {})[r["event"]] = r["count"]
    devices = [{"device": d, "label": L(C.DEVICES, d), "clicks": e.get("appointment_click", 0), "starts": e.get("appointment_start", 0), "submits": e.get("appointment_submit", 0),
                "completion": rate(e.get("appointment_submit", 0), e.get("appointment_start", 0))} for d, e in by_dev.items() if d]
    by_page: dict = {}
    for r in q(db, EventStat, f, group=(EventStat.path, EventStat.event), metrics=("count",),
               where=(EventStat.event.in_(["appointment_click", "appointment_start", "appointment_submit", "phone_click", "external_booking"]),)):
        by_page.setdefault(r["path"], {})[r["event"]] = r["count"]
    views = {r["path"]: r["views"] for r in q(db, PageStat, f, group=(PageStat.path,), metrics=("views",), where=(PageStat.path.in_(list(by_page)),))} if by_page else {}
    t = titles(db, by_page)
    pages = []
    for p, e in by_page.items():
        st, su = e.get("appointment_start", 0), e.get("appointment_submit", 0)
        pages.append({"path": p, "title": t.get(p) or p, "views": views.get(p, 0), "clicks": e.get("appointment_click", 0), "starts": st, "submits": su,
                      "phone": e.get("phone_click", 0), "external": e.get("external_booking", 0),
                      "click_rate": rate(e.get("appointment_click", 0), views.get(p), 2), "completion": rate(su, st), "abandoned": st - su if st else None})
    pages.sort(key=lambda r: -(r["clicks"] + r["phone"]))
    friction = sorted([p for p in pages if p["starts"] >= 20 and p["completion"] is not None], key=lambda r: r["completion"])[:8]
    names = ["appointment_click", "appointment_submit", "phone_click", "external_booking", "doctor_search", "hospital_search", "hc_search",
             "contact_submit", "doctor_contact", "hospital_contact", "email_click", "directions_click"]
    cards = [{"key": n, "label": L(C.EVENTS, n), "value": ev.get(n, 0), "delta": pct(ev.get(n, 0), evp.get(n)) if o else None} for n in names]
    daily = series(db, f, EventStat, metrics=("count",), where=(EventStat.event == "appointment_submit",))
    return {"funnel": funnel, "cards": cards, "devices": devices, "pages": pages[:40], "friction": friction, "series": daily,
            "overall_rate": rate(ev.get("appointment_submit", 0), sessions, 2), "sessions": sessions,
            "missing": [] if complete_measured else ["booking_system"], "demo": origins(db, EventStat, PageStat)}


# ---------------------------------------------------------------- E. SEO and Google search
SM = ("clicks", "impressions", "position_sum")


def _seo(r: dict) -> dict:
    r["ctr"], r["position"] = rate(r["clicks"], r["impressions"], 2), div(r["position_sum"], r["impressions"], 1)
    return r


def expected_ctr(position: float) -> float:
    """Rough share of impressions that turn into clicks at a given average position. A yardstick, not a fact."""
    return min(40.0, 32.0 / max(position, 1) ** 1.05)


def module_e(db: Session, f: F) -> dict:
    if not has_rows(db, SearchStat):
        return {"missing": ["gsc"], "demo": False}
    o = f.other()
    cur, prev = _seo(one(db, SearchStat, f, SM)), (_seo(one(db, SearchStat, o, SM)) if o else None)
    queries = [_seo(r) for r in q(db, SearchStat, f, group=(SearchStat.query,), metrics=SM, order=func.sum(SearchStat.clicks).desc(), limit=300)]
    pq = {r["query"]: _seo(r) for r in q(db, SearchStat, o, group=(SearchStat.query,), metrics=SM)} if o else {}
    for r in queries:
        p = pq.get(r["query"])
        r["clicks_delta"], r["position_delta"] = (pct(r["clicks"], p["clicks"]) if p else None), (round(r["position"] - p["position"], 1) if p and p["position"] and r["position"] else None)
    mi = median(r["impressions"] for r in queries) if queries else 0
    low_ctr = sorted([{**r, "expected_ctr": round(expected_ctr(r["position"]), 1), "missed_clicks": round(r["impressions"] * (expected_ctr(r["position"]) - r["ctr"]) / 100)}
                      for r in queries if r["impressions"] >= mi and r["position"] and r["ctr"] is not None and r["ctr"] < expected_ctr(r["position"]) * .6],
                     key=lambda r: -r["missed_clicks"])[:15]
    striking = sorted([r for r in queries if r["position"] and 8 <= r["position"] <= 20 and r["impressions"] >= mi], key=lambda r: -r["impressions"])[:15]
    pages = {r["path"]: _seo(r) for r in q(db, SearchStat, f, group=(SearchStat.path,), metrics=SM)}
    pp = {r["path"]: _seo(r) for r in q(db, SearchStat, o, group=(SearchStat.path,), metrics=SM)} if o else {}
    t = titles(db, pages)
    moves = [{"path": p, "title": t.get(p) or p, "clicks": r["clicks"], "prev_clicks": pp[p]["clicks"], "change": r["clicks"] - pp[p]["clicks"],
              "impressions": r["impressions"], "position": r["position"], "prev_position": pp[p]["position"]} for p, r in pages.items() if p in pp]
    demand = q(db, SearchStat, f, group=(Page.category,), metrics=SM, need_page=True)
    for r in demand:
        _seo(r)
        r["label"] = L(C.CATEGORIES, r["category"] or "other")
    ai = one(db, Traffic, f, ("sessions",), where=(Traffic.channel == "ai_assistant",))["sessions"]
    aip = one(db, Traffic, o, ("sessions",), where=(Traffic.channel == "ai_assistant",))["sessions"] if o else None
    return {
        "kpis": [{"key": k, "value": cur[k], "prev": prev[k] if prev else None,
                  "delta": (round(cur[k] - prev[k], 1) if k == "position" and prev and prev[k] and cur[k] else pct(cur[k], prev[k])) if prev else None}
                 for k in ("clicks", "impressions", "ctr", "position")],
        "series": [_seo(r) | {"date": r["date"].isoformat()} for r in q(db, SearchStat, f, group=(SearchStat.date,), metrics=SM, order=SearchStat.date)],
        "queries": queries[:50], "low_ctr": low_ctr, "striking": striking,
        "gaining": sorted([m for m in moves if m["change"] > 0], key=lambda r: -r["change"])[:10],
        "losing": sorted([m for m in moves if m["change"] < 0], key=lambda r: r["change"])[:10],
        "demand": sorted(demand, key=lambda r: -r["impressions"]),
        "ai_sessions": {"value": ai, "delta": pct(ai, aip) if o else None},
        "missing": ["competitors", "keyword_volume"], "demo": origins(db, SearchStat),
    }


# ---------------------------------------------------------------- F. Content and communication
def module_f(db: Session, f: F) -> dict:
    pm = ("views", "users", "sessions", "engaged_sessions", "engagement_sec", "entrances")
    where = (Page.category.in_(C.CONTENT_KEYS),) if not f.category else ()
    rows = {r["category"]: r for r in q(db, PageStat, f, group=(Page.category,), metrics=pm, where=where)}
    o = f.other()
    prev = {r["category"]: r["views"] for r in q(db, PageStat, o, group=(Page.category,), metrics=("views",), where=where)} if o else {}
    by_ch: dict = {}
    for r in q(db, PageStat, f, group=(Page.category, PageStat.channel), metrics=("views",), where=where):
        by_ch.setdefault(r["category"], {})[r["channel"]] = r["views"]
    n_pages = dict(db.execute(select(Page.category, func.count(distinct(PageStat.path))).join(Page, Page.path == PageStat.path)
                              .where(PageStat.date >= f.start, PageStat.date <= f.end).group_by(Page.category)).all())
    inter = {r["category"]: r["count"] for r in q(db, EventStat, f, group=(Page.category,), metrics=("count",), where=where, need_page=True)}
    site = site_kpis(db, replace(f, category=None, hospital=None, health_centre=None, ignored=set()))
    out = []
    for cat, r in rows.items():
        er = rate(r["engaged_sessions"], r["sessions"])
        ch = by_ch.get(cat, {})
        out.append({"key": cat, "label": L(C.CATEGORIES, cat), "pages": n_pages.get(cat, 0), "reach": r["users"], "views": r["views"], "engagement_rate": er,
                    "sessions": r["sessions"], "engaged_sessions": r["engaged_sessions"],
                    "avg_engagement": div(r["engagement_sec"], r["users"], 0), "entrances": r["entrances"],
                    "social": ch.get("organic_social", 0) + ch.get("paid_social", 0), "referral": ch.get("referral", 0),
                    "social_share": rate(ch.get("organic_social", 0) + ch.get("paid_social", 0), r["views"]),
                    "interactions": inter.get(cat, 0), "views_per_page": div(r["views"], n_pages.get(cat), 0), "trend": pct(r["views"], prev.get(cat))})
    # effectiveness: half engagement against the site average, half views per item against the median category. 100 = site norm.
    mvp = median([r["views_per_page"] or 0 for r in out]) if out else 0
    for r in out:
        a = (r["engagement_rate"] or 0) / (site["engagement_rate"] or 1)
        b = (r["views_per_page"] or 0) / (mvp or 1)
        r["effectiveness"] = round(min(200, 50 * a + 50 * min(b, 3)))
    out.sort(key=lambda r: -r["views"])
    top = top_pages(db, f, limit=15, where=where)
    cats = dict(db.execute(select(Page.path, Page.category).where(Page.path.in_([r["path"] for r in top]))).all()) if top else {}
    for r in top:
        r["category"] = L(C.CATEGORIES, cats.get(r["path"]))
    topics = []
    if has_rows(db, SearchStat):
        for r in q(db, SearchStat, replace(f, category=None, ignored=set()), group=(SearchStat.query,), metrics=SM, order=func.sum(SearchStat.impressions).desc(), limit=120):
            _seo(r)
            if r["position"] and r["position"] > 8 and r["impressions"] >= 200:
                topics.append({"topic": r["query"], "source": "google", "evidence": r["impressions"], "position": r["position"]})
    for r in q(db, SiteSearch, replace(f, ignored=set()), group=(SiteSearch.term,), metrics=("searches", "no_results"), order=func.sum(SiteSearch.no_results).desc(), limit=10):
        if r["no_results"] and r["no_results"] >= r["searches"] * .5:
            topics.append({"topic": r["term"], "source": "site_search", "evidence": r["searches"], "position": None})
    f.ignored.discard("category")
    return {"rows": out, "top": top, "topics": sorted(topics, key=lambda r: -r["evidence"])[:14], "site_engagement_rate": site["engagement_rate"],
            "demo": origins(db, PageStat, SearchStat, SiteSearch)}


# ---------------------------------------------------------------- G. Digital marketing
AM = ("impressions", "reach", "clicks", "cost", "conversions", "engagements")


def _ad(r: dict) -> dict:
    r["ctr"], r["cpc"], r["cost_per_conversion"] = rate(r["clicks"], r["impressions"], 2), div(r["cost"], r["clicks"]), div(r["cost"], r["conversions"])
    r["cost"], r["conversions"] = round(r["cost"], 2), round(r["conversions"], 1)
    return r


def module_g(db: Session, f: F) -> dict:
    if not has_rows(db, AdStat):
        return {"missing": ["gads", "meta"], "demo": False}
    o = f.other()
    cur, prev = _ad(one(db, AdStat, f, AM)), (_ad(one(db, AdStat, o, AM)) if o else None)
    plats = [_ad(r) for r in q(db, AdStat, f, group=(AdStat.platform,), metrics=AM)]
    camps = [_ad(r) for r in q(db, AdStat, f, group=(AdStat.campaign, AdStat.platform, AdStat.landing), metrics=AM, order=func.sum(AdStat.cost).desc())]
    paths = {c["landing"] for c in camps if c["landing"]}
    land = {r["path"]: r for r in q(db, PageStat, replace(f, ignored=set()), group=(PageStat.path,), metrics=("sessions", "engaged_sessions", "views"), where=(PageStat.path.in_(list(paths)),))} if paths else {}
    req = {r["path"]: r["count"] for r in q(db, EventStat, replace(f, ignored=set()), group=(EventStat.path,), metrics=("count",),
                                             where=(EventStat.path.in_(list(paths)), EventStat.event.in_(C.KEY_EVENTS)))} if paths else {}
    t = titles(db, paths)
    cpcs = [c["cost_per_conversion"] for c in camps if c["cost_per_conversion"]]
    mcpc, mctr = (median(cpcs) if cpcs else None), (median([c["ctr"] or 0 for c in camps]) if camps else None)
    for c in camps:
        lp = land.get(c["landing"], {})
        c["landing_title"] = t.get(c["landing"]) or c["landing"]
        c["landing_engagement"] = rate(lp.get("engaged_sessions", 0), lp.get("sessions"))
        c["landing_requests"] = req.get(c["landing"], 0)  # all requests sent from that page in the period, whatever the visitor's source
        c["inefficient"] = bool((mcpc and c["cost_per_conversion"] and c["cost_per_conversion"] > mcpc * 1.5) or (mctr and (c["ctr"] or 0) < mctr * .5)
                                or (c["cost"] > 100 and not c["conversions"]))
    today_m = f.end.replace(day=1)
    mtd = db.scalar(select(func.sum(AdStat.cost)).where(AdStat.date >= today_m, AdStat.date <= f.end)) or 0
    budget = db.get(Target, "ad_budget")
    dim = ((today_m.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)).day
    pacing = {"month": today_m.isoformat(), "spent": round(mtd, 2), "budget": budget.value if budget else None, "day": f.end.day, "days": dim,
              "projected": round(mtd / f.end.day * dim, 2)}
    daily = [{"date": r["date"].isoformat(), "cost": round(r["cost"], 2), "clicks": r["clicks"]} for r in q(db, AdStat, f, group=(AdStat.date,), metrics=("cost", "clicks"), order=AdStat.date)]
    return {"kpis": [{"key": k, "value": cur[k], "prev": prev[k] if prev else None, "delta": pct(cur[k], prev[k]) if prev else None}
                     for k in ("reach", "impressions", "clicks", "ctr", "cpc", "cost", "conversions", "cost_per_conversion")],
            "platforms": sorted(plats, key=lambda r: -r["cost"]), "campaigns": camps, "pacing": pacing, "series": daily,
            "missing": ["revenue"], "demo": origins(db, AdStat)}


# ---------------------------------------------------------------- H. Revenue and business opportunity
FINANCE_FIELDS = ["month", "service or price-list code", "number of paid episodes (non-GHS)", "revenue invoiced (€)", "revenue collected (€)", "district of the patient (optional)"]


def module_h(db: Session, f: F) -> dict:
    paid = (Page.paid.is_(True),)
    pm = ("views", "users", "sessions", "engaged_sessions", "engagement_sec")
    o = f.other()
    cur = q(db, PageStat, f, metrics=pm, where=paid, need_page=True)[0]
    prev = q(db, PageStat, o, metrics=pm, where=paid, need_page=True)[0] if o else None
    enq, enqp = event_counts(db, f, ["paid_enquiry"]).get("paid_enquiry", 0), (event_counts(db, o, ["paid_enquiry"]).get("paid_enquiry", 0) if o else None)
    if not db.scalar(select(Page.path).where(Page.paid.is_(True)).limit(1)):  # no page is marked as a paid service: unknown, not zero
        cur = {k: None for k in cur}
        prev = None
    pages = top_pages(db, f, limit=10, where=paid)
    abroad = one(db, Traffic, f, ("sessions",), where=(Traffic.district == "abroad",))["sessions"]
    en = one(db, Traffic, f, ("sessions",), where=(Traffic.lang == "en",))["sessions"]
    total = one(db, Traffic, f, ("sessions",))["sessions"]
    countries = [c for c in shares(q(db, Traffic, f, group=(Traffic.country,), metrics=("sessions",)), "country", "sessions", {}) if c["key"] != "Cyprus"][:6]
    districts = shares([r for r in q(db, Traffic, f, group=(Traffic.district,), metrics=("sessions",)) if r["district"] not in ("abroad", "unknown", "")], "district", "sessions", C.DISTRICTS)
    queries = []
    if has_rows(db, SearchStat):
        queries = [_seo(r) for r in q(db, SearchStat, f, group=(SearchStat.query,), metrics=SM, where=paid, need_page=True, order=func.sum(SearchStat.impressions).desc(), limit=10)]
    potential = [r for r in service_rows(db, replace(f, ignored=set()), "category") if r.get("flag_low_interaction") or r.get("flag_low_visibility")]
    return {
        "kpis": [{"key": "paid_views", "value": cur["views"], "delta": pct(cur["views"], prev["views"]) if prev else None},
                 {"key": "paid_users", "value": cur["users"], "delta": pct(cur["users"], prev["users"]) if prev else None},
                 {"key": "paid_engagement", "value": rate(cur["engaged_sessions"], cur["sessions"]), "delta": None},
                 {"key": "paid_enquiries", "value": enq, "delta": pct(enq, enqp) if o else None},
                 {"key": "enquiry_rate", "value": rate(enq, cur["sessions"], 2), "delta": None},
                 {"key": "abroad_sessions", "value": abroad, "delta": None}, {"key": "english_sessions", "value": en, "delta": None}],
        "abroad_share": rate(abroad, total), "english_share": rate(en, total),
        "pages": pages, "queries": queries, "countries": countries, "districts": districts, "potential": potential,
        # nothing below can be computed from website data alone
        "financial": {k: None for k in ("revenue", "revenue_per_conversion", "conversion_value", "cost_per_acquisition", "revenue_trend", "estimated_opportunity")},
        "finance_fields": FINANCE_FIELDS, "missing": ["finance", "booking_system"], "demo": origins(db, PageStat, EventStat, Traffic),
    }


# ---------------------------------------------------------------- I. User experience and website optimisation
SEV = {"high": 3, "medium": 2, "low": 1, "ok": 0}


def module_i(db: Session, f: F) -> dict:
    checks = db.scalars(select(UxCheck).where(UxCheck.severity != "ok")).all()
    views = {r["path"]: r["views"] for r in q(db, PageStat, replace(f, ignored=set()), group=(PageStat.path,), metrics=("views",))}
    t = titles(db, {c.path for c in checks})
    issues = []
    for c in checks:
        v = views.get(C.normalise(c.path)[0], 0)
        score = C.UX_CHECKS.get(c.check, ("", "", 2))[2] * SEV[c.severity] * math.log10(v + 10)
        issues.append({"path": c.path, "title": t.get(c.path) or c.path, "check": c.check, "label": L(C.UX_CHECKS, c.check), "severity": c.severity,
                       "value": c.value, "detail": c.detail, "views": v, "score": round(score, 1), "origin": c.origin})
    issues.sort(key=lambda r: -r["score"])
    groups: dict = {}
    for i in issues:
        g = groups.setdefault(i["check"], {"check": i["check"], "label": i["label"], "pages": 0, "high": 0, "views": 0})
        g["pages"] += 1
        g["high"] += i["severity"] == "high"
        g["views"] += i["views"]
    n_pages = db.scalar(select(func.count()).select_from(Page)) or 0
    bad = len({i["path"] for i in issues if i["severity"] in ("high", "medium")})
    dev = {r["device"]: r for r in q(db, Traffic, replace(f, ignored=set()), group=(Traffic.device,), metrics=("sessions", "engaged_sessions"))}
    er = {d: rate(r["engaged_sessions"], r["sessions"]) for d, r in dev.items()}
    terms = q(db, SiteSearch, replace(f, ignored=set()), group=(SiteSearch.term,), metrics=("searches", "no_results"), order=func.sum(SiteSearch.searches).desc(), limit=20)
    for r in terms:
        r["no_result_rate"] = rate(r["no_results"], r["searches"])
    last = db.scalar(select(func.max(UxCheck.run_at)))
    tags = [{"detail": c.detail, "pages": c.value, "origin": c.origin} for c in db.scalars(select(UxCheck).where(UxCheck.check == "third_party_tag"))]
    return {"tags": tags, "top10": issues[:10], "issues": issues[:80], "groups": sorted(groups.values(), key=lambda g: -(g["high"] * 100 + g["pages"])),
            "health": {"pages": n_pages, "with_issues": bad, "score": rate(n_pages - bad, n_pages, 0) if n_pages else None},
            "mobile_gap": {"mobile": er.get("mobile"), "desktop": er.get("desktop")},
            "site_search": terms, "last_run": last.isoformat() if last else None,
            "missing": [] if checks else ["crawl"], "demo": any(c.origin == "demo" for c in checks) or origins(db, SiteSearch)}


MODULES = {"a": module_a, "b": module_b, "c": module_c, "d": module_d, "e": module_e, "f": module_f, "g": module_g, "h": module_h, "i": module_i}


def run(db: Session, key: str, f: F, **kw) -> dict:
    _ui[0] = f.ui
    f = fit(db, f)
    out = MODULES[key](db, f, **kw)
    cov = coverage(db, f)
    if key == "a":
        out["channels_metric"] = "sessions"
    if not cov["detail"]:
        keep = set().union(*[CH_CARDS[b] for b in channel_bases(db, f)]) if key in ("a", "b") else set()
        cards = [dict(c) for c in out.get("kpis", []) if c["key"] in keep]
        nr = dict(out["new_returning"]) if key == "b" and keep & {"new", "returning"} else None
        blank(out, NEED_DETAIL)
        for c in cards:  # figures a channel file does hold for this period
            next(x for x in out["kpis"] if x["key"] == c["key"]).update(c)
        if nr:
            out["new_returning"] = nr
        if key == "a":
            out["channels"], out["channels_metric"] = file_channels(db, f)
        for r in out.get("rows", []) if key == "c" else []:
            r["spark"] = []
        for k in ("landing", "exits"):  # lists ranked by a figure the file does not hold
            if k in out:
                out[k] = []
    if not cov["events"]:
        blank(out, NEED_EVENTS)
    out["coverage"] = cov
    out["ignored"] = sorted(f.ignored)
    out["period"] = {"start": f.start.isoformat(), "end": f.end.isoformat(), "days": f.days, "compare": f.compare, "fit": f.fit,
                     "asked": ({"start": f.asked[0].isoformat(), "end": f.asked[1].isoformat()} if f.asked else None),
                     "prev": ({"start": f.other().start.isoformat(), "end": f.other().end.isoformat()} if f.other() else None)}
    return out
