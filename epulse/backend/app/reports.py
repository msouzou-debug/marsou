"""Files people take away: the Monthly Digital Business Intelligence Report as PDF, and Excel exports.

Excel: typed figures are blue, everything worked out from them is a live formula in black (totals, shares, rates),
so each number can be traced. No XLOOKUP/LET/FILTER, so it opens in any Excel. The Notes sheet says what the file is,
the period, the filters and whether it is DEMO DATA.
PDF: A4, selectable text, Liberation Sans (on the server) or DejaVu Sans, both with Greek.
"""
import io
import os
import re
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import HRFlowable, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import catalog as C
from .common import TZ
from .insights import n

BLUE, DEEP, GREEN, GREY, LIGHT, RED = "069FEC", "1B75BB", "8BC53F", "58595B", "EAEAEA", "C0392B"

# ------------------------------------------------------------------ Excel
# sheet spec: (title el, title en, path to rows in the module answer, [(header el, header en, key | "=formula")])
# In a formula, [key] is replaced by the cell of that column in the same row. Formula columns are also applied to the total row.
X = {
    "a": [("Δείκτες", "Indicators", "kpis", [("Δείκτης", "Indicator", "key"), ("Περίοδος", "Period", "value"), ("Προηγούμενη", "Previous", "prev"), ("Μεταβολή %", "Change %", '=IF([prev]=0,"",([value]-[prev])/[prev])')]),
          ("Πηγές", "Sources", "channels", [("Πηγή", "Source", "label"), ("Επισκέψεις (ή χρήστες, από αρχείο πηγών)", "Sessions (or users, from a sources file)", "value"), ("Μερίδιο", "Share", "=[value]/SUM([value:col])")]),
          ("Σελίδες", "Pages", "top_pages", [("Σελίδα", "Page", "title"), ("Διαδρομή", "Path", "path"), ("Προβολές", "Views", "views"), ("Χρήστες", "Users", "users"), ("Επισκέψεις", "Sessions", "sessions"),
                                             ("Επισκέψεις με αλληλεπίδραση", "Engaged sessions", "engaged_sessions"), ("Ποσοστό αλληλεπίδρασης", "Engagement rate", '=IF([sessions]=0,"",[engaged_sessions]/[sessions])')]),
          ("Ανά ημέρα", "Daily", "series", [("Ημερομηνία", "Date", "date"), ("Επισκέψεις", "Sessions", "sessions"), ("Χρήστες", "Users", "users"), ("Προβολές", "Views", "views"), ("Προβολές ανά επίσκεψη", "Views per session", '=IF([sessions]=0,"",[views]/[sessions])')])],
    "b": [("Επαρχίες", "Districts", "districts", [("Επαρχία", "District", "label"), ("Επισκέψεις", "Sessions", "sessions"), ("Χρήστες", "Users", "users"), ("Με αλληλεπίδραση", "Engaged", "engaged_sessions"),
                                                    ("Μερίδιο", "Share", "=[sessions]/SUM([sessions:col])"), ("Ποσοστό αλληλεπίδρασης", "Engagement rate", '=IF([sessions]=0,"",[engaged_sessions]/[sessions])')]),
          ("Συσκευές", "Devices", "devices", [("Συσκευή", "Device", "label"), ("Επισκέψεις", "Sessions", "sessions"), ("Με αλληλεπίδραση", "Engaged", "engaged_sessions"), ("Ποσοστό αλληλεπίδρασης", "Engagement rate", '=IF([sessions]=0,"",[engaged_sessions]/[sessions])')]),
          ("Σελίδες εισόδου", "Landing pages", "landing", [("Σελίδα", "Page", "title"), ("Είσοδοι", "Entrances", "entrances"), ("Επισκέψεις", "Sessions", "sessions"), ("Έξοδοι", "Exits", "exits"), ("Ποσοστό εξόδου", "Exit rate", '=IF([sessions]=0,"",[exits]/[sessions])')])],
    "c": [("Υπηρεσίες", "Services", "rows", [("Υπηρεσία", "Service", "label"), ("Προβολές", "Views", "views"), ("Χρήστες", "Users", "users"), ("Επισκέψεις", "Sessions", "sessions"), ("Με αλληλεπίδραση", "Engaged", "engaged_sessions"),
                                              ("Εμφανίσεις Google", "Google impressions", "impressions"), ("Κλικ Google", "Google clicks", "clicks"), ("Μέση θέση", "Avg position", "position"),
                                              ("Κλικ επικοινωνίας", "Contact clicks", "contact_clicks"), ("Κλικ ραντεβού", "Appointment clicks", "appointment_clicks"), ("Αιτήματα", "Requests", "requests"),
                                              ("Ποσοστό αλληλεπίδρασης", "Engagement rate", '=IF([sessions]=0,"",[engaged_sessions]/[sessions])'),
                                              ("Επαφές ανά επίσκεψη", "Contacts per session", '=IF([sessions]=0,"",([contact_clicks]+[appointment_clicks])/[sessions])'),
                                              ("Αιτήματα ανά επίσκεψη", "Requests per session", '=IF([sessions]=0,"",[requests]/[sessions])')])],
    "d": [("Διαδρομή", "Funnel", "funnel", [("Στάδιο", "Stage", "key"), ("Πλήθος", "Count", "value"), ("Προηγούμενη περίοδος", "Previous period", "prev"), ("Από το προηγούμενο στάδιο", "From previous stage", '=IF(OR(ROW()=5,[value]="",[value:above]=""),"",[value]/[value:above])')]),
          ("Σελίδες", "Pages", "pages", [("Σελίδα", "Page", "title"), ("Προβολές", "Views", "views"), ("Κλικ ραντεβού", "Appointment clicks", "clicks"), ("Έναρξη φόρμας", "Form started", "starts"), ("Αιτήματα", "Requests", "submits"), ("Κλικ τηλεφώνου", "Phone clicks", "phone"),
                                         ("Κλικ ανά προβολή", "Clicks per view", '=IF([views]=0,"",[clicks]/[views])'), ("Ολοκλήρωση φόρμας", "Form completion", '=IF([starts]=0,"",[submits]/[starts])')])],
    "e": [("Αναζητήσεις", "Queries", "queries", [("Αναζήτηση", "Query", "query"), ("Κλικ", "Clicks", "clicks"), ("Εμφανίσεις", "Impressions", "impressions"), ("Θέση x εμφανίσεις", "Position x impressions", "position_sum"),
                                                  ("CTR", "CTR", '=IF([impressions]=0,"",[clicks]/[impressions])'), ("Μέση θέση", "Avg position", '=IF([impressions]=0,"",[position_sum]/[impressions])')])],
    "f": [("Περιεχόμενο", "Content", "rows", [("Κατηγορία", "Category", "label"), ("Σελίδες", "Pages", "pages"), ("Χρήστες", "Reach", "reach"), ("Προβολές", "Views", "views"), ("Επισκέψεις", "Sessions", "sessions"), ("Με αλληλεπίδραση", "Engaged", "engaged_sessions"),
                                               ("Από κοινωνικά δίκτυα", "From social", "social"), ("Ποσοστό αλληλεπίδρασης", "Engagement rate", '=IF([sessions]=0,"",[engaged_sessions]/[sessions])'),
                                               ("Προβολές ανά σελίδα", "Views per page", '=IF([pages]=0,"",[views]/[pages])'), ("Μερίδιο κοινωνικών δικτύων", "Social share", '=IF([views]=0,"",[social]/[views])')])],
    "g": [("Εκστρατείες", "Campaigns", "campaigns", [("Εκστρατεία", "Campaign", "campaign"), ("Πλατφόρμα", "Platform", "platform"), ("Εμφανίσεις", "Impressions", "impressions"), ("Απήχηση", "Reach", "reach"), ("Κλικ", "Clicks", "clicks"),
                                                      ("Δαπάνη €", "Spend €", "cost"), ("Μετατροπές", "Conversions", "conversions"), ("CTR", "CTR", '=IF([impressions]=0,"",[clicks]/[impressions])'),
                                                      ("Κόστος ανά κλικ €", "Cost per click €", '=IF([clicks]=0,"",[cost]/[clicks])'), ("Κόστος ανά μετατροπή €", "Cost per conversion €", '=IF([conversions]=0,"",[cost]/[conversions])')])],
    "h": [("Σελίδες επί πληρωμή", "Paid-service pages", "pages", [("Σελίδα", "Page", "title"), ("Προβολές", "Views", "views"), ("Χρήστες", "Users", "users"), ("Επισκέψεις", "Sessions", "sessions"), ("Με αλληλεπίδραση", "Engaged", "engaged_sessions"),
                                                                     ("Ποσοστό αλληλεπίδρασης", "Engagement rate", '=IF([sessions]=0,"",[engaged_sessions]/[sessions])')])],
    "i": [("Ευρήματα", "Findings", "issues", [("Σελίδα", "Page", "title"), ("Διαδρομή", "Path", "path"), ("Έλεγχος", "Check", "label"), ("Σοβαρότητα", "Severity", "severity"), ("Περιγραφή", "Detail", "detail"), ("Προβολές", "Views", "views"), ("Βαθμός", "Score", "score")])],
}
PCT = re.compile(r"rate|share|CTR|Ποσοστό|Μερίδιο|Μεταβολή|Change|Ολοκλήρωση|completion|per session|per view|ανά επίσκεψη|ανά προβολή|From previous|Από το προηγούμενο")
NO_TOTAL = {"position", "score", "prev"}


