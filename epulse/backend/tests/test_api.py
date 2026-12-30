import io

import openpyxl

from app import ai, catalog, insights
from app.connectors import site

NOV = "start=2026-11-01&end=2026-11-30"


def test_needs_sign_in_and_csrf_header(login):
    from fastapi.testclient import TestClient
    from app.main import app
    assert TestClient(app).get("/api/meta").status_code == 401
    c = login("marketing")
    c.headers.pop("X-EPulse")
    assert c.post("/api/annotations", json={"date": "2026-11-05", "text": "x"}).status_code == 400


def test_every_module_answers_and_says_demo(login):
    c = login("management")
    for k in "abcdefghi":
        r = c.get(f"/api/module/{k}?{NOV}")
        assert r.status_code == 200, (k, r.text)
        assert r.json()["demo"] is True, k


def test_filter_a_table_cannot_apply_is_reported(login):
    j = login("marketing").get(f"/api/module/e?{NOV}&district=nicosia").json()
    assert "district" in j["ignored"]


def test_revenue_is_never_estimated(login):
    j = login("management").get(f"/api/module/h?{NOV}").json()
    assert all(v is None for v in j["financial"].values())
    assert "finance" in j["missing"]


def test_completed_appointments_are_missing_not_zero(login):
    j = login("management").get(f"/api/module/d?{NOV}").json()
    done = next(s for s in j["funnel"] if s["key"] == "complete")
    assert done["value"] is None and "booking_system" in j["missing"]


def test_whole_month_is_compared_with_the_month_before(login):
    j = login("marketing").get(f"/api/module/a?{NOV}").json()
    assert j["period"]["prev"] == {"start": "2026-10-01", "end": "2026-10-31"}


def test_excel_has_live_formulas_and_demo_label(login):
    r = login("management").get(f"/api/module/a/xlsx?{NOV}&ui=en")
    assert r.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert "DEMO" in str(wb["Notes"]["B5"].value)
    ws = wb["Sources"]
    assert str(ws["C5"].value).startswith("=") and str(ws.cell(ws.max_row, 2).value).startswith("=SUM(")


def test_management_reads_but_cannot_change(login):
    c = login("management")
    assert c.post("/api/annotations", json={"date": "2026-11-05", "text": "x"}).status_code == 403
    assert c.post("/api/reports", json={"start": "2026-11-01", "end": "2026-11-30"}).status_code == 403
    assert c.get("/api/users").status_code == 403
    assert c.get("/api/sources").json()["settings"] == {}


