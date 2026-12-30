"""Builds the ePulse manual (Greek part, then English part), for users and the administrator.

    python docs/build_manual.py docs/brand_assets docs/shots_manual backend/app/static/docs/ePulse_Manual_v1.1.docx
    soffice --headless --convert-to pdf --outdir backend/app/static/docs backend/app/static/docs/ePulse_Manual_v1.1.docx

The output folder is the one the application serves under «Εγχειρίδια». The rights table is read from
backend/app/catalog.py, the table the application enforces. Screenshots come from docs/screenshots_manual.js.
Document helpers follow eSocial's manual builder so the two manuals look alike.
"""
import os
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

BRAND, SHOTS, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BRAND)
sys.path.insert(0, os.path.join(HERE, "..", "backend"))
from word_brand import BLUE_DEEP, TEXT, _bottom_border, apply_brand  # noqa: E402

from app import catalog  # noqa: E402

VERSION, DATE = "1.1", "30/12/2026"

doc = Document()
apply_brand(doc, base_size=10)
for sn in ("Normal", "Heading 1", "Heading 2", "Heading 3"):
    st = doc.styles[sn]
    st.font.name = "Arial"  # Lato has no Greek letters
    rpr = st.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(a), "Arial")
for s in doc.sections:
    s.left_margin = s.right_margin = Cm(2.2)
    s.top_margin, s.bottom_margin = Cm(2.0), Cm(1.8)
sec = doc.sections[0]
sec.header.paragraphs[0].add_run().add_picture(os.path.join(BRAND, "logo", "okypy_logo_full.png"), width=Inches(1.0))
fp = sec.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
r = fp.add_run(f"ΟΚΥπΥ / SHSO   ePulse: εγχειρίδιο / manual v{VERSION}   ")
r.font.size, r.font.color.rgb = Pt(8), TEXT
rr = fp.add_run()
rr.font.size = Pt(8)
for t in ("begin", "instr", "end"):
    el = OxmlElement("w:instrText" if t == "instr" else "w:fldChar")
    if t == "instr":
        el.set(qn("xml:space"), "preserve")
        el.text = "PAGE"
    else:
        el.set(qn("w:fldCharType"), t)
    rr._r.append(el)


CUR = {"code": "el-GR"}


def run(p, text, bold=False, size=None, color=None, italic=False):
    r = p.add_run(text)
    r.bold, r.italic = bold, italic
    if size:
        r.font.size = Pt(size)
    if color:
        r.font.color.rgb = color
    lg = OxmlElement("w:lang")
    lg.set(qn("w:val"), CUR["code"])
    r._r.get_or_add_rPr().append(lg)
    return r


def H1(t): run(doc.add_heading(level=1), t)
def H2(t): run(doc.add_heading(level=2), t)


def P(t):
    p = doc.add_paragraph()
    run(p, t)
    p.paragraph_format.space_after = Pt(5)


def STEPS(items):
    for i, t in enumerate(items, 1):  # numbering restarts for every list
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.left_indent, pf.first_line_indent, pf.space_after = Cm(0.9), Cm(-0.6), Pt(2)
        run(p, f"{i}.\t", bold=True, color=BLUE_DEEP)
        run(p, t)
        pf.tab_stops.add_tab_stop(Cm(0.9))


def BL(items):
    for t in items:
        p = doc.add_paragraph(style="List Bullet")
        run(p, t)
        p.paragraph_format.space_after = Pt(2)


def shade(cell, fill):
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(sh)


def NOTE(t):
    tb = doc.add_table(rows=1, cols=1)
    c = tb.rows[0].cells[0]
    c.text = ""
    run(c.paragraphs[0], t, size=9)
    shade(c, "E8F3FB")
    doc.add_paragraph().paragraph_format.space_after = Pt(1)


def SHOT(name, caption, width=16.0):
    path = os.path.join(SHOTS, CUR["code"][:2], name)
    if not os.path.exists(path):
        raise SystemExit(f"missing screenshot {name}: run docs/screenshots_manual.js first")
    doc.add_picture(path, width=Cm(width))
    pic = doc.paragraphs[-1]
    pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for dp in pic._p.iter(qn("wp:docPr")):  # alternative text for screen readers
        dp.set("descr", caption)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run(p, caption, size=8, color=TEXT, italic=True)


def SHOT_ROW(names, caption, width=5.3):
    """Several narrow pictures side by side (the phone screens), with one caption."""
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for i, name in enumerate(names):
        path = os.path.join(SHOTS, CUR["code"][:2], name)
        if not os.path.exists(path):
            raise SystemExit(f"missing screenshot {name}: run docs/screenshots_manual.js first")
        if i:
            p.add_run("  ")
        p.add_run().add_picture(path, width=Cm(width))
    for dp in p._p.iter(qn("wp:docPr")):
        dp.set("descr", caption)
    c = doc.add_paragraph(); c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run(c, caption, size=8, color=TEXT, italic=True)


def T(headers, rows, widths, size=9, center_from=99):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style, t.alignment, t.autofit = "Table Grid", WD_TABLE_ALIGNMENT.CENTER, False
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        c.text = ""
        run(c.paragraphs[0], h, bold=True, size=size, color=RGBColor(255, 255, 255))
        shade(c, "1B75BB")  # white on the darker brand blue passes contrast; the light blue does not
    hdr = OxmlElement("w:tblHeader")
    hdr.set(qn("w:val"), "true")
    t.rows[0]._tr.get_or_add_trPr().append(hdr)
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        if isinstance(row, tuple) and row[0] == "__g":
            m = cells[0].merge(cells[-1])
            m.text = ""
            run(m.paragraphs[0], row[1], bold=True, size=size, color=BLUE_DEEP)
            shade(m, "E8F3FB")
            continue
        for i, v in enumerate(row):
            cells[i].text = ""
            run(cells[i].paragraphs[0], str(v), size=size)
            if i >= center_from:
                cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            if ri % 2 == 1:
                shade(cells[i], "F3F4F5")
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)



ROLE_KEYS = ["admin", "analyst", "management"]
PERM_LABELS = [  # (permission in catalog.PERMS, Greek, English)
    ("view", "Βλέπει όλες τις οθόνες ανάλυσης, τα ευρήματα και τις αναφορές", "See every analysis screen, the findings and the reports"),
    ("export", "Κατεβάζει σε Excel και σε PDF", "Download as Excel and PDF"),
    ("report", "Δημιουργεί και διαγράφει αναφορές", "Create and delete reports"),
    ("annotate", "Γράφει σημειώσεις στο γράφημα, ορίζει στόχους, αλλάζει κατηγορία σελίδας", "Write notes on the chart, set targets, change a page's category"),
    ("sync", "Ξεκινά λήψη από μια πηγή και ανεβάζει αρχείο CSV", "Start a run from a source and upload a CSV file"),
    ("sources", "Αλλάζει ρυθμίσεις σύνδεσης και κλειδιά· σβήνει ή δημιουργεί δοκιμαστικά δεδομένα", "Change connection settings and keys; delete or create demo data"),
    ("users", "Προσθέτει χρήστες, αλλάζει ρόλους, δίνει νέο προσωρινό κωδικό", "Add users, change roles, issue a new temporary password"),
    ("audit", "Βλέπει το ημερολόγιο ελέγχου", "See the audit log"),
]


