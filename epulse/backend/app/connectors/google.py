"""Google sources: GA4 (Data API), Search Console and Google Ads, with one service-account key.

NOT TESTED against SHSO's accounts: no access existed when this was written, and Google's documentation could not be
opened from the build environment. Field names follow the public API as known in 2026; the first real run must be
watched (Data sources screen shows the answer of each run). What the administrator of each product has to do is in
docs/CONNECTIONS.md: add the service account's e-mail as a Viewer on the GA4 property, as a user on the Search Console
property and on the Google Ads account.

Only aggregated rows are read. No user-level export, no User-ID, no audiences are requested.
"""
import json
import time
from datetime import date, timedelta
from urllib.parse import quote

import httpx
import jwt
from sqlalchemy import delete

from .. import catalog as C
from .. import vault
from ..config import settings
from ..models import AdStat, EventStat, HourStat, PageStat, SearchStat, TechStat, Totals, Traffic

SCOPES = {"ga4": "https://www.googleapis.com/auth/analytics.readonly", "gsc": "https://www.googleapis.com/auth/webmasters.readonly",
          "gads": "https://www.googleapis.com/auth/adwords"}
CHANNEL = {"Organic Search": "organic_search", "Direct": "direct", "Organic Social": "organic_social", "Paid Search": "paid_search",
           "Paid Social": "paid_social", "Referral": "referral", "Email": "email", "AI Assistant": "ai_assistant", "Organic Video": "organic_social"}
AI_SOURCES = ("chatgpt", "openai", "gemini", "copilot", "perplexity", "claude.ai")
REGION = {"Nicosia": "nicosia", "Lefkosia": "nicosia", "Limassol": "limassol", "Lemesos": "limassol", "Larnaca": "larnaca", "Larnaka": "larnaca",
          "Paphos": "paphos", "Pafos": "paphos", "Famagusta": "famagusta", "Ammochostos": "famagusta"}
EVENT_BY_GA = {v[2]: k for k, v in C.EVENTS.items()}


def client() -> httpx.Client:
    return httpx.Client(timeout=120, proxy=settings.https_proxy or None, trust_env=not settings.https_proxy)


def token(db, product: str, http: httpx.Client) -> str:
    raw = vault.get(db, "google_sa_json")
    if not raw:
        raise RuntimeError("No Google service-account key is saved")
    sa = json.loads(raw)
    now = int(time.time())
    assertion = jwt.encode({"iss": sa["client_email"], "scope": SCOPES[product], "aud": sa["token_uri"], "iat": now, "exp": now + 3000}, sa["private_key"], algorithm="RS256")
    r = http.post(sa["token_uri"], data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion})
    r.raise_for_status()
    return r.json()["access_token"]


def _channel(group: str, source: str) -> str:
    if any(s in (source or "").lower() for s in AI_SOURCES):
        return "ai_assistant"
    return CHANNEL.get(group, "other")


def _district(country: str, region: str) -> str:
    if country != "Cyprus":
        return "abroad"
    return next((v for k, v in REGION.items() if k.lower() in (region or "").lower()), "unknown")


def _lang(browser_language: str) -> str:
    b = (browser_language or "").lower()
    return "el" if b.startswith(("greek", "el")) else "en" if b.startswith(("english", "en")) else "other"


def ga4_report(http, tok, prop, start: date, end: date, dims, mets, flt=None) -> tuple[list[dict], list[str]]:
    rows, notes, offset = [], [], 0
    while True:
        body = {"dateRanges": [{"startDate": start.isoformat(), "endDate": end.isoformat()}], "dimensions": [{"name": d} for d in dims],
                "metrics": [{"name": m} for m in mets], "limit": 100000, "offset": offset, "keepEmptyRows": False}
        if flt:
            body["dimensionFilter"] = flt
        r = http.post(f"https://analyticsdata.googleapis.com/v1beta/properties/{prop}:runReport", headers={"Authorization": f"Bearer {tok}"}, json=body)
        r.raise_for_status()
        j = r.json()
        md = j.get("metadata", {})
        if md.get("subjectToThresholding"):
            notes.append("Google withheld some small rows (thresholding)")
        if md.get("dataLossFromOtherRow"):
            notes.append("some rows were folded into '(other)'")
        for x in j.get("rows", []):
            rows.append({**{d: v["value"] for d, v in zip(dims, x["dimensionValues"])}, **{m: float(v["value"]) for m, v in zip(mets, x["metricValues"])}})
        offset += 100000
        if offset >= int(j.get("rowCount", 0)):
            return rows, sorted(set(notes))


def _d(s: str) -> date:
    return date(int(s[:4]), int(s[4:6]), int(s[6:8]))