def test_report_is_built_saved_and_printed(login):
    c = login("marketing")
    r = c.post("/api/reports", json={"kind": "monthly", "start": "2026-11-01", "end": "2026-11-30", "lang": "el"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["engine"] == "rules" and j["demo"] is True
    assert all(len(v) <= 5 for v in j["sections"].values())
    for it in j["sections"]["findings"]:
        assert it["evidence"] and it["basis"] in ("data", "hypothesis")
    pdf = c.get(f"/api/reports/{j['id']}/pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"


def test_assistant_text_with_a_number_not_in_the_evidence_is_caught(db):
    assert ai.unsupported_numbers("Οι επισκέψεις ήταν 20.000 και αυξήθηκαν 37%", [20000])
    assert ai.unsupported_numbers("Οι επισκέψεις ήταν 20.000", [20000]) == []


def test_secrets_are_stored_but_never_returned(login):
    c = login("admin")
    r = c.put("/api/sources/settings", json={"meta_token": "tok-123", "meta_account": "act_1"})
    assert r.status_code == 200
    s = c.get("/api/sources").json()["settings"]
    assert s["meta_token"] == {"secret": True, "what": s["meta_token"]["what"], "set": True, "value": ""}
    assert s["meta_account"]["value"] == "act_1"
    assert "tok-123" not in str(c.get("/api/audit").json())
    c.put("/api/sources/settings", json={"meta_token": "", "meta_account": ""})


def test_csv_with_personal_columns_is_refused_and_good_file_loads(login):
    c = login("marketing")
    bad = c.post("/api/sources/import/site_search", files={"file": ("a.csv", b"date,term,searches,patient_name\n2026-11-01,x,1,y\n")})
    assert bad.status_code == 422
    ok = c.post("/api/sources/import/event_stats", files={"file": ("b.csv", b"date,event,count\n2026-11-30,booking_complete,412\n")})
    assert ok.status_code == 200, ok.text
    j = c.get(f"/api/module/d?{NOV}").json()
    assert next(s for s in j["funnel"] if s["key"] == "complete")["value"] == 412


def test_users_get_a_one_time_password_and_last_admin_stays(login):
    c = login("admin")
    r = c.post("/api/users", json={"username": "new.user", "name": "Νέος Χρήστης", "email": "new.user@example.invalid", "role": "analyst"})
    assert r.status_code == 200 and len(r.json()["temp_password"]) >= 10
    me = next(u for u in c.get("/api/users").json() if u["username"] == "admin")
    assert c.put(f"/api/users/{me['id']}", json={"role": "analyst"}).status_code == 409


def test_paths_are_classified_and_queries_dropped():
    assert catalog.normalise("/en/hospital/x?name=John") == ("/hospital/x/", "en")
    assert catalog.classify("/anazitisi-iatrou/")["category"] == "doctor_search"
    assert catalog.classify("/doctor/abc/")["category"] == "doctors"


def test_page_inspection_finds_the_usual_problems():
    html = '<html lang="el"><head><title></title></head><body><h1>A</h1><h3>B</h3><img src="a.png"><script src="https://connect.facebook.net/en_US/fbevents.js"></script></body></html>'
    found, doc = site.inspect(html, "/clinic/x/", "departments")
    kinds = {f[0] for f in found}
    assert {"missing_title", "missing_alt", "heading", "no_cta"} <= kinds
    assert site.tags_in(doc) == ["Meta Pixel"]


def test_insight_numbers_come_from_the_evidence(db):
    from datetime import date
    p = insights.for_period(db, date(2026, 11, 1), date(2026, 11, 30))
    assert p["demo"] and isinstance(insights.facts(p), list) and len(p["plan"]) <= 12


def test_manuals_are_listed_and_served_only_when_signed_in(login):
    from fastapi.testclient import TestClient
    from app.main import app
    c = login("management")
    names = [d["name"] for d in c.get("/api/docs-list").json()]
    assert "ePulse_Manual_v1.1.pdf" in names and "ePulse_UAT_v1.1.xlsx" in names
    assert c.get("/api/docs-file/ePulse_Manual_v1.1.pdf").content[:4] == b"%PDF"
    assert c.get("/api/docs-file/..%2Fconfig.py").status_code == 404
    assert TestClient(app).get("/api/docs-file/ePulse_Manual_v1.1.pdf").status_code == 401


GA4_FILE = """# ----------------------------------------
# Pages and screens: Page path and screen class
# Start date: {a}
# End date: {b}
Page path and screen class,Views,Active users,Online active user views,Average online active user engagement time,Event count,Key events,Total revenue
/anazitisi-iatrou/,100,40,2.5,60.0,200,0,0
/en/anazitisi-iatrou/,20,10,2,30.0,40,0,0
/news,5,5,1,10,5,0,0
(not set),3,3,1,0,3,0,0
"""


def test_monthly_ga4_file_replaces_demo_and_invents_nothing(login):
    """Kept last in this file: loading a real month deletes the demo rows the other tests read."""
    c = login("admin")
    up = lambda a, b: c.post("/api/sources/import/ga4_pages", files={"file": ("p.csv", GA4_FILE.format(a=a, b=b).encode(), "text/csv")})  # noqa: E731
    assert up("20261101", "20261115").status_code == 422  # not a whole month: refused, nothing changes
    assert c.get("/api/meta").json()["demo"] is True
    r = up("20261101", "20261130")
    assert r.status_code == 200 and r.json()["rows"] == 3, r.text  # one row per page and language; "(not set)" is skipped
    assert c.get("/api/meta").json()["demo"] is False
    counts = c.get("/api/sources").json()["counts"]
    assert all("demo" not in v["by_origin"] for v in counts.values())
    a = c.get("/api/module/a?start=2026-11-01&end=2026-11-30").json()
    k = {x["key"]: x["value"] for x in a["kpis"]}
    assert k["views"] == 125 and k["sessions"] is None and k["users"] is None
    assert a["series"] == [] and a["channels"] == [] and a["coverage"]["file_months"] == ["2026-11-01"] and not a["demo"]
    top = a["top_pages"][0]
    assert (top["path"], top["views"], top["users"], top["sessions"]) == ("/anazitisi-iatrou/", 120, 50, None)
    assert top["avg_engagement"] == 54  # (60 x 40 + 30 x 10) / 50
    assert c.get("/api/module/a?start=2026-11-10&end=2026-11-20").json()["coverage"]["file_partial"] == ["2026-11-01"]
    assert up("20261101", "20261130").json()["rows"] == 3  # loading the month again replaces it
    assert c.get("/api/module/a?start=2026-11-01&end=2026-11-30").json()["kpis"][4]["value"] == 125
    assert c.post("/api/reports", json={"kind": "monthly", "start": "2026-11-01", "end": "2026-11-30", "lang": "el"}).status_code == 200


def test_version_log_matches_the_server_version():
    import os, re
    from app import api as _api
    ts = open(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "src", "version.ts"), encoding="utf-8").read()
    assert re.search(r'\{ v: "([\d.]+)"', ts).group(1) == _api.VERSION


def test_mail_settings_report_by_email_and_password_mail(monkeypatch, login):
    """E-mail goes out only when set up, only to ePulse users, and a demo report says so in the subject."""
    from app import mail as _mail
    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=0, **kw): self.host = host
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self, context=None): sent.append("tls")
        def login(self, u, p): sent.append(("login", u))
        def send_message(self, m): sent.append(m)
    monkeypatch.setattr(_mail.smtplib, "SMTP", FakeSMTP)
    c = login("admin")
    assert c.post("/api/sources/mail-test").json()["ok"] is False                      # nothing saved yet
    assert c.put("/api/sources/settings", json={"mail_security": "magic"}).status_code == 422
    assert c.put("/api/sources/settings", json={"mail_host": "smtp.test", "mail_from": "epulse@shso.test", "mail_user": "svc", "mail_password": "x"}).status_code == 200
    assert c.get("/api/meta").json()["mail"] is True
    uid = c.post("/api/users", json={"username": "mailto", "name": "Παραλήπτης", "email": "p@shso.test", "role": "management"}).json()
    assert uid["emailed"] is True and uid["temp_password"] in sent[-1].get_content()
    rid = c.post("/api/reports", json={"kind": "monthly", "start": "2026-11-01", "end": "2026-11-30", "lang": "el", "use_ai": False}).json()["id"]
    assert c.post(f"/api/reports/{rid}/email", json={"user_ids": []}).status_code == 422
    r = c.post(f"/api/reports/{rid}/email", json={"user_ids": [uid["id"], 99999]})
    assert r.status_code == 200 and r.json()["sent"] == 1
    m = sent[-1]
    assert m["To"] == "p@shso.test" and m["From"] == "epulse@shso.test" and "ePulse" in m["Subject"]
    assert [p.get_content_type() for p in m.iter_attachments()] == ["application/pdf"]
    assert login("management").post("/api/sources/mail-test").status_code == 403
    c.put("/api/sources/settings", json={"mail_host": "", "mail_from": "", "mail_user": "", "mail_password": ""})


