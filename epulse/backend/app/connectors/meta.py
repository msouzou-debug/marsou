"""Meta Ads (Facebook, Instagram): campaign figures per day through the Insights API, with a system-user token that
has ads_read. NOT TESTED against SHSO's ad account.

ePulse only reads from Meta. It sends nothing to it: no Conversions API calls, no page or visitor information.
Meta's own conversion counts are limited for health advertisers, so cost per request is worked out in ePulse from
spend (here) and requests on the website (GA4 events), joined by campaign landing page."""
from datetime import date

from sqlalchemy import delete

from .. import vault
from ..models import AdStat
from .google import client


def sync_meta(db, start: date, end: date) -> tuple[int, str]:
    acct, tok = vault.get(db, "meta_account"), vault.get(db, "meta_token")
    if not acct or not tok:
        raise RuntimeError("The Meta ad account ID or the token is not saved")
    rows, url = [], f"https://graph.facebook.com/v23.0/{acct}/insights"
    params = {"level": "campaign", "time_increment": 1, "breakdowns": "publisher_platform", "limit": 500, "time_range": f'{{"since":"{start}","until":"{end}"}}',
              "fields": "campaign_name,impressions,reach,clicks,spend,inline_post_engagement,actions"}
    with client() as http:
        while url:
            r = http.get(url, params=params, headers={"Authorization": f"Bearer {tok}"})
            r.raise_for_status()
            j = r.json()
            for x in j.get("data", []):
                plat = x.get("publisher_platform", "facebook")
                conv = sum(float(a["value"]) for a in x.get("actions", []) if a.get("action_type") in ("lead", "link_click_conversion", "offsite_conversion"))
                rows.append(dict(date=date.fromisoformat(x["date_start"]), platform=plat if plat in ("facebook", "instagram") else "other", campaign=x["campaign_name"][:160], landing="",
                                 impressions=int(x.get("impressions", 0)), reach=int(x.get("reach", 0)), clicks=int(x.get("clicks", 0)), cost=float(x.get("spend", 0)),
                                 conversions=conv, engagements=int(float(x.get("inline_post_engagement", 0)))))
            url, params = j.get("paging", {}).get("next"), None
    db.execute(delete(AdStat).where(AdStat.date >= start, AdStat.date <= end, AdStat.platform.in_(("facebook", "instagram", "other")), AdStat.origin.in_(("demo", "meta"))))
    if rows:
        db.execute(AdStat.__table__.insert(), [dict(origin="meta", **r) for r in rows])
    return len(rows), "daily reach cannot be added up across days; conversions from Meta are limited for health advertisers"
