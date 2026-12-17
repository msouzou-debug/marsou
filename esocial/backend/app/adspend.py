"""Spend from the ad accounts: Meta Ads Manager, LinkedIn Campaign Manager, Google Ads, TikTok Ads Manager, X Ads.

The spend comes in as the export file of the ad platform, the same way the statistics do. Each line of the file is a
campaign as the platform names it. The user pairs it once with an eSocial campaign and the pairing is remembered.
The imported total then replaces the hand-typed spend and paid clicks of that campaign and network.

The column names below were written from memory of the platforms' exports, not checked against real SHSO files.
The reader reports the columns it used and the ones it ignored, so a first real file shows at once what is missing.
"""
import json
import re
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import csvimport, netstats
from .config import settings
from .db import now
from .inbox import fold
from .models import AdCampaign, AdSpend, AppSetting, Campaign, CampaignBudget

# platform: (name, network that carries the spend)
PLATFORMS = {
    "meta": ("Meta Ads Manager", "fb"),
    "linkedin": ("LinkedIn Campaign Manager", "li"),
    "google": ("Google Ads", "yt"),
    "tiktok": ("TikTok Ads Manager", "tt"),
    "x": ("X Ads", "x"),
}
COLS = {
    "name": ["campaign name", "campaign", "campaign group name", "campaign group", "όνομα καμπάνιας", "όνομα εκστρατείας", "καμπάνια", "εκστρατεία"],
    "spent": ["amount spent", "total spent", "spend", "spent", "cost", "total cost", "billed charge", "ποσό που δαπανήθηκε", "δαπάνη", "κόστος"],
    "clicks": ["link clicks", "clicks", "clicks (destination)", "clicks (all)", "κλικ σε σύνδεσμο", "κλικ στον σύνδεσμο", "κλικ"],
    "impressions": ["impressions", "impr.", "impression", "εμφανίσεις", "προβολές"],
    "start": ["reporting starts", "start date (in utc)", "start date", "day", "date", "by day", "time period", "έναρξη αναφοράς", "ημέρα", "ημερομηνία"],
    "end": ["reporting ends", "end date (in utc)", "end date", "λήξη αναφοράς"],
    "platform": ["platform", "publisher platform", "πλατφόρμα"],
    "currency": ["currency", "currency code", "νόμισμα"],
}
RUN_KEY = "_ads_run"


class AdError(ValueError):
    pass


def _norm(h) -> str:
    return re.sub(r"\s+", " ", str(h).strip().lower())


def _header(row: list) -> tuple[dict[str, int], str]:
    """({field: column}, currency written in the spend header). 'Amount spent (EUR)' counts as 'amount spent'."""
    col, cur = {}, ""
    heads = [_norm(c) for c in row]
    bare = [re.sub(r"\s*\([a-z]{3}\)$", "", h) for h in heads]
    for key, names in COLS.items():
        for n in names:
            hit = next((i for i, h in enumerate(heads) if (h == n or bare[i] == n) and i not in col.values()), None)
            if hit is not None:
                col[key] = hit
                if key == "spent" and heads[hit] != bare[hit]:
                    cur = heads[hit][-4:-1].upper()
                break
    return col, cur


def _money(v: str) -> float | None:
    """1,234.50 and 1.234,50 are the same amount: with both marks in a figure, the last one is the decimal mark."""
    v = re.sub(r"[€$£\s\u00a0]|EUR", "", v or "")
    if "," in v and "." in v:
        dec = "," if v.rfind(",") > v.rfind(".") else "."
        v = v.replace("." if dec == "," else ",", "").replace(dec, ".")
    return csvimport._num(v)


def _day(parts, mdy: bool) -> date | None:
    if not parts:
        return None
    try:
        if parts[0] == "ymd":
            return date(parts[1], parts[2], parts[3])
        if parts[0] == "amb":
            return date(parts[3], parts[1], parts[2]) if mdy else date(parts[3], parts[2], parts[1])
    except ValueError:
        pass
    return None


