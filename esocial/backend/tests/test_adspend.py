"""Spend from the ad accounts: reading the export files, pairing, replacing the hand-typed figure."""
import pytest
from sqlalchemy import select

from app import adspend
from app.config import settings
from app.models import AdCampaign, AuditLog, Campaign
from .conftest import EDITOR, VIEWER

META = ("Reporting starts,Reporting ends,Campaign name,Amount spent (EUR),Link clicks,Impressions\n"
        "2026-11-01,2026-11-30,Flu vaccine Nov,\"1,234.50\",321,45000\n"
        "2026-11-01,2026-11-30,Blood donors,80.00,40,9000\n").encode()
META2 = META.replace(b"\"1,234.50\",321", b"1300.00,350")  # the same month exported again later
META_DEC = (b"Reporting starts,Reporting ends,Campaign name,Amount spent (EUR),Link clicks,Impressions\n"
            b"2026-12-01,2026-12-15,Flu vaccine Nov,100.00,20,3000\n")
GOOGLE = ("Campaign report\n1 November 2026 - 30 November 2026\nCampaign,Currency code,Cost,Clicks,Impr.\n"
          "YT flu,EUR,50.25,10,2000\nTotal: Campaigns,EUR,50.25,10,2000\n").encode()
LINKEDIN = ("Start Date (in UTC)\tCampaign Name\tTotal Spent\tClicks\tImpressions\n"
            "11/30/2026\tHiring nurses\t10.00\t3\t100\n12/01/2026\tHiring nurses\t12.50\t4\t150\n").encode("utf-16")


def test_reads_each_platform():
    m = adspend.parse(META, "m.csv", "meta")
    assert [(i["name"], i["spent"], i["clicks"], i["network"]) for i in m["items"]] == [("Blood donors", 80.0, 40, "fb"), ("Flu vaccine Nov", 1234.5, 321, "fb")]
    assert m["items"][0]["start"].isoformat() == "2026-11-01" and m["items"][0]["end"].isoformat() == "2026-11-30"
    g = adspend.parse(GOOGLE, "g.csv", "google")
    assert [(i["name"], i["spent"], i["network"], i["start"]) for i in g["items"]] == [("YT flu", 50.25, "yt", None)] and g["skipped"] == 1
    li = adspend.parse(LINKEDIN, "l.csv", "linkedin")["items"][0]  # days add up; 11/30 can only be month first
    assert (li["spent"], li["clicks"], li["start"].isoformat(), li["end"].isoformat(), li["network"]) == (22.5, 7, "2026-11-30", "2026-12-01", "li")
    split = adspend.parse(b"Campaign name,Platform,Amount spent (EUR)\nA,facebook,5\nA,instagram,7\n", "s.csv", "meta")
    assert {(i["network"], i["spent"]) for i in split["items"]} == {("fb", 5.0), ("ig", 7.0)} and split["split"]
    with pytest.raises(adspend.AdError):
        adspend.parse(b"Campaign name,Amount spent (USD)\nA,5\n", "u.csv", "meta")
    with pytest.raises(adspend.AdError):
        adspend.parse(b"Date,Reach\n2026-11-01,5\n", "x.csv", "meta")


