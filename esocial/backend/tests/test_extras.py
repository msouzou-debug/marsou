"""Share links, short links, access review, manuals, brand kit."""
import io
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.main import app

from .conftest import ADMIN, EDITOR, LCA, VIEWER
from .test_stats import load as load_csv
from .test_workflow import PNG


def test_report_share_link(login):
    ed = login(EDITOR)
    load_csv(ed, account=9)
    body = {"start": (date.today() - timedelta(days=27)).isoformat(), "end": date.today().isoformat(), "account_id": 9, "lang": "en"}
    assert login(VIEWER).post("/api/stats/shares", json=body).status_code == 403
    s = ed.post("/api/stats/shares", json=body).json()
    path = s["url"].split("localhost:5173")[1]
    anon = TestClient(app)                                                # no sign-in
    page = anon.get(path)
    assert page.status_code == 200 and "24.640" in page.text and "<script" not in page.text and 'lang="en"' in page.text
    assert anon.get("/api/stats").status_code == 401                      # the link opens the report and nothing else
    assert anon.get("/api/public/report/wrong").status_code == 404
    listed = ed.get("/api/stats/shares").json()[0]
    assert listed["views"] == 1 and "url" not in listed                   # the address is shown once, never again
    assert ed.delete(f"/api/stats/shares/{s['id']}").status_code == 204
    assert anon.get(path).status_code == 404                              # revoked
    yr = ed.post("/api/stats/shares", json=body | {"compare": "year"}).json()   # the comparison chosen on screen travels with the link
    assert "compared with" in anon.get(yr["url"].split("localhost:5173")[1]).text and yr["params"]["compare"] == "year"
    none = ed.post("/api/stats/shares", json=body | {"compare": "none"}).json()
    assert "compared with" not in anon.get(none["url"].split("localhost:5173")[1]).text
    assert ed.post("/api/stats/shares", json=body | {"compare": "custom", "compare_start": "2025-01-01"}).status_code == 422
    cu = ed.post("/api/stats/shares", json=body | {"compare": "custom", "compare_start": "2025-01-01", "compare_end": "2025-01-31"}).json()
    assert "01/01/2025 – 31/01/2025" in anon.get(cu["url"].split("localhost:5173")[1]).text


def test_short_link_adds_utm_and_counts(login):
    ed = login(EDITOR)
    camp = next(c for c in ed.get("/api/campaigns").json() if c["utm"] == "prevention")
    assert ed.post("/api/links", json={"url": "javascript:alert(1)"}).status_code == 422
    assert login(VIEWER).post("/api/links", json={"url": "https://www.shso.org.cy/"}).status_code == 403
    r = ed.post("/api/links", json={"url": "https://www.shso.org.cy/vaccines?x=1", "campaign_id": camp["id"]}).json()
    assert r["url"] == "https://www.shso.org.cy/vaccines?x=1&utm_medium=social&utm_campaign=prevention"
    code = r["short"].rsplit("/s/", 1)[1]
    anon = TestClient(app, follow_redirects=False)
    hop = anon.get(f"/s/{code}")
    assert hop.status_code == 302 and hop.headers["location"] == r["url"]
    assert anon.get("/s/nope").status_code == 404
    assert next(x for x in ed.get("/api/links").json() if x["id"] == r["id"])["clicks"] == 1


def test_quarterly_access_review(login):
    admin = login(ADMIN)
    assert login(EDITOR).post("/api/admin/access-reviews").status_code == 403
    r = admin.post("/api/admin/access-reviews").json()
    assert r["count"] >= 8 and r["signed_by"] is None and all("former.user" not in u["email"] for u in r["users"])
    again = admin.post("/api/admin/access-reviews").json()               # unsigned list for the quarter is replaced
    assert len([x for x in admin.get("/api/admin/access-reviews").json() if x["quarter"] == r["quarter"] and not x["signed_at"]]) == 1
    signed = admin.post(f"/api/admin/access-reviews/{again['id']}/sign").json()
    assert signed["signed_by"] and admin.post(f"/api/admin/access-reviews/{again['id']}/sign").status_code == 409
    csv = admin.get(f"/api/admin/access-reviews/{again['id']}/csv")
    assert csv.status_code == 200 and "confirmed_by" in csv.text and "editor1@shso.org.cy" in csv.text
    assert admin.post("/api/admin/access-reviews").json()["id"] != again["id"]   # a signed one is kept, a new one starts


def test_manuals_in_the_app(login):
    ed = login(EDITOR)
    docs = ed.get("/api/docs-list").json()
    assert {d["name"] for d in docs} == {"eSocial_Manual_v1.35.pdf", "eSocial_Manual_v1.35.docx", "eSocial_UAT_v1.35.xlsx"}
    pdf = ed.get("/api/docs-file/eSocial_Manual_v1.35.pdf")
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-"
    assert ed.get("/api/docs-file/..%2F..%2Fconfig.py").status_code == 404
    assert TestClient(app).get("/api/docs-file/eSocial_Manual_v1.35.pdf").status_code == 401


def test_version_log(login):
    from app import changelog

    v = login(VIEWER).get("/api/version").json()  # everyone sees it
    assert v["version"] == changelog.VERSION == v["log"][0]["v"] and all(e["el"] and e["en"] and len(e["date"]) == 10 for e in v["log"])
    assert [e["date"] for e in v["log"]] == sorted((e["date"] for e in v["log"]), reverse=True)
    assert TestClient(app).get("/api/version").status_code == 401


def test_brand_kit_and_account_filter(login):
    ed = login(EDITOR)
    a = ed.post("/api/assets", data={"name_el": "Λογότυπο ΟΚΥπΥ", "alt_el": "Το λογότυπο του ΟΚΥπΥ", "brand": "true"}, files={"file": ("logo.png", io.BytesIO(PNG), "image/png")}).json()
    assert a["brand"] is True
    kit = ed.get("/api/assets?brand=true").json()
    assert a["id"] in [x["id"] for x in kit] and all(x["brand"] for x in kit)
    assert ed.put(f"/api/assets/{a['id']}", json={"brand": False}).json()["brand"] is False
    only7 = ed.get("/api/posts?account_id=7").json()
    assert only7 and all(7 in p["accounts"] for p in only7)
    assert login(LCA).get("/api/posts?account_id=1").json() == []