def parse(raw: bytes, filename: str, platform: str) -> dict:
    """{items: [{network, key, name, start, end, spent, clicks, impressions}], used, ignored, skipped}"""
    if platform not in PLATFORMS:
        raise AdError("Unknown ad platform")
    try:
        tables = csvimport.read_tables(raw, filename)
    except csvimport.CsvError as e:
        raise AdError(str(e))
    found = None
    for _, table in tables:  # Google Ads puts a title and the period above the header
        for i, row in enumerate(table[:12]):
            col, cur = _header(row)
            if "name" in col and "spent" in col:
                found = (table, i, col, cur)
                break
        if found:
            break
    if not found:
        raise AdError("No campaign and spend columns found. The file needs a column such as 'Campaign name' and one such as 'Amount spent'.")
    table, hi, col, cur = found
    body = table[hi + 1:]
    cell = lambda r, k: (r[col[k]].strip() if k in col and col[k] < len(r) else "")  # noqa: E731
    curs = {cur} | {cell(r, "currency").upper() for r in body}
    if curs - {"", "EUR", "€"}:
        raise AdError("The file is not in euro (" + ", ".join(sorted(curs - {"", "EUR", "€"})) + "). Export it from an account billed in euro.")
    parts = [(csvimport._date_parts(cell(r, "start")), csvimport._date_parts(cell(r, "end"))) for r in body]
    amb = [p for pair in parts for p in pair if p and p[0] == "amb"]
    mdy = any(p[2] > 12 for p in amb) and not any(p[1] > 12 for p in amb)  # 12/25/2026 can only be month first
    net0 = PLATFORMS[platform][1]
    items: dict[tuple, dict] = {}
    skipped = 0
    for r, (ps, pe) in zip(body, parts):
        name, spent = cell(r, "name"), _money(cell(r, "spent"))
        if not name or spent is None or fold(name).startswith(("total", "συνολ", "grand total")) or name in ("--", "-"):
            skipped += 1
            continue
        net = net0
        if platform == "meta" and "instagram" in cell(r, "platform").lower():
            net = "ig"
        start = _day(ps, mdy)
        end = _day(pe, mdy) or start
        it = items.setdefault((net, fold(name)[:300]), {"network": net, "key": fold(name)[:300], "name": name[:300], "start": start, "end": end,
                                                        "spent": 0.0, "clicks": 0, "impressions": 0, "dated": True})
        it["spent"] += spent
        it["clicks"] += int(csvimport._num(cell(r, "clicks")) or 0)
        it["impressions"] += int(csvimport._num(cell(r, "impressions")) or 0)
        if start is None:
            it["dated"] = False
        else:
            it["start"] = min(it["start"] or start, start)
            it["end"] = max(it["end"] or end, end)
    if not items:
        raise AdError("The file has no campaign lines with a spend figure.")
    out = []
    for it in items.values():
        if not it.pop("dated"):
            it["start"] = it["end"] = None
        it["spent"] = round(it["spent"], 2)
        out.append(it)
    heads = [_norm(c) for c in table[hi]]
    return {"items": sorted(out, key=lambda x: (x["network"], x["key"])), "used": [heads[i] for i in sorted(col.values())],
            "ignored": [h for i, h in enumerate(heads) if h and i not in col.values()][:40], "skipped": skipped,
            "split": platform == "meta" and "platform" in col}


def suggest(db: Session, name: str) -> int | None:
    """An eSocial campaign with exactly the same name or utm tag, if there is just one."""
    k = fold(name)
    hits = [c.id for c in db.scalars(select(Campaign)).unique() if k in {fold(c.name_el), fold(c.name_en or ""), fold(c.utm or "")} - {""}]
    return hits[0] if len(hits) == 1 else None