PAGES_BY_MONTH = """# ----------------------------------------
# Pages and screens: Page path and screen class
# Start date: 20260101
# End date: 20261222
Page path and screen class,Month,Views,Active users,Online active user views,Average online active user engagement time,Event count,Key events,Total revenue
/anazitisi-iatrou/,10,80,30,2.5,50.0,160,0,0
/anazitisi-iatrou/,11,100,40,2.5,60.0,200,0,0
/anazitisi-iatrou/,12,70,20,2.5,60.0,140,0,0
/news,10,6,6,1,10,6,0,0
"""
USERS_BY_MONTH = """# ----------------------------------------
# User acquisition: First user primary channel group (Default Channel Group)
# Start date: 20260101
# End date: 20261222
First user primary channel group (Default Channel Group),Month,Total users,New users,Returning users,Average online active user engagement time,Engaged online sessions per active user,Event count,Key events,User key event rate
Organic Search,11,300,280,60,117.3,1.7,3000,0,0
Direct,11,80,70,20,140.1,2.2,900,0,0
AI Assistant,11,15,15,2,70.6,1.3,100,0,0
Cross-network,11,5,5,0,16.5,1,9,0,0
Organic Search,12,200,190,40,117.3,1.7,2000,0,0
"""
SESSIONS_NOV = """# ----------------------------------------
# Traffic acquisition: Session primary channel group (Default Channel Group)
# Start date: 20261101
# End date: 20261130
Session primary channel group (Default Channel Group),Sessions,Engaged sessions,Engagement rate,Average engagement time per session,Events per session,Event count,Key events,Session key event rate,Total revenue
Organic Search,400,240,0.6,50,7,2800,0,0,0
Direct,100,60,0.6,80,7,700,0,0,0
"""


