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