def test_import_pair_and_replace(login, db):
    ed = login(EDITOR)
    assert login(VIEWER).get("/api/adspend").status_code == 403
    new = lambda n: ed.post("/api/campaigns", json={"name_el": n, "start": "2026-11-01", "end": "2026-12-31"}).json()  # noqa: E731
    camps = [new("Δοκιμή δαπάνης Α"), new("Δοκιμή δαπάνης Β")]  # its own campaigns: the sample ones feed other tests
    c1, c2 = camps[0]["id"], camps[1]["id"]
    body = lambda c: {k: c[k] for k in ("name_el", "name_en", "goal_el", "goal_en", "start", "end", "status", "kpi", "target", "hashtags", "utm", "accounts")}  # noqa: E731
    r = ed.put(f"/api/campaigns/{c1}", json={**body(camps[0]), "budgets": [{"network": "fb", "budget": 2000, "spent": 11, "paid_clicks": 2}]})
    assert r.json()["paid"]["fb"] == [2000, 11, 2] and r.json()["imported"] == {}

    up = lambda raw, commit=False, links="{}", platform="meta": ed.post(  # noqa: E731
        "/api/adspend/import", files={"file": ("ads.csv", raw, "text/csv")}, data={"platform": platform, "commit": str(commit).lower(), "links": links})
    pre = up(META).json()
    assert [i["known"] for i in pre["items"]] == [False, False] and db.scalar(select(AdCampaign)) is None  # a preview stores nothing
    flu = next(i for i in pre["items"] if i["name"] == "Flu vaccine Nov")
    assert up(META, True, '{"%s": 999999}' % flu["ref"]).status_code == 422
    done = up(META, True, '{"%s": %d}' % (flu["ref"], c1)).json()
    assert done == {"stored": 2, "spent": 1314.5}
    c = ed.get(f"/api/campaigns/{c1}").json()
    assert c["paid"]["fb"] == [2000, 1234.5, 321] and c["imported"]["fb"] and c["calc"]["spent"] >= 1234.5  # the import replaced 11 and 2; the budget stays

    # typing over an imported figure does nothing; the budget can still change, and dropping the line keeps it
    r = ed.put(f"/api/campaigns/{c1}", json={**body(camps[0]), "budgets": [{"network": "fb", "budget": 2500, "spent": 1, "paid_clicks": 1}]})
    assert r.json()["paid"]["fb"] == [2500, 1234.5, 321]
    assert ed.put(f"/api/campaigns/{c1}", json={**body(camps[0]), "budgets": []}).json()["paid"]["fb"] == [2500, 1234.5, 321]

    # the pairing is remembered; the same month again replaces, another month adds
    pre = up(META2).json()
    flu = next(i for i in pre["items"] if i["name"] == "Flu vaccine Nov")
    assert flu["known"] and flu["campaign_id"] == c1 and flu["held"] == 1234.5
    up(META2, True)
    assert ed.get(f"/api/campaigns/{c1}").json()["paid"]["fb"] == [2500, 1300.0, 350]
    up(META_DEC, True)
    assert ed.get(f"/api/campaigns/{c1}").json()["paid"]["fb"] == [2500, 1400.0, 370]

    # the line left unpaired is kept and can be paired later, moved, marked as not ours, or removed
    lst = ed.get("/api/adspend").json()
    blood = next(i for i in lst["items"] if i["name"] == "Blood donors")
    assert blood["campaign_id"] is None and blood["spent"] == 80.0 and "meta" in lst["platforms"] and not lst["meta"]["on"]
    ed.put(f"/api/adspend/{blood['id']}", json={"campaign_id": c2})
    assert ed.get(f"/api/campaigns/{c2}").json()["paid"]["fb"][1:] == [80.0, 40]
    ed.put(f"/api/adspend/{blood['id']}", json={"campaign_id": c1})
    assert ed.get(f"/api/campaigns/{c1}").json()["paid"]["fb"] == [2500, 1480.0, 410]
    c2now = ed.get(f"/api/campaigns/{c2}").json()
    assert c2now["imported"] == {} and c2now["paid"]["fb"][1:] == [80.0, 40]  # back to hand entry, figures left as they were
    ed.put(f"/api/adspend/{blood['id']}", json={"skip": True})
    assert ed.get(f"/api/campaigns/{c1}").json()["paid"]["fb"] == [2500, 1400.0, 370]
    flu_id = next(i for i in lst["items"] if i["name"] == "Flu vaccine Nov")["id"]
    assert ed.delete(f"/api/adspend/{flu_id}").json() == {"ok": True}
    assert ed.get(f"/api/campaigns/{c1}").json()["imported"] == {}
    acts = set(db.scalars(select(AuditLog.action).where(AuditLog.action.like("adspend.%"))))
    assert acts == {"adspend.import", "adspend.pair", "adspend.delete"}
    assert ed.post("/api/adspend/collect").status_code == 409  # the Meta read is off


def test_meta_read(login, db, monkeypatch):
    cid = login(EDITOR).post("/api/campaigns", json={"name_el": "Δοκιμή Meta", "start": "2026-11-01", "end": "2026-12-31"}).json()["id"]
    c = db.get(Campaign, cid)
    pages = [{"data": [{"campaign_name": "Boost A", "spend": "12.30", "inline_link_clicks": "5", "impressions": "900", "account_currency": "EUR"}],
              "paging": {"cursors": {"after": "x"}, "next": "https://graph.facebook.com/next"}},
             {"data": [{"campaign_name": "Boost B", "spend": "1.00", "account_currency": "EUR"}]}]
    calls = []

    def fake(path, token, **params):
        calls.append((path, params.get("after")))
        return True, pages[len(calls) - 1]

    monkeypatch.setattr(adspend.netstats, "_get", fake)
    monkeypatch.setattr(settings, "meta_token", "t")
    monkeypatch.setattr(settings, "meta_ad_account", "act_123456")
    out = adspend.collect_meta(db)
    assert out["ok"] and out["campaigns"] == 2 and calls == [("/act_123456/insights", None), ("/act_123456/insights", "x")]
    a = db.scalar(select(AdCampaign).where(AdCampaign.name == "Boost A"))
    a.campaign_id = c.id
    adspend.apply(db, c.id, "fb")
    pages[0]["data"][0]["spend"] = "20.00"
    calls.clear()
    adspend.collect_meta(db)  # a lifetime figure replaces the one before it
    db.refresh(c)
    line = next(b for b in c.budgets if b.network == "fb")
    assert (line.spent, line.paid_clicks, line.source) == (20.0, 5, "import")
    monkeypatch.setattr(adspend.netstats, "_get", lambda *a, **k: (False, "HTTP 403. missing permission"))
    assert adspend.collect_meta(db) == {**adspend.last_run(db)} and "403" in adspend.last_run(db)["error"]
