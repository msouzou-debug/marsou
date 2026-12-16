"""Reports generated on the server: Excel, PDF, PowerPoint and HTML (brief 4.7).

One neutral model per report (stats_model / campaign_model) feeds all four formats, so the
figures are the same everywhere. House rules: Arial, ΟΚΥπΥ colours, Cyprus number format
(1.234,5), dates DD/MM/YYYY, the euro sign before the number. In Excel every total and ratio
is a live formula: blue = typed figures, black = formulas, green = links to another sheet.
"""
import base64
import html
import io
import os
from datetime import date

from . import ai, rules
from .config import settings

BLUE, GREEN, INK, LINE = "1B75BB", "8BC53F", "3F4043", "DDE3E9"
LOGO = os.path.join(os.path.dirname(__file__), "static", "okypy_logo_full.png")
T = lambda lang, el, en: en if lang == "en" else el  # noqa: E731


def dmy(d) -> str:
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return d.strftime("%d/%m/%Y")


def fmt(v, kind: str) -> str:
    """Cyprus format for PDF, PowerPoint and HTML (Excel keeps real numbers)."""
    if v is None:
        return "–"
    if kind == "text":
        return str(v)
    if kind == "date":
        return dmy(v)
    if kind == "pct":
        return f"{v * 100:.1f}".replace(".", ",") + "%"
    dec = 2 if kind == "eur2" else 0
    s = f"{v:,.{dec}f}".replace(",", "§").replace(".", ",").replace("§", ".")
    return ("€ " + s) if kind in ("eur", "eur2") else s


WHAT = {"prev": ("την προηγούμενη περίοδο", "the previous period"), "year": ("την ίδια περίοδο πέρσι", "the same period last year"),
        "custom": ("την περίοδο σύγκρισης", "the comparison period")}


def _change(cur: float, prev: float, lang: str, mode: str = "prev") -> str:
    if not prev:
        return T(lang, "χωρίς στοιχεία για ", "no figures for ") + T(lang, *WHAT[mode])
    c = (cur - prev) / prev
    if c > 10:  # more than eleven times the earlier figure: the earlier period was only partly loaded, so a percentage would mislead
        return T(lang, "τα στοιχεία για ", "the figures for ") + T(lang, *WHAT[mode]) + T(lang, " δεν είναι πλήρη", " are incomplete")
    return ("+" if c >= 0 else "") + fmt(c, "pct") + T(lang, " από ", " on ") + T(lang, *WHAT[mode])


def _ratio(cur, prev):
    """Change as a fraction, or None when there is nothing to compare with."""
    return (cur - prev) / prev if prev else None


def _polish(sentences: list[str], lang: str) -> tuple[list[str], bool]:
    """The summary is built from the figures. With the gateway connected the assistant rewrites it."""
    if not settings.gateway_url:
        return sentences, False
    try:
        out = ai.run("summary", " ".join(sentences), lang="English" if lang == "en" else "Greek")
        return [out["text"]], True
    except Exception:
        return sentences, False