def module_xlsx(key: str, data: dict, lang: str, title: str, filters: dict, user: str) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Σημειώσεις" if lang == "el" else "Notes"
    el = lang == "el"
    notes = [("ePulse", title), ("Περίοδος" if el else "Period", f"{data['period']['start']} – {data['period']['end']}"),
             ("Φίλτρα" if el else "Filters", ", ".join(f"{k}={v}" for k, v in filters.items()) or "—"),
             ("Φίλτρα που δεν εφαρμόστηκαν" if el else "Filters not applied", ", ".join(data.get("ignored") or []) or "—"),
             ("Δεδομένα" if el else "Data", ("ΔΟΚΙΜΑΣΤΙΚΑ ΔΕΔΟΜΕΝΑ (DEMO): δεν είναι μετρήσεις της ιστοσελίδας" if el else "DEMO DATA: not measurements of the website") if data.get("demo") else ("Πραγματικά δεδομένα" if el else "Real data")),
             ("Δημιουργήθηκε" if el else "Created", f"{datetime.now(TZ):%d/%m/%Y %H:%M} · {user}"),
             ("Χρώματα" if el else "Colours", "Μπλε = στοιχεία από την πηγή. Μαύρο = τύπος του Excel." if el else "Blue = figures from the source. Black = Excel formula.")]
    for r, (a, b) in enumerate(notes, 1):
        ws.cell(r, 1, a).font = Font(bold=True, color=DEEP)
        ws.cell(r, 2, b).font = Font(color=RED, bold=True) if data.get("demo") and r == 5 else Font(color=GREY)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 30, 90
    for tel, ten, path, cols in X.get(key, []):
        rows = data.get(path) or []
        sh = wb.create_sheet((tel if el else ten)[:31])
        sh.cell(1, 1, (tel if el else ten) + (" · DEMO" if data.get("demo") else "")).font = Font(bold=True, size=13, color=DEEP)
        sh.cell(2, 1, f"{data['period']['start']} – {data['period']['end']}").font = Font(color=GREY)
        keys = [c[2] for c in cols]
        letter = {k: get_column_letter(i + 1) for i, k in enumerate(keys) if not k.startswith("=")}
        first, last = 5, 4 + len(rows)
        for i, (hel, hen, k) in enumerate(cols, 1):
            c = sh.cell(4, i, hel if el else hen)
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=BLUE), Alignment(wrap_text=True, vertical="center")
            sh.column_dimensions[get_column_letter(i)].width = 44 if k in ("title", "label", "query", "campaign", "detail", "path") else 16

        def formula(tpl: str, r: int) -> str:
            tpl = re.sub(r"\[(\w+):col\]", lambda m: f"${letter[m.group(1)]}${first}:${letter[m.group(1)]}${max(last, first)}", tpl)
            tpl = re.sub(r"\[(\w+):above\]", lambda m: f"{letter[m.group(1)]}{r - 1}", tpl)
            return re.sub(r"\[(\w+)\]", lambda m: f"{letter[m.group(1)]}{r}", tpl)
        for ri, row in enumerate(rows, first):
            for ci, (hel, hen, k) in enumerate(cols, 1):
                if k.startswith("="):
                    c = sh.cell(ri, ci, formula(k, ri))
                    c.number_format = "0.0%" if PCT.search(hen) else "#,##0.00"
                else:
                    v = row.get(k)
                    if k == "key" and key in ("a", "d"):
                        v = KPI_LABELS.get(v, (v, v))[0 if el else 1]
                    c = sh.cell(ri, ci, v)
                    if isinstance(v, (int, float)):
                        c.font, c.number_format = Font(color="0000FF"), ("#,##0" if isinstance(v, int) else "#,##0.00")
                if ri % 2 == 0:
                    c.fill = PatternFill("solid", fgColor="F5F7F9")
        if rows and key not in ("i",) and path not in ("kpis", "funnel"):
            tr = last + 1
            sh.cell(tr, 1, "Σύνολο" if el else "Total").font = Font(bold=True)
            for ci, (hel, hen, k) in enumerate(cols, 1):
                if k.startswith("="):
                    if ":col" in k or ":above" in k:
                        continue
                    c = sh.cell(tr, ci, formula(k, tr))
                    c.number_format = "0.0%" if PCT.search(hen) else "#,##0.00"
                elif ci > 1 and k not in NO_TOTAL and any(isinstance(r.get(k), (int, float)) for r in rows):
                    c = sh.cell(tr, ci, f"=SUM({get_column_letter(ci)}{first}:{get_column_letter(ci)}{last})")
                    c.number_format = "#,##0.00" if k == "cost" else "#,##0"
                else:
                    continue
                c.font = Font(bold=True)
        sh.freeze_panes = "B5"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


