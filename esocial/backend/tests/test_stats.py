"""Statistics from CSV and the four report formats (acceptance criteria 5 and 9)."""
import io
import os
import shutil
import subprocess
import zipfile
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook

from app import csvimport

from .conftest import ADMIN, EDITOR, LCA, VIEWER

D = [date.today() - timedelta(days=n) for n in (20, 13, 6, 2)]
META = ("sep=,\n\"Post ID\",\"Page name\",\"Title\",\"Publish time\",\"Permalink\",\"Reach\",\"Impressions\",\"Reactions\",\"Comments\",\"Shares\",\"Link clicks\"\n"
        + "".join(f'{100 + i},ΟΚΥπΥ,"Ανάρτηση {i}, δοκιμή",{d.strftime("%m/%d/%Y")} 09:30,https://fb.example/{i},"{r:,}",{r + 500},{e},{4 + i},{2 * i},{c}\n'
                  for i, (d, r, e, c) in enumerate(zip(D, (12400, 3200, 8050, 990), (310, 40, 205, 12), (220, 15, 96, 3))))
        + "Total,,,,,24640,26640,567,22,12,334\n").encode("utf-8-sig")
REACH, ENG, CLICKS = 12400 + 3200 + 8050 + 990, (310 + 4 + 0) + (40 + 5 + 2) + (205 + 6 + 4) + (12 + 7 + 6), 220 + 15 + 96 + 3
PERIOD = f"start={(date.today() - timedelta(days=27)).isoformat()}&end={date.today().isoformat()}"


def load(c, account=10, data=META, commit=True, fmt="mdy"):
    return c.post("/api/stats/import", data={"account_id": account, "date_format": fmt, "commit": str(commit).lower()},
                  files={"file": ("meta_export.csv", io.BytesIO(data), "text/csv")})


def test_parser_edge_cases():
    with pytest.raises(csvimport.CsvError, match="AMBIGUOUS"):
        csvimport.parse("Date,Reach\n01/02/2026,5\n".encode())
    assert csvimport.parse("Date,Reach\n13/02/2026,5\n".encode())["date_format"] == "dmy"
    assert csvimport.parse("Date;Reach;Followers\n2026-02-01;1.250;20.500\n".encode())["rows"][0]["metrics"] == {"reach": 1250.0, "followers": 20500.0}
    with pytest.raises(csvimport.CsvError):
        csvimport.parse(b"Name,Value\nx,1\n")
    assert csvimport.parse("Ημερομηνία;Απήχηση\n15/03/2026;7\n".encode("utf-16"))["totals"] == {"reach": 7.0}


def test_import_totals_match_the_csv(login):
    ed = login(EDITOR)
    assert login(VIEWER).post("/api/stats/import", data={"account_id": 10}, files={"file": ("a.csv", META, "text/csv")}).status_code == 403
    pre = load(ed, commit=False).json()
    assert pre["committed"] is False and pre["rows"] == 4 and pre["skipped"] == 1 and "Page name" in pre["ignored"]
    assert ed.get(f"/api/stats?{PERIOD}&account_id=10").json()["totals"]["reach"] == 0   # a preview stores nothing
    done = load(ed).json()
    assert done["committed"] and done["totals"] == {"reach": REACH, "impressions": REACH + 2000, "eng": ENG, "clicks": CLICKS}
    s = ed.get(f"/api/stats?{PERIOD}&account_id=10").json()
    assert (s["totals"]["reach"], s["totals"]["eng"], s["totals"]["clicks"], s["totals"]["posts"]) == (REACH, ENG, CLICKS, 4)
    assert sum(w["reach"] for w in s["weeks"]) == REACH and s["top"][0]["eng"] == 314
    load(ed)                                                                             # same file again replaces, never doubles
    assert ed.get(f"/api/stats?{PERIOD}&account_id=10").json()["totals"]["reach"] == REACH
    assert len(ed.get("/api/stats/imports").json()) >= 2
    assert load(ed, data=b"Date,Reach\n01/02/2026,5\n", fmt="auto").status_code == 422   # ambiguous dates need a choice


def test_contributor_sees_only_own_hospital_statistics(login):
    lca = login(LCA)
    assert [a["id"] for a in lca.get(f"/api/stats?{PERIOD}").json()["accounts"]] == [7]
    assert lca.get(f"/api/stats?{PERIOD}&account_id=10").status_code == 404
    assert lca.get(f"/api/stats/export?format=pdf&{PERIOD}&account_id=10").status_code == 404