def stats_model(s: dict, lang: str, today: date) -> dict:
    L = lambda el, en: T(lang, el, en)  # noqa: E731
    t, p, mode = s["totals"], s.get("prev"), s.get("compare", "prev")
    ch = (lambda k: _change(t[k], p[k], lang, mode)) if p else (lambda k: "")  # noqa: E731
    rate = t["eng"] / t["reach"] if t["reach"] else 0
    nm = lambda a: a["name_en"] if lang == "en" else a["name_el"]  # noqa: E731
    accounts = [[nm(a), rules.NETS[a["network"]]["n"], a["posts"], a["reach"], a["impressions"],
                 a["eng"], a["clicks"], a["followers"]] for a in s["accounts"]]
    best = max(s["accounts"], key=lambda a: a["eng"], default=None)
    summary = [L(f"Από {dmy(s['start'])} έως {dmy(s['end'])} οι αναρτήσεις έφτασαν σε {fmt(t['reach'], 'int')} χρήστες και συγκέντρωσαν {fmt(t['eng'], 'int')} αλληλεπιδράσεις και {fmt(t['clicks'], 'int')} κλικ.",
                 f"From {dmy(s['start'])} to {dmy(s['end'])} posts reached {fmt(t['reach'], 'int')} people, with {fmt(t['eng'], 'int')} engagements and {fmt(t['clicks'], 'int')} link clicks.")]
    if p:
        summary.append(L(f"Απήχηση: {ch('reach')}. Αλληλεπιδράσεις: {ch('eng')}.", f"Reach: {ch('reach')}. Engagements: {ch('eng')}."))
    if best and best["eng"]:
        summary.append(L(f"Τις περισσότερες αλληλεπιδράσεις είχε ο λογαριασμός {nm(best)} ({rules.NETS[best['network']]['n']}).",
                         f"The account with the most engagements was {nm(best)} ({rules.NETS[best['network']]['n']})."))
    summary, by_ai = _polish(summary, lang)
    acc_name = {a["id"]: nm(a) for a in s["accounts"]}
    subtitle = L(f"Περίοδος {dmy(s['start'])} – {dmy(s['end'])}", f"Period {dmy(s['start'])} – {dmy(s['end'])}")
    cmp_tables, cmp_notes = [], []
    chart = {"title": L("Απήχηση ανά εβδομάδα", "Reach by week"), "labels": [dmy(w["week"])[:5] for w in s["weeks"]],
             "name": L("Απήχηση", "Reach"), "values": [w["reach"] for w in s["weeks"]]}
    wk_cols = [(L("Εβδομάδα από", "Week starting"), "date"), (L("Απήχηση", "Reach"), "int"), (L("Αλληλεπιδράσεις", "Engagements"), "int"), (L("Κλικ", "Clicks"), "int")]
    wk_rows = [[w["week"], w["reach"], w["eng"], w["clicks"]] for w in s["weeks"]]
    if p:
        span = f"{dmy(s['prev_start'])} – {dmy(s['prev_end'])}"
        subtitle += L(f" · σύγκριση με {span}", f" · compared with {span}")
        c_lbl, p_lbl = L("Περίοδος σύγκρισης", "Comparison period"), L("Περίοδος", "Period")
        meas = [("posts", L("Αναρτήσεις", "Posts")), ("reach", L("Απήχηση", "Reach")), ("impressions", L("Εμφανίσεις", "Impressions")),
                ("eng", L("Αλληλεπιδράσεις", "Engagements")), ("clicks", L("Κλικ", "Clicks"))]
        cmp_tables = [
            {"key": "compare", "title": L(f"Σύγκριση με {span}", f"Compared with {span}"), "total": False,
             "cols": [(L("Δείκτης", "Measure"), "text"), (p_lbl, "int"), (c_lbl, "int"), (L("Μεταβολή", "Change"), "int"), (L("Μεταβολή %", "Change %"), "pct")],
             "rows": [[lbl, t[k], p[k], t[k] - p[k], _ratio(t[k], p[k])] for k, lbl in meas]},
            {"key": "accounts_cmp", "title": L("Σύγκριση ανά λογαριασμό", "Comparison by account"), "total": True,
             "cols": [(L("Λογαριασμός", "Account"), "text"), (L("Απήχηση", "Reach"), "int"), (L("Απήχηση, σύγκριση", "Reach, comparison"), "int"), (L("Μεταβολή %", "Change %"), "pct"),
                      (L("Αλληλεπιδράσεις", "Engagements"), "int"), (L("Αλληλεπιδράσεις, σύγκριση", "Engagements, comparison"), "int"), (L("Μεταβολή % ", "Change % "), "pct")],
             "rows": [[f"{rules.NETS[a['network']]['n']}: {acc_name[a['id']]}", a["reach"], a["prev"]["reach"], _ratio(a["reach"], a["prev"]["reach"]),
                       a["eng"], a["prev"]["eng"], _ratio(a["eng"], a["prev"]["eng"])] for a in s["accounts"]]}]
        chart |= {"name": L(f"Απήχηση {dmy(s['start'])} – {dmy(s['end'])}", f"Reach {dmy(s['start'])} – {dmy(s['end'])}"),
                  "name2": L(f"Απήχηση {span}", f"Reach {span}"), "values2": [w["prev_reach"] for w in s["weeks"]]}
        wk_cols.append((L("Απήχηση, περίοδος σύγκρισης", "Reach, comparison period"), "int"))
        wk_rows = [r + [w["prev_reach"]] for r, w in zip(wk_rows, s["weeks"])]
        days = lambda a, b: (date.fromisoformat(b) - date.fromisoformat(a)).days + 1  # noqa: E731
        d1, d2 = days(s["start"], s["end"]), days(s["prev_start"], s["prev_end"])
        if d1 != d2:
            cmp_notes.append(L(f"Οι δύο περίοδοι δεν έχουν την ίδια διάρκεια ({d1} και {d2} ημέρες).", f"The two periods are not the same length ({d1} and {d2} days)."))
        nm = lambda a, _n=nm: f"{rules.NETS[a['network']]['n']}: {_n(a)}"  # noqa: E731
        none = [nm(a) for a in s["accounts"] if a["basis"] and not a["prev"]["basis"]]
        if none:
            cmp_notes.append(L("Χωρίς στοιχεία στην περίοδο σύγκρισης: ", "No figures in the comparison period: ") + ", ".join(none) + ".")
        gone = [nm(a) for a in s["accounts"] if a["prev"]["basis"] and not a["basis"]]
        if gone:
            cmp_notes.append(L("Χωρίς στοιχεία απήχησης στην περίοδο, ενώ υπάρχουν στην περίοδο σύγκρισης: ", "No reach figures in the period, although the comparison period has them: ") + ", ".join(gone) + ".")
        mixed = [nm(a) for a in s["accounts"] if a["basis"] and a["prev"]["basis"] and a["basis"] != a["prev"]["basis"]]
        if mixed:
            cmp_notes.append(L("Η σύγκριση δεν γίνεται με τα ίδια στοιχεία (σε μία περίοδο ανά ανάρτηση, στην άλλη ανά ημέρα) για: ",
                               "The comparison is not like for like (per-post figures in one period, daily figures in the other) for: ") + ", ".join(mixed) + ".")
    return {
        "scope": "stats", "lang": lang, "title": L("Στατιστικά μέσων κοινωνικής δικτύωσης", "Social media statistics"),
        "subtitle": subtitle,
        "generated": dmy(today), "summary": summary, "summary_by_ai": by_ai, "raw": s,
        "kpis": [{"label": L("Απήχηση", "Reach"), "value": t["reach"], "kind": "int", "note": ch("reach")},
                 {"label": L("Αλληλεπιδράσεις", "Engagements"), "value": t["eng"], "kind": "int", "note": ch("eng")},
                 {"label": L("Κλικ σε συνδέσμους", "Link clicks"), "value": t["clicks"], "kind": "int", "note": ch("clicks")},
                 {"label": L("Αλληλεπιδράσεις προς απήχηση", "Engagement rate"), "value": rate, "kind": "pct", "note": L("αλληλεπιδράσεις / απήχηση", "engagements / reach")}],
        "chart": chart,
        "tables": cmp_tables[:1] + [
            {"key": "accounts", "title": L("Ανά λογαριασμό", "By account"), "total": True,
             "cols": [(L("Λογαριασμός", "Account"), "text"), (L("Δίκτυο", "Network"), "text"), (L("Αναρτήσεις", "Posts"), "int"), (L("Απήχηση", "Reach"), "int"),
                      (L("Εμφανίσεις", "Impressions"), "int"), (L("Αλληλεπιδράσεις", "Engagements"), "int"), (L("Κλικ", "Clicks"), "int"), (L("Ακόλουθοι", "Followers"), "int")],
             "rows": accounts}] + cmp_tables[1:] + [
            {"key": "weeks", "title": L("Ανά εβδομάδα", "By week"), "total": True, "cols": wk_cols, "rows": wk_rows},
            {"key": "top", "title": L("Αναρτήσεις με τις περισσότερες αλληλεπιδράσεις", "Posts with the most engagements"), "total": False,
             "cols": [(L("Ημερομηνία", "Date"), "date"), (L("Λογαριασμός", "Account"), "text"), (L("Ανάρτηση", "Post"), "text"), (L("Απήχηση", "Reach"), "int"),
                      (L("Αλληλεπιδράσεις", "Engagements"), "int"), (L("Κλικ", "Clicks"), "int")],
             "rows": [[x["date"], acc_name.get(x["account_id"], ""), (x["label"] or "")[:90], x["reach"], x["eng"], x["clicks"]] for x in s["top"]]},
        ],
        "notes": [L("Πηγή: αρχεία που εξάγονται από τα δίκτυα και εισάγονται στο eSocial. Οι αλληλεπιδράσεις είναι αντιδράσεις, σχόλια και κοινοποιήσεις· τα κλικ μετρώνται χωριστά.", "Source: files exported from the networks and loaded into eSocial. Engagements are reactions, comments and shares; clicks are counted separately."),
                  L("Η απήχηση είναι το άθροισμα της απήχησης κάθε ανάρτησης. Το ίδιο άτομο μπορεί να μετρηθεί σε περισσότερες από μία αναρτήσεις.",
                    "Reach is the sum of each post's reach. The same person can be counted in more than one post.")] + cmp_notes,
    }


