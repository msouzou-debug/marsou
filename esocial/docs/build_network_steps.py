"""Builds the steps for Marketing to open statistics access for LinkedIn, TikTok and X (phase 2a). Greek, Word.

    python docs/build_network_steps.py docs/brand_assets docs/eSocial_Vimata_LinkedIn_TikTok_X.docx

The conditions come from web searches of 15/12/2026 (LinkedIn's pages on learn.microsoft.com, TikTok's scopes
reference, several 2026 guides on X pricing). The networks' own developer sites could not be opened from the build
session, so the document marks what is unconfirmed and tells the reader where to stop and ask.
"""
import os
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

BRAND, OUT = sys.argv[1], sys.argv[2]
sys.path.insert(0, BRAND)
from word_brand import BLUE_DEEP, TEXT, apply_brand  # noqa: E402

doc = Document()
apply_brand(doc, base_size=10.5)
for sn in ("Normal", "Heading 1", "Heading 2"):
    st = doc.styles[sn]
    st.font.name = "Arial"
    rpr = st.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(a), "Arial")
sec = doc.sections[0]
sec.left_margin = sec.right_margin = Cm(2.3)
sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(1.8)
sec.header.paragraphs[0].add_run().add_picture(os.path.join(BRAND, "logo", "okypy_logo_full.png"), width=Inches(1.1))
fp = sec.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
fr = fp.add_run("eSocial: στατιστικά από LinkedIn, TikTok και X · 15/12/2026   ")
fr.font.size, fr.font.color.rgb = Pt(8), TEXT
pg = fp.add_run()
pg.font.size = Pt(8)
for t in ("begin", "instr", "end"):
    el = OxmlElement("w:instrText" if t == "instr" else "w:fldChar")
    if t == "instr":
        el.set(qn("xml:space"), "preserve")
        el.text = "PAGE"
    else:
        el.set(qn("w:fldCharType"), t)
    pg._r.append(el)


def run(p, text, bold=False, size=None, color=None):
    r = p.add_run(text)
    r.bold = bold
    if size:
        r.font.size = Pt(size)
    if color:
        r.font.color.rgb = color
    lg = OxmlElement("w:lang")
    lg.set(qn("w:val"), "el-GR")
    r._r.get_or_add_rPr().append(lg)
    return r


def P(text, after=6):
    p = doc.add_paragraph()
    run(p, text)
    p.paragraph_format.space_after = Pt(after)
    return p


def LINE(label, text):
    p = doc.add_paragraph()
    run(p, label + " ", bold=True)
    run(p, text)
    p.paragraph_format.space_after = Pt(3)


def shade(cell, fill):
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(sh)


def TABLE(headers, rows, widths, size=9.5):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style, t.alignment, t.autofit = "Table Grid", WD_TABLE_ALIGNMENT.CENTER, False
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        c.text = ""
        run(c.paragraphs[0], h, bold=True, size=size, color=RGBColor(255, 255, 255))
        shade(c, "1B75BB")
    hdr = OxmlElement("w:tblHeader")
    hdr.set(qn("w:val"), "true")
    t.rows[0]._tr.get_or_add_trPr().append(hdr)
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            run(cells[i].paragraphs[0], v, size=size)
            if ri % 2 == 1:
                shade(cells[i], "F3F4F5")
    for i, w in enumerate(widths):  # set on the grid as well: Word and LibreOffice read different places
        t.columns[i].width = Cm(w)
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)




def H(text):
    run(doc.add_heading(level=1), text)


def STEPS(items):
    for i, t in enumerate(items, 1):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent, p.paragraph_format.first_line_indent = Cm(0.8), Cm(-0.8)
        p.paragraph_format.space_after = Pt(5)
        run(p, f"{i}.  {t}")


run(doc.add_paragraph(), "eSocial: πρόσβαση στα στατιστικά του LinkedIn, του TikTok και του X", bold=True, size=16, color=BLUE_DEEP)
LINE("Προς:", "Marinos Shaxiates, Head of Marketing")
LINE("Κοινοποίηση:", "Παναγιώτη Δημοσθένους, Μονάδα Στρατηγικού Σχεδιασμού και Μάρκετινγκ")
LINE("Από:", "Μάριο Σούζου, Διεύθυνση Οικονομικών")
LINE("Ημερομηνία:", "15 Δεκεμβρίου 2026")
doc.add_paragraph()