def rights_table(lg):
    i = 0 if lg == "el" else 1
    rows = [[p[1 + i]] + ["✓" if r in catalog.PERMS[p[0]] else "—" for r in ROLE_KEYS] for p in PERM_LABELS]
    T([("Ενέργεια" if lg == "el" else "Action")] + [catalog.ROLES[r][i] for r in ROLE_KEYS], rows, [8.7, 2.6, 2.6, 2.6], size=8, center_from=1)


def cover(part, title, sub):
    doc.add_picture(os.path.join(SHOTS, "epulse_logo.png"), width=Cm(6.5))
    for dp in doc.paragraphs[-1]._p.iter(qn("wp:docPr")):
        dp.set("descr", "ePulse")
    run(doc.add_paragraph(), part, size=9, color=TEXT)
    run(doc.add_paragraph(), title, bold=True, size=20, color=BLUE_DEEP)
    run(doc.add_paragraph(), sub, size=11)
    _bottom_border(doc.add_paragraph())


# ======================================================================= GREEK
def greek():
    CUR["code"] = "el-GR"
    cover(f"Έκδοση {VERSION} · {DATE} · Μέρος Α: Ελληνικά (το αγγλικό μέρος ακολουθεί)", "ePulse: οδηγός χρήστη και διαχειριστή",
          "Ανάλυση της ιστοσελίδας www.shso.org.cy για το Μάρκετινγκ και τη Διοίκηση του ΟΚΥπΥ")
    P("Το ePulse δείχνει τι κάνουν οι επισκέπτες στην ιστοσελίδα του Οργανισμού Κρατικών Υπηρεσιών Υγείας (ΟΚΥπΥ) και τι σημαίνει αυτό για τις υπηρεσίες μας. Διαβάζει συγκεντρωτικά στοιχεία από το Google Analytics 4, το Search Console, το Google Ads και το Meta Ads, και ελέγχει την ίδια την ιστοσελίδα. Δεν αλλάζει τίποτα σε αυτά τα συστήματα.")
    NOTE("Μέχρι να συνδεθούν οι πηγές, το ePulse δείχνει δοκιμαστικά δεδομένα. Φέρουν πάντα την ένδειξη DEMO: στην κορυφή κάθε οθόνης, σε κάθε αρχείο Excel και σε κάθε σελίδα PDF. Οι εικόνες αυτού του οδηγού είναι με δοκιμαστικά δεδομένα. Μην τα χρησιμοποιήσετε σε απόφαση ή σε παρουσίαση.")

    H1("1. Είσοδος")
    STEPS(["Ανοίξτε τη διεύθυνση του ePulse που σας έδωσε ο διαχειριστής. Λειτουργεί μόνο μέσα στο δίκτυο του ΟΚΥπΥ ή με VPN.",
           "Γράψτε το όνομα χρήστη και τον προσωρινό κωδικό.",
           "Ορίστε δικό σας κωδικό, με 8 χαρακτήρες ή περισσότερους. Μέχρι να το κάνετε δεν ανοίγει καμία οθόνη.",
           "Για αγγλικά πατήστε «English» κάτω αριστερά. Η επιλογή μένει και στην επόμενη είσοδο."])
    P("Το μάτι δίπλα στον κωδικό τον εμφανίζει, για να ελέγξετε τι γράψατε. Με δεύτερο πάτημα τον κρύβει ξανά. Το ePulse ανοίγει και από κινητό: δείτε την ενότητα 12.")
    SHOT("login.png", "Εικόνα 1. Η οθόνη εισόδου", 13.5)
    P("Μετά από πέντε λάθος κωδικούς ο λογαριασμός κλειδώνει για 15 λεπτά. Αν ξεχάσετε τον κωδικό, ο διαχειριστής σάς δίνει νέο προσωρινό. Η σύνδεση λήγει μετά από οκτώ ώρες.")

    H1("2. Η οθόνη με μια ματιά")
    P("Αριστερά είναι το μενού. Οι δέκα οθόνες ανάλυσης είναι χωρισμένες σε τέσσερις ομάδες: «Επισκόπηση», «Κοινό και προβολή», «Υπηρεσίες και ραντεβού», «Περιεχόμενο και εμπειρία». Από κάτω είναι τα εργαλεία: «Αναφορές», «Εγχειρίδια» και «Ρυθμίσεις». Οι «Ρυθμίσεις» έχουν τρεις καρτέλες: «Πηγές δεδομένων», «Διαχείριση» και «Εκδόσεις». Ο ρόλος «Διοίκηση» βλέπει πρώτα την «Επισκόπηση» και ανοίγει τις υπόλοιπες οθόνες από το «Όλες οι οθόνες ανάλυσης». Πάνω από κάθε οθόνη ανάλυσης υπάρχει η γραμμή με την περίοδο, τη σύγκριση και το κουμπί «Φίλτρα». Ό,τι διαλέξετε εκεί ισχύει σε όλες τις οθόνες, μέχρι να το αλλάξετε.")
    SHOT("a.png", "Εικόνα 2. Συνοπτική εικόνα, με την περίοδο και τα φίλτρα στην κορυφή")
    H2("Περίοδος και σύγκριση")
    P("Διαλέξτε έτοιμη περίοδο (π.χ. «Τελευταίος πλήρης μήνας») ή διαλέξτε «Άλλη περίοδος» και δώστε δικές σας ημερομηνίες στο παράθυρο «Φίλτρα». Δίπλα διαλέγετε με τι συγκρίνονται οι αριθμοί: με την προηγούμενη περίοδο, με την ίδια περίοδο πέρσι, ή με τίποτα. Κάτω από κάθε δείκτη, το βελάκι και το ποσοστό δείχνουν τη μεταβολή και δίπλα γράφει με τι συγκρίνεται. Η γραμμή «Από πέρσι» δείχνει πάντα τη μεταβολή σε σχέση με την ίδια περίοδο πέρσι. Τα υπόλοιπα φίλτρα ανοίγουν με το κουμπί «Φίλτρα» και κλείνουν με το «Έτοιμο».")
    H2("Φίλτρα")
    P("Τα φίλτρα είναι οκτώ: κατηγορία υπηρεσίας, νοσοκομείο, κέντρο υγείας, επαρχία, γλώσσα, συσκευή, πηγή επισκέψεων και εκστρατεία. Όποιο είναι ενεργό χρωματίζεται. Το «Καθαρισμός φίλτρων» τα σβήνει όλα.")
    H2("Τρεις ενδείξεις που αξίζει να ξέρετε")
    T(["Ένδειξη", "Τι σημαίνει"], [
        ["DEMO / Δοκιμαστικά δεδομένα", "Οι αριθμοί δεν είναι μετρήσεις της ιστοσελίδας. Σβήνονται μόνοι τους, πίνακα προς πίνακα, μόλις έρθουν πραγματικά στοιχεία."],
        ["Δεν μετριέται", "Καμία συνδεδεμένη πηγή δεν δίνει αυτό το στοιχείο. Το ePulse δεν βάζει μηδέν και δεν κάνει εκτίμηση. Σήμερα ισχύει για τα ραντεβού που έκλεισαν και για τα έσοδα."],
        ["Φίλτρα που δεν εφαρμόζονται σε όλους τους πίνακες εδώ", "Κάποιος πίνακας της οθόνης δεν μπορεί να χωριστεί με το φίλτρο που διαλέξατε. Π.χ. το Google δεν δίνει όρους αναζήτησης ανά επαρχία. Ο πίνακας αυτός δείχνει το σύνολο."]], [5.5, 11.0])

    H1("3. Οι οθόνες ανάλυσης")
    T(["Οθόνη", "Σε τι απαντά", "Τι να προσέξετε"], [
        ["A. Συνοπτική εικόνα", "Πώς πήγε η περίοδος: χρήστες, επισκέψεις, προβολές, αλληλεπίδραση, αιτήματα.", "Η πράσινη κουκκίδα στο γράφημα είναι σημείωση της ομάδας. Η μπάρα κάτω από έναν δείκτη είναι η πορεία προς τον μηνιαίο στόχο."],
        ["B. Κοινό", "Ποιοι έρχονται: επαρχία, χώρα, γλώσσα, συσκευή, ημέρα και ώρα.", "Δεν υπάρχει ηλικία ή φύλο, και δεν βγαίνει συμπέρασμα για την υγεία κανενός."],
        ["C. Υπηρεσίες υγείας", "Ενδιαφέρον και ενέργειες ανά υπηρεσία, νοσοκομείο, κέντρο υγείας ή επαρχία.", "Δύο λίστες δείχνουν πού υπάρχει ενδιαφέρον χωρίς ενέργειες και πού υπάρχει ζήτηση στο Google με χαμηλή θέση."],
        ["D. Ραντεβού και επικοινωνία", "Τη διαδρομή από την αναζήτηση ιατρού ως το αίτημα, και πού χάνονται οι επισκέπτες.", "Αίτημα δεν σημαίνει ραντεβού που έγινε. Το τελευταίο στάδιο το γνωρίζει μόνο το σύστημα ραντεβού."],
        ["E. Αναζήτηση Google", "Με ποιες λέξεις μάς βρίσκουν, σε ποια θέση, και πόσοι πατούν.", "«Ένα βήμα πριν την πρώτη σελίδα»: σελίδες που με λίγη δουλειά ανεβαίνουν."],
        ["F. Περιεχόμενο", "Τι διαβάζεται, ανά είδος περιεχομένου.", "Τα «Θέματα που ζητά ο κόσμος» είναι ιδέες για νέο περιεχόμενο."],
        ["G. Διαφήμιση", "Δαπάνη, κλικ και κόστος ανά αποτέλεσμα σε Google Ads και Meta.", "Ο «Προϋπολογισμός μήνα» θέλει να έχει οριστεί ποσό στη Διαχείριση."],
        ["H. Έσοδα και ευκαιρίες", "Ενδιαφέρον για υπηρεσίες επί πληρωμή και επισκέπτες από το εξωτερικό.", "Επισκέψεις δεν είναι έσοδα. Ποσό εμφανίζεται μόνο όταν δοθούν στοιχεία από τις Οικονομικές Υπηρεσίες."],
        ["I. Εμπειρία χρήστη", "Τι δυσκολεύει τον επισκέπτη, με τις δέκα πρώτες διορθώσεις.", "Ο έλεγχος είναι αυτόματος και βασικός. Δεν αντικαθιστά έλεγχο προσβασιμότητας από ειδικό."]], [3.6, 6.2, 6.7], size=8)
    SHOT("d.png", "Εικόνα 3. Ραντεβού και επικοινωνία: η διαδρομή ως το αίτημα")
    P("Στους πίνακες με σελίδες, το βελάκι δίπλα στη διεύθυνση ανοίγει τη σελίδα της ιστοσελίδας σε νέα καρτέλα.")
    H2("Σημείωση στο γράφημα (Μάρκετινγκ)")
    P("Στη «Συνοπτική εικόνα» πατήστε «Προσθήκη σημείωσης», διαλέξτε ημερομηνία και γράψτε τι έγινε, π.χ. «Ξεκίνησε η εκστρατεία για τη γρίπη». Έτσι όποιος δει αργότερα μια απότομη αλλαγή ξέρει την αιτία.")

    H1("4. Ευρήματα και προτάσεις")
    P("Η οθόνη «Ευρήματα και προτάσεις» μαζεύει ό,τι δείχνουν οι άλλες σε πέντε ενότητες: κύρια ευρήματα, ευκαιρίες, κίνδυνοι, αξιοποίηση υπηρεσιών και έσοδα. Κάθε ενότητα έχει το πολύ πέντε στοιχεία. Αν τα δεδομένα δεν στηρίζουν πέντε, εμφανίζονται λιγότερα.")
    SHOT("j.png", "Εικόνα 4. Ευρήματα και προτάσεις")
    P("Κάθε στοιχείο δείχνει τους αριθμούς στους οποίους στηρίζεται, γιατί μετρά, το αναμενόμενο όφελος, τη δυσκολία, την προτεραιότητα και τον δείκτη που θα δείξει αν πέτυχε. Η ένδειξη «Από δεδομένα» σημαίνει ότι το εύρημα βγαίνει ευθέως από μετρήσεις. Η ένδειξη «Υπόθεση προς έλεγχο» σημαίνει ότι είναι πιθανή εξήγηση και θέλει επιβεβαίωση πριν γίνει κάτι.")
    P("Τους αριθμούς τούς υπολογίζει το σύστημα με σταθερούς κανόνες. Ο ψηφιακός βοηθός, όταν έχει ρυθμιστεί, ξαναγράφει μόνο το κείμενο. Αν το κείμενό του έχει αριθμό που δεν υπάρχει στα τεκμήρια, απορρίπτεται. Στο τέλος της οθόνης υπάρχει το «Πλάνο 90 ημερών».")

    H1("5. Αναφορές")
    STEPS(["Ανοίξτε τις «Αναφορές».", "Στη «Νέα αναφορά» διαλέξτε μηνιαία ή τριμηνιαία, την περίοδο και τη γλώσσα.",
           "Πατήστε «Δημιουργία». Με ψηφιακό βοηθό μπορεί να πάρει ως ένα λεπτό.", "Πατήστε «Κατεβάστε το PDF»."])
    SHOT("reports.png", "Εικόνα 5. Αναφορές", 14.5)
    P("Η αναφορά έχει έντεκα ενότητες και τίτλο «SHSO Monthly Digital Business Intelligence Report». Μένει στη λίστα όπως δημιουργήθηκε: αν αλλάξουν αργότερα τα στοιχεία, η παλιά αναφορά δεν αλλάζει. Τη δημιουργία και τη διαγραφή τις κάνουν το Μάρκετινγκ και ο διαχειριστής. Η Διοίκηση διαβάζει και κατεβάζει.")

    H1("6. Εξαγωγή σε Excel")
    P("Κάθε οθόνη ανάλυσης, εκτός από τα «Ευρήματα και προτάσεις», έχει το κουμπί «Κατεβάστε σε Excel». Το αρχείο έχει τα στοιχεία της οθόνης με την περίοδο και τα φίλτρα που ίσχυαν. Τα δεδομένα είναι με μπλε γράμματα και οι υπολογισμοί είναι τύποι με μαύρα, ώστε κάθε σύνολο να ελέγχεται. Το φύλλο «Σημειώσεις» γράφει περίοδο, φίλτρα και αν τα δεδομένα είναι δοκιμαστικά.")

    H1("7. Πηγές δεδομένων")
    P("Η οθόνη δείχνει από πού έρχονται τα στοιχεία, πότε έγινε η τελευταία λήψη και τι λείπει. Τη βλέπουν όλοι. Η αυτόματη λήψη γίνεται κάθε νύχτα.")
    SHOT("sources.png", "Εικόνα 6. Πηγές δεδομένων")
    T(["Ενέργεια", "Ποιος", "Πώς"], [
        ["Λήψη τώρα", "Μάρκετινγκ, διαχειριστής", "Πατήστε το κουμπί στην πηγή. Η κατάσταση ανανεώνεται μόνη της. Το αποτέλεσμα φαίνεται στο «Ιστορικό λήψεων»."],
        ["Εκδόσεις", "Όλοι", "Το ιστορικό αλλαγών κάθε έκδοσης, η έκδοση στη συσκευή και στον διακομιστή, και το κουμπί «Ανανέωση εφαρμογής», που φορτώνει ξανά το ePulse από τον διακομιστή χωρίς να σας αποσυνδέσει."],
        ["Αποστολή αναφοράς με email", "Μάρκετινγκ, διαχειριστής", "Ανοίξτε μια αναφορά και πατήστε «Αποστολή με email». Παραλήπτες μπορούν να είναι μόνο χρήστες του ePulse. Το PDF πηγαίνει συνημμένο. Το κουμπί εμφανίζεται όταν ο διαχειριστής έχει ρυθμίσει την αλληλογραφία στις «Πηγές δεδομένων»."],
        ["Αυτόματη αποστολή αναφορών", "Μάρκετινγκ, διαχειριστής", "Στις «Αναφορές», στο «Αυτόματη αποστολή αναφορών», πατήστε «Νέα αυτόματη αποστολή». Δώστε όνομα, διαλέξτε «Κάθε μήνα» ή «Κάθε εβδομάδα», την ημέρα, τη γλώσσα και τους παραλήπτες, που είναι μόνο χρήστες του ePulse. Η μηνιαία φεύγει το πρώτο βράδυ, από την ημέρα που ορίσατε, που τα στοιχεία του προηγούμενου μήνα έχουν φορτωθεί. Η εβδομαδιαία καλύπτει Δευτέρα έως Κυριακή και χρειάζεται σύνδεση με το Google Analytics. Η στήλη «Κατάσταση» γράφει αν στάλθηκε ή τι περιμένει. Το «Αποστολή τώρα» στέλνει αμέσως την τελευταία περίοδο που έκλεισε. Το ePulse δεν στέλνει ποτέ κενή αναφορά, ούτε την ίδια περίοδο δύο φορές."],
        ["Προσωρινός κωδικός με email", "Διαχειριστής", "Όταν έχει ρυθμιστεί η αλληλογραφία, ο προσωρινός κωδικός στέλνεται και στον ίδιο τον χρήστη. Στην πρώτη σύνδεση του ζητείται νέος κωδικός."],
        ["Αρχεία του Google Analytics", "Μάρκετινγκ, διαχειριστής", "Μέχρι να συνδεθεί το Google Analytics, κατεβάστε από εκεί ως CSV τις αναφορές «Pages and screens» (σελίδες), «User acquisition» (χρήστες ανά πηγή) και «Traffic acquisition» (επισκέψεις ανά πηγή) και ανεβάστε τες από τη «Φόρτωση αρχείου CSV». Μπορείτε να διαλέξετε πολλά αρχεία μαζί και βλέπετε το αποτέλεσμα για το καθένα. Κάθε αρχείο καλύπτει έναν ολόκληρο ημερολογιακό μήνα, ή περισσότερους μήνες με τη στήλη «Month» (στο Google Analytics πατήστε το + δίπλα στην πρώτη στήλη του πίνακα και διαλέξτε Month). Αρχείο με ένα σύνολο για όλο το έτος δεν γίνεται δεκτό. Συσκευές, τοποθεσία και ημερήσια πορεία δεν περιέχονται και εμφανίζονται ως «–». Με το πρώτο πραγματικό αρχείο σβήνονται όλα τα δοκιμαστικά δεδομένα. Διαλέγετε πάντα ολόκληρους μήνες στην περίοδο."],
        ["Φόρτωση αρχείου CSV", "Μάρκετινγκ, διαχειριστής", "Για όσα δεν έρχονται αυτόματα: όροι αναζήτησης μέσα στην ιστοσελίδα, διαφήμιση, συμβάντα. Οι στήλες γράφονται στην οθόνη. Η ημερομηνία είναι ΕΕΕΕ-ΜΜ-ΗΗ. Αρχείο με στήλη που μοιάζει προσωπική (όνομα, email, τηλέφωνο, ταυτότητα) απορρίπτεται ολόκληρο."],
        ["Ραντεβού που έκλεισαν", "Μάρκετινγκ, διαχειριστής", "Μέχρι να συνδεθεί το σύστημα ραντεβού, ανεβάστε μηνιαίο σύνολο ως CSV συμβάντων με event = booking_complete."]], [3.6, 3.6, 9.3], size=8)
    P("Ο πίνακας «Τι πρέπει να στέλνει η ιστοσελίδα στο GA4» είναι το σχέδιο μέτρησης για τον συνεργάτη που διαχειρίζεται την ιστοσελίδα.")

    H1("8. Για τον διαχειριστή")
    SHOT("admin.png", "Εικόνα 7. Διαχείριση")
    T(["Εργασία", "Τι κάνετε"], [
        ["Νέος χρήστης", "Διαχείριση, «Νέος χρήστης»: όνομα χρήστη, ονοματεπώνυμο, email και ρόλος. Ο προσωρινός κωδικός εμφανίζεται μία φορά· δώστε τον στον χρήστη από κοντά ή με τηλέφωνο."],
        ["Ξεχασμένος κωδικός ή κλειδωμένος λογαριασμός", "«Νέος προσωρινός κωδικός». Ο παλιός παύει να ισχύει και το κλείδωμα λύνεται."],
        ["Αποχώρηση χρήστη", "«Απενεργοποίηση». Ο λογαριασμός δεν σβήνεται, για να μένει σωστό το ημερολόγιο ελέγχου. Ο τελευταίος ενεργός διαχειριστής δεν απενεργοποιείται."],
        ["Μηνιαίοι στόχοι", "Γράψτε στόχο δίπλα σε κάθε δείκτη και τον μηνιαίο προϋπολογισμό διαφήμισης. Κενό σημαίνει χωρίς στόχο. Τους αλλάζει και το Μάρκετινγκ."],
        ["Κατάλογος σελίδων", "Κάθε σελίδα παίρνει κατηγορία από κανόνα. Αν ο κανόνας έκανε λάθος, αλλάξτε την εδώ. Η επιλογή σας δεν αλλάζει ξανά από τον κανόνα."],
        ["Ρυθμίσεις σύνδεσης", "Πηγές δεδομένων, «Ρυθμίσεις σύνδεσης». Τα κλειδιά αποθηκεύονται κρυπτογραφημένα και δεν εμφανίζονται ξανά. Μην τα στέλνετε με email ή μήνυμα."],
        ["Δοκιμαστικά δεδομένα", "Σβήνονται μόνα τους όταν έρθουν πραγματικά. Με το «Διαγραφή δοκιμαστικών δεδομένων» σβήνονται όλα αμέσως."],
        ["Ημερολόγιο ελέγχου", "Κάθε είσοδος, εξαγωγή, αναφορά και αλλαγή, με όνομα και ώρα. Για τις ρυθμίσεις γράφεται ποια άλλαξε, ποτέ η τιμή. Δεν σβήνεται και δεν αλλάζει."],
        ["Αντίγραφα ασφαλείας", "Γίνονται κάθε νύχτα στον διακομιστή και κρατούνται τα 14 τελευταία."]], [4.3, 12.2], size=8)
    P("Η πρώτη λήψη από κάθε πηγή φέρνει 14 μήνες, ώστε να υπάρχει σύγκριση με πέρσι. Μετά, η νυχτερινή λήψη ξαναδιαβάζει τις τελευταίες ημέρες, επειδή το Google διορθώνει τα πρόσφατα στοιχεία. Γι' αυτό ο χθεσινός αριθμός μπορεί να αλλάξει λίγο αύριο.")

    H1("9. Προστασία δεδομένων")
    BL(["Το ePulse κρατά μόνο ημερήσια σύνολα. Δεν κρατά στοιχεία επισκέπτη, διευθύνσεις IP ή δεδομένα ασθενών.",
        "Ό,τι ακολουθεί το «?» σε μια διεύθυνση απορρίπτεται πριν αποθηκευτεί οτιδήποτε.",
        "Δεν στέλνει τίποτα σε διαφημιστικές πλατφόρμες. Από το Google Ads και το Meta μόνο διαβάζει.",
        "Με πολλά φίλτρα μαζί μπορεί να εμφανιστεί πολύ μικρός αριθμός, π.χ. 1 ή 2 επισκέψεις. Μη χρησιμοποιείτε τόσο μικρούς αριθμούς σε αναφορά προς τρίτους. Το ελάχιστο όριο εκκρεμεί να οριστεί με τον Υπεύθυνο Προστασίας Δεδομένων."])

    H1("10. Τι δεν έχει γίνει ακόμη")
    T(["Θέμα", "Κατάσταση"], [
        ["Σύνδεση με GA4, Search Console, Google Ads, Meta Ads", "Έτοιμη, αλλά δεν έχει δοκιμαστεί με τους λογαριασμούς του ΟΚΥπΥ. Περιμένει προσβάσεις ανάγνωσης και τον proxy."],
        ["Ραντεβού που έκλεισαν", "Χρειάζεται στοιχεία από το σύστημα ραντεβού. Ως τότε, μηνιαίο CSV."],
        ["Έσοδα από μη δικαιούχους", "Χρειάζεται μηνιαίο αρχείο από τις Οικονομικές Υπηρεσίες."],
        ["Αποστολή αναφοράς με email σε τακτή ημέρα", "Δεν έχει κατασκευαστεί. Η αναφορά κατεβαίνει από την οθόνη."],
        ["Ελάχιστο όριο για μικρούς αριθμούς", "Δεν έχει κατασκευαστεί. Περιμένει απόφαση."],
        ["Όγκος αναζητήσεων και ανταγωνιστές", "Δεν γίνεται χωρίς εργαλείο επί πληρωμή. Τίποτα δεν εκτιμάται."],
        ["Έλεγχος σε πραγματικά κινητά", "Η εμφάνιση στο κινητό ελέγχθηκε σε προσομοίωση iPhone και Android. Ο έλεγχος σε πραγματικές συσκευές γίνεται με τα σενάρια της ενότητας «Χρήση από κινητό» του UAT."],
        ["Κρυπτογραφημένη διεύθυνση (HTTPS)", "Περιμένει πιστοποιητικό και όνομα από το Τμήμα Πληροφορικής. Ως τότε ο browser γράφει «Μη ασφαλής»."]], [6.5, 10.0], size=8)

    H1("11. Όταν κάτι δεν δουλεύει")
    T(["Τι βλέπετε", "Τι κάνετε"], [
        ["«Λάθος όνομα χρήστη ή κωδικός» ενώ ο κωδικός είναι σωστός", "Ο λογαριασμός κλείδωσε. Περιμένετε 15 λεπτά ή ζητήστε νέο προσωρινό κωδικό."],
        ["Λείπει ένα κουμπί ή ένα μενού", "Ο ρόλος σας δεν το περιλαμβάνει. Δείτε το Παράρτημα Α."],
        ["«Δεν υπάρχουν στοιχεία για αυτή την περίοδο»", "Ελέγξτε τις ημερομηνίες και σβήστε τα φίλτρα. Δεξιά στη γραμμή των φίλτρων γράφει από πότε ως πότε υπάρχουν στοιχεία."],
        ["Η λήψη γράφει «σφάλμα»", "Το μήνυμα στο «Ιστορικό λήψεων» λέει τι απάντησε η πηγή. Συνήθως λείπει πρόσβαση ή ο proxy. Ενημερώστε τον διαχειριστή."],
        ["Το CSV απορρίπτεται", "Το μήνυμα ονομάζει τη στήλη που λείπει ή που μοιάζει προσωπική. Διορθώστε το αρχείο και ανεβάστε το ξανά."],
        ["Ο αριθμός διαφέρει από το GA4", "Ελέγξτε ότι η περίοδος και τα φίλτρα είναι ίδια. Τα στοιχεία των τελευταίων δύο ημερών αλλάζουν ακόμη στο Google."],
        ["Η διεύθυνση δεν ανοίγει καθόλου", "Το ePulse ανοίγει μόνο από το δίκτυο του ΟΚΥπΥ ή με VPN."],
        ["Στο κινητό η διεύθυνση δεν ανοίγει", "Συνδέστε το κινητό στο Wi-Fi του ΟΚΥπΥ ή ανοίξτε το VPN. Με δεδομένα κινητής χωρίς VPN δεν ανοίγει."],
        ["Στο κινητό φαίνεται η παλιά εμφάνιση", "Κλείστε την καρτέλα του browser και ανοίξτε ξανά τη διεύθυνση."]], [6.0, 10.5], size=8)

    H1("12. Το ePulse στο κινητό")
    P("Το ePulse ανοίγει και από κινητό ή tablet, iPhone και Android, με την ίδια διεύθυνση και τον ίδιο κωδικό. Το κινητό πρέπει να είναι στο Wi-Fi του ΟΚΥπΥ ή να έχει ανοιχτό το VPN. Με δεδομένα κινητής χωρίς VPN η διεύθυνση δεν ανοίγει.")
    SHOT_ROW(["m_a.png", "m_menu.png", "m_filters.png"], "Εικόνα 8. Στο κινητό: μια οθόνη ανάλυσης, το μενού και τα φίλτρα")
    P("Οι οθόνες και οι αριθμοί είναι οι ίδιοι με του υπολογιστή. Αλλάζει μόνο ο τρόπος που φτάνετε σε αυτά:")
    T(["Στον υπολογιστή", "Στο κινητό"], [
        ["Το μενού είναι μόνιμα αριστερά", "Κάτω υπάρχει μόνιμη γραμμή με τέσσερα κουμπιά: «Εικόνα», «Ευρήματα», «Αναφορές» και «Μενού». Το «Μενού» ανοίγει όλες τις οθόνες από τα αριστερά και κλείνει μόλις διαλέξετε μία."],
        ["Όνομα, γλώσσα και «Έξοδος» κάτω αριστερά", "Βρίσκονται στο κάτω μέρος του μενού."],
        ["Περίοδος, σύγκριση και «Φίλτρα» σε μία γραμμή", "Η περίοδος και η σύγκριση φαίνονται πάντα. Το κουμπί «Φίλτρα» ανοίγει τα υπόλοιπα σε παράθυρο από το κάτω μέρος της οθόνης, που κλείνει με το «Έτοιμο». Το κουμπί γράφει πόσα είναι ενεργά, π.χ. «Φίλτρα (2)»."],
        ["Περνάτε το ποντίκι πάνω από το γράφημα", "Αγγίξτε το γράφημα στο σημείο που θέλετε. Εμφανίζονται η ημερομηνία και η τιμή."],
        ["Οι φαρδιοί πίνακες χωρούν στην οθόνη", "Σύρετε τον πίνακα δεξιά και αριστερά με το δάχτυλο. Η υπόλοιπη σελίδα μένει στη θέση της."],
        ["Πλήρες μήνυμα DEMO", "Πιο σύντομο: «Δοκιμαστικά δεδομένα, όχι πραγματικές μετρήσεις». Εμφανίζεται σε κάθε οθόνη."]], [6.5, 10.0], size=8)
    H2("Εικονίδιο στην αρχική οθόνη")
    P("Για να ανοίγετε το ePulse χωρίς να γράφετε τη διεύθυνση, προσθέστε το στην αρχική οθόνη του κινητού.")
    BL(["iPhone (Safari): αγγίξτε το κουμπί κοινοποίησης και μετά «Προσθήκη στην οθόνη Αφετηρίας».",
        "Android (Chrome): αγγίξτε το μενού με τις τρεις τελείες και μετά «Προσθήκη στην αρχική οθόνη» ή «Εγκατάσταση εφαρμογής».",
        "Στο iPhone το εικονίδιο ανοίγει το ePulse σε πλήρη οθόνη. Στο Android ανοίγει μέσα στο Chrome μέχρι να ενεργοποιηθεί το HTTPS.",
        "Αν μια οθόνη δείχνει παλιά, αγγίξτε «Μενού» και μετά «Ανανέωση εφαρμογής». Όταν υπάρχει νέα έκδοση, εμφανίζεται μπλε γραμμή με το ίδιο κουμπί."])
    H2("Τι να έχετε υπόψη")
    BL(["Η «Διαχείριση» και οι «Πηγές δεδομένων» δουλεύουν στο κινητό, αλλά έχουν πολλά πεδία και είναι πιο άνετες στον υπολογιστή.",
        "Στον πίνακα «Πότε έρχονται» της οθόνης «Κοινό» τα χρώματα φαίνονται και στο κινητό. Ο ακριβής αριθμός κάθε ώρας φαίνεται μόνο με ποντίκι.",
        "Τα αρχεία Excel και PDF κατεβαίνουν στο κινητό. Αν περιέχουν δοκιμαστικά δεδομένα, γράφουν DEMO όπως και στον υπολογιστή.",
        "Μην αφήνετε το κινητό ξεκλείδωτο με ανοιχτό το ePulse. Όταν τελειώσετε, πατήστε «Έξοδος» από το μενού."])

    H1("Παράρτημα Α. Δικαιώματα ανά ρόλο")
    P("Ο πίνακας διαβάζεται από τον ίδιο κατάλογο που εφαρμόζει η εφαρμογή.")
    rights_table("el")

    H1("Παράρτημα Β. Πώς διαβάζονται οι δείκτες")
    T(["Δείκτης", "Τι μετρά"], [
        ["Χρήστες", "Διαφορετικοί φυλλομετρητές που άνοιξαν την ιστοσελίδα. Το ίδιο άτομο σε κινητό και σε υπολογιστή μετρά δύο φορές."],
        ["Επισκέψεις", "Μία επίσκεψη είναι μια συνεχόμενη περιήγηση. Τελειώνει μετά από 30 λεπτά αδράνειας."],
        ["Ποσοστό αλληλεπίδρασης", "Επισκέψεις που κράτησαν πάνω από 10 δευτερόλεπτα, είχαν δεύτερη σελίδα ή κάποια ενέργεια, ως ποσοστό του συνόλου."],
        ["Αίτημα ραντεβού", "Φόρμα ραντεβού που στάλθηκε από την ιστοσελίδα. Δεν σημαίνει ότι το ραντεβού κλείστηκε ή έγινε."],
        ["Αιτήματα ανά 100 επισκέψεις", "Αιτήματα ραντεβού διά επισκέψεις, επί 100."],
        ["CTR", "Κλικ ως ποσοστό των εμφανίσεων στο Google."],
        ["Μέση θέση", "Η θέση της σελίδας στα αποτελέσματα του Google, κατά μέσο όρο. Μικρότερος αριθμός είναι καλύτερος."],
        ["Κόστος ανά αποτέλεσμα", "Δαπάνη διαφήμισης διά τα αποτελέσματα που μετρά η πλατφόρμα για την εκστρατεία."]], [4.3, 12.2], size=8)


