"""The Settings screen: connection details saved by the administrator, secrets write-only."""
import httpx
import pytest
from sqlalchemy import select

from app import ai, graph, runtime
from app.config import settings
from app.models import AppSetting, AuditLog

from .conftest import ADMIN, EDITOR


@pytest.fixture(autouse=True)
def clean(db):
    yield
    for r in db.scalars(select(AppSetting)).all():
        db.delete(r)
    db.commit()
    runtime.refresh(db, force=True)


def field(j, key):
    return next(f for f in j["fields"] if f["key"] == key)


def test_only_the_administrator(login):
    ed = login(EDITOR)
    assert ed.get("/api/admin/settings").status_code == 403
    assert ed.put("/api/admin/settings", json={"values": {"password_min": 6}}).status_code == 403
    assert ed.post("/api/admin/settings/test/mail").status_code == 403


def test_secret_is_stored_encrypted_and_never_returned(login, db):
    admin = login(ADMIN)
    r = admin.put("/api/admin/settings", json={"values": {"graph_secret": "S3cret-Value-Xyz", "graph_tenant": "tenant-1", "mail_mode": "graph"}})
    assert r.status_code == 200 and set(r.json()["changed"]) == {"graph_secret", "graph_tenant", "mail_mode"}
    assert "S3cret-Value-Xyz" not in r.text and "S3cret-Value-Xyz" not in admin.get("/api/admin/settings").text
    f = field(admin.get("/api/admin/settings").json(), "graph_secret")
    assert f["set"] is True and f["source"] == "screen" and "value" not in f
    assert settings.graph_secret == "S3cret-Value-Xyz" and settings.graph_tenant == "tenant-1" and settings.mail_mode == "graph"
    stored = db.scalar(select(AppSetting).where(AppSetting.key == "graph_secret")).value
    assert "S3cret-Value-Xyz" not in stored
    log = db.scalars(select(AuditLog).where(AuditLog.action == "settings.update")).all()[-1]
    assert "S3cret-Value-Xyz" not in str((log.before, log.after)) and log.after["graph_secret"] == "set" and log.after["graph_tenant"] == "tenant-1"
    # an empty box keeps the secret; reset brings the settings file's value back
    assert admin.put("/api/admin/settings", json={"values": {"graph_secret": ""}}).json()["changed"] == []
    assert settings.graph_secret == "S3cret-Value-Xyz"
    assert admin.put("/api/admin/settings", json={"reset": ["graph_secret", "graph_tenant", "mail_mode"]}).status_code == 200
    assert settings.graph_secret == "" and field(admin.get("/api/admin/settings").json(), "graph_secret")["set"] is False


def test_values_are_checked_and_take_effect(login, db):
    admin = login(ADMIN)
    for bad in ({"password_min": 3}, {"password_min": "abc"}, {"mail_mode": "pigeon"}, {"earchive_url": "ftp://x"}, {"graph_tenant": "a\nb"}):
        assert admin.put("/api/admin/settings", json={"values": bad}).status_code == 422, bad
    assert admin.put("/api/admin/settings", json={"values": {"nonsense": "1"}}).json()["changed"] == []
    assert admin.put("/api/admin/settings", json={"values": {"password_min": 10, "ad_enabled": True}}).status_code == 200
    assert settings.password_min == 10 and settings.ad_enabled is True
    person = {"username": "n.new", "name": "Νέο μέλος", "email": "n.new@shso.org.cy"}
    assert admin.put("/api/admin/settings", json={"values": {"ad_enabled": False}}).status_code == 200
    assert admin.post("/api/admin/users", json={**person, "password": "123456789"}).status_code == 422       # 9 < 10
    assert admin.post("/api/admin/users", json={**person, "password": "1234567890"}).status_code == 201
    # the assistant's address follows the key
    assert admin.put("/api/admin/settings", json={"values": {"gateway_key": "key-123"}}).status_code == 200
    assert settings.gateway_url == "https://api.anthropic.com" and admin.get("/api/meta").json()["ai_stub"] is False
    admin.put("/api/admin/settings", json={"reset": ["gateway_key", "password_min", "ad_enabled"]})
    assert settings.gateway_url == "" and settings.password_min == 8


def test_a_secret_saved_under_another_key_is_asked_again(login, db):
    admin = login(ADMIN)
    admin.put("/api/admin/settings", json={"values": {"earchive_token": "tok-1"}})
    row = db.scalar(select(AppSetting).where(AppSetting.key == "earchive_token"))
    row.value = "not-a-valid-ciphertext"
    db.commit()
    f = field(admin.get("/api/admin/settings").json(), "earchive_token")
    assert f["unreadable"] is True and f["set"] is False and settings.earchive_token == ""