def _replace(db, model, start, end, rows, origin, extra=()):
    db.execute(delete(model).where(model.date >= start, model.date <= end, model.origin.in_(("demo", origin)), *extra))
    for i in range(0, len(rows), 5000):
        db.execute(model.__table__.insert(), [dict(origin=origin, **r) for r in rows[i:i + 5000]])
    return len(rows)


def sync_ga4(db, start: date, end: date) -> tuple[int, str]:
    prop = vault.get(db, "ga4_property")
    if not prop:
        raise RuntimeError("No GA4 property ID is saved")
    notes, n = [], 0
    base = ["activeUsers", "newUsers", "sessions", "engagedSessions", "userEngagementDuration", "screenPageViews"]
    with client() as http:
        tok = token(db, "ga4", http)

        def rep(dims, mets, flt=None):
            rows, nn = ga4_report(http, tok, prop, start, end, dims, mets, flt)
            notes.extend(nn)
            return rows
        # site totals per day, with new and returning users
        day = {r["date"]: r for r in rep(["date"], base)}
        nvr: dict = {}
        for r in rep(["date", "newVsReturning"], ["activeUsers"]):
            nvr.setdefault(r["date"], {})[r["newVsReturning"]] = r["activeUsers"]
        tot = [dict(grain="day", date=_d(k), users=int(r["activeUsers"]), new_users=int(r["newUsers"]), returning_users=int(nvr.get(k, {}).get("returning", 0)),
                    sessions=int(r["sessions"]), engaged_sessions=int(r["engagedSessions"]), engagement_sec=r["userEngagementDuration"], views=int(r["screenPageViews"])) for k, r in day.items()]
        n += _replace(db, Totals, start, end, tot, "ga4", (Totals.grain == "day",))
        # exact monthly users for every whole calendar month in the range
        m = start.replace(day=1)
        while m <= end:
            nxt = (m.replace(day=28) + timedelta(days=4)).replace(day=1)
            if m >= start and nxt - timedelta(days=1) <= end:
                r, nn = ga4_report(http, tok, prop, m, nxt - timedelta(days=1), ["newVsReturning"], base)
                if r:
                    allr, _ = ga4_report(http, tok, prop, m, nxt - timedelta(days=1), [], base)
                    a = allr[0]
                    ret = next((x["activeUsers"] for x in r if x["newVsReturning"] == "returning"), 0)
                    _replace(db, Totals, m, m, [dict(grain="month", date=m, users=int(a["activeUsers"]), new_users=int(a["newUsers"]), returning_users=int(ret), sessions=int(a["sessions"]),
                                                     engaged_sessions=int(a["engagedSessions"]), engagement_sec=a["userEngagementDuration"], views=int(a["screenPageViews"]))], "ga4", (Totals.grain == "month",))
            m = nxt
        tr = [dict(date=_d(r["date"]), channel=_channel(r["sessionDefaultChannelGroup"], r["sessionSource"]), source=r["sessionSource"][:80], medium=r["sessionMedium"][:40],
                   campaign=("" if r["sessionCampaignName"] in ("(not set)", "(direct)", "(organic)", "(referral)") else r["sessionCampaignName"])[:120],
                   device=r["deviceCategory"], lang=_lang(r["language"]), country=r["country"][:60], district=_district(r["country"], r["region"]),
                   users=int(r["activeUsers"]), new_users=int(r["newUsers"]), sessions=int(r["sessions"]), engaged_sessions=int(r["engagedSessions"]),
                   engagement_sec=r["userEngagementDuration"], views=int(r["screenPageViews"]))
              for r in rep(["date", "sessionDefaultChannelGroup", "sessionSource", "sessionMedium", "sessionCampaignName", "deviceCategory", "language", "country", "region"], base)]
        n += _replace(db, Traffic, start, end, tr, "ga4")
        ent = {}
        for r in rep(["date", "landingPage", "deviceCategory", "sessionDefaultChannelGroup"], ["sessions"]):
            p, lang = C.normalise(r["landingPage"])
            ent[(r["date"], p, lang, r["deviceCategory"], r["sessionDefaultChannelGroup"])] = int(r["sessions"])
        pg = []
        for r in rep(["date", "pagePath", "deviceCategory", "sessionDefaultChannelGroup"], ["screenPageViews", "activeUsers", "sessions", "engagedSessions", "userEngagementDuration"]):
            p, lang = C.normalise(r["pagePath"])
            # exits are not offered by the Data API: left at 0, and the exit-page table says so
            pg.append(dict(date=_d(r["date"]), path=p, device=r["deviceCategory"], lang=lang, channel=_channel(r["sessionDefaultChannelGroup"], ""), views=int(r["screenPageViews"]),
                           users=int(r["activeUsers"]), sessions=int(r["sessions"]), engaged_sessions=int(r["engagedSessions"]), engagement_sec=r["userEngagementDuration"],
                           entrances=ent.get((r["date"], p, lang, r["deviceCategory"], r["sessionDefaultChannelGroup"]), 0), exits=0))
        n += _replace(db, PageStat, start, end, pg, "ga4")
        flt = {"filter": {"fieldName": "eventName", "inListFilter": {"values": list(EVENT_BY_GA)}}}
        ev = []
        for r in rep(["date", "eventName", "pagePath", "deviceCategory", "sessionDefaultChannelGroup"], ["eventCount"], flt):
            p, lang = C.normalise(r["pagePath"])
            ev.append(dict(date=_d(r["date"]), event=EVENT_BY_GA[r["eventName"]], path=p, device=r["deviceCategory"], lang=lang, channel=_channel(r["sessionDefaultChannelGroup"], ""), count=int(r["eventCount"])))
        n += _replace(db, EventStat, start, end, ev, "ga4")
        n += _replace(db, HourStat, start, end, [dict(date=_d(r["date"]), hour=int(r["hour"]), sessions=int(r["sessions"])) for r in rep(["date", "hour"], ["sessions"])], "ga4")
        n += _replace(db, TechStat, start, end, [dict(date=_d(r["date"]), browser=r["browser"][:40], device=r["deviceCategory"], users=int(r["activeUsers"])) for r in rep(["date", "browser", "deviceCategory"], ["activeUsers"])], "ga4")
    seen = {e["event"] for e in ev}
    absent = [C.EVENTS[k][2] for k in C.EVENTS if k not in seen]
    if absent:
        notes.append("events not received from the site: " + ", ".join(absent))
    return n, "; ".join(sorted(set(notes)))


