"""Statistics straight from the networks (phase 2a). First step: Meta (Facebook Page and Instagram account).

What is here now is the connection check. With the access key of the Meta system user it lists the pages and the
Instagram account the key can read, then asks Meta for each figure eSocial would use and records which ones Meta
accepts. Meta renamed and withdrew many figures in 2026, and its documentation could not be read when this was
written (15/12/2026), so the names below are candidates to be tried against the real account, newest first.
The nightly collection is built on the names this check confirms. Nothing here writes to Meta: every call is a GET.
NOT TESTED against Meta.
"""
from datetime import timedelta

import httpx

from .common import today
from .config import settings

PAGE = ["page_media_view", "page_total_media_view_unique", "page_post_engagements", "page_follows", "page_daily_follows",
        "page_daily_follows_unique", "page_views_total", "page_impressions", "page_impressions_unique", "page_fans"]
POST = ["post_media_view", "post_total_media_view_unique", "post_clicks", "post_reactions_by_type_total", "post_impressions", "post_impressions_unique"]
IG_TOTAL = ["views", "reach", "total_interactions", "accounts_engaged", "likes", "comments", "shares", "saves", "follows_and_unfollows"]
IG_SERIES = ["follower_count", "reach"]
IG_MEDIA = ["views", "reach", "likes", "comments", "shares", "saved", "total_interactions"]


def _base() -> str:
    v = settings.meta_api_version.strip().strip("/")
    return "https://graph.facebook.com" + (f"/{v}" if v else "")


def _get(path: str, token: str, **params) -> tuple[bool, dict | str]:
    """(ok, json) or (False, Meta's own message). The key travels in a header, never in the address."""
    proxy = settings.net_proxy or settings.ai_proxy or None
    try:
        r = httpx.get(_base() + path, params=params, headers={"Authorization": "Bearer " + token}, timeout=30, proxy=proxy, trust_env=not proxy)
    except httpx.HTTPError as e:
        return False, type(e).__name__ + ": the server could not reach graph.facebook.com (proxy or firewall)"
    try:
        j = r.json()
    except ValueError:
        return False, f"HTTP {r.status_code}"
    if r.status_code != 200 or "error" in j:
        err = j.get("error", {}) if isinstance(j, dict) else {}
        return False, f"HTTP {r.status_code}. {str(err.get('message', ''))[:240]}".strip()
    return True, j


def meta_check() -> dict:
    """{ok, error?, pages: [{name, id, instagram, figures: {group: {name: 'ok' | reason}}}]}"""
    token = settings.meta_token
    if not token:
        return {"ok": False, "error": "no_key"}
    ok, j = _get("/me/accounts", token, fields="id,name,access_token,followers_count,instagram_business_account{id,username,followers_count}", limit=50)
    if not ok:
        return {"ok": False, "error": j}
    since, until = (today() - timedelta(days=8)).isoformat(), (today() - timedelta(days=1)).isoformat()
    pages = []
    for p in j.get("data", []):
        ptok = p.get("access_token") or token  # page figures are read with the page's own key
        out = {"name": p.get("name"), "id": p.get("id"), "followers": p.get("followers_count"), "figures": {"page": {}, "post": {}}}
        for m in PAGE:
            good, res = _get(f"/{p['id']}/insights", ptok, metric=m, period="day", since=since, until=until)
            out["figures"]["page"][m] = "ok" if good and res.get("data") else ("empty answer" if good else res)
        good, res = _get(f"/{p['id']}/posts", ptok, fields="id,created_time", limit=1)
        post_id = res["data"][0]["id"] if good and res.get("data") else None
        for m in POST if post_id else []:
            good, res = _get(f"/{post_id}/insights", ptok, metric=m)
            out["figures"]["post"][m] = "ok" if good and res.get("data") else ("empty answer" if good else res)
        ig = p.get("instagram_business_account")
        if ig:
            out["instagram"] = {"username": ig.get("username"), "id": ig.get("id"), "followers": ig.get("followers_count")}
            out["figures"].update({"instagram": {}, "instagram_series": {}, "instagram_media": {}})
            for m in IG_TOTAL:
                good, res = _get(f"/{ig['id']}/insights", ptok, metric=m, period="day", metric_type="total_value", since=since, until=until)
                out["figures"]["instagram"][m] = "ok" if good and res.get("data") else ("empty answer" if good else res)
            for m in IG_SERIES:
                good, res = _get(f"/{ig['id']}/insights", ptok, metric=m, period="day", since=since, until=until)
                out["figures"]["instagram_series"][m] = "ok" if good and res.get("data") else ("empty answer" if good else res)
            good, res = _get(f"/{ig['id']}/media", ptok, fields="id,timestamp", limit=1)
            media_id = res["data"][0]["id"] if good and res.get("data") else None
            for m in IG_MEDIA if media_id else []:
                good, res = _get(f"/{media_id}/insights", ptok, metric=m)
                out["figures"]["instagram_media"][m] = "ok" if good and res.get("data") else ("empty answer" if good else res)
        # phase 2b and 3: can the key read comments and tags? One small GET each; nothing is stored here.
        rd = out["figures"]["inbox"] = {}
        say = lambda good, res: "ok" if good else res  # noqa: E731
        rd["facebook_comments"] = say(*_get(f"/{p['id']}/posts", ptok, fields="id,comments.limit(1){id,message,from,created_time,permalink_url}", limit=1))
        rd["facebook_tagged"] = say(*_get(f"/{p['id']}/tagged", ptok, fields="id,message,from,created_time,permalink_url", limit=1))
        if ig:
            rd["instagram_comments"] = say(*_get(f"/{ig['id']}/media", ptok, fields="id,permalink,comments.limit(1){id,text,username,timestamp}", limit=1))
            rd["instagram_tags"] = say(*_get(f"/{ig['id']}/tags", ptok, fields="id,caption,username,timestamp,permalink", limit=1))
        pages.append(out)
    return {"ok": bool(pages), "error": None if pages else "no_pages", "pages": pages, "api": _base()}