KPI_LABELS = {
    "users": ("Χρήστες", "Users"), "new_users": ("Νέοι χρήστες", "New users"), "returning_users": ("Χρήστες που επέστρεψαν", "Returning users"),
    "sessions": ("Επισκέψεις", "Sessions"), "views": ("Προβολές σελίδων", "Page views"), "avg_engagement": ("Μέσος χρόνος αλληλεπίδρασης (δευτ.)", "Average engagement time (sec)"),
    "engagement_rate": ("Ποσοστό αλληλεπίδρασης %", "Engagement rate %"), "appointment_interactions": ("Ενέργειες για ραντεβού", "Appointment interactions"),
    "appointment_requests": ("Αιτήματα ραντεβού", "Appointment requests"), "contact_interactions": ("Ενέργειες επικοινωνίας", "Contact interactions"),
    "conversion_rate": ("Αιτήματα ανά 100 επισκέψεις", "Requests per 100 sessions"),
    "search": ("Αναζήτηση ιατρού, νοσοκομείου, κέντρου υγείας", "Doctor, hospital, health-centre search"), "intent": ("Κλικ για ραντεβού", "Appointment click"),
    "start": ("Έναρξη φόρμας", "Form started"), "submit": ("Αίτημα που στάλθηκε", "Request sent"), "complete": ("Ραντεβού που έκλεισε", "Appointment booked"),
    "clicks": ("Κλικ από Google", "Clicks from Google"), "impressions": ("Εμφανίσεις στο Google", "Impressions on Google"), "ctr": ("CTR %", "CTR %"), "position": ("Μέση θέση", "Average position"),
}