def sync_gsc(db, start: date, end: date) -> tuple[int, str]:
    site = vault.get(db, "gsc_site")
    if not site:
        raise RuntimeError("No Search Console property is saved")
    rows, first = [], 0
    with client() as http:
        tok = token(db, "gsc", http)
        while True:
            r = http.post(f"https://www.googleapis.com/webmasters/v3/sites/{quote(site, safe='')}/searchAnalytics/query",
                          headers={"Authorization": f"Bearer {tok}"},
                          json={"startDate": start.isoformat(), "endDate": end.isoformat(), "dimensions": ["date", "query", "page"], "rowLimit": 25000, "startRow": first})
            r.raise_for_status()
            got = r.json().get("rows", [])
            for x in got:
                d, query, page = x["keys"]
                path = C.normalise(httpx.URL(page).path)[0]
                rows.append(dict(date=date.fromisoformat(d), query=query[:200], path=path, device="", clicks=int(x["clicks"]), impressions=int(x["impressions"]),
                                 position_sum=x["position"] * x["impressions"]))
            first += 25000
            if len(got) < 25000:
                break
    return _replace(db, SearchStat, start, end, rows, "gsc"), "Google leaves out rare queries, so query rows add up to less than the property total"


def sync_gads(db, start: date, end: date) -> tuple[int, str]:
    cust = vault.get(db, "gads_customer").replace("-", "")
    if not cust:
        raise RuntimeError("No Google Ads customer ID is saved")
    q = ("SELECT segments.date, campaign.name, metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.conversions "
         f"FROM campaign WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'")
    rows = []
    with client() as http:
        h = {"Authorization": f"Bearer {token(db, 'gads', http)}"}
        if vault.get(db, "gads_developer_token").strip():  # optional: Google retired these in September 2026 and ignores the header
            h["developer-token"] = vault.get(db, "gads_developer_token").strip()
        if vault.get(db, "gads_login_customer"):
            h["login-customer-id"] = vault.get(db, "gads_login_customer").replace("-", "")
        r = http.post(f"https://googleads.googleapis.com/v21/customers/{cust}/googleAds:searchStream", headers=h, json={"query": q})
        r.raise_for_status()
        for chunk in r.json():
            for x in chunk.get("results", []):
                m = x["metrics"]
                rows.append(dict(date=date.fromisoformat(x["segments"]["date"]), platform="google", campaign=x["campaign"]["name"][:160], landing="", impressions=int(m.get("impressions", 0)),
                                 reach=0, clicks=int(m.get("clicks", 0)), cost=int(m.get("costMicros", 0)) / 1e6, conversions=float(m.get("conversions", 0)), engagements=0))
    return _replace(db, AdStat, start, end, rows, "gads", (AdStat.platform == "google",)), "reach is not reported by Google Ads search campaigns"