P("Για να παίρνει το eSocial τα στατιστικά του LinkedIn, του TikTok και του X χωρίς αρχεία, κάθε δίκτυο θέλει μια αίτηση από τον Οργανισμό. Οι αιτήσεις γίνονται από όποιον διαχειρίζεται τον αντίστοιχο λογαριασμό. Το LinkedIn και το TikTok τις εξετάζουν και μπορεί να αργήσουν, γι' αυτό αξίζει να ξεκινήσουν τώρα, παράλληλα με τη Meta.")
P("Σε όλα ζητάμε μόνο ανάγνωση στατιστικών. Κανένα από τα βήματα δεν δίνει στο eSocial δικαίωμα να δημοσιεύει ή να διαβάζει μηνύματα.")

H("Τα τρία δίκτυα με μια ματιά")
TABLE(["Δίκτυο", "Κόστος", "Ποιος το κάνει", "Αναμονή", "Τι μας δίνετε"], [
    ["LinkedIn", "Δωρεάν", "Διαχειριστής της σελίδας ΟΚΥπΥ στο LinkedIn", "Έγκριση από το LinkedIn. Δεν δίνει προθεσμία.", "Client ID, και το Client secret με ασφαλή τρόπο"],
    ["TikTok", "Δωρεάν", "Όποιος έχει τον λογαριασμό @okypycy", "Έλεγχος εφαρμογής από το TikTok", "Client key, και το Client secret με ασφαλή τρόπο"],
    ["X", "Χρέωση ανά χρήση. Εκτίμηση: λίγα ευρώ τον μήνα.", "Όποιος έχει τον λογαριασμό @okypycy και κάρτα του Οργανισμού", "Καμία έγκριση. Χρειάζεται τρόπος πληρωμής.", "Τα κλειδιά της εφαρμογής, με ασφαλή τρόπο"]], [2.0, 3.0, 4.2, 3.6, 3.6])

H("LinkedIn")
P("Το LinkedIn δίνει τα στατιστικά σελίδας μέσω του «Community Management API». Είναι δωρεάν, αλλά θέλει αίτηση. Η έγκριση ξεκινά από μια βαθμίδα δοκιμών (Development) με όριο 500 κλήσεων την ημέρα. Για μία σελίδα με μία ενημέρωση κάθε βράδυ το όριο αυτό αρκεί, οπότε δεν χρειάζεται η ανώτερη βαθμίδα.")
STEPS(["Ανοίξτε τη διεύθυνση linkedin.com/developers και συνδεθείτε με λογαριασμό που είναι διαχειριστής (super admin) της σελίδας του ΟΚΥπΥ.",
       "Πατήστε «Create app». Όνομα «eSocial ΟΚΥπΥ». Στο «LinkedIn Page» επιλέξτε τη σελίδα του Οργανισμού. Ανεβάστε το λογότυπο.",
       "Η εφαρμογή πρέπει να είναι καινούργια και να μην έχει άλλο προϊόν. Το LinkedIn δέχεται την αίτηση για τη βαθμίδα δοκιμών μόνο σε τέτοια εφαρμογή.",
       "Στην καρτέλα «Settings» πατήστε «Verify» δίπλα στη σελίδα και επιβεβαιώστε ως διαχειριστής της.",
       "Στην καρτέλα «Products» βρείτε το «Community Management API» και πατήστε «Request access».",
       "Συμπληρώστε τη φόρμα. Στη χρήση γράψτε ότι ο Οργανισμός διαβάζει τα στατιστικά της δικής του σελίδας για εσωτερικές αναφορές, με ένα εσωτερικό εργαλείο, χωρίς τρίτους. Δώστε υπηρεσιακό email και τη διεύθυνση www.shso.org.cy.",
       "Όταν έρθει η έγκριση, από την καρτέλα «Auth» σημειώστε το Client ID και το Client secret."])
P("Το LinkedIn δίνει δώδεκα μήνες για να ολοκληρωθεί η σύνδεση από τη στιγμή της έγκρισης. Αν η αίτηση απορριφθεί, μην υποβάλετε δεύτερη πριν μας ενημερώσετε· οδηγοί τρίτων αναφέρουν ότι η απόρριψη είναι οριστική για τη συγκεκριμένη εφαρμογή και χρειάζεται νέα.")