# ------------------------------------------------------------------ PDF
_FONT = None


def _font() -> str:
    global _FONT
    if _FONT:
        return _FONT
    for name, reg, bold in (("Liberation", "LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf"), ("DejaVu", "DejaVuSans.ttf", "DejaVuSans-Bold.ttf")):
        for d in ("/usr/share/fonts/truetype/liberation", "/usr/share/fonts/truetype/liberation2", "/usr/share/fonts/liberation-sans", "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu"):
            if os.path.exists(os.path.join(d, reg)):
                pdfmetrics.registerFont(TTFont(name, os.path.join(d, reg)))
                pdfmetrics.registerFont(TTFont(name + "-Bold", os.path.join(d, bold)))
                _FONT = name
                return name
    _FONT = "Helvetica"  # no Greek: the install script checks that Liberation fonts are present
    return _FONT


def _val(e: dict, lang: str) -> str:
    v, u = e["value"], e["unit"]
    if v is None:
        return "δεν μετριέται" if lang == "el" else "not measured"
    if not isinstance(v, (int, float)):
        return str(v)
    d = 0 if isinstance(v, int) or u == "" and float(v).is_integer() else (2 if u == "€" else 1)
    return n(v, lang, d) + {"%": "%", "€": " €", "pp": (" π.μ." if lang == "el" else " pp"), "s": (" δευτ." if lang == "el" else " s")}.get(u, "")