# ======================================================================= ENGLISH
def english():
    CUR["code"] = "en-GB"
    cover(f"Version {VERSION} · {DATE} · Part B: English", "ePulse: user and administrator guide",
          "Analysis of www.shso.org.cy for SHSO Marketing and Management")
    P("ePulse shows what visitors do on the website of the State Health Services Organisation (SHSO) and what that means for our services. It reads aggregated figures from Google Analytics 4, Search Console, Google Ads and Meta Ads, and checks the website itself. It changes nothing in those systems.")
    NOTE("Until the sources are connected, ePulse shows demo data. It is always labelled DEMO: at the top of every screen, in every Excel file and on every PDF page. The pictures in this guide use demo data. Do not use it in a decision or a presentation.")

    H1("1. Signing in")
    STEPS(["Open the ePulse address the administrator gave you. It works only on the SHSO network or over VPN.",
           "Type your user name and the temporary password.",
           "Set your own password, 8 characters or more. No screen opens until you do.",
           "For Greek press “Ελληνικά” at the bottom left. The choice is kept for your next sign-in."])
    P("The eye next to the password shows it, so you can check what you typed. Press it again to hide it. ePulse also opens on a phone: see section 12.")
    SHOT("login.png", "Figure 1. The sign-in screen", 13.5)
    P("After five wrong passwords the account locks for 15 minutes. If you forget your password, the administrator gives you a new temporary one. A session ends after eight hours.")

    H1("2. The screen at a glance")
    P("The menu is on the left. The ten analysis screens sit in four groups: Overview, Audience and reach, Services and appointments, Content and experience. Below them are the tools: Reports, Manuals and Settings. Settings has three tabs: Data sources, Administration and Versions. The Management role sees Overview first and opens the other screens from “All analysis screens”. Above every analysis screen is the bar with the period, the comparison and the Filters button. What you choose there applies on every screen until you change it.")
    SHOT("a.png", "Figure 2. Executive dashboard, with the period and filters at the top")
    H2("Period and comparison")
    P("Pick a ready period (for example “Last whole month”) or choose “Custom period” and give your own dates in the Filters panel. Next to it you choose what the figures are compared with: the previous period, the same period last year, or nothing. Under each indicator the arrow and percentage show the change, and the text beside them says what it is compared with. The “On last year” line always shows the change on the same period last year. The other filters open with the Filters button and close with Done.")
    H2("Filters")
    P("There are eight filters: service category, hospital, health centre, district, language, device, traffic source and campaign. An active filter is highlighted. “Clear filters” removes them all.")
    H2("Three labels worth knowing")
    T(["Label", "What it means"], [
        ["DEMO / Demo data", "The numbers are not measurements of the website. They are deleted by themselves, table by table, as real figures arrive."],
        ["Not measured", "No connected source provides this figure. ePulse shows neither zero nor an estimate. Today this applies to appointments booked and to revenue."],
        ["Filters that do not apply to every table here", "A table on the screen cannot be split by the filter you chose. Google, for example, does not give search terms per district. That table shows the total."]], [5.5, 11.0])

    H1("3. The analysis screens")
    T(["Screen", "What it answers", "What to watch for"], [
        ["A. Executive dashboard", "How the period went: users, sessions, views, engagement, requests.", "A green dot on the chart is a note left by the team. The bar under an indicator is progress to the monthly target."],
        ["B. Audience", "Who comes: district, country, language, device, day and hour.", "There is no age or gender, and no conclusion about anyone's health."],
        ["C. Healthcare services", "Interest and actions per service, hospital, health centre or district.", "Two lists show where there is interest without action, and where there is demand on Google at a low position."],
        ["D. Appointments and contact", "The path from doctor search to the request, and where visitors drop out.", "A request is not an appointment that took place. Only the booking system knows the last stage."],
        ["E. Google search", "Which words find us, at what position, and how many click.", "“One step from page one”: pages that a little work would lift."],
        ["F. Content", "What gets read, per type of content.", "“Topics people ask for” are ideas for new content."],
        ["G. Advertising", "Spend, clicks and cost per result on Google Ads and Meta.", "“Month's budget” needs an amount set under Administration."],
        ["H. Revenue and opportunity", "Interest in paid services and visitors from abroad.", "Visits are not revenue. An amount shows only once Finance provides figures."],
        ["I. User experience", "What gets in the visitor's way, with the first ten fixes.", "The check is automatic and basic. It does not replace an accessibility audit by a specialist."]], [3.6, 6.2, 6.7], size=8)
    SHOT("d.png", "Figure 3. Appointments and contact: the path to a request")
    P("In tables of pages, the small arrow next to an address opens the web page in a new tab.")
    H2("A note on the chart (Marketing)")
    P("On the Executive dashboard press “Add a note”, pick a date and write what happened, for example “The flu campaign started”. Anyone who later sees a sharp change then knows the cause.")

    H1("4. Findings and recommendations")
    P("The “Findings and recommendations” screen gathers what the others show under five headings: major findings, opportunities, risks, service utilisation and revenue. Each heading has five items at most. Where the data does not support five, fewer are shown.")
    SHOT("j.png", "Figure 4. Findings and recommendations")
    P("Each item shows the figures it rests on, why it matters, the expected impact, the difficulty, the priority and the indicator that will show whether it worked. “From data” means the finding comes straight from measurements. “Hypothesis to check” means it is a likely explanation that needs confirming before anyone acts on it.")
    P("The system computes the numbers with fixed rules. The assistant, when it is set up, only rewrites the text. If its text contains a number that is not in the evidence, the text is rejected. The “90-day plan” is at the bottom of the screen.")

    H1("5. Reports")
    STEPS(["Open “Reports”.", "Under “New report” choose monthly or quarterly, the period and the language.",
           "Press “Create”. With the assistant it can take up to a minute.", "Press “Download the PDF”."])
    SHOT("reports.png", "Figure 5. Reports", 14.5)
    P("The report has eleven sections and is titled “SHSO Monthly Digital Business Intelligence Report”. It stays in the list as it was created: if the figures change later, the old report does not. Marketing and the administrator create and delete reports. Management reads and downloads.")

    H1("6. Excel export")
    P("Every analysis screen except “Findings and recommendations” has a “Download as Excel” button. The file holds the screen's figures for the period and filters in force. Data is in blue and calculations are formulas in black, so every total can be checked. The “Notes” sheet states the period, the filters and whether the data is demo.")

    H1("7. Data sources")
    P("The screen shows where the figures come from, when the last run happened and what is missing. Everyone can see it. The automatic run happens every night.")
    SHOT("sources.png", "Figure 6. Data sources")
    T(["Action", "Who", "How"], [
        ["Run now", "Marketing, administrator", "Press the button on the source. The status refreshes by itself. The result shows under “Run history”."],
        ["Versions", "Everyone", "The change log of every version, the version on the device and on the server, and the “Refresh the app” button, which loads ePulse again from the server without signing you out."],
        ["Send a report by e-mail", "Marketing, administrator", "Open a report and press “Send by e-mail”. Only ePulse users can be recipients. The PDF goes as an attachment. The button shows once the administrator has set up mail under “Data sources”."],
        ["Reports sent automatically", "Marketing, administrator", "Under “Reports”, in “Reports sent automatically”, press “New automatic report”. Give a name, pick Monthly or Weekly, the day, the language and the recipients, who are ePulse users only. The monthly report leaves on the first night, from the day you set, on which the previous month’s figures are loaded. The weekly report covers Monday to Sunday and needs the Google Analytics connection. The Status column says whether it was sent or what it is waiting for. “Send now” sends the last closed period straight away. ePulse never sends an empty report, and never the same period twice."],
        ["Temporary password by e-mail", "Administrator", "Once mail is set up, the temporary password is also sent to the user. At first sign-in they are asked for a new password."],
        ["Google Analytics files", "Marketing, administrator", "Until Google Analytics is connected, download as CSV its Pages and screens report (pages), User acquisition (users per source) and Traffic acquisition (sessions per source), and load them under Upload a CSV file. You can pick several files at once and you see the result for each. Each file covers one whole calendar month, or several months with a Month column (in Google Analytics press + next to the first column of the table and choose Month). A file with one total for the whole year is refused. Devices, location and the daily trend are not in the files and show as a dash. The first real file deletes all demo data. Always pick whole months as the period."],
        ["Upload a CSV file", "Marketing, administrator", "For what does not arrive automatically: search terms inside the website, advertising, events. The columns are listed on the screen. The date is YYYY-MM-DD. A file with a column that looks personal (name, e-mail, phone, ID) is refused whole."],
        ["Appointments booked", "Marketing, administrator", "Until the booking system is connected, upload a monthly total as an events CSV with event = booking_complete."]], [3.6, 3.6, 9.3], size=8)
    P("The table “What the website must send to GA4” is the tracking plan for the agency that runs the website.")

    H1("8. For the administrator")
    SHOT("admin.png", "Figure 7. Administration")
    T(["Task", "What you do"], [
        ["New user", "Administration, “New user”: user name, full name, e-mail and role. The temporary password is shown once; give it to the user in person or by phone."],
        ["Forgotten password or locked account", "“New temporary password”. The old one stops working and the lock is lifted."],
        ["A user leaves", "“Deactivate”. The account is not deleted, so the audit log stays correct. The last active administrator cannot be deactivated."],
        ["Monthly targets", "Type a target next to each indicator, and the monthly advertising budget. Empty means no target. Marketing can change them too."],
        ["Page catalogue", "Each page gets its category from a rule. If the rule got it wrong, change it here. Your choice is never overwritten by the rule."],
        ["Connection settings", "Data sources, “Connection settings”. Keys are stored encrypted and never shown again. Do not send them by e-mail or chat."],
        ["Demo data", "It is deleted by itself as real data arrives. “Delete demo data” removes all of it at once."],
        ["Audit log", "Every sign-in, export, report and change, with name and time. For settings the name of the setting is recorded, never its value. It cannot be deleted or edited."],
        ["Backups", "Taken every night on the server; the last 14 are kept."]], [4.3, 12.2], size=8)
    P("The first run from each source brings 14 months, so last year can be compared. After that the nightly run re-reads the last few days, because Google revises recent figures. That is why yesterday's number can change slightly tomorrow.")

    H1("9. Data protection")
    BL(["ePulse keeps daily totals only. It keeps no visitor identifiers, IP addresses or patient data.",
        "Anything after the “?” in an address is dropped before anything is stored.",
        "It sends nothing to advertising platforms. It only reads from Google Ads and Meta.",
        "With several filters together a very small number can appear, such as 1 or 2 sessions. Do not use numbers that small in a report to third parties. A minimum threshold is still to be agreed with the Data Protection Officer."])

    H1("10. What has not been done yet")
    T(["Item", "Status"], [
        ["Connection to GA4, Search Console, Google Ads, Meta Ads", "Built, but not tested against SHSO's accounts. Waiting for read access and the proxy."],
        ["Appointments booked", "Needs data from the booking system. Until then, a monthly CSV."],
        ["Revenue from non-beneficiaries", "Needs a monthly file from Finance."],
        ["Sending a report by e-mail on a set day", "Not built. The report is downloaded from the screen."],
        ["Minimum threshold for small numbers", "Not built. Waiting for a decision."],
        ["Search volume and competitors", "Not possible without a paid tool. Nothing is estimated."],
        ["Testing on real phones", "The phone layout was checked in a simulated iPhone and Android browser. Testing on real devices is done with the UAT module “Use on a phone”."],
        ["Encrypted address (HTTPS)", "Waiting for a certificate and a name from the IT Department. Until then the browser says “Not secure”."]], [6.5, 10.0], size=8)

    H1("11. When something doesn't work")
    T(["What you see", "What to do"], [
        ["“Wrong user name or password” although the password is right", "The account has locked. Wait 15 minutes or ask for a new temporary password."],
        ["A button or menu is missing", "Your role does not include it. See Annex A."],
        ["“No figures for this period”", "Check the dates and clear the filters. The right end of the filter bar says from when to when figures exist."],
        ["A run says “error”", "The message under “Run history” says what the source answered. Usually access or the proxy is missing. Tell the administrator."],
        ["The CSV is refused", "The message names the column that is missing or looks personal. Fix the file and upload it again."],
        ["A number differs from GA4", "Check that the period and filters are the same. Figures for the last two days still change at Google."],
        ["The address does not open at all", "ePulse opens only from the SHSO network or over VPN."],
        ["The address does not open on the phone", "Connect the phone to SHSO Wi-Fi or turn on the VPN. It does not open on mobile data without VPN."],
        ["The phone shows the old layout", "Close the browser tab and open the address again."]], [6.0, 10.5], size=8)

    H1("12. ePulse on your phone")
    P("ePulse also opens on a phone or tablet, iPhone and Android, with the same address and the same password. The phone must be on SHSO Wi-Fi or have the VPN on. On mobile data without VPN the address does not open.")
    SHOT_ROW(["m_a.png", "m_menu.png", "m_filters.png"], "Figure 8. On a phone: an analysis screen, the menu and the filters")
    P("The screens and the numbers are the same as on a computer. Only the way you reach them changes:")
    T(["On a computer", "On a phone"], [
        ["The menu stays on the left", "A bar with four buttons stays at the bottom: Overview, Findings, Reports and Menu. Menu slides in every screen from the left and closes once you choose one."],
        ["Name, language and “Sign out” at the bottom left", "They are at the bottom of the menu."],
        ["Period, comparison and Filters on one bar", "The period and the comparison are always visible. The “Filters” button opens the rest in a panel from the bottom of the screen, closed with Done. The button says how many are on, e.g. “Filters (2)”."],
        ["You move the mouse over a chart", "Tap the chart where you want. The date and the value appear."],
        ["Wide tables fit the screen", "Drag the table left and right with your finger. The rest of the page stays put."],
        ["Full DEMO message", "Shorter: “Demo data, not real measurements”. It shows on every screen."]], [6.5, 10.0], size=8)
    H2("Icon on the home screen")
    P("To open ePulse without typing the address, add it to the phone's home screen.")
    BL(["iPhone (Safari): tap the Share button, then “Add to Home Screen”.",
        "Android (Chrome): tap the three-dot menu, then “Add to Home screen” or “Install app”.",
        "On iPhone the icon opens ePulse full screen. On Android it opens inside Chrome until HTTPS is switched on.",
        "If a screen looks old, tap Menu and then “Refresh the app”. When a new version is available, a blue bar with the same button appears."])
    H2("Worth knowing")
    BL(["“Administration” and “Data sources” work on a phone, but they have many fields and are easier on a computer.",
        "In the “When they come” grid on the “Audience” screen the colours show on a phone too. The exact number for each hour shows only with a mouse.",
        "Excel and PDF files download to the phone. If they hold demo data they read DEMO, as on a computer.",
        "Do not leave the phone unlocked with ePulse open. When you finish, tap “Sign out” in the menu."])

    H1("Annex A. Rights by role")
    P("The table is read from the same catalogue the application enforces.")
    rights_table("en")

    H1("Annex B. How to read the indicators")
    T(["Indicator", "What it counts"], [
        ["Users", "Distinct browsers that opened the site. The same person on a phone and a computer counts twice."],
        ["Sessions", "A session is one continuous visit. It ends after 30 minutes of inactivity."],
        ["Engagement rate", "Sessions that lasted over 10 seconds, had a second page or an action, as a share of all sessions."],
        ["Appointment request", "An appointment form sent from the website. It does not mean the appointment was booked or kept."],
        ["Requests per 100 sessions", "Appointment requests divided by sessions, times 100."],
        ["CTR", "Clicks as a share of impressions on Google."],
        ["Average position", "Where the page shows in Google results, on average. A lower number is better."],
        ["Cost per result", "Advertising spend divided by the results the platform counts for the campaign."]], [4.3, 12.2], size=8)


greek()
doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
english()
doc.core_properties.title = f"ePulse: εγχειρίδιο / manual v{VERSION}"
doc.core_properties.author = "ΟΚΥπΥ / SHSO"
doc.save(OUT)
print("saved", OUT)