def campaign_model(c: dict, accounts: dict, lang: str, today: date) -> dict:
    L = lambda el, en: T(lang, el, en)  # noqa: E731
    r = c["calc"]
    name = (c["name_en"] or c["name_el"]) if lang == "en" else c["name_el"]
    kpi = {"reach": L("Χρήστες που είδαν", "People reached"), "eng": L("Αλληλεπιδράσεις", "Engagements"), "clicks": L("Κλικ σε συνδέσμους", "Link clicks")}[c["kpi"]]
    rows = []
    for n in r["nets"]:
        s, p = c["stats"].get(n, [0, 0, 0, 0]), c["paid"].get(n, [0, 0, 0])
        rows.append([rules.NETS[n]["n"], s[0], s[1], s[2], s[3], p[0], p[1], p[2]])
    ahead = r["kpiPct"] >= r["timePct"]
    summary = [L(f"Η εκστρατεία «{name}» έχει φτάσει το {fmt(r['kpiPct'], 'pct')} του στόχου ({fmt(r['kpiVal'], 'int')} από {fmt(c['target'], 'int')}), ενώ έχει περάσει το {fmt(r['timePct'], 'pct')} του χρόνου.",
                 f"The campaign “{name}” has reached {fmt(r['kpiPct'], 'pct')} of its target ({fmt(r['kpiVal'], 'int')} of {fmt(c['target'], 'int')}), with {fmt(r['timePct'], 'pct')} of the time gone."),
               L("Δεν έχει ξεκινήσει ακόμη.", "It has not started yet.") if today < date.fromisoformat(c["start"]) else
               L("Προχωρά πιο γρήγορα από το χρονοδιάγραμμα." if ahead else "Προχωρά πιο αργά από το χρονοδιάγραμμα.", "It is ahead of schedule." if ahead else "It is behind schedule."),
               L(f"Έχουν δαπανηθεί {fmt(r['spent'], 'eur')} από {fmt(r['budget'], 'eur')}, με κόστος {fmt(r['cpc'], 'eur2')} ανά κλικ από διαφήμιση.",
                 f"{fmt(r['spent'], 'eur')} of {fmt(r['budget'], 'eur')} has been spent, at {fmt(r['cpc'], 'eur2')} per paid click.")]
    summary, by_ai = _polish(summary, lang)
    return {
        "scope": "campaign", "lang": lang, "title": L("Εκστρατεία: ", "Campaign: ") + name,
        "subtitle": f"{dmy(c['start'])} – {dmy(c['end'])}", "generated": dmy(today), "summary": summary, "summary_by_ai": by_ai,
        "raw": c | {"kpi_label": kpi, "today": today.isoformat(), "name": name},
        "kpis": [{"label": kpi, "value": r["kpiVal"], "kind": "int", "note": L("στόχος ", "target ") + fmt(c["target"], "int") + f" ({fmt(r['kpiPct'], 'pct')})"},
                 {"label": L("Χρόνος που πέρασε", "Time elapsed"), "value": r["timePct"], "kind": "pct", "note": ""},
                 {"label": L("Δαπάνη", "Spent"), "value": r["spent"], "kind": "eur", "note": L("από ", "of ") + fmt(r["budget"], "eur")},
                 {"label": L("Κόστος ανά κλικ", "Cost per click"), "value": r["cpc"], "kind": "eur2", "note": fmt(r["paidClicks"], "int") + L(" κλικ από διαφήμιση", " paid clicks")}],
        "chart": {"title": L("Απήχηση ανά δίκτυο", "Reach by network"), "labels": [x[0] for x in rows], "name": L("Απήχηση", "Reach"), "values": [x[2] for x in rows], "bar": True} if rows else None,
        "tables": [{"key": "nets", "title": L("Ανά δίκτυο", "By network"), "total": True,
                    "cols": [(L("Δίκτυο", "Network"), "text"), (L("Αναρτήσεις", "Posts"), "int"), (L("Απήχηση", "Reach"), "int"), (L("Αλληλεπιδράσεις", "Engagements"), "int"),
                             (L("Κλικ", "Clicks"), "int"), (L("Προϋπολογισμός", "Budget"), "eur"), (L("Δαπάνη", "Spent"), "eur"), (L("Κλικ από διαφήμιση", "Paid clicks"), "int")],
                    "rows": rows}],
        "notes": [(c["goal_en"] or c["goal_el"]) if lang == "en" else c["goal_el"],
                  L("Η δαπάνη καταχωρίζεται με το χέρι. Τα αποτελέσματα των αναρτήσεων προέρχονται από τα αρχεία CSV των δικτύων.",
                    "Spend is entered by hand. Post results come from the networks' CSV files.")],
    }


def _totals(tbl: dict) -> list:
    out = []
    for i, (_, kind) in enumerate(tbl["cols"]):
        out.append(sum((r[i] or 0) for r in tbl["rows"]) if kind in ("int", "eur", "eur2") else None)
    return out


