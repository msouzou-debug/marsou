"""Builds the eSocial user manual (Greek part, then English part).

    python docs/build_manual.py docs/brand_assets docs/screenshots backend/app/static/docs/eSocial_Manual_v1.8.docx

The output folder is the one the application serves under «Εγχειρίδια».

The rights table is read from backend/app/rules.py, the same table the application enforces,
so the manual cannot drift from the app. Screenshots come from docs/screenshots.js.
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

from app.rules import PERMS as _PERMS  # noqa: E402

VERSION, DATE, ADMIN = "1.8", "17/12/2026", "admin"
PERMS = [(p[0], p[1]["el"], p[1]["en"], (p[2].split() if len(p) > 2 else [])) for p in _PERMS]
ROLES = {"el": ["Διαχειριστής", "Υπεύθυνος έγκρισης", "Συντάκτης", "Συνεργάτης νοσοκομείου", "Χειριστής εισερχομένων", "Μόνο ανάγνωση"],
         "en": ["Administrator", "Approver", "Editor", "Hospital contributor", "Inbox agent", "Read-only"]}
CELL = {"el": {"y": "✓", "u": "Δικό του νοσοκομείο", "o": "Μόνο δικά του", "-": "—"}, "en": {"y": "✓", "u": "Own hospital", "o": "Own items", "-": "—"}}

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
r = fp.add_run(f"ΟΚΥπΥ / SHSO   eSocial: εγχειρίδιο χρήσης / user manual v{VERSION}   ")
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
    path = os.path.join(SHOTS, name)
    if not os.path.exists(path):
        raise SystemExit(f"missing screenshot {name}: run docs/screenshots.js first")
    doc.add_picture(path, width=Cm(width))
    pic = doc.paragraphs[-1]
    pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for dp in pic._p.iter(qn("wp:docPr")):  # alternative text for screen readers
        dp.set("descr", caption)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run(p, caption, size=8, color=TEXT, italic=True)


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


def rights_table(lg):
    rows = []
    for key, el, en, vals in PERMS:
        if key == "g":
            rows.append(("__g", el if lg == "el" else en))
        else:
            rows.append([el if lg == "el" else en] + [CELL[lg][v] for v in vals])
    T([("Ενέργεια" if lg == "el" else "Action")] + ROLES[lg], rows, [3.6, 2.15, 2.15, 2.15, 2.15, 2.15, 2.15], size=7, center_from=1)


def cover(part, title, sub):
    doc.add_picture(os.path.join(BRAND, "logo", "esocial_logo.png"), width=Cm(7.5))
    for dp in doc.paragraphs[-1]._p.iter(qn("wp:docPr")):
        dp.set("descr", "eSocial")
    run(doc.add_paragraph(), part, size=9, color=TEXT)
    run(doc.add_paragraph(), title, bold=True, size=20, color=BLUE_DEEP)
    run(doc.add_paragraph(), sub, size=11)
    _bottom_border(doc.add_paragraph())


# ======================================================================= GREEK
def greek():
    CUR["code"] = "el-GR"
    cover("Μέρος Α: Ελληνικά", "Εγχειρίδιο χρήσης eSocial",
          f"Για το Τμήμα Επικοινωνίας και Μάρκετινγκ, τους συνεργάτες των νοσοκομείων και τη Διοίκηση. Έκδοση {VERSION}, {DATE}. Περιγράφει την εφαρμογή όπως έχει κατασκευαστεί.")
    P("Το εγχειρίδιο είναι οργανωμένο ανά εργασία. Ο συντάκτης χρειάζεται κυρίως τις ενότητες 3 έως 6, ο υπεύθυνος έγκρισης την 7 και ο διαχειριστής την 11. Όσα δεν έχουν κατασκευαστεί ακόμη βρίσκονται στην ενότητα 12.")
    NOTE("Τα ονόματα στις εικόνες είναι ρόλοι («Συντάκτης 1», «Υπεύθυνος έγκρισης») και τα στοιχεία είναι δείγματα. Δεν αντιστοιχούν σε πραγματικά πρόσωπα ή αποτελέσματα. Οι σελίδες νοσοκομείων που φαίνονται στις εικόνες είναι επίσης δείγματα: ο ΟΚΥπΥ έχει σήμερα επτά λογαριασμούς, όλους κεντρικούς (Facebook, Instagram, LinkedIn, X, YouTube, TikTok, Threads).")

    H1("1. Ποιος κάνει τι")
    P("Κάθε χρήστης έχει έναν ή περισσότερους ρόλους. Ο ρόλος ορίζει τι βλέπει και τι μπορεί να αλλάξει. Όποιος έχει δύο ρόλους έχει τα δικαιώματα και των δύο. Ο πλήρης πίνακας βρίσκεται στο Παράρτημα Α.")
    T(["Ρόλος", "Τι κάνει στην πράξη"], [
        ["Συντάκτης", "Γράφει αναρτήσεις, ανεβάζει αρχεία, οργανώνει εκστρατείες, εισάγει στατιστικά και κατεβάζει αναφορές."],
        ["Υπεύθυνος έγκρισης", "Ό,τι ο συντάκτης. Εγκρίνει, απορρίπτει ή ζητά αλλαγές, ποτέ όμως σε δική του ανάρτηση. Διαγράφει αρχεία από τη βιβλιοθήκη."],
        ["Συνεργάτης νοσοκομείου", "Ανεβάζει υλικό για το δικό του νοσοκομείο. Αναρτήσεις γράφει μόνο για λογαριασμούς του νοσοκομείου του, και σήμερα δεν υπάρχουν τέτοιοι λογαριασμοί. Ο ρόλος δεν χρησιμοποιείται προς το παρόν."],
        ["Διαχειριστής", "Ορίζει χρήστες, λογαριασμούς δικτύων, πρότυπα αναρτήσεων και ημέρες υγείας. Βλέπει το ημερολόγιο ελέγχου. Δεν εγκρίνει αναρτήσεις, εκτός αν είναι και υπεύθυνος έγκρισης."],
        ["Χειριστής εισερχομένων", "Θα απαντά σε σχόλια και μηνύματα όταν λειτουργήσουν τα εισερχόμενα (Φάση 2). Σήμερα βλέπει ημερολόγιο, εκστρατείες και στατιστικά."],
        ["Μόνο ανάγνωση", "Βλέπει ημερολόγιο, εκστρατείες και αναφορές, χωρίς να αλλάζει τίποτα."]], [4.0, 12.5])

    H1("2. Είσοδος, γλώσσα και κινητό")
    P("Μπαίνετε με το όνομα χρήστη και τον προσωρινό κωδικό που σας δίνει ο διαχειριστής, από υπολογιστή στο δίκτυο του ΟΚΥπΥ ή μέσω VPN. Στην πρώτη σύνδεση το eSocial σάς ζητά να ορίσετε δικό σας κωδικό, με 8 χαρακτήρες ή περισσότερους. Τον αλλάζετε όποτε θέλετε με το κουμπί «Αλλαγή κωδικού», κάτω αριστερά. Μετά από πέντε λάθος προσπάθειες ο λογαριασμός κλειδώνει για 15 λεπτά. Αν ξεχάσετε τον κωδικό, ο διαχειριστής σάς δίνει νέο προσωρινό. Όταν συνδεθεί το eSocial με το Active Directory του Οργανισμού, θα μπαίνετε με τον κωδικό των Windows. Αν δεν βλέπετε μια οθόνη που περιμένετε, ο ρόλος σας δεν την περιλαμβάνει: ζητήστε αλλαγή από τον διαχειριστή.")
    P("Η εφαρμογή ανοίγει στα ελληνικά. Με τα κουμπιά ΕΛ και EN πάνω δεξιά αλλάζετε γλώσσα και η επιλογή σας κρατιέται για την επόμενη φορά.")
    P("Το κουμπί «?» πάνω δεξιά ανοίγει σύντομη βοήθεια για την οθόνη που βλέπετε. Στο μενού «Εγχειρίδια» κατεβάζετε αυτό το εγχειρίδιο και το αρχείο ελέγχου αποδοχής.")
    H2("Εγκατάσταση στο κινητό")
    STEPS(["iPhone: ανοίξτε τη διεύθυνση του eSocial στο Safari, πατήστε «Κοινή χρήση» και μετά «Προσθήκη στην οθόνη Αφετηρίας».",
           "Android: ανοίξτε τη διεύθυνση στο Chrome, πατήστε το μενού με τις τρεις τελείες και μετά «Εγκατάσταση εφαρμογής».",
           "Το εικονίδιο του eSocial εμφανίζεται στην αρχική οθόνη του κινητού και ανοίγει σαν κανονική εφαρμογή."])
    P("Στο κινητό οι βασικές οθόνες βρίσκονται στη γραμμή κάτω: Αρχική, Ημερολόγιο, Νέα, Εγκρίσεις και Αρχεία. Οι υπόλοιπες είναι στο μενού πάνω αριστερά. Το ημερολόγιο εμφανίζεται ως λίστα ανά ημέρα. Η φωτογραφία ή το βίντεο ανεβαίνει απευθείας από την κάμερα ή τη συλλογή του κινητού.")
    SHOT("mobile_el.png", "Εικόνα 1. Η Επισκόπηση στο κινητό", width=5.2)

    H1("3. Η Επισκόπηση δείχνει τι χρειάζεται προσοχή")
    P("Στο πάνω μέρος βλέπετε πόσες αναρτήσεις βγαίνουν τις επόμενες επτά ημέρες, πόσες περιμένουν έγκριση, πόσα πρόχειρα έχετε και πόσες ημέρες της εβδομάδας δεν έχουν καμία ανάρτηση. Δεξιά, στο «Χρειάζονται προσοχή», εμφανίζονται συγκαταθέσεις που έληξαν ή λήγουν σε 30 ημέρες, αναρτήσεις που σας επιστράφηκαν και αναρτήσεις που βγαίνουν σε λιγότερο από 24 ώρες χωρίς έγκριση. Πατήστε μια ανάρτηση για να την ανοίξετε.")
    SHOT("overview_el.png", "Εικόνα 2. Επισκόπηση")

    H1("4. Πώς γράφετε και υποβάλλετε μια ανάρτηση")
    STEPS(["Πατήστε «Νέα ανάρτηση».",
           "Επιλέξτε τους λογαριασμούς. Είναι ομαδοποιημένοι ανά νοσοκομείο. Όπου το δίκτυο έχει περισσότερες μορφές, διαλέξτε μία: ανάρτηση, Story, Reel, carousel, Shorts ή έγγραφο.",
           "Γράψτε το κείμενο στα ελληνικά ή ξεκινήστε από πρότυπο (βλέπε πιο κάτω). Το αγγλικό κείμενο είναι προαιρετικό. Ο μετρητής δείχνει το όριο χαρακτήρων του πιο αυστηρού δικτύου που επιλέξατε.",
           "Ορίστε ημερομηνία και ώρα. Το «Καλύτερη ώρα» προτείνει ημέρα και ώρα για το πρώτο δίκτυο. Η πρόταση είναι ενδεικτική μέχρι να εισαχθούν αρκετά στατιστικά.",
           "Αν η ανάρτηση ανήκει σε εκστρατεία, επιλέξτε την. Το «Προσθήκη hashtags» βάζει τα hashtags της εκστρατείας στο κείμενο.",
           "Προσθέστε εικόνες, βίντεο ή έγγραφα (ενότητα 5).",
           "Σημειώστε τους τρεις ελέγχους: δεν υπάρχουν προσωπικά δεδομένα ή δεδομένα υγείας, οι ιατρικές αναφορές έχουν ελεγχθεί, η ανάρτηση αφορά το σωστό νοσοκομείο.",
           "Αν το κείμενο έχει ιατρικό ισχυρισμό, αναφέρεται σε ασθενή ή αφορά ευαίσθητο θέμα, σημειώστε και το τέταρτο πλαίσιο. Η ανάρτηση θα χρειαστεί δεύτερη έγκριση.",
           "Πατήστε «Υποβολή για έγκριση». Οι υπεύθυνοι έγκρισης ειδοποιούνται με email."])
    P("Το κουμπί υποβολής ενεργοποιείται μόνο όταν δεν υπάρχει κανένα εμπόδιο. Τα εμπόδια φαίνονται στο κίτρινο πλαίσιο δίπλα στο κουμπί, π.χ. «Instagram: χρειάζεται εικόνα ή βίντεο» ή «Η συγκατάθεση έληξε». Δεξιά βλέπετε πώς θα φαίνεται η ανάρτηση σε κάθε δίκτυο. Με το «Αποθήκευση ως πρόχειρο» συνεχίζετε αργότερα.")
    SHOT("compose_el.png", "Εικόνα 3. Σύνταξη ανάρτησης με προεπισκόπηση ανά δίκτυο")
    NOTE("Αν αλλάξετε οτιδήποτε σε ανάρτηση που έχει υποβληθεί ή εγκριθεί, και όχι μόνο την ημερομηνία, η ανάρτηση παίρνει νέα έκδοση και επιστρέφει για έγκριση.")
    H2("Σύντομος σύνδεσμος")
    P("Όταν η ανάρτηση παραπέμπει σε ιστοσελίδα, πατήστε «Σύντομος σύνδεσμος» και γράψτε τη διεύθυνση. Το eSocial προσθέτει στη διεύθυνση τα στοιχεία της εκστρατείας (utm), βάζει στο κείμενο έναν σύντομο σύνδεσμο και μετρά πόσες φορές πατήθηκε.")
    H2("Πρότυπα αναρτήσεων")
    P("Στο «Ξεκινήστε από πρότυπο» υπάρχουν έτοιμα κείμενα για αναρτήσεις που επαναλαμβάνονται: θέσεις εργασίας, ανακοίνωση για υπηρεσία, αλλαγή ωραρίου Εξωτερικών Ιατρείων, εκδήλωση, αιμοδοσία και άλλα. Ό,τι βρίσκεται σε αγκύλες, π.χ. [ημερομηνία], το συμπληρώνετε εσείς. Η ανάρτηση δεν υποβάλλεται όσο μένουν αγκύλες στο κείμενο.")
    H2("Ο βοηθός σύνταξης")
    P("Ο βοηθός γράφει πρόχειρο από μια σύντομη περιγραφή, μεταφράζει στα αγγλικά, συντομεύει το κείμενο, προτείνει hashtags και ελέγχει το κείμενο για ιατρικούς ισχυρισμούς και προσωπικά δεδομένα. Ο βοηθός μόνο προτείνει. Τίποτα δεν μπαίνει στην ανάρτηση αν δεν πατήσετε «Χρήση», και ό,τι γράφει το διαβάζετε πριν από την υποβολή.")
    P("Τα κουμπιά «Μετάφραση στα αγγλικά», «Πιο σύντομο», «Hashtags» και «Έλεγχος κειμένου» δουλεύουν πάνω σε ό,τι έχετε γράψει στο πεδίο «Κείμενο στα ελληνικά». Αν το πεδίο είναι κενό, ο βοηθός σάς ζητά να γράψετε πρώτα το κείμενο.")
    P("Όταν η ανάρτηση έχει εικόνες, εμφανίζονται δύο ακόμη κουμπιά. Το «Κείμενο από τις εικόνες» διαβάζει τις εικόνες και προτείνει κείμενο στα ελληνικά. Το «Έλεγχος κειμένου και εικόνων» ελέγχει μαζί το κείμενο και ό,τι γράφουν ή δείχνουν οι εικόνες. Κάτω από την απάντηση φαίνεται πόσες εικόνες διάβασε ο βοηθός.")
    P("Οι εικόνες στέλνονται στον βοηθό μόνο όταν πατήσετε ένα από αυτά τα δύο κουμπιά, και έως έξι κάθε φορά. Όσες έχουν δηλωθεί στη βιβλιοθήκη ότι δείχνουν αναγνωρίσιμα πρόσωπα δεν στέλνονται ποτέ. Αν μια εικόνα γράφει ονόματα ή άλλα προσωπικά δεδομένα, όπως μια ευχαριστήρια επιστολή, μην τη στείλετε στον βοηθό χωρίς να το έχετε συμφωνήσει με τον Υπεύθυνο Προστασίας Δεδομένων.")
    NOTE("Όσο ο βοηθός δεν έχει συνδεθεί, η οθόνη γράφει «Δοκιμαστική λειτουργία» και οι απαντήσεις του είναι έτοιμα δείγματα.")

    H1("5. Πώς ανεβάζετε αρχεία και καταγράφετε τη συγκατάθεση")
    P("Κάθε αρχείο μπαίνει πρώτα στη βιβλιοθήκη, ώστε η περιγραφή και η συγκατάθεση να το ακολουθούν σε κάθε ανάρτηση. Το όριο είναι 4 GB ανά αρχείο.")
    STEPS(["Στη σύνταξη πατήστε «Ανέβασμα από τη συσκευή», ή στη βιβλιοθήκη «Ανέβασμα αρχείου».",
           "Πατήστε «Επιλογή αρχείων» και διαλέξτε ένα ή περισσότερα αρχεία. Με το «Προσθήκη κι άλλων αρχείων» προσθέτετε και άλλα χωρίς να χαθούν τα προηγούμενα. Τα αρχεία εμφανίζονται σε αριθμημένη λίστα, και με το «Αφαίρεση» βγάζετε όποιο δεν θέλετε.",
           "Γράψτε τίτλο και περιγραφή στα ελληνικά. Η περιγραφή είναι υποχρεωτική, γιατί τη διαβάζουν όσοι δεν βλέπουν την εικόνα. Η αγγλική περιγραφή είναι προαιρετική.",
           "Επιλέξτε νοσοκομείο και, αν θέλετε, ετικέτες για την αναζήτηση.",
           "Δηλώστε αν εικονίζονται πρόσωπα που αναγνωρίζονται. Αν ναι, ανεβάστε το υπογεγραμμένο έντυπο συγκατάθεσης και ορίστε έως πότε ισχύει.",
           "Στα βίντεο σημειώστε ότι οι υπότιτλοι είναι ενσωματωμένοι ή ανεβάστε αρχείο .srt ή .vtt.",
           "Πατήστε «Αποθήκευση στη βιβλιοθήκη»."])
    P("Όταν ανεβάζετε πολλά αρχεία μαζί, για παράδειγμα τις εικόνες μιας ανάρτησης με περισσότερες από μία εικόνες, όλα παίρνουν την ίδια περιγραφή, το ίδιο νοσοκομείο και την ίδια δήλωση για πρόσωπα. Ο τίτλος αριθμείται μόνος του (1/3, 2/3, 3/3) και τα αρχεία μπαίνουν στην ανάρτηση με τη σειρά της λίστας. Αν κάποιο αρχείο χρειάζεται δική του περιγραφή ή συγκατάθεση, ανεβάστε το χωριστά. Αν ένα αρχείο δεν ανέβει, τα υπόλοιπα μένουν και το μήνυμα γράφει ποιο απέτυχε.")
    P("Δίπλα σε κάθε συνημμένο της ανάρτησης φαίνεται σε ποια δίκτυα δημοσιεύεται κανονικά, σε ποια μπαίνει ως σύνδεσμος λήψης και σε ποια δεν υποστηρίζεται. Ένα PDF, για παράδειγμα, εμφανίζεται ως έγγραφο στο LinkedIn και ως σύνδεσμος στο Facebook.")
    P("Τα βίντεο που δεν είναι MP4 ή MOV μετατρέπονται σε MP4 και οι φωτογραφίες HEIC του iPhone σε JPG. Η μετατροπή γίνεται μόνη της μέσα σε λίγα λεπτά και το αρχικό αρχείο διατηρείται.")
    P("Τα εγκεκριμένα λογότυπα, πλαίσια και πρότυπα σημειώνονται ως «Γραφιστικό υλικό του ΟΚΥπΥ» όταν ανεβαίνουν. Το φίλτρο «Γραφιστικό υλικό» στη βιβλιοθήκη δείχνει μόνο αυτά.")
    SHOT("library_el.png", "Εικόνα 4. Βιβλιοθήκη πολυμέσων με την κατάσταση της συγκατάθεσης")
    NOTE("Αρχείο με συγκατάθεση που έληξε ή λείπει δεν μπαίνει σε ανάρτηση. Αν ανακληθεί μια συγκατάθεση, ο υπεύθυνος έγκρισης ή ο διαχειριστής διαγράφει το αρχείο. Οι αναρτήσεις που δεν έχουν δημοσιευτεί το χάνουν και επιστρέφουν στον συντάκτη.")

    H1("6. Ημερολόγιο")
    P("Το ημερολόγιο έχει τρεις προβολές: Μήνας, Εβδομάδα και Λίστα. Κάθε ανάρτηση έχει χρώμα ανάλογα με την κατάστασή της και οι παγκόσμιες ημέρες υγείας φαίνονται με πράσινο. Φιλτράρετε ανά δίκτυο, λογαριασμό, νοσοκομείο, εκστρατεία και κατάσταση, ή βλέπετε μόνο τις δικές σας αναρτήσεις.")
    P("Για να αλλάξετε ημερομηνία, σύρετε την ανάρτηση σε άλλη ημέρα ή ανοίξτε την και αλλάξτε την ημερομηνία εκεί. Αν είχε ήδη εγκριθεί, επιστρέφει για νέα έγκριση.")
    SHOT("calendar_el.png", "Εικόνα 5. Ημερολόγιο σε προβολή εβδομάδας")

    H1("7. Έγκριση αναρτήσεων")
    P("Στην οθόνη «Εγκρίσεις» ο υπεύθυνος έγκρισης βλέπει όσες αναρτήσεις περιμένουν, με το κείμενο, τα συνημμένα, την κατάσταση της συγκατάθεσης και το τι άλλαξε από την προηγούμενη έκδοση.")
    STEPS(["Πατήστε «Έγκριση» αν η ανάρτηση είναι σωστή.",
           "Αν χρειάζεται διόρθωση, πατήστε «Ζητήστε αλλαγές» και γράψτε τι πρέπει να αλλάξει. Ο συντάκτης ειδοποιείται με email και βλέπει το σχόλιο στο ιστορικό της ανάρτησης.",
           "Αν η ανάρτηση δεν πρέπει να βγει, πατήστε «Απόρριψη» και γράψτε τον λόγο."])
    P("Κανείς δεν εγκρίνει δική του ανάρτηση. Αν μια ανάρτηση βγαίνει σε λιγότερο από 24 ώρες και δεν έχει εγκριθεί, οι υπεύθυνοι έγκρισης και ο συντάκτης λαμβάνουν υπενθύμιση με email.")
    SHOT("approvals_el.png", "Εικόνα 6. Αναρτήσεις που περιμένουν έγκριση")
    H2("Δεύτερη έγκριση για ευαίσθητα θέματα")
    P("Η ανάρτηση που έχει σημειωθεί ως ευαίσθητη χρειάζεται δύο εγκρίσεις, από δύο διαφορετικούς υπεύθυνους έγκρισης.")
    H2("Μετά την έγκριση")
    P("Το eSocial δεν δημοσιεύει ακόμη στα δίκτυα. Όταν ανεβάσετε την εγκεκριμένη ανάρτηση στο δίκτυο, ανοίξτε την στο eSocial και πατήστε «Σήμανση ως δημοσιευμένη». Από εκείνη τη στιγμή η ανάρτηση τηρείται ως αρχείο και δεν αλλάζει ούτε διαγράφεται. Όταν ενεργοποιηθεί η σύνδεση με το eArchive, η ανάρτηση καταχωρίζεται εκεί μαζί με το ιστορικό εγκρίσεων, και ο αριθμός καταχώρισης εμφανίζεται στο ιστορικό της.")

    H1("8. Εκστρατείες")
    P("Η οθόνη «Εκστρατείες» δείχνει χρονοδιάγραμμα όλων των εκστρατειών και μία κάρτα για καθεμία, με την πρόοδο προς τον στόχο, τον χρόνο που πέρασε και τη δαπάνη.")
    STEPS(["Πατήστε «+ Νέα εκστρατεία».",
           "Συμπληρώστε όνομα, σκοπό, ημερομηνίες και κατάσταση. Ορίστε τι μετράτε (χρήστες που είδαν, αλληλεπιδράσεις ή κλικ σε συνδέσμους) και τον αριθμό του στόχου.",
           "Επιλέξτε λογαριασμούς, hashtags και utm_campaign.",
           "Για κάθε δίκτυο με πληρωμένη προώθηση γράψτε προϋπολογισμό, δαπάνη και κλικ από διαφήμιση. Τα ποσά καταχωρίζονται με το χέρι.",
           "Πατήστε «Αποθήκευση». Από την οθόνη της εκστρατείας, το «+ Νέα ανάρτηση» ανοίγει πρόχειρο με τους λογαριασμούς της."])
    P("Η οθόνη της εκστρατείας υπολογίζει το υπόλοιπο του προϋπολογισμού και το κόστος ανά κλικ, και δείχνει αν η εκστρατεία προχωρά πιο γρήγορα ή πιο αργά από το χρονοδιάγραμμα. Η αναφορά της κατεβαίνει σε Excel, PDF, PowerPoint και HTML.")
    SHOT("campaign_el.png", "Εικόνα 7. Οθόνη εκστρατείας με αποτελέσματα ανά δίκτυο")

    H1("9. Στατιστικά και αναφορές")
    P("Τα στατιστικά έρχονται από τα αρχεία που εξάγει κάθε δίκτυο (CSV, Excel ή zip). Τα ανεβάζετε όπως είναι, χωρίς αλλαγές. Η οθόνη δείχνει απήχηση, αλληλεπιδράσεις και κλικ σε συνδέσμους για την περίοδο που επιλέγετε και τα συγκρίνει με άλλη περίοδο.")
    H2("Σύγκριση περιόδων")
    P("Στο πεδίο «Σύγκριση με» ορίζετε με ποια περίοδο συγκρίνονται τα στοιχεία. Αν δεν αλλάξετε κάτι, η σύγκριση γίνεται με την προηγούμενη περίοδο ίδιας διάρκειας.")
    BL(["«Προηγούμενη περίοδο»: οι ίδιες σε αριθμό ημέρες ακριβώς πριν. Για τον Νοέμβριο, οι 30 ημέρες πριν από την 1η Νοεμβρίου.",
         "«Ίδια περίοδο πέρσι»: οι ίδιες ημερομηνίες έναν χρόνο πριν.",
         "«Ημερομηνίες που επιλέγω»: γράφετε εσείς από πότε έως πότε.",
         "«Χωρίς σύγκριση»: η οθόνη δείχνει μόνο την περίοδο."])
    P("Οι κάρτες στο πάνω μέρος δείχνουν τη μεταβολή και, σε παρένθεση, τον αριθμό της περιόδου σύγκρισης. Το κουμπί «Φέτος» ορίζει την περίοδο από την 1η Ιανουαρίου έως σήμερα.")
    P("Ο πίνακας «Σύγκριση ανά δείκτη» έχει μία γραμμή για κάθε δείκτη: αναρτήσεις, απήχηση, εμφανίσεις, αλληλεπιδράσεις και κλικ. Δίπλα δίπλα βλέπετε την περίοδο, την περίοδο σύγκρισης, τη μεταβολή σε αριθμό και τη μεταβολή σε ποσοστό. Όταν συγκρίνετε δύο διαφορετικά έτη, οι στήλες γράφουν τα έτη, για παράδειγμα «2026» και «2025». Η αύξηση φαίνεται με πράσινο και η μείωση με κόκκινο.")
    P("Στο «Ανά λογαριασμό» διαλέγετε έναν δείκτη και βλέπετε τις ίδιες στήλες για κάθε λογαριασμό, με γραμμή συνόλου. Η στήλη «Μερίδιο στη μεταβολή» δείχνει πόσο από τη συνολική μεταβολή οφείλεται σε κάθε λογαριασμό.")
    P("Το γράφημα δείχνει την απήχηση ανά εβδομάδα: η συνεχής γραμμή είναι η περίοδος και η διακεκομμένη η περίοδος σύγκρισης. Όταν η περίοδος ξεπερνά τις 16 εβδομάδες, το γράφημα γίνεται ανά μήνα, με δύο ράβδους για κάθε μήνα, μία για κάθε περίοδο.")
    NOTE("Η σύγκριση στέκει μόνο όταν οι δύο περίοδοι έχουν τα ίδια στοιχεία. Κάτω από τον πίνακα το eSocial γράφει ποιοι λογαριασμοί δεν έχουν στοιχεία σε μία από τις δύο περιόδους. Η μεταβολή % δείχνει «–» όταν η περίοδος σύγκρισης είναι μηδέν ή όταν ο αριθμός της περιόδου είναι πάνω από έντεκα φορές μεγαλύτερος. Συνήθως αυτό σημαίνει ότι για την περίοδο σύγκρισης έχει φορτωθεί μόνο μέρος των αρχείων. Το μερίδιο στη μεταβολή δείχνει «–» όταν οι μεταβολές των λογαριασμών αλληλοεξουδετερώνονται.")
    H2("Εισαγωγή αρχείου στατιστικών")
    STEPS(["Στο δίκτυο, εξαγάγετε τα στατιστικά σε CSV. Στο Meta Business Suite, για παράδειγμα: Insights, Περιεχόμενο, Εξαγωγή δεδομένων.",
           "Στο eSocial πατήστε «+ Εισαγωγή στατιστικών», επιλέξτε τον λογαριασμό και το αρχείο.",
           "Πατήστε «Έλεγχος αρχείου». Βλέπετε πόσες γραμμές διαβάστηκαν, την περίοδο, τα σύνολα και ποιες στήλες χρησιμοποιήθηκαν. Συγκρίνετε τα σύνολα με το αρχείο.",
           "Πατήστε «Αποθήκευση στοιχείων»."])
    P("Αν το eSocial δεν μπορεί να καταλάβει αν οι ημερομηνίες γράφονται ημέρα/μήνας ή μήνας/ημέρα, σας ζητά να το ορίσετε. Τα αρχεία της Meta γράφουν πρώτα τον μήνα. Αν ανεβάσετε ξανά αρχείο για τον ίδιο λογαριασμό και τις ίδιες ημερομηνίες, τα παλιά στοιχεία αντικαθίστανται και δεν μετριούνται δύο φορές.")
    SHOT("import_el.png", "Εικόνα 8. Έλεγχος αρχείου CSV πριν από την αποθήκευση")
    H2("Αναφορές")
    P("Με τα κουμπιά Excel, PDF, PowerPoint και HTML κατεβάζετε την αναφορά της περιόδου, στη γλώσσα που έχετε επιλέξει. Στο Excel όλα τα σύνολα και τα ποσοστά είναι τύποι: με μπλε τα στοιχεία που καταχωρίστηκαν, με μαύρο οι τύποι και με πράσινο οι συνδέσεις με άλλο φύλλο. Η αναφορά περιέχει τη σύγκριση που έχετε επιλέξει στην οθόνη, με τις ίδιες στήλες: περίοδος, περίοδος σύγκρισης, μεταβολή και μεταβολή %. Στο Excel τη βρίσκετε στο φύλλο «Σύγκριση»: τα στοιχεία της περιόδου σύγκρισης είναι γραμμένα με μπλε και οι μεταβολές υπολογίζονται με τύπους. Για μεγάλες περιόδους υπάρχει και το φύλλο «Μήνες». Στο φύλλο «Σύνοψη» τα κελιά ελέγχου πρέπει να δείχνουν 0.")
    NOTE("Η απήχηση είναι το άθροισμα της απήχησης κάθε ανάρτησης. Το ίδιο άτομο μπορεί να μετρηθεί σε περισσότερες από μία αναρτήσεις.")
    SHOT("stats_el.png", "Εικόνα 9. Στατιστικά με τη σύγκριση περιόδων και τα κουμπιά για την αναφορά")
    H2("Αποστολή αναφορών με email")
    P("Στο κάτω μέρος της οθόνης ορίζετε αναφορές που φεύγουν μόνες τους: η εβδομαδιαία κάθε Δευτέρα για την εβδομάδα που πέρασε, η μηνιαία την 1η του μήνα για τον προηγούμενο μήνα. Επιλέγετε μορφές αρχείων, παραλήπτες και σύγκριση: με την προηγούμενη περίοδο, με την ίδια περίοδο πέρσι ή χωρίς σύγκριση. Η επιλογή «Στην ομάδα Μάρκετινγκ» στέλνει σε όλους τους ενεργούς συντάκτες, υπεύθυνους έγκρισης και διαχειριστές. Άλλες διευθύνσεις τις γράφετε μία σε κάθε γραμμή. Με το «Αποστολή τώρα» δοκιμάζετε ότι οι παραλήπτες λαμβάνουν την αναφορά.")
    H2("Σύνδεσμος κοινοποίησης")
    P("Με το «Δημιουργία συνδέσμου» παίρνετε μια διεύθυνση που ανοίγει την αναφορά της περιόδου χωρίς σύνδεση στο eSocial. Η αναφορά ανοίγει με τη σύγκριση που είχατε επιλέξει όταν δημιουργήσατε τον σύνδεσμο. Ορίζετε αν λήγει σε 7, 30 ή 90 ημέρες. Η διεύθυνση εμφανίζεται μία φορά: αντιγράψτε τη αμέσως. Με το «Ακύρωση» ο σύνδεσμος παύει να ανοίγει. Δώστε τον μόνο σε όσους πρέπει να δουν τα στοιχεία.")

    H1("10. Ιδέες")
    P("Στις «Ιδέες» η ομάδα κρατά ιδέες και συνδέσμους σε παραδείγματα άλλων οργανισμών και ψηφίζει όσες αξίζουν. Το «Μετατροπή σε πρόχειρο» ανοίγει πρόχειρη ανάρτηση με το κείμενο της ιδέας.")

    H1("11. Διαχείριση")
    P("Η οθόνη «Διαχείριση» έχει καρτέλες. Κάθε χρήστης βλέπει όσες του επιτρέπει ο ρόλος του.")
    T(["Καρτέλα", "Τι κάνετε εκεί"], [
        ["Χρήστες", "Προσθέτετε ένα άτομο με όνομα χρήστη και προσωρινό κωδικό, και του δίνετε ρόλους. Τον προσωρινό κωδικό τον δίνετε στο άτομο προφορικά ή με ξεχωριστό μήνυμα· το eSocial δεν τον στέλνει και δεν τον εμφανίζει ξανά. Από την «Αλλαγή» ορίζετε νέο προσωρινό κωδικό, όταν κάποιος ξεχάσει τον δικό του ή κλειδωθεί. Βλέπετε ρόλους, νοσοκομείο και τελευταία σύνδεση. Όποιος δεν έχει συνδεθεί για 60 ημέρες ή περισσότερο επισημαίνεται. Η εφαρμογή δεν απενεργοποιεί κανέναν μόνη της: αποφασίζει ο διαχειριστής."],
        ["Ρυθμίσεις συνδέσεων", "Εδώ ορίζετε όσα χρειάζεται το eSocial για να στέλνει email, για τον βοηθό σύνταξης, για την καταχώριση στο eArchive και για τη σύνδεση των χρηστών. Κλειδιά και κωδικοί αποθηκεύονται κρυπτογραφημένα και δεν εμφανίζονται ξανά· η οθόνη δείχνει μόνο αν έχουν οριστεί. Με το κουμπί δοκιμής στέλνετε ένα μήνυμα στον εαυτό σας ή κάνετε μια ερώτηση στον βοηθό, για να δείτε ότι η σύνδεση δουλεύει. Κάθε αλλαγή γράφεται στο ημερολόγιο ελέγχου."],
        ["Λογαριασμοί δικτύων", "Προσθέτετε ή αλλάζετε σελίδες και λογαριασμούς, με τη διεύθυνσή τους και το νοσοκομείο. Ένας λογαριασμός δεν διαγράφεται: απενεργοποιείται. Εδώ προσθέτετε και νοσοκομεία ή μονάδες."],
        ["Δικαιώματα ανά ρόλο", "Ο πίνακας του Παραρτήματος Α, όπως τον εφαρμόζει η εφαρμογή."],
        ["Έλεγχος πρόσβασης", "Κάθε τρίμηνο βγάζετε τη λίστα όσων έχουν πρόσβαση, με ρόλους και τελευταία σύνδεση. Το Μάρκετινγκ την ελέγχει και η επιβεβαίωση καταγράφεται με όνομα και ώρα. Η λίστα κατεβαίνει σε CSV."],
        ["Πρότυπα αναρτήσεων", "Προσθέτετε, αλλάζετε ή βγάζετε από τη χρήση τα έτοιμα κείμενα."],
        ["Αποστολή αναφορών", "Οι ίδιες ρυθμίσεις με την ενότητα 9."],
        ["Ημερολόγιο ελέγχου", "Κάθε δημιουργία, αλλαγή, έγκριση και διαγραφή, με χρήστη και ώρα. Δεν αλλάζει και δεν διαγράφεται. Κατεβαίνει ολόκληρο σε CSV."],
        ["Ημέρες υγείας", "Οι ημέρες που φαίνονται με πράσινο στο ημερολόγιο."]], [4.0, 12.5])
    SHOT("users_el.png", "Εικόνα 10. Χρήστες, με επισήμανση όσων δεν έχουν συνδεθεί πρόσφατα")
    SHOT("templates_el.png", "Εικόνα 11. Πρότυπα αναρτήσεων")
    P("Όποιος δεν χρειάζεται πια πρόσβαση απενεργοποιείται στην καρτέλα «Χρήστες» πριν από την επιβεβαίωση του τριμηνιαίου ελέγχου.")

    H1("12. Τι δεν έχει κατασκευαστεί ακόμη")
    T(["Λειτουργία", "Πότε"], [
        ["Καταχώριση των δημοσιευμένων αναρτήσεων στο eArchive", "Έτοιμη· ενεργοποιείται όταν γίνουν οι ρυθμίσεις"],
        ["Αρχεία από OneDrive και SharePoint", "Έτοιμα, αλλά λειτουργούν μόνο με σύνδεση μέσω Entra ID. Δεν χρησιμοποιούνται προς το παρόν"],
        ["Αρχεία από Canva, Google Drive και Dropbox", "Δεν έχουν κατασκευαστεί"],
        ["Απευθείας δημοσίευση στα δίκτυα, εισερχόμενα (σχόλια και μηνύματα), αυτόματα στατιστικά, αναστολή όλων των δημοσιεύσεων σε κρίση, δαπάνη από τους διαφημιστικούς λογαριασμούς, σελίδα συνδέσμων, ειδοποιήσεις στο κινητό", "Φάση 2"],
        ["Παρακολούθηση αναφορών στον ΟΚΥπΥ στα δίκτυα", "Φάση 3"]], [12.0, 4.5])

    H1("13. Όταν κάτι δεν λειτουργεί")
    T(["Τι βλέπετε", "Τι κάνετε"], [
        ["Το κουμπί «Υποβολή για έγκριση» δεν πατιέται", "Διαβάστε το κίτρινο πλαίσιο δίπλα στο κουμπί και λύστε κάθε εμπόδιο που αναφέρει."],
        ["«Συμπληρώστε τα σημεία του κειμένου που είναι ακόμη σε αγκύλες»", "Το κείμενο προέρχεται από πρότυπο. Αντικαταστήστε κάθε [αγκύλη] με το πραγματικό στοιχείο."],
        ["«Η συγκατάθεση έληξε»", "Ζητήστε νέο υπογεγραμμένο έντυπο ή διαλέξτε άλλο αρχείο από τη βιβλιοθήκη."],
        ["Μια οθόνη ή ένα κουμπί λείπει", "Ο ρόλος σας δεν το περιλαμβάνει. Δείτε το Παράρτημα Α και, αν χρειάζεται, ζητήστε αλλαγή από τον διαχειριστή."],
        ["«Το αρχείο ξεπερνά τα 4 GB»", "Συμπιέστε το βίντεο ή κόψτε το σε μικρότερα μέρη."],
        ["«Η μετατροπή απέτυχε»", "Ανεβάστε το αρχείο ως MP4 ή JPG."],
        ["Η εγκεκριμένη ανάρτηση γύρισε σε «Υπό έγκριση»", "Κάτι άλλαξε στην ανάρτηση. Κάθε αλλαγή μετά την υποβολή χρειάζεται νέα έγκριση."],
        ["Το δεύτερο πάτημα στο «Έγκριση» δεν γίνεται δεκτό", "Η ανάρτηση είναι ευαίσθητη και χρειάζεται έγκριση από δεύτερο υπεύθυνο έγκρισης."],
        ["«Λάθος όνομα χρήστη ή κωδικός» ενώ ο κωδικός είναι σωστός", "Ο λογαριασμός έχει κλειδώσει μετά από πέντε λάθος προσπάθειες. Περιμένετε 15 λεπτά. Αν δεν έχετε προστεθεί στο eSocial, ζητήστε το από τον διαχειριστή."],
        ["Τα σύνολα του CSV δεν ταιριάζουν με το αρχείο", "Ελέγξτε τη μορφή ημερομηνίας και τις στήλες που δεν χρησιμοποιήθηκαν. Μην αποθηκεύσετε και ενημερώστε τον διαχειριστή."]], [6.0, 10.5])
    P(f"Για οτιδήποτε άλλο επικοινωνήστε με τον διαχειριστή του eSocial ({ADMIN}).")

    H1("Παράρτημα Α. Πίνακας δικαιωμάτων")
    P("«✓»: επιτρέπεται. «Δικό του νοσοκομείο»: μόνο για το νοσοκομείο του χρήστη. «Μόνο δικά του»: μόνο για όσα δημιούργησε ο ίδιος. «—»: δεν επιτρέπεται. Ο πίνακας εγκρίθηκε στις 26/11/2026. Οι γραμμές για εισερχόμενα, αναστολή δημοσιεύσεων και σελίδα συνδέσμων αφορούν λειτουργίες της Φάσης 2. Η γραμμή «Αποστολή για εξωτερική έγκριση» δεν χρησιμοποιείται: η εξωτερική έγκριση με σύνδεσμο αφαιρέθηκε την 1η Δεκεμβρίου 2026.")
    rights_table("el")


# ======================================================================= ENGLISH
def english():
    CUR["code"] = "en-GB"
    cover("Part B: English", "eSocial user manual",
          f"For the Communications and Marketing team, hospital contributors and management. Version {VERSION}, {DATE}. It describes the application as built.")
    P("The manual is organised by task. Editors mostly need sections 3 to 6, approvers section 7 and the administrator section 11. What has not been built yet is listed in section 12.")
    NOTE("The names in the figures are roles (“Συντάκτης 1”, “Υπεύθυνος έγκρισης”) and the figures are samples. They are not real people or real results. The hospital pages in the figures are samples too: SHSO has seven accounts today, all at head office (Facebook, Instagram, LinkedIn, X, YouTube, TikTok, Threads).")

    H1("1. Who does what")
    P("Every user has one or more roles. The role sets what they see and what they can change. A user with two roles has the rights of both. The full table is in Annex A.")
    T(["Role", "What they do in practice"], [
        ["Editor", "Writes posts, uploads files, runs campaigns, loads statistics and downloads reports."],
        ["Approver", "Everything an editor does. Approves, rejects or asks for changes, but never on their own post. Deletes files from the library."],
        ["Hospital contributor", "Uploads material for their own hospital. Writes posts only for that hospital's accounts, and there are none today. The role is not in use for now."],
        ["Administrator", "Sets up users, network accounts, post templates and health days. Sees the audit log. Does not approve posts unless also an approver."],
        ["Inbox agent", "Will answer comments and messages once the inbox is live (Phase 2). Today they see the calendar, campaigns and statistics."],
        ["Read-only", "Sees the calendar, campaigns and reports and changes nothing."]], [4.0, 12.5])

    H1("2. Signing in, language and phone")
    P("You sign in with the user name and temporary password the administrator gives you, from a computer on the SHSO network or over VPN. At first sign-in eSocial asks you to set your own password, 8 characters or more. You can change it any time with “Change password”, bottom left. After five wrong attempts the account locks for 15 minutes. If you forget your password, the administrator gives you a new temporary one. Once eSocial is connected to the Organisation's Active Directory, you will sign in with your Windows password. If a screen you expect is missing, your role does not include it: ask the administrator for a change.")
    P("The application opens in Greek. The ΕΛ and EN buttons at the top right change the language, and your choice is kept for next time.")
    P("The “?” button at the top right opens short help for the screen you are on. Under “Manuals” in the menu you can download this manual and the acceptance-test workbook.")
    H2("Installing on a phone")
    STEPS(["iPhone: open the eSocial address in Safari, tap Share, then “Add to Home Screen”.",
           "Android: open the address in Chrome, tap the three-dot menu, then “Install app”.",
           "The eSocial icon appears on the phone's home screen and opens like any other app."])
    P("On a phone the main screens are on the bar at the bottom: Home, Calendar, New, Approvals and Files. The rest are in the menu at the top left. The calendar is shown as a list by day. A photo or video uploads straight from the phone's camera or gallery.")
    SHOT("mobile_en.png", "Figure 1. The Overview on a phone", width=5.2)

    H1("3. The Overview shows what needs attention")
    P("At the top you see how many posts go out in the next seven days, how many are waiting for approval, how many drafts you have and how many days this week have no post at all. On the right, “Needs attention” lists consents that have expired or expire within 30 days, posts returned to you, and posts due within 24 hours that are still not approved. Click a post to open it.")
    SHOT("overview_en.png", "Figure 2. Overview")

    H1("4. How to write and submit a post")
    STEPS(["Click “New post”.",
           "Choose the accounts. They are grouped by hospital. Where a network has more than one format, pick one: post, Story, Reel, carousel, Shorts or document.",
           "Write the Greek text, or start from a template (see below). English text is optional. The counter shows the character limit of the strictest network you chose.",
           "Set the date and time. “Best time” suggests a day and time for the first network. The suggestion is indicative until enough statistics are loaded.",
           "If the post belongs to a campaign, select it. “Add hashtags” puts the campaign's hashtags into the text.",
           "Add images, video or documents (section 5).",
           "Tick the three checks: no personal or health data, medical statements checked, right hospital.",
           "If the text makes a medical claim, refers to a patient or covers a sensitive topic, tick the fourth box as well. The post will need a second approval.",
           "Click “Submit for approval”. The approvers are notified by e-mail."])
    P("The submit button only works when nothing is blocking the post. Blockers are listed in the yellow box next to the button, for example “Instagram: needs an image or video” or “Consent expired”. On the right you see how the post will look on each network. “Save draft” lets you carry on later.")
    SHOT("compose_en.png", "Figure 3. The post editor with a preview for each network")
    NOTE("If you change anything in a post that has been submitted or approved, not just its date, the post gets a new version and goes back for approval.")
    H2("Short link")
    P("When a post points to a web page, click “Short link” and enter the address. eSocial adds the campaign's tags (utm) to the address, puts a short link into the text and counts how many times it is clicked.")
    H2("Post templates")
    P("“Start from a template” offers ready texts for recurring posts: vacancies, a service notice, a change in outpatient clinic hours, an event, blood donation and others. You fill in whatever is in square brackets, for example [date]. A post cannot be submitted while brackets remain in the text.")
    H2("The writing assistant")
    P("The assistant writes a draft from a short description, translates into English, shortens the text, suggests hashtags and checks the text for medical claims and personal data. It only suggests. Nothing goes into the post unless you click “Use this”, and you read whatever it writes before you submit.")
    P("The buttons “Translate to English”, “Shorten”, “Hashtags” and “Check text” work on whatever you have written in the “Greek text” field. If the field is empty, the assistant asks you to write the text first.")
    P("When the post has images, two more buttons appear. “Text from the images” reads the images and suggests a Greek text. “Check text and images” checks the text together with what the images say or show. Under the answer you see how many images the assistant read.")
    P("Images go to the assistant only when you click one of those two buttons, and no more than six at a time. Images marked in the library as showing identifiable people are never sent. If an image carries names or other personal data, a thank-you letter for example, do not send it to the assistant unless this has been agreed with the Data Protection Officer.")
    NOTE("Until the assistant is connected, the screen says “Test mode” and its answers are canned samples.")

    H1("5. How to upload files and record consent")
    P("Every file goes into the library first, so that its description and consent follow it into every post. The limit is 4 GB per file.")
    STEPS(["In the editor click “Upload from this device”, or in the library “Upload file”.",
           "Click “Choose files” and pick one or more files. “Add more files” adds others without losing the earlier ones. The files appear in a numbered list, and “Remove” takes out any you do not want.",
           "Give a title and a Greek description. The description is required, because people who cannot see the image rely on it. An English description is optional.",
           "Choose the hospital and, if you like, tags for searching.",
           "Say whether identifiable people appear. If they do, upload the signed consent form and set the date it is valid until.",
           "For videos, tick that captions are built in, or upload a .srt or .vtt file.",
           "Click “Save to library”."])
    P("When you upload several files together, the images of a multi-image post for example, they all get the same description, the same hospital and the same statement about people. The title is numbered for you (1/3, 2/3, 3/3) and the files go into the post in the order of the list. If a file needs its own description or consent, upload it separately. If one file fails, the others stay and the message names the one that failed.")
    P("Next to each attachment in a post you see where it posts natively, where it goes out as a download link and where it is not supported. A PDF, for example, shows as a document on LinkedIn and as a link on Facebook.")
    P("Videos that are not MP4 or MOV are converted to MP4, and iPhone HEIC photos to JPG. This happens by itself within a few minutes, and the original file is kept.")
    P("Approved logos, frames and templates are marked as “SHSO brand kit” when they are uploaded. The “Brand kit” filter in the library shows only those.")
    SHOT("library_en.png", "Figure 4. The media library with the state of each consent")
    NOTE("A file whose consent has expired or is missing cannot go into a post. If consent is withdrawn, an approver or the administrator deletes the file. Posts that have not been published lose it and go back to the editor.")

    H1("6. Calendar")
    P("The calendar has three views: Month, Week and List. Each post is coloured by status, and health awareness days are in green. Filter by network, account, hospital, campaign and status, or show only your own posts.")
    P("To change a date, drag the post to another day, or open it and change the date there. If it had been approved, it goes back for a new approval.")
    SHOT("calendar_en.png", "Figure 5. The calendar in week view")

    H1("7. Approving posts")
    P("On the “Approvals” screen the approver sees every post that is waiting, with its text, attachments, the state of each consent and what changed since the last version.")
    STEPS(["Click “Approve” if the post is right.",
           "If it needs fixing, click “Request changes” and say what has to change. The editor is notified by e-mail and sees the comment in the post's history.",
           "If the post should not go out, click “Reject” and give the reason."])
    P("Nobody approves their own post. If a post is due within 24 hours and has not been approved, the approvers and the editor get a reminder by e-mail.")
    SHOT("approvals_en.png", "Figure 6. Posts waiting for approval")
    H2("Second approval for sensitive topics")
    P("A post marked as sensitive needs two approvals, from two different approvers.")
    H2("After approval")
    P("eSocial does not publish to the networks yet. Once you have put the approved post on the network, open it in eSocial and click “Mark as published”. From then on the post is kept as a record and cannot be changed or deleted. Once the eArchive connection is switched on, the post is filed there with its approval history, and the filing number shows in its history.")

    H1("8. Campaigns")
    P("The “Campaigns” screen shows a timeline of all campaigns and a card for each, with progress to target, time elapsed and spend.")
    STEPS(["Click “+ New campaign”.",
           "Fill in the name, goal, dates and status. Choose what you measure (people reached, engagements or link clicks) and the target number.",
           "Choose accounts, hashtags and utm_campaign.",
           "For each network with paid promotion, enter the budget, the spend and the paid clicks. These amounts are entered by hand.",
           "Click “Save”. From the campaign's screen, “+ New post” opens a draft with its accounts."])
    P("The campaign screen works out the remaining budget and the cost per click, and shows whether the campaign is ahead of or behind schedule. Its report downloads as Excel, PDF, PowerPoint and HTML.")
    SHOT("campaign_en.png", "Figure 7. A campaign with results by network")

    H1("9. Statistics and reports")
    P("Statistics come from the files each network exports (CSV, Excel or zip). You upload them as they are, unchanged. The screen shows reach, engagements and link clicks for the period you choose and compares them with another period.")
    H2("Comparing periods")
    P("The “Compare with” field sets the period the figures are compared with. If you leave it alone, that is the previous period of the same length.")
    BL(["“Previous period”: the same number of days just before. For November, the 30 days before 1 November.",
         "“Same period last year”: the same dates one year earlier.",
         "“Dates I choose”: you type the start and the end yourself.",
         "“No comparison”: the screen shows the period only."])
    P("The cards at the top show the change and, in brackets, the figure for the comparison period. The “This year” button sets the period from 1 January to today.")
    P("The “Variance by measure” table has one row per measure: posts, reach, impressions, engagements and clicks. Side by side you see the period, the comparison period, the variance as a number and the variance as a percentage. When you compare two different years, the columns carry the years, for example “2026” and “2025”. A rise is green and a fall is red.")
    P("Under “By account” you pick a measure and see the same columns for each account, with a total row. The “Share of variance” column shows how much of the total variance comes from each account.")
    P("The chart shows reach by week: the solid line is the period and the dashed line is the comparison period. When the period is longer than 16 weeks the chart goes by month, with two bars for each month, one per period.")
    NOTE("A comparison only holds when both periods have the same kind of figures. Under the table eSocial lists the accounts that have no figures in one of the two periods. Variance % shows “–” when the comparison period is zero or when the period's figure is more than eleven times larger. That usually means only some of the files for the comparison period have been loaded. Share of variance shows “–” when the accounts' variances cancel each other out.")
    H2("Importing a statistics file")
    STEPS(["On the network, export the statistics as CSV. In Meta Business Suite, for example: Insights, Content, Export data.",
           "In eSocial click “+ Import statistics” and choose the account and the file.",
           "Click “Check the file”. You see how many rows were read, the period, the totals and which columns were used. Compare the totals with the file.",
           "Click “Save the figures”."])
    P("If eSocial cannot tell whether dates are written day/month or month/day, it asks you to say. Meta files put the month first. If you load a file again for the same account and dates, the earlier figures are replaced and nothing is counted twice.")
    SHOT("import_en.png", "Figure 8. Checking a CSV file before saving")
    H2("Reports")
    P("The Excel, PDF, PowerPoint and HTML buttons download the report for the period, in the language you are using. In Excel every total and ratio is a formula: typed figures are blue, formulas black and links to another sheet green. The report carries the comparison you chose on screen, with the same columns: period, comparison period, variance and variance %. In Excel it is on the “Comparison” sheet: the comparison period’s figures are typed in blue and the variances are formulas. Long periods also get a “Months” sheet. On the “Summary” sheet the check cells must read 0.")
    NOTE("Reach is the sum of each post's reach. The same person can be counted in more than one post.")
    SHOT("stats_en.png", "Figure 9. Statistics with the period comparison and the report buttons")
    H2("Reports by e-mail")
    P("At the bottom of the screen you set up reports that go out by themselves: the weekly one every Monday for the week before, the monthly one on the 1st for the month before. You choose the file formats, the recipients and the comparison: with the previous period, with the same period last year, or none. “To the Marketing team” sends to every active editor, approver and administrator. Other addresses go one per line. “Send now” lets you check that the recipients receive the report.")
    H2("Share link")
    P("“Create a link” gives you an address that opens the report for the period without signing in to eSocial. The report opens with the comparison you had chosen when you created the link. You choose whether it expires in 7, 30 or 90 days. The address is shown once: copy it straight away. “Revoke” stops the link from opening. Give it only to people who should see the figures.")

    H1("10. Ideas")
    P("In “Ideas” the team keeps ideas and links to examples from other organisations and votes for the ones worth doing. “Turn into a draft” opens a draft post with the idea's text.")

    H1("11. Administration")
    P("The “Administration” screen has tabs. Each user sees the ones their role allows.")
    T(["Tab", "What you do there"], [
        ["Users", "Add a person with a user name and a temporary password, and give them roles. Pass the temporary password on in person or in a separate message; eSocial does not send it and does not show it again. Under “Edit” you set a new temporary password when someone forgets theirs or gets locked out. See roles, hospital and last sign-in. Anyone who has not signed in for 60 days or more is flagged. The application never switches a user off by itself: the administrator decides."],
        ["Connection settings", "Here you set what eSocial needs to send e-mail, for the writing assistant, for filing in eArchive and for sign-in. Keys and secrets are stored encrypted and are never shown again; the screen only says whether one is set. The test button sends a message to yourself or asks the assistant one question, so you can see the connection works. Every change goes to the audit log."],
        ["Network accounts", "Add or change pages and accounts, with their address and hospital. An account is never deleted: it is switched off. Hospitals and units are added here too."],
        ["Rights by role", "The table in Annex A, as the application enforces it."],
        ["Access review", "Every quarter you produce the list of who has access, with roles and last sign-in. Marketing checks it and the confirmation is recorded with name and time. The list downloads as CSV."],
        ["Post templates", "Add, change or retire the ready texts."],
        ["Reports by e-mail", "The same settings as in section 9."],
        ["Audit log", "Every creation, change, approval and deletion, with user and time. It cannot be changed or deleted. It downloads in full as CSV."],
        ["Health days", "The days shown in green in the calendar."]], [4.0, 12.5])
    SHOT("users_en.png", "Figure 10. Users, with a flag on those who have not signed in recently")
    SHOT("templates_en.png", "Figure 11. Post templates")
    P("Anyone who no longer needs access is switched off on the Users tab before the quarterly review is confirmed.")

    H1("12. What has not been built yet")
    T(["Feature", "When"], [
        ["Filing published posts in eArchive", "Ready; switched on once the settings are made"],
        ["Files from OneDrive and SharePoint", "Ready, but they work only with Entra ID sign-in. Not in use for now"],
        ["Files from Canva, Google Drive and Dropbox", "Not built"],
        ["Publishing straight to the networks, the inbox (comments and messages), automatic statistics, pausing all posts in a crisis, spend from the ad accounts, the link page, phone notifications", "Phase 2"],
        ["Listening for mentions of SHSO on the networks", "Phase 3"]], [12.0, 4.5])

    H1("13. When something doesn't work")
    T(["What you see", "What to do"], [
        ["“Submit for approval” can't be clicked", "Read the yellow box next to the button and clear each blocker it lists."],
        ["“Fill in the parts of the text still in square brackets”", "The text came from a template. Replace every [bracket] with the real detail."],
        ["“Consent expired”", "Get a new signed form, or pick another file from the library."],
        ["A screen or button is missing", "Your role doesn't include it. See Annex A and ask the administrator if you need a change."],
        ["“The file is over the 4 GB limit”", "Compress the video or split it into shorter parts."],
        ["“Conversion failed”", "Upload the file as MP4 or JPG."],
        ["An approved post went back to “In review”", "Something in the post changed. Every change after submission needs a new approval."],
        ["A second click on “Approve” is refused", "The post is sensitive and needs approval from a second approver."],
        ["“Wrong user name or password” although the password is right", "The account has locked after five wrong attempts. Wait 15 minutes. If you have not been added to eSocial, ask the administrator."],
        ["The CSV totals don't match the file", "Check the date format and the columns that were not used. Don't save, and tell the administrator."]], [6.0, 10.5])
    P(f"For anything else, contact the eSocial administrator ({ADMIN}).")

    H1("Annex A. Rights table")
    P("“✓”: allowed. “Own hospital”: only for the user's hospital. “Own items”: only for things they created. “—”: not allowed. The table was approved on 26/11/2026. The rows for the inbox, pausing all posts and the link page cover Phase 2 features. The row “Send for external approval” is not in use: external approval by link was removed on 1 December 2026.")
    rights_table("en")


greek()
doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
english()
doc.core_properties.title = f"eSocial: εγχειρίδιο χρήσης / user manual v{VERSION}"
doc.core_properties.author = "ΟΚΥπΥ / SHSO"
doc.save(OUT)
print("saved", OUT, "| rights rows:", sum(1 for p in PERMS if p[0] != "g"))