def test_connection_tests(login, db, monkeypatch):
    admin = login(ADMIN)
    assert admin.post("/api/admin/settings/test/mail").json() == {"ok": False, "error": "outbox"}
    assert admin.post("/api/admin/settings/test/assistant").json()["error"] == "no_key"
    admin.put("/api/admin/settings", json={"values": {"mail_mode": "graph", "graph_secret": "Very-Secret-1", "graph_tenant": "t", "graph_client": "c"}})
    sent = []
    monkeypatch.setattr(graph, "send_mail", lambda to, subject, body, attachments=None: sent.append(to) or [])
    assert admin.post("/api/admin/settings/test/mail").json() == {"ok": True, "to": ADMIN} and sent == [ADMIN]

    def refused(*a, **k):
        req = httpx.Request("POST", "https://login.microsoftonline.com/t/oauth2/v2.0/token")
        raise httpx.HTTPStatusError("401", request=req, response=httpx.Response(401, request=req, json={"error": "invalid_client", "error_description": "AADSTS7000215: Invalid client secret provided."}))

    monkeypatch.setattr(graph, "send_mail", refused)
    r = admin.post("/api/admin/settings/test/mail")
    assert r.json()["ok"] is False and "AADSTS7000215" in r.json()["error"] and "Very-Secret-1" not in r.text
    monkeypatch.setattr(ai, "run", lambda action, text, **kw: {"text": "#Υγεία", "stub": False})
    assert admin.post("/api/admin/settings/test/assistant").json()["ok"] is True
    assert admin.post("/api/admin/settings/test/other").status_code == 404


def test_meta_link_check_reports_which_figures_answer(login, db, monkeypatch):
    """The key is sent in a header, each candidate figure is tried, and the report carries Meta's reasons but never the key."""
    from app import netstats
    admin = login(ADMIN)
    assert admin.post("/api/admin/settings/test/networks").json() == {"ok": False, "error": "no_key"}
    assert admin.put("/api/admin/settings", json={"values": {"meta_api_version": "25"}}).status_code == 422
    admin.put("/api/admin/settings", json={"values": {"meta_token": "SYSTEM-USER-KEY-1", "meta_api_version": "v25.0"}})
    seen = []

    def fake(url, params=None, headers=None, **kw):
        seen.append((url, dict(params or {}), headers["Authorization"]))
        path, metric = url.split("graph.facebook.com/v25.0")[1], (params or {}).get("metric")
        if path == "/me/accounts":
            body = {"data": [{"id": "10", "name": "ΟΚΥπΥ", "access_token": "PAGE-KEY-2", "followers_count": 20922, "instagram_business_account": {"id": "77", "username": "okypy.cy", "followers_count": 3600}}]}
        elif path in ("/10/posts", "/77/media"):
            body = {"data": [{"id": "p1" if path == "/10/posts" else "m1"}]}
        elif metric in ("page_media_view", "page_follows", "post_clicks", "views", "reach", "follower_count", "likes"):
            body = {"data": [{"name": metric, "values": [{"value": 5}]}]}
        else:
            return httpx.Response(400, json={"error": {"message": f"(#100) The value must be a valid insights metric: {metric}", "code": 100}})
        return httpx.Response(200, json=body)

    monkeypatch.setattr(netstats.httpx, "get", fake)
    r = admin.post("/api/admin/settings/test/networks")
    j = r.json()
    assert j["ok"] is True and j["api"].endswith("/v25.0") and "SYSTEM-USER-KEY-1" not in r.text and "PAGE-KEY-2" not in r.text
    page = j["pages"][0]
    assert page["name"] == "ΟΚΥπΥ" and page["instagram"]["username"] == "okypy.cy"
    assert page["figures"]["page"]["page_media_view"] == "ok" and "valid insights metric" in page["figures"]["page"]["page_impressions"]
    assert page["figures"]["post"]["post_clicks"] == "ok" and page["figures"]["instagram"]["views"] == "ok"
    assert page["figures"]["instagram_series"]["follower_count"] == "ok" and page["figures"]["instagram_media"]["likes"] == "ok"
    assert seen[0][2] == "Bearer SYSTEM-USER-KEY-1" and all("access_token" not in p and "KEY" not in u for u, p, _ in seen)   # never in the address
    assert seen[1][2] == "Bearer PAGE-KEY-2"                                                         # page figures use the page's own key
    monkeypatch.setattr(netstats.httpx, "get", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("blocked")))
    assert "could not reach graph.facebook.com" in admin.post("/api/admin/settings/test/networks").json()["error"]
    monkeypatch.setattr(netstats.httpx, "get", lambda *a, **k: httpx.Response(200, json={"data": []}))
    assert admin.post("/api/admin/settings/test/networks").json()["error"] == "no_pages"