def test_ga4_files_by_month_and_by_channel(login):
    """Runs after the monthly-file test above, on real figures only."""
    c = login("admin")
    up = lambda text: c.post("/api/sources/import/ga4_pages", files={"file": ("f.csv", text.encode(), "text/csv")})  # noqa: E731
    year = up(GA4_FILE.format(a="20250101", b="20251231"))
    assert year.status_code == 422 and "Month" in year.json()["detail"]  # a yearly total is never split into months
    r = up(PAGES_BY_MONTH)
    assert r.status_code == 200 and r.json()["rows"] == 3 and "12/2026" in r.json()["dates"], r.text  # December is not complete: left out
    k = lambda q: {x["key"]: x for x in c.get("/api/module/a?" + q).json()["kpis"]}  # noqa: E731
    nov, octo = "start=2026-11-01&end=2026-11-30", "start=2026-10-01&end=2026-10-31"
    assert k(nov)["views"]["value"] == 100 and k(octo)["views"]["value"] == 86
    assert k(nov)["views"]["delta"] == 16.3 and k(nov)["users"]["value"] is None  # compared with October, loaded from the same file

    r = up(USERS_BY_MONTH)
    assert r.status_code == 200 and r.json()["rows"] == 4 and r.json()["dates"].startswith("User acquisition"), r.text
    a = c.get("/api/module/a?" + nov).json()
    kk = {x["key"]: x["value"] for x in a["kpis"]}
    assert (kk["users"], kk["new_users"], kk["returning_users"], kk["sessions"]) == (400, 370, 82, None)
    assert a["channels_metric"] == "users" and [(x["key"], x["value"]) for x in a["channels"]] == [("organic_search", 300), ("direct", 80), ("ai_assistant", 15), ("other", 5)]
    assert a["devices"] == [] and a["series"] == [] and a["coverage"]["channel_months"] == ["2026-11-01"]
    b = c.get("/api/module/b?" + nov).json()
    assert b["new_returning"]["new"] == 370 and b["devices"] == []
    assert k(octo)["users"]["value"] is None  # no sources file for October: not measured, not zero
    assert c.get("/api/module/a?start=2026-11-01&end=2026-11-30&device=mobile").json()["channels"] == []  # the file has no devices

    r = up(SESSIONS_NOV)
    assert r.status_code == 200 and r.json()["dates"].startswith("Traffic acquisition"), r.text
    a = c.get("/api/module/a?" + nov).json()
    kk = {x["key"]: x["value"] for x in a["kpis"]}
    assert (kk["sessions"], kk["engagement_rate"], kk["users"]) == (500, 60.0, 400)
    assert a["channels_metric"] == "sessions" and a["channels"][0]["value"] == 400 and a["channels"][0]["share"] == 80.0
    assert c.get("/api/sources").json()["counts"]["channel_months"]["by_origin"] == {"file": 6}
    assert c.post("/api/reports", json={"kind": "monthly", "start": "2026-11-01", "end": "2026-11-30", "lang": "el"}).status_code == 200
    assert c.get("/api/module/a/xlsx?" + nov).status_code == 200

    # a period that cuts through months is moved to the whole months inside it that have a file
    a = c.get("/api/module/a?start=2026-10-05&end=2026-12-29").json()
    assert a["period"]["fit"] == "months" and (a["period"]["start"], a["period"]["end"]) == ("2026-11-01", "2026-11-30")
    assert a["period"]["asked"] == {"start": "2026-10-05", "end": "2026-12-29"} and {x["key"]: x["value"] for x in a["kpis"]}["views"] == 100
    a = c.get("/api/module/a?start=2026-12-01&end=2026-12-29").json()
    assert a["period"]["fit"] == "none" and {x["key"]: x["value"] for x in a["kpis"]}["views"] is None
    assert c.get("/api/module/a?" + nov).json()["period"]["fit"] is None