def apply(db: Session, campaign_id: int | None, network: str) -> None:
    """Writes the imported total of a campaign and network onto its budget line. With nothing imported the line goes back to hand entry."""
    if not campaign_id:
        return
    db.flush()
    ads = db.scalars(select(AdCampaign).where(AdCampaign.campaign_id == campaign_id, AdCampaign.network == network, AdCampaign.skip.is_(False))).unique().all()
    rows = [r for a in ads for r in a.rows]
    line = db.scalar(select(CampaignBudget).where(CampaignBudget.campaign_id == campaign_id, CampaignBudget.network == network))
    if rows:
        if not line:
            line = CampaignBudget(campaign_id=campaign_id, network=network, budget=0)
            db.add(line)
        line.spent, line.paid_clicks = round(sum(r.spent for r in rows), 2), sum(r.clicks for r in rows)
        line.source, line.imported_at = "import", max(r.created_at for r in rows)
    elif line and line.source == "import":
        line.source, line.imported_at = "manual", None
    db.flush()


def store(db: Session, item: dict, source: str, filename: str, who: str) -> AdCampaign:
    """Keeps one figure for an ad campaign. Figures already held for the same days are replaced, never added twice."""
    ad = db.scalar(select(AdCampaign).where(AdCampaign.network == item["network"], AdCampaign.key == item["key"]))
    if not ad:
        ad = AdCampaign(network=item["network"], key=item["key"], name=item["name"])
        db.add(ad)
        db.flush()
    s, e = item["start"], item["end"]
    ad.rows = [r for r in ad.rows if s is not None and r.start is not None and (r.end < s or r.start > e)]
    ad.rows.append(AdSpend(start=s, end=e, spent=item["spent"], clicks=item["clicks"], impressions=item["impressions"],
                           source=source, filename=filename[:300], created_at=now(), created_by=who[:200]))
    db.flush()
    return ad


# ---------------- straight from Meta (off until checked on the real account) ----------------
def last_run(db: Session) -> dict | None:
    row = db.get(AppSetting, RUN_KEY)
    try:
        return json.loads(row.value) if row else None
    except ValueError:
        return None


def collect_meta(db: Session) -> dict:
    """Reads the lifetime spend of every campaign of the ad account. NOT TESTED against Meta: the field names are
    from memory and need the ads_read permission on the key. Returns and records {at, ok, campaigns | error}."""
    out: dict = {"at": now().isoformat(), "ok": False}
    acct = re.sub(r"^act_", "", settings.meta_ad_account.strip())
    if not (settings.meta_token and acct):
        out["error"] = "The Meta key or the ad account number is missing."
    else:
        items, after = [], None
        for _ in range(20):
            params = {"level": "campaign", "fields": "campaign_name,spend,inline_link_clicks,impressions,account_currency", "date_preset": "maximum", "limit": 200}
            if after:
                params["after"] = after
            ok, j = netstats._get(f"/act_{acct}/insights", settings.meta_token, **params)
            if not ok:
                out["error"] = str(j)
                break
            for d in j.get("data", []):
                if str(d.get("account_currency", "EUR")).upper() != "EUR":
                    out["error"] = "The ad account is not billed in euro."
                    break
                name = str(d.get("campaign_name", "")).strip()
                if name:
                    items.append({"network": "fb", "key": fold(name)[:300], "name": name[:300], "start": None, "end": None,
                                  "spent": round(float(d.get("spend") or 0), 2), "clicks": int(float(d.get("inline_link_clicks") or 0)),
                                  "impressions": int(float(d.get("impressions") or 0))})
            after = (j.get("paging", {}).get("cursors", {}) or {}).get("after") if j.get("paging", {}).get("next") else None
            if "error" in out or not after:
                break
        if "error" not in out:
            touched = set()
            for it in items:
                ad = store(db, it, "meta", "", "eSocial")
                touched.add((ad.campaign_id, ad.network))
            for cid, net in touched:
                apply(db, cid, net)
            out.update(ok=True, campaigns=len(items))
    row = db.get(AppSetting, RUN_KEY)
    if row:
        row.value, row.updated_at = json.dumps(out), now()
    else:
        db.add(AppSetting(key=RUN_KEY, value=json.dumps(out), updated_by="eSocial"))
    db.flush()
    return out