def _recalc(xlsx: bytes, tmp_path):
    """Recalculate with LibreOffice so the test reads what Excel would show."""
    src = tmp_path / "in.xlsx"
    src.write_bytes(xlsx)
    out = tmp_path / "out"
    subprocess.run(["soffice", "--headless", f"-env:UserInstallation=file://{tmp_path}/lo", "--convert-to", "xlsx", "--outdir", str(out), str(src)],
                   check=True, capture_output=True, timeout=180)
    return load_workbook(out / "in.xlsx", data_only=True)


@pytest.mark.parametrize("lang", ["el", "en"])
def test_statistics_report_in_four_formats(login, tmp_path, lang):
    ed = login(EDITOR)
    load(ed)
    get = lambda f: ed.get(f"/api/stats/export?format={f}&{PERIOD}&account_id=10&lang={lang}")  # noqa: E731
    x = get("xlsx")
    assert x.status_code == 200
    wb = load_workbook(io.BytesIO(x.content))
    formulas = [c.value for ws in wb for row in ws.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=")]
    assert len(formulas) >= 20 and not any(f in " ".join(formulas) for f in ("XLOOKUP", "LET(", "FILTER(", "UNIQUE(", "IFS("))
    acc = wb.worksheets[1]
    total_row = next(r for r in range(5, 30) if str(acc[f"D{r}"].value).startswith("=SUM("))
    assert acc["D5"].font.color.rgb.endswith("0000FF") and acc[f"D{total_row}"].font.color.rgb.endswith("000000")   # typed blue, formula black
    assert wb.worksheets[0]["B4"].value.startswith("='") and wb.worksheets[0]["B4"].font.color.rgb.endswith("008000")  # cross-sheet green
    if shutil.which("soffice"):
        calc = _recalc(x.content, tmp_path)
        vals = [c.value for ws in calc for row in ws.iter_rows() for c in row]
        assert not [v for v in vals if isinstance(v, str) and v.startswith(("#", "Err:"))]
        s = calc.worksheets[0]
        assert (s["B4"].value, s["B5"].value, s["B6"].value) == (REACH, ENG, CLICKS)          # totals match the CSV
        assert round(s["B7"].value, 6) == round(ENG / REACH, 6) and s["B11"].value == 0       # rate, and the cross-check cell
    pdf = get("pdf")
    assert pdf.content[:5] == b"%PDF-" and len(pdf.content) > 5000
    if shutil.which("pdftotext"):
        (tmp_path / "r.pdf").write_bytes(pdf.content)
        text = subprocess.run(["pdftotext", "-layout", str(tmp_path / "r.pdf"), "-"], capture_output=True, text=True).stdout
        assert ("Σύνοψη" if lang == "el" else "Summary") in text and "24.640" in text      # selectable text, Cyprus number format
    pptx = get("pptx")
    names = zipfile.ZipFile(io.BytesIO(pptx.content)).namelist()
    assert sum(n.startswith("ppt/slides/slide") for n in names) >= 3 and any("chart" in n for n in names)
    page = get("html").text
    assert "<table" in page and "24.640" in page and f'lang="{lang}"' in page and "<script" not in page
    assert ed.get(f"/api/stats/export?format=docx&{PERIOD}").status_code == 422


def test_campaign_report_in_four_formats(login, tmp_path):
    ed = login(EDITOR)
    c = next(x for x in ed.get("/api/campaigns").json() if x["utm"] == "prevention")
    for f in ("xlsx", "pdf", "pptx", "html"):
        r = ed.get(f"/api/stats/export?format={f}&scope=campaign&campaign_id={c['id']}&lang=el")
        assert r.status_code == 200 and len(r.content) > 2000, f
        if f == "xlsx" and shutil.which("soffice"):
            s = _recalc(r.content, tmp_path).worksheets[0]
            assert s["B5"].value == c["calc"]["reach"] and round(s["B6"].value, 6) == round(c["calc"]["kpiPct"], 6)
            assert (s["B11"].value, s["B12"].value, s["B13"].value) == (3300, 1730, 1570) and round(s["B14"].value, 4) == round(1730 / 6810, 4)
            assert round(s["B10"].value, 4) == round(c["calc"]["timePct"], 4)
    assert ed.get("/api/stats/export?format=pdf&scope=campaign&campaign_id=9999").status_code == 404


def test_accounts_and_units_admin(login):
    admin, ed = login(ADMIN), login(EDITOR)
    body = {"network": "fb", "name_el": "ΓΝ Πάφου", "name_en": "Paphos General Hospital", "unit": "pafos", "url": "https://www.facebook.com/example", "active": True}
    assert ed.post("/api/admin/accounts", json=body).status_code == 403
    aid = admin.post("/api/admin/accounts", json=body).json()["id"]
    assert admin.post("/api/admin/accounts", json=body | {"url": "javascript:alert(1)"}).status_code == 422
    assert admin.put(f"/api/admin/accounts/{aid}", json=body | {"active": False}).status_code == 200
    r = ed.post("/api/posts", json={"text_el": "Δοκιμή ανενεργού λογαριασμού", "accounts": [aid]})
    assert r.status_code == 422                                                           # a switched-off account can't be chosen
    meta = ed.get("/api/meta").json()
    assert {"nic", "mak", "lim", "lca", "pafos", "fam", "tro", "pol", "ath"} <= {u["key"] for u in meta["units"]}
    assert meta["accounts"][0]["url"] == "https://www.facebook.com/shsocy/"
    assert admin.post("/api/admin/units", json={"key": "kyp", "name_el": "Κέντρο Υγείας Κυπερούντας", "name_en": "Kyperounta Health Centre"}).status_code == 201
    assert admin.post("/api/admin/units", json={"key": "kyp", "name_el": "Διπλό", "name_en": "Duplicate"}).status_code == 409


# ---------------- files as the networks give them (shapes taken from the real exports of 15/12/2026) ----------------
def _fb_workbook() -> bytes:
    """A workbook with a sheet per chart: title rows above the header, a total line below, links behind 'View post'."""
    from datetime import datetime

    from openpyxl import Workbook
    wb = Workbook()
    ov = wb.active
    ov.title = "Overview"
    ov.append(["Facebook"]), ov.append(["Views", 300])

    def sheet(name, head, rows):
        ws = wb.create_sheet(name)
        ws.append([name]), ws.append(["Page name"]), ws.append([]), ws.append(head)
        for r in rows:
            ws.append(r)
        return ws
    d1, d2 = datetime(2026, 11, 1), datetime(2026, 11, 2)
    sheet("Page Engagements", ["Date", "Post Engagements", "Page Actions"], [[d1, 50, 0], [d2, 70, 0]])
    pv = sheet("Page Views", ["Date", "Organic Views", "Paid Views"], [[d1, 100, 10], [d2, 180, 10]])
    pv.append([]), pv.append(["Total", "Value"]), pv.append(["Views", 300])
    sheet("Change in Page Follows", ["Date", "Page Follows", "Page Unfollows"], [[d1, 3, 1]])
    sheet("Total Page Follows", ["Date", "Total Page Follows"], [[d1, 20000], [d2, 20010]])
    sheet("Post Engagements", ["Date", "Clicks", "Post Shares", "Post Comments", "Post Reactions"], [[d1, 30, 1, 2, 3], [d2, 40, 1, 1, 1]])
    sheet("Views Vs Reach", ["Date", "Post Views", "Post Reach"], [[d1, 90, 60], [d2, 150, 80]])
    tp = sheet("Top Posts", ["Date", "Account", "Media Type", "Message", "Link", "Clicks", "Reactions", "Comments", "Shares", "Reach", "Views", "Social Actions", "Follows", "Likes"],
               [[datetime(2026, 11, 1, 10, 1), "Page", "Image", "Πρώτη ανάρτηση", "View post", 30, 5, 1, 0, 60, 90, None, None, None],
                [datetime(2026, 11, 2, 9, 0), "Page", "Reel", "Δεύτερη ανάρτηση", "View post", None, None, None, None, 80, None, 2, 0, 7]])
    tp["E5"].hyperlink, tp["E6"].hyperlink = "https://www.facebook.com/1/posts/11", "https://www.facebook.com/1/posts/22"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def test_reads_a_facebook_workbook_with_a_sheet_per_chart():
    r = csvimport.parse_file(_fb_workbook(), "Facebook.xlsx")
    day, post = r["parts"]
    assert set(r["skipped_sheets"]) == {"Overview", "Change in Page Follows"}
    assert day["level"] == "day" and len(day["rows"]) == 2 and day["date_from"] == date(2026, 11, 1)
    # page views (the report's headline) win over post views; engagements come from their own column, not the pieces
    assert day["totals"] == {"reach": 140.0, "impressions": 300.0, "eng": 120.0, "clicks": 70.0}
    assert day["rows"][-1]["metrics"]["followers"] == 20010.0 and "Organic Views + Paid Views" in day["used"]["impressions"]
    assert post["level"] == "post" and [p["ext_id"] for p in post["rows"]] == ["https://www.facebook.com/1/posts/11", "https://www.facebook.com/1/posts/22"]
    assert post["rows"][0]["metrics"] == {"reach": 60.0, "impressions": 90.0, "clicks": 30.0, "eng": 6.0} and post["rows"][1]["metrics"]["eng"] == 9.0
    assert post["rows"][0]["label"] == "Πρώτη ανάρτηση"


def test_reads_linkedin_columns_and_dates_without_a_year():
    li = ("Aggregated engagement metrics\n"
          "Date,Impressions (organic),Impressions (sponsored),Impressions (total),Unique impressions (organic),Clicks (organic),Clicks (sponsored),Clicks (total),"
          "Reactions (organic),Reactions (sponsored),Reactions (total),Comments (total),Reposts (total),Engagement rate (total)\n"
          "12/31/2025,800,32,832,248,60,3,63,29,0,29,1,0,0.11\n01/01/2026,441,0,441,172,61,0,61,9,0,9,0,0,0.15\n").encode()
    p = csvimport.parse(li)
    assert p["date_format"] == "mdy" and p["date_from"] == date(2025, 12, 31)
    assert p["totals"] == {"reach": 420.0, "impressions": 1273.0, "eng": 39.0, "clicks": 124.0}          # the (total) columns, counted once
    assert p["ignored"] == ["Engagement rate (total)"]
    # TikTok writes "December 31" with no year: the run of days ends on the latest such day that is not in the future
    tk = b'"Date","Video Views","Profile Views","Likes","Comments","Shares"\n"December 30","5","0","1","0","0"\n"December 31","48","0","0","0","0"\n"January 1","74","4","1","0","0"\n"January 2","67","5","2","0","1"\n'
    p = csvimport.parse(tk, today=date(2026, 12, 15))
    assert [r["date"] for r in p["rows"]] == [date(2025, 12, 30), date(2025, 12, 31), date(2026, 1, 1), date(2026, 1, 2)]
    assert p["totals"] == {"impressions": 194.0, "eng": 5.0} and p["ignored"] == ["Profile Views"]
    p = csvimport.parse(b"Date,Video Views\nDecember 13,9\nDecember 14,4\n", today=date(2026, 12, 15))
    assert [r["date"] for r in p["rows"]] == [date(2026, 12, 13), date(2026, 12, 14)]
    p = csvimport.parse(b"Date,Video Views\nDecember 20,9\n", today=date(2026, 12, 15))                    # not yet reached this year
    assert p["rows"][0]["date"] == date(2025, 12, 20)
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("Overview.csv", tk)
    r = csvimport.parse_file(z.getvalue(), "Overview.zip", today=date(2026, 12, 15))
    assert len(r["parts"]) == 1 and r["parts"][0]["totals"]["impressions"] == 194.0
    with pytest.raises(csvimport.CsvError):
        csvimport.parse_file(b"PK\x03\x04 not a zip", "x.zip")
    with pytest.raises(csvimport.CsvError):
        csvimport.parse_file(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 not excel", "x.xls")


def test_a_workbook_is_stored_as_days_and_posts(login, db):
    from sqlalchemy import func, select

    from app.models import Metric, StatImport
    c = login(ADMIN)
    wb = _fb_workbook()
    pre = c.post("/api/stats/import", data={"account_id": 8, "commit": "false"}, files={"file": ("Facebook.xlsx", wb, "application/octet-stream")})
    assert pre.status_code == 200 and [p["level"] for p in pre.json()["parts"]] == ["day", "post"] and pre.json()["committed"] is False
    assert db.scalar(select(func.count()).select_from(Metric).where(Metric.account_id == 8)) == 0          # a preview stores nothing
    for _ in range(2):                                                                                     # loading twice replaces, never doubles
        done = c.post("/api/stats/import", data={"account_id": 8, "commit": "true"}, files={"file": ("Facebook.xlsx", wb, "application/octet-stream")})
        assert done.status_code == 200 and done.json()["committed"] is True
    db.expire_all()
    total = lambda level, metric: db.scalar(select(func.sum(Metric.value)).where(Metric.account_id == 8, Metric.level == level, Metric.metric == metric))  # noqa: E731
    assert total("day", "impressions") == 300 and total("day", "eng") == 120 and total("post", "reach") == 140
    assert db.scalar(select(func.count()).select_from(StatImport).where(StatImport.account_id == 8)) == 4  # a day part and a post part, twice


def test_meta_content_export_and_instagram_stories():
    # Meta writes "Publish time" in Pacific time: 23:30 on 1 November there is 09:30 on 2 November in Cyprus.
    # A title with "quotes" and line breaks must stay one row; "Views" is used, not the older "Impressions".
    meta = ('"Post ID","Page ID","Page name",Title,"Publish time",Permalink,"Post type",Date,Comments,Impressions,Interactions,Reactions,Shares,Viewers,Views\n'
            '111,9,"Page","Πρώτη γραμμή\nμε ""εισαγωγικά"", και κόμμα","11/01/2026 23:30",https://www.facebook.com/p/1,Photo,Lifetime,2,400,12,9,1,300,500\n'
            '222,9,"Page","Δεύτερη","07/15/2026 00:10",https://www.facebook.com/p/2,Reel,Lifetime,0,--,3,3,0,80,90\n').encode("utf-8-sig")
    r = csvimport.parse_file(meta, "content.csv")
    p = r["parts"][0]
    assert p["notes"] == ["meta_time"] and p["level"] == "post" and len(p["rows"]) == 2 and p["skipped"] == 0
    assert [x["date"] for x in p["rows"]] == [date(2026, 11, 2), date(2026, 7, 15)]
    assert p["rows"][0]["metrics"] == {"reach": 300.0, "impressions": 500.0, "eng": 12.0} and p["rows"][0]["ext_id"] == "111"
    assert "εισαγωγικά" in p["rows"][0]["label"] and p["used"]["impressions"] == "Views"
    # a file from another tool with the same column name keeps its dates as written
    assert csvimport.parse(b"Publish time,Reach\n11/01/2026 23:30,5\n13/01/2026 08:00,1\n")["rows"][0]["date"] == date(2026, 1, 11)

    from datetime import datetime

    from openpyxl import Workbook
    wb = Workbook()
    wb.active.title = "Account Engagement"
    wb.active.append(["Date", "Likes", "Comments", "Saves", "Shares", "Story Replies"]), wb.active.append([datetime(2026, 1, 1), 5, 1, 1, 2, 3])
    st = wb.create_sheet("Stories Performance")
    st.append(["Date", "Views", "Reach"]), st.append([datetime(2026, 1, 1), 40, 30])
    ts = wb.create_sheet("Top Stories")
    ts.append(["Date", "Message", "Link", "Reach", "Views", "Engagement"]), ts.append([datetime(2026, 1, 1), "", "", 30, 40, 0])
    tp = wb.create_sheet("Top Posts")
    tp.append(["Date", "Message", "Link", "Reach", "Views", "Engagement"]), tp.append([datetime(2026, 1, 1), "Ανάρτηση", "https://www.instagram.com/p/x", 100, 150, 9])
    out = io.BytesIO()
    wb.save(out)
    r = csvimport.parse_file(out.getvalue(), "Instagram.xlsx")
    day, post = r["parts"]
    assert set(r["skipped_sheets"]) == {"Stories Performance", "Top Stories"}                        # stories are not the account's reach
    assert day["totals"] == {"eng": 12.0} and len(post["rows"]) == 1 and post["totals"] == {"reach": 100.0, "impressions": 150.0, "eng": 9.0}


def test_a_figure_that_is_zero_every_day_is_not_stored():
    """A report for a year before the account was linked gives 0 followers and 0 views on every day: that is "not collected", not a count."""
    from datetime import datetime

    from openpyxl import Workbook
    wb = Workbook()
    wb.active.title = "Total Followers"
    wb.active.append(["Date", "Total Followers"])
    v = wb.create_sheet("Post Views")
    v.append(["Date", "Post Views"])
    r = wb.create_sheet("Post Views (2)")
    r.append(["Date", "Post Views", "Reach"])
    for d in (1, 2, 3):
        wb.active.append([datetime(2025, 1, d), 0]), v.append([datetime(2025, 1, d), 0]), r.append([datetime(2025, 1, d), 0, 40 * d])
    tp = wb.create_sheet("Top Posts")
    tp.append(["Date", "Message", "Link", "Likes", "Comments", "Shares", "Views", "Reach"]), tp.append([datetime(2025, 1, 2), "Βίντεο", "https://www.tiktok.com/v/1", 5, 1, 2, 300, 240])
    out = io.BytesIO()
    wb.save(out)
    res = csvimport.parse_file(out.getvalue(), "TikTok.xlsx")
    day, post = res["parts"]
    assert day["totals"] == {"reach": 240.0} and all(set(x["metrics"]) == {"reach"} for x in day["rows"]) and "followers" not in day["used"]
    assert post["totals"] == {"reach": 240.0, "impressions": 300.0, "eng": 8.0}


def test_linkedin_report_workbook_counts_every_reaction_and_the_clicks():
    from datetime import datetime

    from openpyxl import Workbook
    wb = Workbook()
    wb.active.title = "Impressions"
    wb.active.append(["Date", "Impressions", "Unique Impressions"]), wb.active.append([datetime(2026, 1, 1), 900, 300])
    e = wb.create_sheet("Engagements")
    e.append(["Date", "Likes", "Comments", "Reposts", "Post Clicks (All)"]), e.append([datetime(2026, 1, 1), 9, 1, 2, 61])
    tp = wb.create_sheet("Top Posts")
    tp.append(["Date", "Message", "Link", "Likes", "Support", "Celebrate", "Love", "Funny", "Insightful", "Comments", "Reposts", "Clicks"])
    tp.append([datetime(2026, 1, 1, 9, 0), "Ανάρτηση", "https://www.linkedin.com/feed/update/urn:li:ugcPost:1", 5, 1, 2, 3, 0, 1, 1, 2, 40])
    out = io.BytesIO()
    wb.save(out)
    day, post = csvimport.parse_file(out.getvalue(), "LinkedIn.xlsx")["parts"]
    assert day["totals"] == {"reach": 300.0, "impressions": 900.0, "eng": 12.0, "clicks": 61.0} and day["ignored"] == []
    assert post["totals"] == {"eng": 15.0, "clicks": 40.0} and post["ignored"] == []


def test_comparison_with_last_year_and_chosen_dates(login, tmp_path):
    """The same dates a year earlier, a chosen period, and no comparison; the Excel comparison is live formulas."""
    ed = login(EDITOR)
    y0, y1 = date(2026, 3, 2), date(2025, 3, 3)                       # both Mondays, one year apart (less a day)
    days = lambda d0, vals: "Date,Reach,Reactions\n" + "".join(f"{(d0 + timedelta(days=7 * i)).isoformat()},{v},{v // 10}\n" for i, v in enumerate(vals))  # noqa: E731
    assert load(ed, data=days(y0, (1000, 2000, 3000)).encode(), fmt="auto").status_code == 200
    assert load(ed, data=days(y1, (500, 500, 1000)).encode(), fmt="auto").status_code == 200
    q = "start=2026-03-01&end=2026-03-28&account_id=10"
    s = ed.get(f"/api/stats?{q}&compare=year").json()
    assert (s["prev_start"], s["prev_end"]) == ("2025-03-01", "2025-03-28")
    assert s["totals"]["reach"] == 6000 and s["prev"]["reach"] == 2000 and s["accounts"][0]["prev"]["eng"] == 200
    assert [w["prev_reach"] for w in s["weeks"]][1:4] == [500, 500, 1000]            # last year's weeks line up with this year's
    s = ed.get(f"/api/stats?{q}").json()                                             # default: the 28 days before
    assert (s["compare"], s["prev_start"], s["prev_end"], s["prev"]["reach"]) == ("prev", "2026-02-01", "2026-02-28", 0)
    s = ed.get(f"/api/stats?{q}&compare=custom&compare_start=2025-03-01&compare_end=2025-03-10").json()
    assert s["prev"]["reach"] == 1000
    assert ed.get(f"/api/stats?{q}&compare=none").json()["prev"] is None
    assert ed.get(f"/api/stats?{q}&compare=custom&compare_start=2025-03-01").status_code == 422
    assert ed.get(f"/api/stats?{q}&compare=week").status_code == 422
    assert ed.get("/api/stats?start=2024-02-29&end=2024-02-29&compare=year").json()["prev_start"] == "2023-02-28"

    x = ed.get(f"/api/stats/export?format=xlsx&{q}&compare=year&lang=en")
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["Summary", "Accounts", "Comparison", "Weeks", "Posts"]   # four weeks: no Months sheet
    cmp = wb["Comparison"]
    assert [cmp[f"{c}5"].value for c in "GHIJ"] == ["2026", "2025", "Variance", "Variance %"]            # reach: the two years side by side
    assert cmp["H6"].value == 2000 and cmp["H6"].font.color.rgb.endswith("0000FF")                       # last year's figure is typed, blue
    assert cmp["G6"].value.startswith("='Accounts'!D") and cmp["G6"].font.color.rgb.endswith("008000")   # this year's is a green link
    assert cmp["I6"].value == "=G6-H6" and cmp["J6"].value.startswith("=IF(OR(H6=0")                     # variance and variance % are formulas
    if shutil.which("soffice"):
        calc = _recalc(x.content, tmp_path)
        vals = [c.value for ws in calc for row in ws.iter_rows() for c in row]
        assert not [v for v in vals if isinstance(v, str) and v.startswith(("#", "Err:"))]
        row = next(r for r in calc["Comparison"].iter_rows(values_only=True) if r[0] == "Reach" and r[1] == 6000)
        assert row[1:5] == (6000, 2000, 4000, 2.0)
        assert calc["Summary"]["B10"].value == 2.0 and calc["Summary"]["B11"].value == 0                 # reach change, and the check cell
    for f in ("pdf", "pptx", "html"):
        r = ed.get(f"/api/stats/export?format={f}&{q}&compare=year&lang=el")
        assert r.status_code == 200 and len(r.content) > 3000
    html = ed.get(f"/api/stats/export?format=html&{q}&compare=year&lang=el").text
    assert "01/03/2025 – 28/03/2025" in html and "stroke-dasharray" in html and "την ίδια περίοδο πέρσι" in html
    assert "stroke-dasharray" not in ed.get(f"/api/stats/export?format=html&{q}&compare=none&lang=el").text
    assert ed.get(f"/api/stats/export?format=xlsx&{q}&compare=none").status_code == 200


def test_year_against_last_year_by_month(login, tmp_path):
    """A long period is laid out by month, each month next to the same month a year earlier."""
    ed = login(EDITOR)
    rows = lambda y, k: "Date,Reach,Reactions\n" + "".join(f"{y}-{m:02d}-15,{k * m * 100},{k * m}\n" for m in range(1, 7))  # noqa: E731
    assert load(ed, data=rows(2026, 2).encode(), fmt="auto").status_code == 200
    assert load(ed, data=rows(2025, 1).encode(), fmt="auto").status_code == 200
    q = "start=2026-01-01&end=2026-06-30&account_id=10&compare=year"
    s = ed.get(f"/api/stats?{q}").json()
    assert [m["month"] for m in s["months"]] == [f"2026-{m:02d}" for m in range(1, 7)]
    assert [(m["reach"], m["prev"]["reach"]) for m in s["months"]] == [(200 * m, 100 * m) for m in range(1, 7)]
    assert s["totals"]["reach"] == 4200 and s["prev"]["reach"] == 2100

    x = ed.get(f"/api/stats/export?format=xlsx&{q}&lang=en")
    wb = load_workbook(io.BytesIO(x.content))
    assert "Months" in wb.sheetnames and "Comparison" in wb.sheetnames
    if shutil.which("soffice"):
        calc = _recalc(x.content, tmp_path)
        vals = [c.value for ws in calc for row in ws.iter_rows() for c in row]
        assert not [v for v in vals if isinstance(v, str) and v.startswith(("#", "Err:"))]
        checks = [r[1] for r in calc["Summary"].iter_rows(values_only=True) if r[0] and "must be 0" in str(r[0])]
        assert len(checks) == 2 and all(v == 0 for v in checks)                      # account and monthly totals both tie back
        jan = next(r for r in calc["Months"].iter_rows(values_only=True) if r[1] == 200 and r[2] == 100)
        assert jan[3:5] == (100, 1.0)
    html = ed.get(f"/api/stats/export?format=html&{q}&lang=en").text
    assert "Reach by month" in html and ">2026<" in html and ">2025<" in html and "+100,0%" in html
    for f in ("pdf", "pptx"):
        assert ed.get(f"/api/stats/export?format={f}&{q}&lang=el").status_code == 200