def test_automatic_reports_wait_for_data_and_mail_and_send_once(monkeypatch, login):
    """Runs after the file tests: November 2026 is loaded from files and there is no daily figure."""
    from datetime import date as D
    from app import api as _api, mail as _mail, schedules
    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=0, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self, context=None): pass
        def login(self, u, p): pass
        def send_message(self, m): sent.append(m)
    monkeypatch.setattr(_mail.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(schedules, "today", lambda: D(2026, 12, 5))
    monkeypatch.setattr(_api, "today", lambda: D(2026, 12, 5))
    assert schedules.period("monthly", D(2026, 12, 5)) == (D(2026, 11, 1), D(2026, 11, 30))
    assert schedules.period("weekly", D(2026, 12, 5)) == (D(2026, 11, 23), D(2026, 11, 29))  # Monday to Sunday
    assert schedules.period("weekly", D(2026, 12, 7)) == (D(2026, 11, 30), D(2026, 12, 6))

    c = login("admin")
    uid = next(u["id"] for u in c.get("/api/users").json() if u["username"] == "mailto")
    body = {"name": "Μηνιαία για το Μάρκετινγκ", "freq": "monthly", "day": 3, "lang": "el", "use_ai": False, "user_ids": [uid]}
    assert login("management").post("/api/report-schedules", json=body).status_code == 403
    assert c.post("/api/report-schedules", json={**body, "user_ids": []}).status_code == 422
    assert c.post("/api/report-schedules", json={**body, "day": 31}).status_code == 422
    m = c.post("/api/report-schedules", json=body).json()
    w = c.post("/api/report-schedules", json={**body, "name": "Εβδομαδιαία", "freq": "weekly", "day": 0}).json()
    assert m["status"] == "new" and m["recipients"] == ["Παραλήπτης"] and m["next"] == {"start": "2026-11-01", "end": "2026-11-30"}
    assert len(login("management").get("/api/report-schedules").json()) == 2

    n0 = len(c.get("/api/reports").json())
    assert schedules.run_due(D(2026, 12, 2)) == 0 and c.get("/api/report-schedules").json()[0]["status"] == "new"  # before day 3: not due
    assert schedules.run_due(D(2026, 12, 5)) == 0                                                                   # e-mail is not set up
    st = {s["name"]: s["status"] for s in c.get("/api/report-schedules").json()}
    assert st == {"Μηνιαία για το Μάρκετινγκ": "wait_mail", "Εβδομαδιαία": "wait_daily"} and len(c.get("/api/reports").json()) == n0 and not sent

    c.put("/api/sources/settings", json={"mail_host": "smtp.test", "mail_from": "epulse@shso.test"})
    assert schedules.run_due(D(2026, 12, 5)) == 1 and len(sent) == 1
    assert sent[0]["To"] == "p@shso.test" and "Μηνιαία αναφορά" in sent[0]["Subject"] and "01/11/2026 – 30/11/2026" in sent[0]["Subject"] and "ΔΟΚΙΜΑΣΤΙΚΑ" not in sent[0]["Subject"]
    assert [p.get_content_type() for p in sent[0].iter_attachments()] == ["application/pdf"]
    s = c.get("/api/report-schedules").json()[0]
    assert s["status"] == "sent" and s["sent_end"] == "2026-11-30" and len(c.get("/api/reports").json()) == n0 + 1
    assert c.get("/api/reports").json()[0]["created_by"] == schedules.ROBOT
    assert schedules.run_due(D(2026, 12, 6)) == 0 and len(sent) == 1                    # the same month is never sent twice
    assert schedules.run_due(D(2027, 1, 4)) == 0 and len(sent) == 1                     # December has no figures: it waits, nothing leaves
    assert c.get("/api/report-schedules").json()[0]["status"] == "wait_data"
    assert c.post(f"/api/report-schedules/{m['id']}/run").json()["status"] == "sent" and len(sent) == 2   # Send now repeats the last closed period
    assert c.put(f"/api/report-schedules/{w['id']}", json={**body, "name": "Εβδομαδιαία", "freq": "weekly", "day": 0, "active": False}).json()["active"] is False
    assert c.delete(f"/api/report-schedules/{w['id']}").status_code == 200 and len(c.get("/api/report-schedules").json()) == 1
    c.put("/api/sources/settings", json={"mail_host": "", "mail_from": ""})
