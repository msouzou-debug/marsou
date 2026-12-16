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
    if kind in ("var", "varpct"):  # a variance always shows its sign
        return ("+" if v > 0 else "-" if v < 0 else "") + fmt(abs(v), "pct" if kind == "varpct" else "int")
    if kind == "pct":
        return f"{v * 100:.1f}".replace(".", ",") + "%"
    dec = 2 if kind == "eur2" else 0
    s = f"{v:,.{dec}f}".replace(",", "§").replace(".", ",").replace("§", ".")
    return ("€ " + s) if kind in ("eur", "eur2") else s


WHAT = {"prev": ("την προηγούμενη περίοδο", "the previous period"), "year": ("την ίδια περίοδο πέρσι", "the same period last year"),
        "custom": ("την περίοδο σύγκρισης", "the comparison period")}


def _ratio(cur, prev):
    """Variance as a fraction. None when there is nothing comparable: no earlier figure, or one so small
    (under a tenth of the current one) that the earlier period was clearly only partly loaded."""
    return (cur - prev) / prev if prev and cur <= 11 * prev else None


def _change(cur: float, prev: float, lang: str, what=WHAT["prev"]) -> str:
    if not prev:
        return T(lang, "χωρίς στοιχεία για ", "no figures for ") + T(lang, *what)
    if _ratio(cur, prev) is None:
        return T(lang, "τα στοιχεία για ", "the figures for ") + T(lang, *what) + T(lang, " δεν είναι πλήρη", " are incomplete")
    return fmt(_ratio(cur, prev), "varpct") + T(lang, " από ", " on ") + T(lang, *what)


def _polish(sentences: list[str], lang: str) -> tuple[list[str], bool]:
    """The summary is built from the figures. With the gateway connected the assistant rewrites it."""
    if not settings.gateway_url:
        return sentences, False
    try:
        out = ai.run("summary", " ".join(sentences), lang="English" if lang == "en" else "Greek")
        return [out["text"]], True
    except Exception:
        return sentences, False


MEASURES = [("posts", "Αναρτήσεις", "Posts"), ("reach", "Απήχηση", "Reach"), ("impressions", "Εμφανίσεις", "Impressions"),
            ("eng", "Αλληλεπιδράσεις", "Engagements"), ("clicks", "Κλικ", "Clicks")]