SEC = {"findings": ("Κύρια ευρήματα", "Major findings"), "opportunities": ("Ευκαιρίες βελτίωσης", "Opportunities for improvement"), "risks": ("Κίνδυνοι", "Risks"),
       "utilisation": ("Αξιοποίηση υπηρεσιών", "Service utilisation"), "revenue": ("Έσοδα, όπου έχει εφαρμογή", "Revenue, where applicable"),
       "marketing": ("Προτεραιότητες μάρκετινγκ", "Marketing priorities"), "website": ("Βελτιώσεις ιστοσελίδας", "Website improvements"), "content": ("Στρατηγική περιεχομένου", "Content strategy")}
WORD = {"high": ("Υψηλή", "High"), "medium": ("Μεσαία", "Medium"), "low": ("Χαμηλή", "Low"), "data": ("Από δεδομένα", "From data"), "hypothesis": ("Υπόθεση προς έλεγχο", "Hypothesis to check")}
MISSING = {
    "gsc": ("Google Search Console", "Google Search Console"), "booking_system": ("Σύστημα ραντεβού (ραντεβού που έκλεισαν)", "Booking system (appointments booked)"),
    "finance": ("Οικονομικά στοιχεία (έσοδα από μη δικαιούχους)", "Financial data (non-beneficiary income)"), "revenue": ("Έσοδα ανά εκστρατεία", "Revenue per campaign"),
    "competitors": ("Ορατότητα άλλων παρόχων στο Google (χρειάζεται εργαλείο επί πληρωμή)", "Other providers' visibility on Google (needs a paid tool)"),
    "keyword_volume": ("Συνολική ζήτηση ανά αναζήτηση (χρειάζεται εργαλείο επί πληρωμή)", "Total demand per search term (needs a paid tool)"),
    "events": ("Συμβάντα της ιστοσελίδας: ραντεβού, τηλέφωνα, φόρμες (χρειάζεται σύνδεση με το Google Analytics)", "Website events: appointments, phone calls, forms (needs the Google Analytics connection)"),
    "gads": ("Google Ads", "Google Ads"), "meta": ("Meta Ads", "Meta Ads"), "crawl": ("Έλεγχος ιστοσελίδας", "Website check"),
}