H("TikTok")
P("Το TikTok δίνει σε μια εφαρμογή τα στοιχεία του λογαριασμού που της δίνει άδεια: ακολούθους, και για κάθε βίντεο προβολές, «μου αρέσει», σχόλια και κοινοποιήσεις. Δεν δίνει τη σειρά ανά ημέρα που έχει το αρχείο Overview, οπότε οι προβολές θα μετρώνται ανά βίντεο.")
STEPS(["Ανοίξτε τη διεύθυνση developers.tiktok.com και συνδεθείτε με τον λογαριασμό @okypycy.",
       "Πατήστε «Manage apps» και μετά «Connect an app». Όνομα «eSocial ΟΚΥπΥ», κατηγορία που ταιριάζει σε οργανισμό υγείας ή δημόσιο φορέα.",
       "Προσθέστε τα προϊόντα «Login Kit» και «Display API».",
       "Στα δικαιώματα (scopes) επιλέξτε μόνο: user.info.basic, user.info.stats, video.list.",
       "Η φόρμα ζητά διεύθυνση ιστοσελίδας, πολιτική απορρήτου και όρους χρήσης. Δώστε τις αντίστοιχες σελίδες του www.shso.org.cy.",
       "Το πεδίο «Redirect URI» θέλει τη διεύθυνση του eSocial. Αφήστε το για το τέλος και ρωτήστε μας τι να γράψετε.",
       "Υποβάλετε για έλεγχο («Submit for review»). Στην περιγραφή γράψτε ό,τι και στο LinkedIn: εσωτερικό εργαλείο αναφορών για τον λογαριασμό του ίδιου του Οργανισμού.",
       "Όταν εγκριθεί, σημειώστε το Client key και το Client secret."])
P("Αν ο λογαριασμός είναι προσωπικός και όχι επαγγελματικός, πείτε το μας πριν ξεκινήσετε. Επηρεάζει ποια στοιχεία δίνει το TikTok.")

H("X")
P("Το X δεν ζητά έγκριση, ζητά πληρωμή. Από τον Φεβρουάριο του 2026 χρεώνει ανά χρήση. Η ανάγνωση μιας δικής σας ανάρτησης κοστίζει περίπου 0,001 δολάρια. Αν το eSocial διαβάζει κάθε βράδυ τις εκατό πιο πρόσφατες αναρτήσεις, το κόστος βγαίνει γύρω στα 3 δολάρια τον μήνα (προκύπτει από 100 αναρτήσεις επί 30 ημέρες). Οι τιμές είναι από οδηγούς τρίτων και θέλουν επιβεβαίωση στη σελίδα τιμών του X πριν δοθεί κάρτα.")
STEPS(["Ανοίξτε τη διεύθυνση developer.x.com και συνδεθείτε με τον λογαριασμό @okypycy.",
       "Δημιουργήστε λογαριασμό προγραμματιστή. Στην περιγραφή χρήσης γράψτε ότι ο Οργανισμός διαβάζει τα στατιστικά των δικών του αναρτήσεων για εσωτερικές αναφορές.",
       "Δείτε τη σελίδα τιμών και επιβεβαιώστε τη χρέωση ανά χρήση. Αν οι τιμές διαφέρουν πολύ από τις παραπάνω, σταματήστε και ενημερώστε μας.",
       "Προσθέστε τρόπο πληρωμής του Οργανισμού και ορίστε ανώτατο μηνιαίο ποσό (spend cap). Προτείνουμε 20 δολάρια, ώστε ένα λάθος να μην κοστίσει.",
       "Δημιουργήστε ένα «Project» και μέσα του μια εφαρμογή «eSocial ΟΚΥπΥ».",
       "Στα δικαιώματα της εφαρμογής επιλέξτε μόνο «Read».",
       "Από την καρτέλα «Keys and tokens» δημιουργήστε τα κλειδιά: API key και secret, Bearer token, Access token και secret."])
P("Η προμήθεια με κάρτα του Οργανισμού μπορεί να θέλει έγκριση δαπάνης. Αν ναι, ο Μάριος Σούζου μπορεί να βοηθήσει με τη διαδικασία στη Διεύθυνση Οικονομικών.")

H("Τα κλειδιά δεν στέλνονται με email")
P("Τα «secret» και τα «token» είναι κωδικοί. Δώστε τα στον Μάριο Σούζου από κοντά ή με τον τρόπο που θα συμφωνήσετε· θα τα καταχωρίσει ο ίδιος στο eSocial, όπου αποθηκεύονται κρυπτογραφημένα. Τα Client ID και Client key δεν είναι μυστικά και μπορούν να σταλούν με email.")

H("Τι δεν έχουμε επιβεβαιώσει")
P("Τα βήματα γράφτηκαν από τη δημόσια τεκμηρίωση και από οδηγούς του 2026, χωρίς να ανοίξουμε εμείς τις σελίδες διαχείρισης των δικτύων. Τα ονόματα των μενού αλλάζουν και μπορεί να διαφέρουν λίγο. Αν κάποιο δίκτυο ζητήσει κάτι που δεν αναφέρεται εδώ, όπως έγγραφα του Οργανισμού, βίντεο επίδειξης ή χρέωση που δεν περιμέναμε, σταματήστε και ενημερώστε μας πριν προχωρήσετε.")

doc.core_properties.title = "eSocial: πρόσβαση στα στατιστικά του LinkedIn, του TikTok και του X"
doc.core_properties.author = "ΟΚΥπΥ, Διεύθυνση Οικονομικών"
doc.save(OUT)
print("saved", OUT)