def stats_model(s: dict, lang: str, today: date) -> dict:
    L = lambda el, en: T(lang, el, en)  # noqa: E731
    t, p, mode = s["totals"], s.get("prev"), s.get("compare", "prev")
    net = lambda a: rules.NETS[a["network"]]["n"]  # noqa: E731
    nm = lambda a: a["name_en"] if lang == "en" else a["name_el"]  # noqa: E731
    full = lambda a: f"{net(a)}: {nm(a)}"  # noqa: E731
    has = lambda v: bool(v) and (v["posts"] or v["followers"] is not None or any(v[k] for k in ("reach", "impressions", "eng", "clicks")))  # noqa: E731
    live = [a for a in s["accounts"] if has(a) or has(a.get("prev"))] or s["accounts"]   # accounts with nothing in either period only add rows of zeros
    rate = t["eng"] / t["reach"] if t["reach"] else 0
    d = date.fromisoformat
    subtitle = L(f"Περίοδος {dmy(s['start'])} – {dmy(s['end'])}", f"Period {dmy(s['start'])} – {dmy(s['end'])}")
    months = s.get("months") or []
    by_month = len(s["weeks"]) > 16 and len(months) >= 3      # a long period reads better by month
    best = max(live, key=lambda a: a["eng"], default=None)
    summary = [L(f"Από {dmy(s['start'])} έως {dmy(s['end'])} οι αναρτήσεις έφτασαν σε {fmt(t['reach'], 'int')} χρήστες και συγκέντρωσαν {fmt(t['eng'], 'int')} αλληλεπιδράσεις και {fmt(t['clicks'], 'int')} κλικ.",
                 f"From {dmy(s['start'])} to {dmy(s['end'])} posts reached {fmt(t['reach'], 'int')} people, with {fmt(t['eng'], 'int')} engagements and {fmt(t['clicks'], 'int')} link clicks.")]
    tables, notes, ch = [], [], (lambda k: "")
    cs = ps = ""
    if p:
        span = f"{dmy(s['prev_start'])} – {dmy(s['prev_end'])}"
        subtitle += L(f" · σύγκριση με {span}", f" · compared with {span}")
        years = d(s["start"]).year == d(s["end"]).year and d(s["prev_start"]).year == d(s["prev_end"]).year and d(s["start"]).year != d(s["prev_start"]).year
        cs, ps = (str(d(s["start"]).year), str(d(s["prev_start"]).year)) if years else (L("Περίοδος", "Period"), L("Περίοδος σύγκρισης", "Comparison period"))
        what = (f"το {ps}", ps) if years and mode == "custom" else WHAT[mode]
        ch = lambda k: _change(t[k], p[k], lang, what) + (f" ({fmt(p[k], 'int')})" if p[k] else "")  # noqa: E731
        v_lbl, vp_lbl = L("Μεταβολή", "Variance"), L("Μεταβολή %", "Variance %")
        col = lambda lbl, which: f"{lbl} {which}" if years else f"{lbl}: {which.lower()}"  # noqa: E731
        row = lambda label, a, b: [label, a, b, a - b, _ratio(a, b)]  # noqa: E731
        tables.append({"key": "variance", "title": L("Σύγκριση ανά δείκτη", "Variance by measure"), "total": False,
                       "cols": [(L("Δείκτης", "Measure"), "text"), (cs, "int"), (ps, "int"), (v_lbl, "var"), (vp_lbl, "varpct")],
                       "rows": [row(L(el, en), t[k], p[k]) for k, el, en in MEASURES]})
        for k, el, en in MEASURES:
            # A share of the variance only means something when the accounts do not cancel each other out.
            gross = sum(abs(a[k] - a["prev"][k]) for a in live)
            ok = gross and abs(t[k] - p[k]) >= 0.1 * gross
            rows = [row(full(a), a[k], a["prev"][k]) + [(a[k] - a["prev"][k]) / (t[k] - p[k]) if ok else None] for a in live if a[k] or a["prev"][k]]
            if rows:
                tables.append({"key": f"acc_{k}", "title": L(f"{el} ανά λογαριασμό", f"{en} by account"), "total": True, "deck": k in ("reach", "eng"),
                               "cols": [(L("Λογαριασμός", "Account"), "text"), (cs, "int"), (ps, "int"), (v_lbl, "var"), (vp_lbl, "varpct"), (L("Μερίδιο στη μεταβολή", "Share of variance"), "pct")],
                               "rows": rows, "foot": row(L("Σύνολο", "Total"), t[k], p[k]) + [1.0 if ok else None]})
        if by_month:
            mrows = [[f"{x['month'][5:]}/{x['month'][:4]}"] + row("", x["reach"], x["prev"]["reach"])[1:] + row("", x["eng"], x["prev"]["eng"])[1:] for x in months]
            tot = lambda k: (sum(x[k] for x in months), sum(x["prev"][k] for x in months))  # noqa: E731
            tables.append({"key": "months", "title": L("Ανά μήνα", "By month"), "total": True,
                           "cols": [(L("Μήνας", "Month"), "text"), (col(L("Απήχηση", "Reach"), cs), "int"), (col(L("Απήχηση", "Reach"), ps), "int"), (v_lbl, "var"), (vp_lbl, "varpct"),
                                    (col(L("Αλληλεπιδράσεις", "Engagements"), cs), "int"), (col(L("Αλληλεπιδράσεις", "Engagements"), ps), "int"), (v_lbl + " ", "var"), (vp_lbl + " ", "varpct")],
                           "rows": mrows, "foot": row(L("Σύνολο", "Total"), *tot("reach")) + row("", *tot("eng"))[1:]})
        summary.append(L(f"Η σύγκριση γίνεται με {what[0]}, {span}.", f"The figures are compared with {what[1]}, {span}."))
        for k, el, en in (("reach", "Απήχηση", "Reach"), ("eng", "Αλληλεπιδράσεις", "Engagements")):
            r = _ratio(t[k], p[k])
            line = f"{L(el, en)}: {fmt(t[k], 'int')} {L('έναντι', 'against')} {fmt(p[k], 'int')} ({fmt(t[k] - p[k], 'var')}" + (f", {fmt(r, 'varpct')})." if r is not None else ").")
            top_acc = max(live, key=lambda a: abs(a[k] - a["prev"][k]), default=None)
            if top_acc and len(live) > 1 and top_acc[k] != top_acc["prev"][k]:
                line += L(f" Η μεγαλύτερη μεταβολή είναι στον λογαριασμό {full(top_acc)} ({fmt(top_acc[k] - top_acc['prev'][k], 'var')}).",
                          f" The largest variance is on {full(top_acc)} ({fmt(top_acc[k] - top_acc['prev'][k], 'var')}).")
            summary.append(line)
        days = lambda a, b: (d(b) - d(a)).days + 1  # noqa: E731
        d1, d2 = days(s["start"], s["end"]), days(s["prev_start"], s["prev_end"])
        if d1 != d2:
            notes.append(L(f"Οι δύο περίοδοι δεν έχουν την ίδια διάρκεια ({d1} και {d2} ημέρες).", f"The two periods are not the same length ({d1} and {d2} days)."))
        if any(r[4] is None and (r[1] or r[2]) for tb in tables for r in tb["rows"]):
            notes.append(L("Όπου η μεταβολή % δείχνει «–», η περίοδος σύγκρισης δεν έχει συγκρίσιμα στοιχεία: είναι μηδέν ή έχει φορτωθεί μόνο μέρος των αρχείων.",
                           "Where variance % shows “–”, the comparison period has no comparable figures: they are zero or only some of the files were loaded."))
        if any(tb["key"].startswith("acc_") and tb["foot"][5] is None for tb in tables):
            notes.append(L("Το μερίδιο στη μεταβολή δεν εμφανίζεται όταν οι μεταβολές των λογαριασμών αλληλοεξουδετερώνονται.",
                           "The share of variance is left out when the accounts' variances cancel each other out."))
        none = [full(a) for a in live if a["basis"] and not a["prev"]["basis"]]
        if none:
            notes.append(L("Χωρίς στοιχεία στην περίοδο σύγκρισης: ", "No figures in the comparison period: ") + ", ".join(none) + ".")
        gone = [full(a) for a in live if a["prev"]["basis"] and not a["basis"]]
        if gone:
            notes.append(L("Χωρίς στοιχεία απήχησης στην περίοδο, ενώ υπάρχουν στην περίοδο σύγκρισης: ", "No reach figures in the period, although the comparison period has them: ") + ", ".join(gone) + ".")
        mixed = [full(a) for a in live if a["basis"] and a["prev"]["basis"] and a["basis"] != a["prev"]["basis"]]
        if mixed:
            notes.append(L("Η σύγκριση δεν γίνεται με τα ίδια στοιχεία (σε μία περίοδο ανά ανάρτηση, στην άλλη ανά ημέρα) για: ",
                           "The comparison is not like for like (per-post figures in one period, daily figures in the other) for: ") + ", ".join(mixed) + ".")
    elif by_month:
        tables.append({"key": "months", "title": L("Ανά μήνα", "By month"), "total": True,
                       "cols": [(L("Μήνας", "Month"), "text"), (L("Απήχηση", "Reach"), "int"), (L("Αλληλεπιδράσεις", "Engagements"), "int"), (L("Κλικ", "Clicks"), "int")],
                       "rows": [[f"{x['month'][5:]}/{x['month'][:4]}", x["reach"], x["eng"], x["clicks"]] for x in months]})
    if best and best["eng"]:
        summary.append(L(f"Τις περισσότερες αλληλεπιδράσεις είχε ο λογαριασμός {nm(best)} ({net(best)}).", f"The account with the most engagements was {nm(best)} ({net(best)})."))
    summary, by_ai = _polish(summary, lang)
    acc_name = {a["id"]: nm(a) for a in s["accounts"]}
    if by_month:
        chart = {"title": L("Απήχηση ανά μήνα", "Reach by month"), "bar": True, "labels": [f"{x['month'][5:]}/{x['month'][2:4]}" for x in months],
                 "name": L("Απήχηση", "Reach"), "values": [x["reach"] for x in months]}
        if p:
            chart |= {"name": cs if cs.isdigit() else f"{dmy(s['start'])} – {dmy(s['end'])}", "name2": ps if ps.isdigit() else span, "values2": [x["prev"]["reach"] for x in months]}
    else:
        chart = {"title": L("Απήχηση ανά εβδομάδα", "Reach by week"), "labels": [dmy(w["week"])[:5] for w in s["weeks"]],
                 "name": L("Απήχηση", "Reach"), "values": [w["reach"] for w in s["weeks"]]}
        if p:
            chart |= {"name": f"{dmy(s['start'])} – {dmy(s['end'])}", "name2": span, "values2": [w["prev_reach"] for w in s["weeks"]]}
    wk_cols = [(L("Εβδομάδα από", "Week starting"), "date"), (L("Απήχηση", "Reach"), "int"), (L("Αλληλεπιδράσεις", "Engagements"), "int"), (L("Κλικ", "Clicks"), "int")]
    wk_rows = [[w["week"], w["reach"], w["eng"], w["clicks"]] for w in s["weeks"]]
    if p:
        wk_cols.append((L("Απήχηση, περίοδος σύγκρισης", "Reach, comparison period"), "int"))
        wk_rows = [r + [w["prev_reach"]] for r, w in zip(wk_rows, s["weeks"])]
    prev_rate = p["eng"] / p["reach"] if p and p["reach"] else None
    tables += [
        {"key": "accounts", "title": L("Στοιχεία της περιόδου ανά λογαριασμό", "Period figures by account") if p else L("Ανά λογαριασμό", "By account"), "total": True, "deck": not p,
         "cols": [(L("Λογαριασμός", "Account"), "text"), (L("Δίκτυο", "Network"), "text"), (L("Αναρτήσεις", "Posts"), "int"), (L("Απήχηση", "Reach"), "int"),
                  (L("Εμφανίσεις", "Impressions"), "int"), (L("Αλληλεπιδράσεις", "Engagements"), "int"), (L("Κλικ", "Clicks"), "int"), (L("Ακόλουθοι", "Followers"), "int")],
         "rows": [[nm(a), net(a), a["posts"], a["reach"], a["impressions"], a["eng"], a["clicks"], a["followers"]] for a in live]},
        {"key": "weeks", "title": L("Ανά εβδομάδα", "By week"), "total": True, "cols": wk_cols, "rows": wk_rows, "hide": by_month},
        {"key": "top", "title": L("Αναρτήσεις με τις περισσότερες αλληλεπιδράσεις", "Posts with the most engagements"), "total": False,
         "cols": [(L("Ημερομηνία", "Date"), "date"), (L("Λογαριασμός", "Account"), "text"), (L("Ανάρτηση", "Post"), "text"), (L("Απήχηση", "Reach"), "int"),
                  (L("Αλληλεπιδράσεις", "Engagements"), "int"), (L("Κλικ", "Clicks"), "int")],
         "rows": [[x["date"], acc_name.get(x["account_id"], ""), (x["label"] or "")[:90], x["reach"], x["eng"], x["clicks"]] for x in s["top"]]}]
    return {
        "scope": "stats", "lang": lang, "title": L("Στατιστικά μέσων κοινωνικής δικτύωσης", "Social media statistics"),
        "subtitle": subtitle, "generated": dmy(today), "summary": summary, "summary_by_ai": by_ai, "raw": s, "live": live, "labels": (cs, ps),
        "kpis": [{"label": L("Απήχηση", "Reach"), "value": t["reach"], "kind": "int", "note": ch("reach")},
                 {"label": L("Αλληλεπιδράσεις", "Engagements"), "value": t["eng"], "kind": "int", "note": ch("eng")},
                 {"label": L("Κλικ σε συνδέσμους", "Link clicks"), "value": t["clicks"], "kind": "int", "note": ch("clicks")},
                 {"label": L("Αλληλεπιδράσεις προς απήχηση", "Engagement rate"), "value": rate, "kind": "pct",
                  "note": f"{ps}: {fmt(prev_rate, 'pct')}" if prev_rate is not None else L("αλληλεπιδράσεις / απήχηση", "engagements / reach")}],
        "chart": chart, "tables": tables,
        "notes": [L("Πηγή: αρχεία που εξάγονται από τα δίκτυα και εισάγονται στο eSocial. Οι αλληλεπιδράσεις είναι αντιδράσεις, σχόλια και κοινοποιήσεις· τα κλικ μετρώνται χωριστά.", "Source: files exported from the networks and loaded into eSocial. Engagements are reactions, comments and shares; clicks are counted separately."),
                  L("Η απήχηση είναι το άθροισμα της απήχησης κάθε ανάρτησης. Το ίδιο άτομο μπορεί να μετρηθεί σε περισσότερες από μία αναρτήσεις.",
                    "Reach is the sum of each post's reach. The same person can be counted in more than one post.")] + notes,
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
    if tbl.get("foot"):
        return tbl["foot"]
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
    NF = {"int": "#,##0", "eur": '"€ "#,##0', "eur2": '"€ "#,##0.00', "pct": "0.0%", "date": "DD/MM/YYYY", "text": "@",
          "var": "+#,##0;-#,##0;0", "varpct": "[Color10]+0.0%;[Red]-0.0%;0.0%"}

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
        n_acc, n_wk, n_top, n_cmp, n_mon = L("Λογαριασμοί", "Accounts"), L("Εβδομάδες", "Weeks"), L("Αναρτήσεις", "Posts"), L("Σύγκριση", "Comparison"), L("Μήνες", "Months")
        cs, ps = m["labels"]
        v_lbl, vp_lbl = L("Μεταβολή", "Variance"), L("Μεταβολή %", "Variance %")
        pct_f = lambda c, pv: f'=IF(OR({pv}=0,{c}>11*{pv}),"",{c}/{pv}-1)'  # noqa: E731  blank when there is nothing comparable

        def hd(ws, ref, label, width=None):
            c = put(ws, ref, label, head)
            c.fill, c.alignment = fill, Alignment(wrap_text=True, vertical="center", horizontal="center" if width == 0 else None)
            if width:
                ws.column_dimensions[ref.rstrip("0123456789")].width = width
            return c

        def quad(ws, r, j, cur, prev, cur_font, bold=False):
            """Four cells side by side: current, previous, variance, variance %."""
            a, b = f"{col(j)}{r}", f"{col(j + 1)}{r}"
            put(ws, a, cur, cur_font, "int", bold).border = thin
            put(ws, b, prev, calc if isinstance(prev, str) else inp, "int", bold).border = thin
            put(ws, f"{col(j + 2)}{r}", f"={a}-{b}", calc, "var", bold).border = thin
            put(ws, f"{col(j + 3)}{r}", pct_f(a, b), calc, "varpct", bold).border = thin

        wa = wb.create_sheet(n_acc)
        title(wa, acc["title"])
        f1, l1, t1 = sheet_table(wa, acc, extra=[(L("Αλληλεπιδράσεις προς απήχηση", "Engagement rate"), "pct", lambda r: f"=IF(D{r}=0,0,F{r}/D{r})")])
        cmp_rows = []
        if raw.get("prev"):
            # one line per account; for every measure: current (link), previous (typed), variance and variance % (formulas)
            wc = wb.create_sheet(n_cmp)
            title(wc, L("Σύγκριση ανά λογαριασμό και δείκτη", "Variance by account and measure"))
            hd(wc, "A5", L("Λογαριασμός", "Account"), 30)
            hd(wc, "B5", L("Δίκτυο", "Network"), 14)
            for k, (key, el, en) in enumerate(MEASURES):
                j = 3 + 4 * k
                wc.merge_cells(start_row=4, start_column=j, end_row=4, end_column=j + 3)
                hd(wc, f"{col(j)}4", L(el, en), 0)
                for o, h in enumerate((cs, ps, v_lbl, vp_lbl)):
                    hd(wc, f"{col(j + o)}5", h, 13)
            fc = 6
            for i, a in enumerate(m["live"]):
                r = fc + i
                put(wc, f"A{r}", acc["rows"][i][0]).border = thin
                put(wc, f"B{r}", acc["rows"][i][1]).border = thin
                for k, (key, _, _) in enumerate(MEASURES):
                    quad(wc, r, 3 + 4 * k, f"={q(n_acc)}!{'CDEFG'[k]}{f1 + i}", a["prev"][key], link)
            tc = fc + len(m["live"])
            put(wc, f"A{tc}", L("Σύνολο", "Total"), calc, bold=True)
            for k in range(len(MEASURES)):
                j = 3 + 4 * k
                quad(wc, tc, j, f"=SUM({col(j)}{fc}:{col(j)}{tc - 1})", f"=SUM({col(j + 1)}{fc}:{col(j + 1)}{tc - 1})", calc, True)
            wc.freeze_panes = "C6"
            top2 = tc + 3
            put(wc, f"A{top2 - 1}", L("Σύγκριση ανά δείκτη", "Variance by measure"), calc, bold=True)
            for j, h in enumerate((L("Δείκτης", "Measure"), cs, ps, v_lbl, vp_lbl), 1):
                hd(wc, f"{col(j)}{top2}", h)
            for k, (key, el, en) in enumerate(MEASURES):
                r, j = top2 + 1 + k, 3 + 4 * k
                put(wc, f"A{r}", L(el, en)).border = thin
                quad(wc, r, 2, f"={col(j)}{tc}", f"={col(j + 1)}{tc}", calc)
                cmp_rows.append((L(el, en), r))
            for i, n in enumerate(m["notes"][2:]):
                put(wc, f"A{top2 + 8 + i}", n, F(color="5F6368"))
        mon_total = None
        if "months" in tb:
            wm = wb.create_sheet(n_mon)
            title(wm, tb["months"]["title"])
            if raw.get("prev"):
                for j, (lbl, _) in enumerate(tb["months"]["cols"], 1):
                    hd(wm, f"{col(j)}4", lbl.strip(), 12 if j == 1 else 15)
                fm = 5
                for i, x in enumerate(raw["months"]):
                    put(wm, f"A{fm + i}", tb["months"]["rows"][i][0]).border = thin
                    quad(wm, fm + i, 2, x["reach"], x["prev"]["reach"], inp)
                    quad(wm, fm + i, 6, x["eng"], x["prev"]["eng"], inp)
                lm = fm + len(raw["months"]) - 1
                put(wm, f"A{lm + 1}", L("Σύνολο", "Total"), calc, bold=True)
                for j in (2, 6):
                    quad(wm, lm + 1, j, f"=SUM({col(j)}{fm}:{col(j)}{lm})", f"=SUM({col(j + 1)}{fm}:{col(j + 1)}{lm})", calc, True)
                wm.freeze_panes, mon_total = "B5", f"B{lm + 1}"
                series = (2, 3)
            else:
                fm, lm, tm = sheet_table(wm, tb["months"])
                mon_total, series = f"B{tm}", (2,)
            bc = BarChart()
            bc.title, bc.height, bc.width = m["chart"]["title"], 8, 20
            for c in series:
                bc.add_data(Reference(wm, min_col=c, min_row=fm - 1, max_row=lm), titles_from_data=True)
            bc.set_categories(Reference(wm, min_col=1, min_row=fm, max_row=lm))
            wm.add_chart(bc, f"A{lm + 4}")
        ww = wb.create_sheet(n_wk)
        title(ww, wk["title"])
        f2, l2, t2 = sheet_table(ww, wk)
        if wk["rows"]:
            ch = LineChart()
            ch.title, ch.height, ch.width = L("Απήχηση ανά εβδομάδα", "Reach by week"), 8, 18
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
            line = lambda i: (f"{cmp_rows[i][0]}: {vp_lbl.lower()}", f"={q(n_cmp)}!E{cmp_rows[i][1]}", "varpct", f"{cs} / {ps}")  # noqa: E731
            rows[6:6] = [line(1)]          # reach, above the check row
            rows += [line(3), line(4)]     # engagements and clicks
        if mon_total:
            rows.append((L("Έλεγχος: απήχηση μηνών μείον απήχηση λογαριασμών (πρέπει 0)", "Check: monthly reach minus account reach (must be 0)"), f"={q(n_mon)}!{mon_total}-{q(n_acc)}!D{t1}", "int", ""))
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
    from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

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
    green, red = colors.HexColor("#1E7B34"), colors.HexColor("#B3261E")
    th_l = P("th", font=bold, fontSize=8, leading=10, color=colors.white)
    th_r = P("thr", font=bold, fontSize=8, leading=10, color=colors.white, alignment=2)

    def table_block(tbl):
        kinds = [kd for _, kd in tbl["cols"]]
        num = lambda kd: kd not in ("text", "date")  # noqa: E731
        data = [[Paragraph(esc(lbl.strip()), th_r if num(kd) else th_l) for lbl, kd in tbl["cols"]]]   # a header sits over its figures
        data += [[Paragraph(esc(fmt(v, kd)), cell) if kd == "text" else fmt(v, kd) for v, kd in zip(r, kinds)] for r in tbl["rows"]]
        body_rows = list(tbl["rows"])
        if tbl["total"]:
            tot = _totals(tbl)
            data.append([T(lang, "Σύνολο", "Total")] + [fmt(v, kd) if v is not None else "" for v, kd in list(zip(tot, kinds))[1:]])
            body_rows.append(tot)
        wide = [3.2 if lbl in ("Ανάρτηση", "Post") else 2.4 if j == 0 and kd == "text" and len(kinds) <= 6 else 1.3 if kd == "text" else 1 for j, (lbl, kd) in enumerate(tbl["cols"])]
        t = Table(data, colWidths=[W * w / sum(wide) for w in wide], repeatRows=1)
        st = [("BACKGROUND", (0, 0), (-1, 0), blue), ("FONTNAME", (0, 1), (-1, -1), reg), ("FONTSIZE", (0, 1), (-1, -1), 8.5), ("TEXTCOLOR", (0, 1), (-1, -1), ink),
              ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#" + LINE)),
              ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FAFBFD")])]
        st += [("ALIGN", (j, 1), (j, -1), "RIGHT") for j, kd in enumerate(kinds) if num(kd)]
        for i, r in enumerate(body_rows, 1):   # a rise is green, a fall is red
            st += [("TEXTCOLOR", (j, i), (j, i), green if r[j] > 0 else red) for j, kd in enumerate(kinds) if kd in ("var", "varpct") and r[j]]
        if tbl["total"]:
            st += [("FONTNAME", (0, -1), (-1, -1), bold), ("LINEABOVE", (0, -1), (-1, -1), 0.8, blue)]
        t.setStyle(TableStyle(st))
        head_p = Paragraph(esc(tbl["title"]), h2)
        return [KeepTogether([head_p, t])] if len(data) <= 16 else [head_p, t]   # a short table never loses its heading to the page before

    lead = [tbl for tbl in m["tables"] if tbl["key"] == "variance"]   # the headline comparison comes before the chart
    for tbl in lead:
        story += table_block(tbl)
    ch = m.get("chart")
    if ch and any(ch["values"]):
        d = Drawing(W, 150)
        c = VerticalBarChart() if ch.get("bar") else HorizontalLineChart()
        c.x, c.y, c.width, c.height = 46, 24, W - 60, 110
        c.data = [ch["values"]] + ([ch["values2"]] if ch.get("values2") else [])
        two = bool(ch.get("values2"))
        step = -(-len(ch["labels"]) // 12)  # at most a dozen labels, so they do not run into each other
        c.categoryAxis.categoryNames = [l if i % step == 0 else "" for i, l in enumerate(ch["labels"])]
        c.categoryAxis.labels.fontName = c.valueAxis.labels.fontName = reg
        c.categoryAxis.labels.fontSize = c.valueAxis.labels.fontSize = 7.5
        c.valueAxis.valueMin = 0
        c.valueAxis.labelTextFormat = lambda v: fmt(v, "int")
        if ch.get("bar"):
            c.bars[0].fillColor, c.bars.strokeColor, c.groupSpacing = blue, None, 6
            if two:
                c.bars[1].fillColor = colors.HexColor("#B8C2CC")
        else:
            c.lines[0].strokeColor, c.lines[0].strokeWidth = blue, 2
            if ch.get("values2"):
                c.lines[1].strokeColor, c.lines[1].strokeWidth, c.lines[1].strokeDashArray = colors.HexColor("#8A9099"), 1.5, (4, 3)
        d.add(c)
        story += [KeepTogether([Paragraph(esc(ch["title"]), h2), d])]
        if ch.get("values2"):
            key = (T(lang, "Μπλε: ", "Blue: "), T(lang, ". Γκρι: ", ". Grey: ")) if ch.get("bar") else (T(lang, "Συνεχής γραμμή: ", "Solid line: "), T(lang, ". Διακεκομμένη: ", ". Dashed: "))
            story.append(Paragraph(esc(key[0] + ch["name"] + key[1] + ch["name2"] + "."), small))
    for tbl in m["tables"]:
        if tbl["rows"] and not tbl.get("hide") and tbl not in lead:
            story += table_block(tbl)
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
            if not ch.get("bar"):
                g.plots[0].series[1].format.line.color.rgb = RGBColor(0x8A, 0x90, 0x99)
                g.plots[0].series[1].format.line.dash_style = MSO_LINE.DASH
        if ch.get("bar"):
            g.plots[0].series[0].format.fill.solid()
            g.plots[0].series[0].format.fill.fore_color.rgb = blue
            if ch.get("values2"):
                g.plots[0].series[1].format.fill.solid()
                g.plots[0].series[1].format.fill.fore_color.rgb = RGBColor(0xB8, 0xC2, 0xCC)
                g.plots[0].gap_width, g.plots[0].overlap = 60, -5

    for tbl in m["tables"]:
        if not tbl["rows"] or tbl.get("hide") or tbl.get("deck") is False:
            continue
        rows = tbl["rows"][:8 if tbl["key"] == "top" else 12]
        s = slide(tbl["title"])
        kinds = [kd for _, kd in tbl["cols"]]
        nr = len(rows) + 1 + (1 if tbl["total"] else 0)
        shape = s.shapes.add_table(nr, len(kinds), Inches(0.6), Inches(1.4), Inches(12.1), Inches(0.42 * nr))
        t = shape.table
        if tbl["key"] == "top":  # the post text needs most of the width
            for c, w in enumerate((1.3, 1.6, 6.0, 1.0, 1.3, 0.9)[:len(kinds)]):
                t.columns[c].width = Inches(w)

        def cell(r, c, v, bold=False, white=False, tone=None):
            ce = t.cell(r, c)
            v = " ".join(str(v).split())  # one line: a line break starts a paragraph that loses the font size
            ce.text = v if len(v) <= 110 else v[:107].rstrip() + "…"
            p = ce.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.RIGHT if kinds[c] not in ("text", "date") else PP_ALIGN.LEFT
            f = p.runs[0].font if p.runs else p.font
            f.name, f.size, f.bold = "Arial", Pt(12), bold
            f.color.rgb = RGBColor(255, 255, 255) if white else tone or ink
            if white:
                ce.fill.solid()
                ce.fill.fore_color.rgb = blue

        for c, (lbl, _) in enumerate(tbl["cols"]):
            cell(0, c, lbl.strip(), True, True)
        tone = lambda v, kd: (RGBColor(0x1E, 0x7B, 0x34) if v > 0 else RGBColor(0xB3, 0x26, 0x1E)) if kd in ("var", "varpct") and v else None  # noqa: E731
        for r, row in enumerate(rows, 1):
            for c, v in enumerate(row):
                cell(r, c, fmt(v, kinds[c]), tone=tone(v, kinds[c]))
        if tbl["total"]:
            tot = _totals(tbl)
            for c in range(len(kinds)):
                cell(nr - 1, c, T(lang, "Σύνολο", "Total") if c == 0 else (fmt(tot[c], kinds[c]) if tot[c] is not None else ""), True, tone=tone(tot[c], kinds[c]) if c else None)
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
        bars = ch.get("bar") or n == 1
        X = lambda i: 50 + (i + (0.5 if bars else 0)) * (640 / (n if bars else n - 1))  # noqa: E731
        Y = lambda v: 190 - v / mx * 160  # noqa: E731
        if bars:   # two periods stand next to each other in every slot
            bw = min(36, 640 / n * (0.36 if v2 else 0.6))
            rect = lambda x, v, c: f'<rect x="{x:.1f}" y="{Y(v):.1f}" width="{bw:.1f}" height="{190 - Y(v):.1f}" fill="{c}"/>'  # noqa: E731
            marks = "".join(rect(X(i) - (bw if v2 else bw / 2), v, "#" + BLUE) + (rect(X(i), v2[i], "#B8C2CC") if v2 else "") for i, v in enumerate(vals))
        else:
            marks = f'<polyline fill="none" stroke="#{BLUE}" stroke-width="2.5" points="{" ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(vals))}"/>'
            if v2:
                marks = f'<polyline fill="none" stroke="#8A9099" stroke-width="2" stroke-dasharray="6 4" points="{" ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(v2))}"/>' + marks
        labels = "".join(f'<text x="{X(i):.1f}" y="208" text-anchor="middle" font-size="11" fill="#5F6368">{e(l)}</text>' for i, l in enumerate(ch["labels"]) if i % -(-n // 12) == 0)
        chart = (f'<h2>{e(ch["title"])}</h2><svg viewBox="0 0 720 216" role="img" aria-label="{e(ch["title"])}" style="width:100%;max-width:720px">'
                 f'<line x1="50" y1="190" x2="700" y2="190" stroke="#{LINE}"/><text x="46" y="34" text-anchor="end" font-size="11" fill="#5F6368">{e(fmt(mx, "int"))}</text>'
                 f'<text x="46" y="194" text-anchor="end" font-size="11" fill="#5F6368">0</text>{marks}{labels}</svg>')
        if v2:
            sw = (lambda c, dash: f'<svg width="26" height="10" aria-hidden="true"><rect y="1" width="14" height="8" fill="{c}"/></svg>') if bars else \
                 (lambda c, dash: f'<svg width="26" height="10" aria-hidden="true"><line x2="24" y1="5" y2="5" stroke="{c}" stroke-width="2.5" stroke-dasharray="{dash}"/></svg>')
            chart += f'<p class="m key">{sw("#" + BLUE, "")} {e(ch["name"])} &nbsp; {sw("#B8C2CC" if bars else "#8A9099", "6 4")} {e(ch["name2"])}</p>'
    tables, lead = "", ""
    for tbl in m["tables"]:
        if not tbl["rows"] or tbl.get("hide"):
            continue
        kinds = [kd for _, kd in tbl["cols"]]
        cls = lambda kd, v=None: "" if kd in ("text", "date") else f' class="n{(" up" if v > 0 else " down") if kd in ("var", "varpct") and v else ""}"'  # noqa: E731
        head = "".join(f'<th scope="col"{cls(kd)}>{e(lbl.strip())}</th>' for lbl, kd in tbl["cols"])
        body = "".join("<tr>" + "".join(f"<td{cls(kd, v)}>{e(fmt(v, kd))}</td>" for v, kd in zip(r, kinds)) + "</tr>" for r in tbl["rows"])
        foot = ""
        if tbl["total"]:
            tot = _totals(tbl)
            foot = "<tfoot><tr><th scope=\"row\">" + T(lang, "Σύνολο", "Total") + "</th>" + "".join(
                f"<td{cls(kd, v)}>{e(fmt(v, kd)) if v is not None else ''}</td>" for v, kd in list(zip(tot, kinds))[1:]) + "</tr></tfoot>"
        block = f'<h2>{e(tbl["title"])}</h2><div class="sc"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody>{foot}</table></div>'
        if tbl["key"] == "variance":
            lead += block
        else:
            tables += block
    kpis = "".join(f'<div class="k"><div class="l">{e(k["label"])}</div><div class="v">{e(fmt(k["value"], k["kind"]))}</div><div class="l">{e(k["note"])}</div></div>' for k in m["kpis"])
    doc = f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(m["title"])}</title><style>
body{{font:15px/1.45 Arial,Helvetica,sans-serif;color:#{INK};margin:0;background:#F5F8FB}}main{{max-width:960px;margin:0 auto;padding:24px 16px;background:#fff}}
h1{{color:#155E97;font-size:24px;margin:12px 0 2px}}h2{{color:#155E97;font-size:17px;margin:26px 0 8px}}.m{{color:#5F6368}}
.ks{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:18px 0}}.k{{border:1px solid #{LINE};border-radius:10px;padding:12px}}
.v{{font-size:26px;font-weight:bold;color:#155E97}}.l{{font-size:13px;color:#5F6368}}.sc{{overflow-x:auto}}
table{{border-collapse:collapse;width:100%}}th{{background:#{BLUE};color:#fff;text-align:left;padding:8px;font-size:14px}}td{{padding:8px;border-bottom:1px solid #{LINE}}}
.n{{text-align:right;font-variant-numeric:tabular-nums}}th.n{{text-align:right}}.up{{color:#1E7B34}}.down{{color:#B3261E}}.key{{font-size:13px}}.key svg{{vertical-align:middle}}tfoot th,tfoot td{{background:#fff;color:#{INK};font-weight:bold;border-top:2px solid #{BLUE}}}
</style></head><body><main>{logo}<h1>{e(m["title"])}</h1><p class="m">{e(m["subtitle"])} · {T(lang, "Ημερομηνία αναφοράς", "Report date")} {e(m["generated"])}</p>
<div class="ks">{kpis}</div><h2>{T(lang, "Σύνοψη", "Summary")}</h2>{"".join(f"<p>{e(s)}</p>" for s in m["summary"])}{lead}{chart}{tables}
{"".join(f'<p class="m" style="font-size:13px">{e(n)}</p>' for n in m["notes"] if n)}</main></body></html>"""
    return doc.encode("utf-8")


RENDER = {"xlsx": to_xlsx, "pdf": to_pdf, "pptx": to_pptx, "html": to_html}