# ---------------------------------------------------------------- Excel
def to_xlsx(m: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, LineChart, Reference
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter as col

    lang = m["lang"]
    L = lambda el, en: T(lang, el, en)  # noqa: E731
    wb = Workbook()
    F = lambda **k: Font(name="Arial", size=10, **k)  # noqa: E731
    inp, calc, link, head = F(color="0000FF"), F(color="000000"), F(color="008000"), F(color="FFFFFF", bold=True)
    fill = PatternFill("solid", fgColor=BLUE)
    thin = Border(bottom=Side(style="thin", color=LINE))
    NF = {"int": "#,##0", "eur": '"€ "#,##0', "eur2": '"€ "#,##0.00', "pct": "0.0%", "date": "DD/MM/YYYY", "text": "@"}

    def put(ws, ref, value, font=calc, kind=None, bold=False):
        c = ws[ref]
        c.value = value
        c.font = Font(name="Arial", size=10, color=font.color, bold=bold or font.bold)
        if kind:
            c.number_format = NF[kind]
        return c

    def sheet_table(ws, tbl, top=4, extra=()):
        """Writes a table with blue typed figures and a SUM row. extra = [(header, kind, formula_fn(row))]."""
        cols = list(tbl["cols"]) + [(h, k) for h, k, _ in extra]
        for j, (label, _) in enumerate(cols, 1):
            c = put(ws, f"{col(j)}{top}", label, head)
            c.fill, c.alignment = fill, Alignment(wrap_text=True, vertical="center")
            ws.column_dimensions[col(j)].width = 44 if label in (L("Ανάρτηση", "Post"),) else 26 if j == 1 else 16
        first = top + 1
        for i, row in enumerate(tbl["rows"]):
            rr = first + i
            for j, ((_, kind), v) in enumerate(zip(tbl["cols"], row), 1):
                if kind == "date" and isinstance(v, str):
                    v = date.fromisoformat(v)
                c = put(ws, f"{col(j)}{rr}", v, calc if kind == "text" else inp, kind)
                c.border = thin
            for j, (_, kind, fn) in enumerate(extra, len(tbl["cols"]) + 1):
                put(ws, f"{col(j)}{rr}", fn(rr), calc, kind).border = thin
        last = first + len(tbl["rows"]) - 1
        trow = last + 1 if tbl["rows"] else first
        if tbl["total"]:
            put(ws, f"A{trow}", L("Σύνολο", "Total"), calc, bold=True)
            for j, (_, kind) in enumerate(tbl["cols"], 1):
                if kind in ("int", "eur", "eur2") and j > 1:
                    put(ws, f"{col(j)}{trow}", f"=SUM({col(j)}{first}:{col(j)}{last})" if tbl["rows"] else 0, calc, kind, bold=True)
            for j, (_, kind, fn) in enumerate(extra, len(tbl["cols"]) + 1):
                put(ws, f"{col(j)}{trow}", fn(trow), calc, kind, bold=True)
        ws.freeze_panes = f"A{first}"
        return first, last, trow

    def title(ws, t):
        put(ws, "A1", t, F(color=BLUE), bold=True).font = Font(name="Arial", size=14, bold=True, color=BLUE)
        put(ws, "A2", m["subtitle"] + " · " + L("Ημερομηνία αναφοράς ", "Report date ") + m["generated"])

    ws = wb.active
    ws.title = L("Σύνοψη", "Summary")
    title(ws, m["title"])
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width, ws.column_dimensions["C"].width = 38, 18, 60
    q = lambda name: f"'{name}'"  # noqa: E731

    if m["scope"] == "stats":
        tb = {x["key"]: x for x in m["tables"]}
        acc, wk, top, raw = tb["accounts"], tb["weeks"], tb["top"], m["raw"]
        n_acc, n_wk, n_top, n_cmp = L("Λογαριασμοί", "Accounts"), L("Εβδομάδες", "Weeks"), L("Αναρτήσεις", "Posts"), L("Σύγκριση", "Comparison")
        wa = wb.create_sheet(n_acc)
        title(wa, acc["title"])
        f1, l1, t1 = sheet_table(wa, acc, extra=[(L("Αλληλεπιδράσεις προς απήχηση", "Engagement rate"), "pct", lambda r: f"=IF(D{r}=0,0,F{r}/D{r})")])
        cmp_rows = []
        if raw.get("prev"):
            # comparison period: typed figures per account, then live formulas against the Accounts sheet
            wc = wb.create_sheet(n_cmp)
            title(wc, tb["compare"]["title"])
            ctbl = {"total": True, "cols": [(lbl, kind) for lbl, kind in acc["cols"][:7]],
                    "rows": [r[:2] + [a["prev"][k] for k in ("posts", "reach", "impressions", "eng", "clicks")] for r, a in zip(acc["rows"], raw["accounts"])]}
            fc, lc, tc = sheet_table(wc, ctbl, top=5)
            put(wc, "A4", L("Στοιχεία της περιόδου σύγκρισης ", "Figures of the comparison period ") + f"{dmy(raw['prev_start'])} – {dmy(raw['prev_end'])}", calc, bold=True)
            for j, h in enumerate(("", L("Μεταβολή απήχησης %", "Reach change %"), L("Μεταβολή αλληλεπιδράσεων %", "Engagements change %")), 8):
                if h:
                    c = put(wc, f"{col(j)}5", h, head)
                    c.fill, c.alignment = fill, Alignment(wrap_text=True, vertical="center")
                    wc.column_dimensions[col(j)].width = 18
            for i in range(len(ctbl["rows"]) + 1):  # one row per account, then the total row
                rc, ra = fc + i, f1 + i
                for letter, src in (("I", "D"), ("J", "F")):
                    put(wc, f"{letter}{rc}", f'=IF({src}{rc}=0,"",{q(n_acc)}!{src}{ra}/{src}{rc}-1)', link, "pct", bold=rc == tc)
            top2 = tc + 3
            for j, h in enumerate((L("Δείκτης", "Measure"), L("Περίοδος", "Period"), L("Περίοδος σύγκρισης", "Comparison period"), L("Μεταβολή", "Change"), L("Μεταβολή %", "Change %")), 1):
                put(wc, f"{col(j)}{top2}", h, head).fill = fill
            for i, (lbl, letter) in enumerate(zip([r[0] for r in tb["compare"]["rows"]], "CDEFG")):
                r = top2 + 1 + i
                put(wc, f"A{r}", lbl)
                put(wc, f"B{r}", f"={q(n_acc)}!{letter}{t1}", link, "int")
                put(wc, f"C{r}", f"={letter}{tc}", calc, "int")
                put(wc, f"D{r}", f"=B{r}-C{r}", calc, "int")
                put(wc, f"E{r}", f'=IF(C{r}=0,"",B{r}/C{r}-1)', calc, "pct")
                cmp_rows.append((lbl, r))
            for i, n in enumerate(m["notes"][2:]):
                put(wc, f"A{top2 + 8 + i}", n, F(color="5F6368"))
        ww = wb.create_sheet(n_wk)
        title(ww, wk["title"])
        f2, l2, t2 = sheet_table(ww, wk)
        if wk["rows"]:
            ch = LineChart()
            ch.title, ch.height, ch.width = m["chart"]["title"], 8, 18
            ch.add_data(Reference(ww, min_col=2, min_row=f2 - 1, max_row=l2), titles_from_data=True)
            if len(wk["cols"]) > 4:
                ch.add_data(Reference(ww, min_col=5, min_row=f2 - 1, max_row=l2), titles_from_data=True)
                ch.series[1].graphicalProperties.line.dashStyle = "dash"
            ch.set_categories(Reference(ww, min_col=1, min_row=f2, max_row=l2))
            ww.add_chart(ch, "G4")
        wt = wb.create_sheet(n_top)
        title(wt, top["title"])
        sheet_table(wt, top, extra=[(L("Αλληλεπιδράσεις προς απήχηση", "Engagement rate"), "pct", lambda r: f"=IF(D{r}=0,0,E{r}/D{r})")])
        rows = [(m["kpis"][0]["label"], f"={q(n_acc)}!D{t1}", "int", m["notes"][1]),
                (m["kpis"][1]["label"], f"={q(n_acc)}!F{t1}", "int", ""),
                (m["kpis"][2]["label"], f"={q(n_acc)}!G{t1}", "int", ""),
                (m["kpis"][3]["label"], "=IF(B4=0,0,B5/B4)", "pct", L("Αλληλεπιδράσεις / απήχηση", "Engagements / reach")),
                (L("Αναρτήσεις", "Posts"), f"={q(n_acc)}!C{t1}", "int", ""),
                (L("Ακόλουθοι", "Followers"), f"={q(n_acc)}!H{t1}", "int", L("Τελευταία τιμή κάθε λογαριασμού στην περίοδο", "Latest figure of each account in the period")),
                (L("Έλεγχος: απήχηση εβδομάδων μείον απήχηση λογαριασμών (πρέπει 0)", "Check: weekly reach minus account reach (must be 0)"), f"={q(n_wk)}!B{t2}-{q(n_acc)}!D{t1}", "int", "")]
        if not cmp_rows:
            rows[6:6] = [(L("Χωρίς σύγκριση περιόδων", "No period comparison"), "", "text", "")]
        else:
            what = T(lang, *WHAT[raw.get("compare", "prev")])
            line = lambda i: (f"{cmp_rows[i][0]}: " + L(f"μεταβολή από {what}", f"change on {what}"), f"={q(n_cmp)}!E{cmp_rows[i][1]}", "pct",  # noqa: E731
                              f"{dmy(raw['prev_start'])} – {dmy(raw['prev_end'])}")
            rows[6:6] = [line(1)]          # reach, above the check row
            rows += [line(3), line(4)]     # engagements and clicks
    else:
        nets = m["tables"][0]
        n_net = L("Δίκτυα", "Networks")
        wn = wb.create_sheet(n_net)
        title(wn, nets["title"])
        f1, l1, t1 = sheet_table(wn, nets, extra=[(L("Υπόλοιπο", "Remaining"), "eur", lambda r: f"=F{r}-G{r}"),
                                                  (L("Κόστος ανά κλικ", "Cost per click"), "eur2", lambda r: f"=IF(H{r}=0,0,G{r}/H{r})")])
        if nets["rows"]:
            ch = BarChart()
            ch.title, ch.height, ch.width = m["chart"]["title"], 8, 18
            ch.add_data(Reference(wn, min_col=3, min_row=f1 - 1, max_row=l1), titles_from_data=True)
            ch.set_categories(Reference(wn, min_col=1, min_row=f1, max_row=l1))
            wn.add_chart(ch, f"A{t1 + 3}")
        c = m["raw"]
        kcol = {"reach": "C", "eng": "D", "clicks": "E"}[c["kpi"]]
        rows = [(L("Στόχος: ", "Target: ") + c["kpi_label"], c["target"], "int", L("Από την εκστρατεία", "From the campaign")),
                (L("Αποτέλεσμα μέχρι σήμερα", "Result so far"), f"={q(n_net)}!{kcol}{t1}", "int", ""),
                (L("Πρόοδος προς τον στόχο", "Progress to target"), "=IF(B4=0,0,B5/B4)", "pct", ""),
                (L("Έναρξη", "Start"), date.fromisoformat(c["start"]), "date", ""),
                (L("Λήξη", "End"), date.fromisoformat(c["end"]), "date", ""),
                (L("Ημερομηνία αναφοράς", "Report date"), date.fromisoformat(c["today"]), "date", L("Αλλάξτε τη για να δείτε άλλη ημέρα", "Change it to see another day")),
                (L("Χρόνος που πέρασε", "Time elapsed"), "=IF(B8<=B7,0,MAX(0,MIN(1,(B9-B7)/(B8-B7))))", "pct", ""),
                (L("Προϋπολογισμός", "Budget"), f"={q(n_net)}!F{t1}", "eur", ""),
                (L("Δαπάνη", "Spent"), f"={q(n_net)}!G{t1}", "eur", ""),
                (L("Υπόλοιπο", "Remaining"), "=B11-B12", "eur", ""),
                (L("Κόστος ανά κλικ από διαφήμιση", "Cost per paid click"), f"={q(n_net)}!J{t1}", "eur2", "")]
    for j, h in enumerate((L("Δείκτης", "Measure"), L("Τιμή", "Value"), L("Σημείωση", "Note")), 1):
        c = put(ws, f"{col(j)}3", h, head)
        c.fill = fill
    for i, (label, value, kind, note) in enumerate(rows):
        r = 4 + i
        put(ws, f"A{r}", label)
        is_f = isinstance(value, str) and value.startswith("=")
        put(ws, f"B{r}", value, (link if "!" in value else calc) if is_f else inp, kind)
        put(ws, f"C{r}", note, F(color="5F6368"))
    r = 4 + len(rows) + 1
    put(ws, f"A{r}", L("Σύνοψη", "Summary"), calc, bold=True)
    for i, s in enumerate(m["summary"]):
        put(ws, f"A{r + 1 + i}", s)
    r += len(m["summary"]) + 2
    put(ws, f"A{r}", L("Χρώματα: μπλε = στοιχεία που καταχωρίστηκαν, μαύρο = τύποι, πράσινο = σύνδεση με άλλο φύλλο. Η σύνοψη γράφτηκε την ημέρα της αναφοράς και δεν αλλάζει μαζί με τα στοιχεία.",
                           "Colours: blue = typed figures, black = formulas, green = link to another sheet. The summary text was written on the report date and does not change with the figures."), F(color="5F6368"))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- PDF
_FONT = None


def _pdf_font():
    """Arial where installed, otherwise Liberation Sans (same metrics, has Greek) or DejaVu."""
    global _FONT
    if _FONT:
        return _FONT
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    for reg, bold in (("/usr/share/fonts/truetype/msttcorefonts/Arial.ttf", "/usr/share/fonts/truetype/msttcorefonts/Arial_Bold.ttf"),
                      ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
                      ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
                      ("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"),
                      ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")):
        if os.path.exists(reg) and os.path.exists(bold):
            pdfmetrics.registerFont(TTFont("Body", reg))
            pdfmetrics.registerFont(TTFont("Body-Bold", bold))
            _FONT = ("Body", "Body-Bold")
            return _FONT
    raise RuntimeError("No font with Greek letters found. Install fonts-liberation on the server.")


def to_pdf(m: dict) -> bytes:
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.charts.lineplots import LinePlot  # noqa: F401
    from reportlab.graphics.charts.linecharts import HorizontalLineChart
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4 as _A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    A4 = landscape(_A4)  # wide tables: full column names fit without breaking words
    reg, bold = _pdf_font()
    blue, ink, grey = colors.HexColor("#" + BLUE), colors.HexColor("#" + INK), colors.HexColor("#5F6368")
    P = lambda name, **k: ParagraphStyle(name, fontName=k.pop("font", reg), textColor=k.pop("color", ink), **k)  # noqa: E731
    h1, h2 = P("h1", font=bold, fontSize=17, leading=21, color=blue), P("h2", font=bold, fontSize=12, leading=16, color=blue, spaceBefore=10, spaceAfter=4)
    body, small, cell = P("b", fontSize=10, leading=14), P("s", fontSize=8.5, leading=11, color=grey), P("c", fontSize=8.5, leading=11)
    esc = html.escape
    buf = io.BytesIO()
    lang = m["lang"]

    def footer(canvas, doc):
        canvas.setFont(reg, 8)
        canvas.setFillColor(grey)
        canvas.drawString(18 * mm, 10 * mm, "eSocial · ΟΚΥπΥ / SHSO · " + m["generated"])
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, T(lang, "Σελίδα ", "Page ") + str(doc.page))

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=18 * mm,
                            title=m["title"], author="eSocial, ΟΚΥπΥ / SHSO", lang="en" if lang == "en" else "el")
    W = A4[0] - 36 * mm
    story = []
    if os.path.exists(LOGO):
        story += [Image(LOGO, width=38 * mm, height=38 * mm * 0.42, kind="proportional", hAlign="LEFT"), Spacer(1, 4)]
    story += [Paragraph(esc(m["title"]), h1), Paragraph(esc(m["subtitle"]), body), Spacer(1, 8)]
    k = m["kpis"]
    kt = Table([[Paragraph(esc(x["label"]), small) for x in k], [Paragraph(esc(fmt(x["value"], x["kind"])), P("kv", font=bold, fontSize=16, leading=20, color=blue)) for x in k],
                [Paragraph(esc(x["note"]), small) for x in k]], colWidths=[W / len(k)] * len(k))
    kt.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#" + LINE)), ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#" + LINE)),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 1), 0, colors.white), ("LINEABOVE", (0, 1), (-1, 2), 0, colors.white)]))
    story += [kt, Paragraph(T(lang, "Σύνοψη", "Summary"), h2)] + [Paragraph(esc(s), body) for s in m["summary"]]
    ch = m.get("chart")
    if ch and any(ch["values"]):
        d = Drawing(W, 150)
        c = VerticalBarChart() if ch.get("bar") else HorizontalLineChart()
        c.x, c.y, c.width, c.height = 46, 24, W - 60, 110
        c.data = [ch["values"]] + ([ch["values2"]] if ch.get("values2") else [])
        step = -(-len(ch["labels"]) // 12)  # at most a dozen labels, so they do not run into each other
        c.categoryAxis.categoryNames = [l if i % step == 0 else "" for i, l in enumerate(ch["labels"])]
        c.categoryAxis.labels.fontName = c.valueAxis.labels.fontName = reg
        c.categoryAxis.labels.fontSize = c.valueAxis.labels.fontSize = 7.5
        c.valueAxis.valueMin = 0
        c.valueAxis.labelTextFormat = lambda v: fmt(v, "int")
        if ch.get("bar"):
            c.bars[0].fillColor = blue
        else:
            c.lines[0].strokeColor, c.lines[0].strokeWidth = blue, 2
            if ch.get("values2"):
                c.lines[1].strokeColor, c.lines[1].strokeWidth, c.lines[1].strokeDashArray = colors.HexColor("#8A9099"), 1.5, (4, 3)
        d.add(c)
        story += [Paragraph(esc(ch["title"]), h2), d]
        if ch.get("values2"):
            story.append(Paragraph(esc(T(lang, "Συνεχής γραμμή: ", "Solid line: ") + ch["name"] + T(lang, ". Διακεκομμένη: ", ". Dashed: ") + ch["name2"] + "."), small))
    for tbl in m["tables"]:
        if not tbl["rows"]:
            continue
        kinds = [kd for _, kd in tbl["cols"]]
        data = [[Paragraph(esc(lbl), P("th", font=bold, fontSize=8, leading=10, color=colors.white)) for lbl, _ in tbl["cols"]]]
        data += [[Paragraph(esc(fmt(v, kd)), cell) if kd == "text" else fmt(v, kd) for v, kd in zip(r, kinds)] for r in tbl["rows"]]
        if tbl["total"]:
            tot = _totals(tbl)
            data.append([T(lang, "Σύνολο", "Total")] + [fmt(v, kd) if v is not None else "" for v, kd in list(zip(tot, kinds))[1:]])
        wide = [3.2 if lbl in ("Ανάρτηση", "Post") else 1.3 if kd == "text" else 1 for lbl, kd in tbl["cols"]]
        t = Table(data, colWidths=[W * w / sum(wide) for w in wide], repeatRows=1)
        st = [("BACKGROUND", (0, 0), (-1, 0), blue), ("FONTNAME", (0, 1), (-1, -1), reg), ("FONTSIZE", (0, 1), (-1, -1), 8.5), ("TEXTCOLOR", (0, 1), (-1, -1), ink),
              ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#" + LINE)),
              ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FAFBFD")])]
        st += [("ALIGN", (j, 1), (j, -1), "RIGHT") for j, kd in enumerate(kinds) if kd not in ("text", "date")]
        if tbl["total"]:
            st.append(("FONTNAME", (0, -1), (-1, -1), bold))
        t.setStyle(TableStyle(st))
        story += [Paragraph(esc(tbl["title"]), h2), t]
    story += [Spacer(1, 10)] + [Paragraph(esc(n), small) for n in m["notes"] if n]
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


# ---------------------------------------------------------------- PowerPoint
def to_pptx(m: dict) -> bytes:
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Inches, Pt

    lang = m["lang"]
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blue, ink, grey = RGBColor.from_string(BLUE), RGBColor.from_string(INK), RGBColor(0x5F, 0x63, 0x68)

    def text(slide, x, y, w, h, s, size=14, bold=False, color=ink, align=None):
        tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap = True
        for i, line in enumerate(s if isinstance(s, list) else [s]):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            if align:
                p.alignment = align
            r = p.add_run()
            r.text = line
            r.font.name, r.font.size, r.font.bold, r.font.color.rgb = "Arial", Pt(size), bold, color
            p.space_after = Pt(6)
        return tb

    def slide(title):
        s = prs.slides.add_slide(prs.slide_layouts[5])  # "Title only": keeps a real title for screen readers
        t = s.shapes.title
        t.left, t.top, t.width, t.height = Inches(0.6), Inches(0.35), Inches(11), Inches(0.9)
        t.text_frame.text = title
        pr = t.text_frame.paragraphs[0]
        pr.alignment = PP_ALIGN.LEFT
        pr.runs[0].font.name, pr.runs[0].font.size, pr.runs[0].font.bold, pr.runs[0].font.color.rgb = "Arial", Pt(28), True, blue
        text(s, 0.6, 6.95, 12, 0.4, "eSocial · ΟΚΥπΥ / SHSO · " + m["generated"], 10, color=grey)
        if os.path.exists(LOGO):
            s.shapes.add_picture(LOGO, Inches(11.5), Inches(0.3), height=Inches(0.7))
        return s

    s = slide(m["title"])
    text(s, 0.6, 1.25, 11, 0.5, m["subtitle"], 16, color=grey)
    n = len(m["kpis"])
    for i, k in enumerate(m["kpis"]):
        x = 0.6 + i * (12.1 / n)
        text(s, x, 2.0, 12.1 / n - 0.2, 0.5, k["label"], 13, color=grey)
        text(s, x, 2.5, 12.1 / n - 0.2, 0.8, fmt(k["value"], k["kind"]), 32, True, blue)
        text(s, x, 3.35, 12.1 / n - 0.2, 0.8, k["note"], 11, color=grey)
    text(s, 0.6, 4.3, 12.1, 2.4, m["summary"], 16)

    ch = m.get("chart")
    if ch and any(ch["values"]):
        s = slide(ch["title"])
        cd = CategoryChartData()
        cd.categories = ch["labels"]
        cd.add_series(ch["name"], ch["values"])
        if ch.get("values2"):
            cd.add_series(ch["name2"], ch["values2"])
        g = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED if ch.get("bar") else XL_CHART_TYPE.LINE_MARKERS, Inches(0.6), Inches(1.4), Inches(12.1), Inches(5.3), cd).chart
        g.has_legend, g.font.name, g.font.size = False, "Arial", Pt(12)
        g.plots[0].series[0].format.line.color.rgb = blue
        if ch.get("values2"):
            from pptx.enum.chart import XL_LEGEND_POSITION
            from pptx.enum.dml import MSO_LINE
            g.has_legend, g.legend.position, g.legend.include_in_layout = True, XL_LEGEND_POSITION.BOTTOM, False
            g.plots[0].series[1].format.line.color.rgb = RGBColor(0x8A, 0x90, 0x99)
            g.plots[0].series[1].format.line.dash_style = MSO_LINE.DASH
        if ch.get("bar"):
            g.plots[0].series[0].format.fill.solid()
            g.plots[0].series[0].format.fill.fore_color.rgb = blue

    for tbl in m["tables"]:
        if not tbl["rows"]:
            continue
        rows = tbl["rows"][:10]
        s = slide(tbl["title"])
        kinds = [kd for _, kd in tbl["cols"]]
        nr = len(rows) + 1 + (1 if tbl["total"] else 0)
        shape = s.shapes.add_table(nr, len(kinds), Inches(0.6), Inches(1.4), Inches(12.1), Inches(0.42 * nr))
        t = shape.table

        def cell(r, c, v, bold=False, white=False):
            ce = t.cell(r, c)
            ce.text = v
            p = ce.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.RIGHT if kinds[c] not in ("text", "date") and r > 0 else PP_ALIGN.LEFT
            f = p.runs[0].font if p.runs else p.font
            f.name, f.size, f.bold = "Arial", Pt(12), bold
            f.color.rgb = RGBColor(255, 255, 255) if white else ink
            if white:
                ce.fill.solid()
                ce.fill.fore_color.rgb = blue

        for c, (lbl, _) in enumerate(tbl["cols"]):
            cell(0, c, lbl, True, True)
        for r, row in enumerate(rows, 1):
            for c, v in enumerate(row):
                cell(r, c, fmt(v, kinds[c]))
        if tbl["total"]:
            tot = _totals(tbl)
            for c in range(len(kinds)):
                cell(nr - 1, c, T(lang, "Σύνολο", "Total") if c == 0 else (fmt(tot[c], kinds[c]) if tot[c] is not None else ""), True)
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- HTML
def to_html(m: dict) -> bytes:
    e, lang = html.escape, m["lang"]
    logo = ""
    if os.path.exists(LOGO):
        logo = f'<img src="data:image/png;base64,{base64.b64encode(open(LOGO, "rb").read()).decode()}" alt="ΟΚΥπΥ / SHSO" style="height:48px">'
    chart = ""
    ch = m.get("chart")
    if ch and any(ch["values"]):
        vals, v2, n = ch["values"], ch.get("values2") or [], len(ch["values"])
        mx = max(vals + v2) or 1
        X = lambda i: 50 + (i + (0.5 if ch.get("bar") or n == 1 else 0)) * (640 / (n if ch.get("bar") or n == 1 else n - 1))  # noqa: E731
        Y = lambda v: 190 - v / mx * 160  # noqa: E731
        marks = "".join(f'<rect x="{X(i) - 18:.1f}" y="{Y(v):.1f}" width="36" height="{190 - Y(v):.1f}" fill="#{BLUE}"/>' for i, v in enumerate(vals)) if ch.get("bar") or n == 1 \
            else f'<polyline fill="none" stroke="#{BLUE}" stroke-width="2.5" points="{" ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(vals))}"/>'
        if v2 and n > 1:
            marks = f'<polyline fill="none" stroke="#8A9099" stroke-width="2" stroke-dasharray="6 4" points="{" ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(v2))}"/>' + marks
        labels = "".join(f'<text x="{X(i):.1f}" y="208" text-anchor="middle" font-size="11" fill="#5F6368">{e(l)}</text>' for i, l in enumerate(ch["labels"]) if i % -(-n // 12) == 0)
        chart = (f'<h2>{e(ch["title"])}</h2><svg viewBox="0 0 720 216" role="img" aria-label="{e(ch["title"])}" style="width:100%;max-width:720px">'
                 f'<line x1="50" y1="190" x2="700" y2="190" stroke="#{LINE}"/><text x="46" y="34" text-anchor="end" font-size="11" fill="#5F6368">{e(fmt(mx, "int"))}</text>'
                 f'<text x="46" y="194" text-anchor="end" font-size="11" fill="#5F6368">0</text>{marks}{labels}</svg>')
        if v2:
            chart += f'<p class="m" style="font-size:13px">{e(T(lang, "Συνεχής γραμμή: ", "Solid line: ") + ch["name"] + T(lang, ". Διακεκομμένη: ", ". Dashed: ") + ch["name2"] + ".")}</p>'
    tables = ""
    for tbl in m["tables"]:
        if not tbl["rows"]:
            continue
        kinds = [kd for _, kd in tbl["cols"]]
        cls = lambda kd: "" if kd in ("text", "date") else ' class="n"'  # noqa: E731
        head = "".join(f'<th scope="col"{cls(kd)}>{e(lbl)}</th>' for lbl, kd in tbl["cols"])
        body = "".join("<tr>" + "".join(f"<td{cls(kd)}>{e(fmt(v, kd))}</td>" for v, kd in zip(r, kinds)) + "</tr>" for r in tbl["rows"])
        foot = ""
        if tbl["total"]:
            tot = _totals(tbl)
            foot = "<tfoot><tr><th scope=\"row\">" + T(lang, "Σύνολο", "Total") + "</th>" + "".join(
                f"<td{cls(kd)}>{e(fmt(v, kd)) if v is not None else ''}</td>" for v, kd in list(zip(tot, kinds))[1:]) + "</tr></tfoot>"
        tables += f'<h2>{e(tbl["title"])}</h2><div class="sc"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody>{foot}</table></div>'
    kpis = "".join(f'<div class="k"><div class="l">{e(k["label"])}</div><div class="v">{e(fmt(k["value"], k["kind"]))}</div><div class="l">{e(k["note"])}</div></div>' for k in m["kpis"])
    doc = f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(m["title"])}</title><style>
body{{font:15px/1.45 Arial,Helvetica,sans-serif;color:#{INK};margin:0;background:#F5F8FB}}main{{max-width:960px;margin:0 auto;padding:24px 16px;background:#fff}}
h1{{color:#155E97;font-size:24px;margin:12px 0 2px}}h2{{color:#155E97;font-size:17px;margin:26px 0 8px}}.m{{color:#5F6368}}
.ks{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:18px 0}}.k{{border:1px solid #{LINE};border-radius:10px;padding:12px}}
.v{{font-size:26px;font-weight:bold;color:#155E97}}.l{{font-size:13px;color:#5F6368}}.sc{{overflow-x:auto}}
table{{border-collapse:collapse;width:100%}}th{{background:#{BLUE};color:#fff;text-align:left;padding:8px;font-size:14px}}td{{padding:8px;border-bottom:1px solid #{LINE}}}
.n{{text-align:right;font-variant-numeric:tabular-nums}}tfoot th,tfoot td{{background:#fff;color:#{INK};font-weight:bold;border-top:2px solid #{BLUE}}}
</style></head><body><main>{logo}<h1>{e(m["title"])}</h1><p class="m">{e(m["subtitle"])} · {T(lang, "Ημερομηνία αναφοράς", "Report date")} {e(m["generated"])}</p>
<div class="ks">{kpis}</div><h2>{T(lang, "Σύνοψη", "Summary")}</h2>{"".join(f"<p>{e(s)}</p>" for s in m["summary"])}{chart}{tables}
{"".join(f'<p class="m" style="font-size:13px">{e(n)}</p>' for n in m["notes"] if n)}</main></body></html>"""
    return doc.encode("utf-8")


RENDER = {"xlsx": to_xlsx, "pdf": to_pdf, "pptx": to_pptx, "html": to_html}