def bi_report_pdf(payload: dict, narrative: dict, lang: str, kind: str, user: str) -> bytes:
    f, el, i = _font(), lang == "el", 0 if lang == "el" else 1
    S = lambda name, **kw: ParagraphStyle(name, fontName=f, textColor=colors.HexColor("#" + GREY), **kw)  # noqa: E731
    body, small = S("b", fontSize=9.5, leading=13.5), S("s", fontSize=8, leading=10.5)
    h1 = ParagraphStyle("h1", fontName=f + "-Bold" if f != "Helvetica" else "Helvetica-Bold", fontSize=14, leading=18, textColor=colors.HexColor("#" + DEEP), spaceBefore=10, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=h1, fontSize=10.5, leading=14, spaceBefore=6, spaceAfter=2, textColor=colors.HexColor("#" + GREY))
    bold = f + "-Bold" if f != "Helvetica" else "Helvetica-Bold"
    m, per = payload["modules"], payload["period"]
    fd = lambda s: f"{s[8:10]}/{s[5:7]}/{s[0:4]}"  # noqa: E731
    title = "Μηνιαία Έκθεση Ψηφιακής Επιχειρηματικής Ευφυΐας ΟΚΥπΥ" if el else "SHSO Monthly Digital Business Intelligence Report"
    if kind == "quarterly":
        title = "Τριμηνιαία Έκθεση Ψηφιακής Επιχειρηματικής Ευφυΐας ΟΚΥπΥ" if el else "SHSO Quarterly Digital Business Intelligence Report"
    if kind == "weekly":
        title = "Εβδομαδιαία Έκθεση Ψηφιακής Επιχειρηματικής Ευφυΐας ΟΚΥπΥ" if el else "SHSO Weekly Digital Business Intelligence Report"
    demo = payload["demo"]

    def page(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(colors.HexColor("#" + BLUE))
        canvas.rect(0, 0, A4[0], 5 * mm, stroke=0, fill=1)
        canvas.setFont(f, 7.5)
        canvas.setFillColor(colors.HexColor("#" + GREY))
        canvas.drawString(18 * mm, 9 * mm, f"ePulse · {'ΟΚΥπΥ' if el else 'SHSO'} · {fd(per['start'])} – {fd(per['end'])}")
        canvas.drawRightString(A4[0] - 18 * mm, 9 * mm, str(doc.page))
        if demo:
            canvas.setFont(bold, 8)
            canvas.setFillColor(colors.HexColor("#" + RED))
            canvas.drawCentredString(A4[0] / 2, A4[1] - 10 * mm, "ΔΟΚΙΜΑΣΤΙΚΑ ΔΕΔΟΜΕΝΑ (DEMO): δεν είναι μετρήσεις της ιστοσελίδας" if el else "DEMO DATA: not measurements of the website")
        canvas.restoreState()

    def table(head, rows, widths=None):
        data = [[Paragraph(f"<font name='{bold}' color='white'>{h}</font>", small) for h in head]] + [[Paragraph(str(c), small) for c in r] for r in rows]
        t = Table(data, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#" + BLUE)), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F7F9")]),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), .25, colors.HexColor("#" + LIGHT)), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        return t

    def items(sec, limit=5):
        out = []
        for it in payload["sections"][sec][:limit]:
            ev = " · ".join(f"{e['label'][lang]}: <b>{_val(e, lang)}</b>" for e in it["evidence"]).replace("<b>", f"<font name='{bold}'>").replace("</b>", "</font>")
            meta = (f"{'Προτεραιότητα' if el else 'Priority'}: {WORD[it['priority']][i]} · {'Δυσκολία' if el else 'Difficulty'}: {WORD[it['difficulty']][i]} · "
                    f"{it['timeframe'][lang]} · {WORD[it['basis']][i]} · KPI: {it['kpi'][lang]}")
            out.append(KeepTogether([Paragraph(f"<font name='{bold}'>{it['title'][lang]}</font>", body), Paragraph(ev, small),
                                     Paragraph(f"{it['why'][lang]} {it['impact'][lang]}", small), Paragraph(f"<font color='#{DEEP}'>{meta}</font>", small), Spacer(1, 5)]))
        if not out:
            out.append(Paragraph("Τα δεδομένα της περιόδου δεν στηρίζουν κάποιο εύρημα εδώ." if el else "The period's data supports no item here.", small))
        return out

    def imp(key):
        t = narrative["implications"].get(key)
        return [Paragraph(t, body), Spacer(1, 4)] if t else []

    story = [Spacer(1, 6), Paragraph(f"<font name='{bold}' size='18' color='#{DEEP}'>{title}</font>", S("t", fontSize=18, leading=23)),
             Paragraph(f"{fd(per['start'])} – {fd(per['end'])} · {'σύγκριση με' if el else 'compared with'} {fd(per['prev']['start'])} – {fd(per['prev']['end'])}", body),
             HRFlowable(width="100%", color=colors.HexColor("#" + BLUE), thickness=1.2, spaceBefore=4, spaceAfter=8)]
    num = [0]

    def H(el_t, en_t):
        num[0] += 1
        return Paragraph(f"{num[0]}. {el_t if el else en_t}", h1)
    story += [H("Σύνοψη για τη Διοίκηση", "Executive summary"), Paragraph(narrative["summary"], body), Spacer(1, 4),
              Paragraph(("Το κείμενο της σύνοψης γράφτηκε από τον ψηφιακό βοηθό και ελέγχθηκε αυτόματα ώστε κάθε αριθμός να υπάρχει στα στοιχεία." if narrative["engine"] == "claude" else
                         "Το κείμενο παράγεται με σταθερούς κανόνες από τα στοιχεία της περιόδου.") if el else
                        ("The summary text was written by the assistant and checked automatically so that every number exists in the figures." if narrative["engine"] == "claude" else
                         "The text is produced by fixed rules from the period's figures."), small)]
    story += [H("Επισκόπηση επιδόσεων", "Performance overview")] + imp("performance")
    story.append(table(["Δείκτης" if el else "Indicator", "Περίοδος" if el else "Period", "Προηγούμενη" if el else "Previous", "Μεταβολή" if el else "Change", "Σε σχέση με πέρσι" if el else "On last year"],
                       [[KPI_LABELS[c["key"]][i], n(c["value"], lang, 0 if isinstance(c["value"], int) else 1), n(c["prev"], lang, 0 if isinstance(c["prev"], int) else 1),
                         (n(c["delta"], lang, 1) + "%") if c["delta"] is not None else "—", (n(c["yoy"], lang, 1) + "%") if c["yoy"] is not None else "—"] for c in m["a"]["kpis"]], [70 * mm, 28 * mm, 28 * mm, 24 * mm, 24 * mm]))
    story += [Spacer(1, 6)] + items("findings")
    story += [H("Το κοινό", "Audience insights")] + imp("audience")
    story.append(table(["Επαρχία" if el else "District", "Επισκέψεις" if el else "Sessions", "Μερίδιο" if el else "Share", "Ποσοστό αλληλεπίδρασης" if el else "Engagement rate"],
                       [[C.label(C.DISTRICTS, d["district"], lang) or "—", n(d["sessions"], lang), n(d["share"], lang, 1) + "%", n(d["engagement_rate"], lang, 1) + "%"] for d in m["b"]["districts"]]))
    story.append(Paragraph("Η επαρχία προκύπτει από τη διεύθυνση IP και είναι ενδεικτική." if el else "The district comes from the IP address and is indicative.", small))
    story += [H("Επιδόσεις υπηρεσιών υγείας", "Healthcare service performance")] + imp("services")
    story.append(table(["Υπηρεσία" if el else "Service", "Προβολές" if el else "Views", "Μεταβολή" if el else "Change", "Μέση θέση Google" if el else "Avg Google position", "Επαφές ανά 100 επισκέψεις" if el else "Contacts per 100 sessions"],
                       [[C.label(C.CATEGORIES, r["key"], lang), n(r["views"], lang), (n(r["trend"], lang, 1) + "%") if r["trend"] is not None else "—", n(r["position"], lang, 1), n(r["interaction_rate"], lang, 1)] for r in m["c"]["rows"][:12]]))
    story += [Spacer(1, 6)] + items("utilisation")
    story += [H("Ραντεβού και μετατροπές", "Appointment and conversion performance")] + imp("appointments")
    story.append(table(["Στάδιο" if el else "Stage", "Πλήθος" if el else "Count", "Από το προηγούμενο στάδιο" if el else "From previous stage"],
                       [[KPI_LABELS[s["key"]][i], n(s["value"], lang) if s["measured"] else ("δεν μετριέται" if el else "not measured"), (n(s["rate_from_previous"], lang, 1) + "%") if s["rate_from_previous"] is not None else "—"] for s in m["d"]["funnel"]]))
    story.append(Paragraph("Το κλικ στο κουμπί και το αίτημα δεν είναι ραντεβού που έγινε." if el else "A button click and a request are not a completed appointment.", small))
    story += [H("Αναζήτηση στο Google και ορατότητα", "SEO and visibility")] + imp("seo")
    if m["e"].get("kpis"):
        story.append(table(["Δείκτης" if el else "Indicator", "Περίοδος" if el else "Period", "Προηγούμενη" if el else "Previous"],
                           [[KPI_LABELS[c["key"]][i], n(c["value"], lang, 0 if isinstance(c["value"], int) else 1), n(c["prev"], lang, 0 if isinstance(c["prev"], int) else 1)] for c in m["e"]["kpis"]]))
        story.append(Spacer(1, 4))
        story.append(table(["Αναζήτηση" if el else "Query", "Κλικ" if el else "Clicks", "Εμφανίσεις" if el else "Impressions", "CTR", "Θέση" if el else "Position"],
                           [[r["query"], n(r["clicks"], lang), n(r["impressions"], lang), n(r["ctr"], lang, 1) + "%", n(r["position"], lang, 1)] for r in m["e"]["queries"][:10]]))
    else:
        story.append(Paragraph("Το Google Search Console δεν έχει συνδεθεί." if el else "Google Search Console is not connected.", body))
    story += [Spacer(1, 6)] + items("opportunities")
    story += [H("Αποτελεσματικότητα μάρκετινγκ", "Marketing effectiveness")] + imp("marketing")
    if m["g"].get("campaigns"):
        story.append(table(["Εκστρατεία" if el else "Campaign", "Πλατφόρμα" if el else "Platform", "Δαπάνη €" if el else "Spend €", "Κλικ" if el else "Clicks", "CTR", "Κόστος ανά κλικ €" if el else "Cost per click €", "Κόστος ανά μετατροπή €" if el else "Cost per conversion €"],
                           [[c["campaign"], c["platform"].capitalize(), n(c["cost"], lang, 2), n(c["clicks"], lang), n(c["ctr"], lang, 2) + "%", n(c["cpc"], lang, 2), n(c["cost_per_conversion"], lang, 2)] for c in m["g"]["campaigns"][:10]]))
    else:
        story.append(Paragraph("Δεν έχουν συνδεθεί λογαριασμοί διαφήμισης." if el else "No advertising accounts are connected.", body))
    story += [Spacer(1, 6)] + items("marketing")
    story += [H("Ευκαιρίες εσόδων", "Revenue opportunities")] + imp("revenue")
    story.append(Paragraph("Πραγματικά έσοδα: δεν υπάρχουν στοιχεία. Όσα ακολουθούν είναι ενδείξεις ενδιαφέροντος, όχι έσοδα." if el else "Actual revenue: no data. What follows shows interest, not income.", body))
    story += items("revenue")
    story += [H("Βελτιώσεις ιστοσελίδας", "Website improvement opportunities")] + imp("website") + items("website") + items("risks")
    story += [H("Στρατηγικές συστάσεις", "Strategic recommendations")] + items("content")
    story += [H("Σχέδιο ενεργειών κατά προτεραιότητα", "Prioritised action plan")]
    story.append(table(["#", "Ενέργεια" if el else "Action", "Προτεραιότητα" if el else "Priority", "Δυσκολία" if el else "Difficulty", "Πότε" if el else "When", "KPI"],
                       [[j, it["title"][lang], WORD[it["priority"]][i], WORD[it["difficulty"]][i], it["timeframe"][lang], it["kpi"][lang]] for j, it in enumerate(payload["plan"], 1)],
                       [8 * mm, 62 * mm, 22 * mm, 20 * mm, 26 * mm, 36 * mm]))
    if payload["missing"]:
        story += [Spacer(1, 8), Paragraph("Πηγές που λείπουν" if el else "Missing data sources", h2),
                  Paragraph("; ".join(MISSING.get(x, (x, x))[i] for x in payload["missing"]) + ".", small)]
    if narrative["rejected"]:
        story.append(Paragraph(("Κείμενα του βοηθού που απορρίφθηκαν από τον έλεγχο αριθμών: " if el else "Assistant text rejected by the number check: ") + "; ".join(narrative["rejected"]), small))
    story.append(Paragraph(f"{'Δημιουργήθηκε' if el else 'Created'} {datetime.now(TZ):%d/%m/%Y %H:%M} · {user}", small))
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm, title=title, author="ePulse").build(story, onFirstPage=page, onLaterPages=page)
    return out.getvalue()
