"""The v1 acceptance criteria from the build brief (section 9) that the core covers."""
import io
import re
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.models import AuditLog, EmailOutbox

from .conftest import ADMIN, APPROVER, EDITOR, EDITOR2, INBOX, LCA, LIM, VIEWER

PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d\x00\x00\x00\x00IEND\xaeB`\x82")
OK = {"pd": True, "cl": True, "un": True}
WHEN = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
TEXT = "Το αντιγριπικό εμβόλιο είναι διαθέσιμο σε όλα τα κέντρα υγείας."


def upload(c, people=False, valid_days=200, name="Δοκιμή", filename="photo.png", data=PNG, mime="image/png", unit="central", **extra):
    form = {"name_el": name, "alt_el": "Περιγραφή εικόνας", "unit": unit, "has_people": str(people).lower(), **extra}
    files = {"file": (filename, io.BytesIO(data), mime)}
    if people:
        form["consent_valid_to"] = (date.today() + timedelta(days=valid_days)).isoformat()
        files["consent_form"] = ("form.pdf", io.BytesIO(b"%PDF-1.4"), "application/pdf")
    return c.post("/api/assets", data=form, files=files)


def new_post(c, accounts=(1, 2, 3), assets=(), **kw):
    body = {"text_el": TEXT, "text_en": "The flu vaccine is available.", "accounts": list(accounts),
            "asset_ids": list(assets), "checks": OK, "scheduled_at": WHEN, **kw}
    r = c.post("/api/posts", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_csrf_header_required(login):
    c = login(EDITOR)
    assert c.post("/api/posts", json={}, headers={"X-ESocial": ""}).status_code == 400


def test_not_signed_in():
    from fastapi.testclient import TestClient

    from app.main import app
    assert TestClient(app).get("/api/posts").status_code == 401


def test_bilingual_post_three_networks_approved(login, db):
    ed, ap = login(EDITOR), login(APPROVER)
    a = upload(ed, people=True)
    assert a.status_code == 201, a.text
    p = new_post(ed, assets=[a.json()["id"]])
    assert p["blockers"] == []
    assert ed.post(f"/api/posts/{p['id']}/submit").json()["status"] == "review"
    r = ap.post(f"/api/posts/{p['id']}/decision", json={"decision": "approve"})
    assert r.status_code == 200 and r.json()["status"] == "approved"
    cal = {x["id"]: x["status"] for x in ap.get("/api/posts").json()}
    assert cal[p["id"]] == "approved"
    # the activity log shows every step, and the approver got an e-mail
    actions = [x.action for x in db.scalars(select(AuditLog).where(AuditLog.entity == "post", AuditLog.entity_id == str(p["id"])).order_by(AuditLog.id))]
    assert actions == ["post.create", "post.submit", "post.approve"]
    assert db.scalar(select(EmailOutbox).where(EmailOutbox.subject.contains(f"#{p['id']}")))
    hist = ap.get(f"/api/posts/{p['id']}").json()["history"]
    assert [h["action"] for h in hist] == ["submit", "approve"] and hist[1]["version"] == 1


def test_expired_consent_blocks_submit(login):
    ed = login(EDITOR)
    expired = next(a for a in ed.get("/api/assets").json() if a["consent_state"]["k"] == "expired")
    p = new_post(ed, accounts=[1], assets=[expired["id"]])
    r = ed.post(f"/api/posts/{p['id']}/submit")
    assert r.status_code == 422
    assert any("Consent expired" in b["en"] for b in r.json()["detail"]["blockers"])


def test_upload_rules(login):
    ed = login(EDITOR)
    # people without a consent form
    r = ed.post("/api/assets", data={"name_el": "x", "alt_el": "y", "has_people": "true"}, files={"file": ("a.png", PNG, "image/png")})
    assert r.status_code == 422
    assert upload(ed, people=True, valid_days=-1).status_code == 422
    assert upload(ed, filename="clip.mp4", data=b"vid", mime="video/mp4").status_code == 422  # no captions
    v = upload(ed, filename="clip.mp4", data=b"vid", mime="video/mp4", captions="true")
    assert v.status_code == 201 and v.json()["kind"] == "video"
    pdf = upload(ed, filename="guide.pdf", data=b"%PDF-1.4", mime="application/pdf").json()
    assert pdf["kind"] == "pdf" and pdf["compat"]["li"] == "y" and pdf["compat"]["fb"] == "w" and pdf["compat"]["ig"] == "n"
    assert ed.post("/api/assets", data={"name_el": "x", "alt_el": ""}, files={"file": ("a.png", PNG, "image/png")}).status_code == 422


def test_network_rules(login):
    ed = login(EDITOR)
    imgs = [upload(ed, name=f"εικόνα {i}").json()["id"] for i in range(5)]
    b = ed.post("/api/posts/blockers", json={"text_el": "α" * 300, "accounts": [4, 5, 2], "asset_ids": imgs, "checks": {},
                                             "formats": {"ig": "reel"}}).json()
    en = " | ".join(x["en"] for x in b)
    for expect in ("X: the text is over 280", "YouTube: needs a video", "X: up to 4 images", "Instagram: a Reel needs a video", "Tick all three checks"):
        assert expect in en, expect


def test_no_self_approval_and_role_limits(login):
    ed, ap, admin, viewer = login(EDITOR), login(APPROVER), login(ADMIN), login(VIEWER)
    # marketing lead is admin + approver: may approve others' posts, never their own
    own = new_post(admin, accounts=[1])
    assert admin.post(f"/api/posts/{own['id']}/submit").status_code == 200
    assert admin.post(f"/api/posts/{own['id']}/decision", json={"decision": "approve"}).status_code == 403
    assert ap.post(f"/api/posts/{own['id']}/decision", json={"decision": "approve"}).status_code == 200
    p = new_post(ed, accounts=[1])
    ed.post(f"/api/posts/{p['id']}/submit")
    assert ed.post(f"/api/posts/{p['id']}/decision", json={"decision": "approve"}).status_code == 403  # editor has no approve right
    assert viewer.post("/api/posts", json={"text_el": TEXT}).status_code == 403
    assert viewer.get("/api/admin/users").status_code == 403
    assert ap.post(f"/api/posts/{p['id']}/decision", json={"decision": "changes", "comment": ""}).status_code == 422
    r = ap.post(f"/api/posts/{p['id']}/decision", json={"decision": "changes", "comment": "Πιο σύντομο"})
    assert r.json()["status"] == "changes"
    assert ed.delete(f"/api/posts/{p['id']}").status_code == 204          # own post
    assert login(EDITOR2).delete(f"/api/posts/{own['id']}").status_code == 403  # someone else's


def test_contributor_scoped_to_own_hospital(login):
    lca, lim, ed = login(LCA), login(LIM), login(EDITOR)
    mine = new_post(lca, accounts=[7])
    assert lca.post("/api/posts", json={"text_el": TEXT, "accounts": [8]}).status_code == 403   # Limassol's page
    assert lca.post("/api/posts", json={"text_el": TEXT, "accounts": [1]}).status_code == 403   # head office page
    seen_by_lim = [p["id"] for p in lim.get("/api/posts").json()]
    assert mine["id"] not in seen_by_lim
    assert lim.get(f"/api/posts/{mine['id']}").status_code == 404
    assert lim.put(f"/api/posts/{mine['id']}", json={"text_el": "x"}).status_code == 404
    assert all(set(p["accounts"]) & {7} for p in lca.get("/api/posts").json())
    # library: own hospital and head office only; upload only to own hospital
    units = {a["unit"] for a in lca.get("/api/assets").json()}
    assert units <= {"lca", "central"} and "lim" not in units
    assert upload(lca, unit="lim").status_code == 403
    assert upload(lca, unit="lca").status_code == 201
    assert lca.post("/api/campaigns", json={"name_el": "Δοκιμή", "start": "2026-01-01", "end": "2026-02-01"}).status_code == 403
    assert mine["id"] in [p["id"] for p in ed.get("/api/posts").json()]


def test_inbox_agent_and_viewer_cannot_edit(login):
    assert login(INBOX).post("/api/posts", json={"text_el": TEXT}).status_code == 403
    assert login(VIEWER).get("/api/posts").status_code == 200


def test_approved_post_that_moves_goes_back(login):
    ed, ap = login(EDITOR), login(APPROVER)
    p = new_post(ed, accounts=[1])
    ed.post(f"/api/posts/{p['id']}/submit")
    ap.post(f"/api/posts/{p['id']}/decision", json={"decision": "approve"})
    later = (datetime.now(timezone.utc) + timedelta(days=12)).isoformat()
    r = ed.put(f"/api/posts/{p['id']}", json={"scheduled_at": later}).json()
    assert r["status"] == "review" and r["version"] == 2
    hist = ed.get(f"/api/posts/{p['id']}").json()["history"]
    assert hist[-1]["action"] == "moved"
    # the old approval doesn't count for the new version
    assert ap.post(f"/api/posts/{p['id']}/decision", json={"decision": "approve"}).json()["status"] == "approved"
    assert ed.post(f"/api/posts/{p['id']}/published").json()["status"] == "published"
    assert ed.put(f"/api/posts/{p['id']}", json={"text_el": "αλλαγή μετά τη δημοσίευση"}).status_code == 409
    assert ap.delete(f"/api/posts/{p['id']}").status_code == 409


def _code(db, to):
    m = db.scalars(select(EmailOutbox).where(EmailOutbox.to == to, EmailOutbox.subject.contains("one-time")).order_by(EmailOutbox.id.desc())).first()
    return re.search(r"\d{6}", m.body).group()


def _token(db, to):
    m = db.scalars(select(EmailOutbox).where(EmailOutbox.to == to, EmailOutbox.body.contains("/#/r/")).order_by(EmailOutbox.id.desc())).first()
    return m.body.rsplit("/#/r/", 1)[1].strip()


def test_external_approval_with_one_time_code(login, db):
    from fastapi.testclient import TestClient

    from app.main import app
    ed, ap = login(EDITOR), login(APPROVER)
    p = new_post(ed, accounts=[1], sensitive=True)
    assert ed.post(f"/api/posts/{p['id']}/external", json={"email": "md@shso.org.cy", "role": "Medical Director"}).status_code == 409  # not submitted
    ed.post(f"/api/posts/{p['id']}/submit")
    # sensitive: one approver is not enough
    assert ap.post(f"/api/posts/{p['id']}/decision", json={"decision": "approve"}).json()["status"] == "review"
    assert ap.post(f"/api/posts/{p['id']}/decision", json={"decision": "approve"}).status_code == 409  # same person twice
    assert ed.post(f"/api/posts/{p['id']}/external", json={"email": "md@shso.org.cy", "role": "Medical Director", "hours": 24}).status_code == 201
    token = _token(db, "md@shso.org.cy")
    ext = TestClient(app, headers={"X-ESocial": "1"})  # no eSocial account
    assert ext.get(f"/api/public/review/{token}").status_code == 401
    assert ext.get("/api/public/review/wrong-token").status_code == 404
    assert ext.post(f"/api/public/review/{token}/code").status_code == 200
    assert ext.post(f"/api/public/review/{token}/code").status_code == 429
    assert ext.post(f"/api/public/review/{token}/verify", json={"code": "000000"}).status_code == 401
    db.expire_all()
    code = _code(db, "md@shso.org.cy")
    session = ext.post(f"/api/public/review/{token}/verify", json={"code": code}).json()["session"]
    assert ext.post(f"/api/public/review/{token}/verify", json={"code": code}).status_code == 401  # one use
    h = {"X-Review-Session": session}
    view = ext.get(f"/api/public/review/{token}", headers=h).json()
    assert view["text_el"] == TEXT and "history" not in view and "comments" not in view
    assert ext.get("/api/posts").status_code == 401
    r = ext.post(f"/api/public/review/{token}/decision", json={"decision": "approve"}, headers=h)
    assert r.status_code == 200
    assert ext.post(f"/api/public/review/{token}/decision", json={"decision": "approve"}, headers=h).status_code == 409
    got = ed.get(f"/api/posts/{p['id']}").json()
    assert got["status"] == "approved"
    assert [x["action"] for x in got["history"]] == ["submit", "approve", "extsent", "extok"]


def test_external_alone_does_not_approve(login, db):
    from fastapi.testclient import TestClient

    from app.main import app
    ed = login(EDITOR)
    p = new_post(ed, accounts=[1])
    ed.post(f"/api/posts/{p['id']}/submit")
    ed.post(f"/api/posts/{p['id']}/external", json={"email": "director@shso.org.cy", "role": "Hospital Director"})
    token = _token(db, "director@shso.org.cy")
    ext = TestClient(app, headers={"X-ESocial": "1"})
    ext.post(f"/api/public/review/{token}/code")
    s = ext.post(f"/api/public/review/{token}/verify", json={"code": _code(db, "director@shso.org.cy")}).json()["session"]
    ext.post(f"/api/public/review/{token}/decision", json={"decision": "approve"}, headers={"X-Review-Session": s})
    assert ed.get(f"/api/posts/{p['id']}").json()["status"] == "review"  # still needs the SHSO approver


def test_campaign_budget_and_progress(login):
    ed = login(EDITOR)
    body = {"name_el": "Αιμοδοσία", "name_en": "Blood donation", "start": (date.today() - timedelta(days=10)).isoformat(),
            "end": (date.today() + timedelta(days=30)).isoformat(), "status": "active", "kpi": "clicks", "target": 1000,
            "hashtags": "#Αιμοδοσία", "utm": "blood", "accounts": [1, 2],
            "budgets": [{"network": "fb", "budget": 500, "spent": 120, "paid_clicks": 300}, {"network": "ig", "budget": 300, "spent": 30, "paid_clicks": 100}]}
    c = ed.post("/api/campaigns", json=body)
    assert c.status_code == 201, c.text
    calc = c.json()["calc"]
    assert calc["budget"] == 800 and calc["spent"] == 150 and calc["cpc"] == 150 / 400 and 0.2 < calc["timePct"] < 0.3
    new_post(ed, accounts=[1], campaign_id=c.json()["id"])
    got = ed.get(f"/api/campaigns/{c.json()['id']}").json()
    assert got["calc"]["planned"] == 1 and len(got["posts"]) == 1
    seeded = next(x for x in ed.get("/api/campaigns").json() if x["utm"] == "prevention")
    assert seeded["calc"]["reach"] == 48200 + 31100 + 9800 + 22700 and seeded["calc"]["kpiPct"] > 0
    body["end"] = "2020-01-01"
    assert ed.put(f"/api/campaigns/{c.json()['id']}", json=body).status_code == 422


def test_ideas_vote_and_convert(login):
    ed, ap = login(EDITOR), login(APPROVER)
    i = ed.post("/api/ideas", json={"title": "Συμβουλές για τον καύσωνα", "networks": ["fb", "ig"]}).json()
    assert ap.post(f"/api/ideas/{i['id']}/vote").json()["votes"] == 1
    assert ap.post(f"/api/ideas/{i['id']}/vote").json()["votes"] == 0
    pid = ed.post(f"/api/ideas/{i['id']}/convert").json()["post_id"]
    p = ed.get(f"/api/posts/{pid}").json()
    assert p["status"] == "draft" and p["accounts"] == [1, 2]
    assert login(VIEWER).post("/api/ideas", json={"title": "Ιδέα χωρίς δικαίωμα"}).status_code == 403


def test_deleting_a_file_pulls_it_from_open_posts(login):
    ed, ap = login(EDITOR), login(APPROVER)
    a = upload(ed, people=True).json()
    p = new_post(ed, accounts=[1], assets=[a["id"]])
    ed.post(f"/api/posts/{p['id']}/submit")
    assert ed.delete(f"/api/assets/{a['id']}").status_code == 403  # editors can't delete files
    assert ap.delete(f"/api/assets/{a['id']}").status_code == 204
    got = ed.get(f"/api/posts/{p['id']}").json()
    assert got["status"] == "changes" and got["asset_ids"] == []
    assert ed.get(f"/api/assets/{a['id']}/file").status_code == 404


def test_admin_users_audit_and_assistant(login):
    admin, ap, ed = login(ADMIN), login(APPROVER), login(EDITOR)
    users = admin.get("/api/admin/users").json()
    k = next(u for u in users if u["email"].startswith("k.ioannou"))
    r = admin.put(f"/api/admin/users/{k['id']}", json={"roles": [{"role": "editor"}, {"role": "contrib"}]})
    assert r.status_code == 422  # contributor needs a hospital
    r = admin.put(f"/api/admin/users/{k['id']}", json={"roles": [{"role": "editor"}, {"role": "inbox"}, {"role": "contrib", "unit": "nic"}]})
    assert {x["role"] for x in r.json()["roles"]} == {"editor", "inbox", "contrib"}
    me = next(u for u in users if u["email"].startswith("marketing.lead"))
    assert admin.put(f"/api/admin/users/{me['id']}", json={"roles": [{"role": "editor"}]}).status_code == 409
    assert ed.get("/api/admin/audit").status_code == 403
    assert any(x["action"] == "user.update" for x in ap.get("/api/admin/audit").json())
    csv = admin.get("/api/admin/audit.csv")
    assert csv.status_code == 200 and "user.update" in csv.text
    flagged = ed.post("/api/ai", json={"action": "check", "text": "Το εμβόλιο θεραπεύει τη γρίπη 100%", "lang": "English"}).json()
    assert flagged["stub"] and "medical claim" in flagged["text"]
    assert ed.post("/api/ai", json={"action": "check", "text": "Νέο ωράριο ιατρείων", "lang": "English"}).json()["text"] == "OK"


def test_meta_and_overview(login):
    ed = login(EDITOR)
    m = ed.get("/api/meta").json()
    assert m["me"]["perms"]["post.edit"]["full"] and m["me"]["perms"]["post.approve"] is None
    assert len(m["accounts"]) >= 10 and m["nets"]["x"]["lim"] == 280
    o = ed.get("/api/overview").json()
    assert o["review_count"] >= 1 and any(a["kind"] == "consent" for a in o["attention"])
