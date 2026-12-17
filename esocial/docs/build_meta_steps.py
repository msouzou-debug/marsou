"""Builds the steps for the Meta Business administrator (Head of Marketing) to give eSocial read-only access to the
statistics of the Facebook Page and the Instagram account. Greek, Word.

    python docs/build_meta_steps.py docs/brand_assets docs/eSocial_Vimata_Meta.docx

Menu names are Meta's and change often; the document says so. NOT checked against Meta's live documentation: the
site was not reachable from the build session on 15/12/2026.
"""
import sys

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt

BRAND, OUT = sys.argv[1], sys.argv[2]
sys.path.insert(0, BRAND)
from word_brand import BLUE_DEEP, apply_brand  # noqa: E402

doc = Document()
apply_brand(doc, base_size=11)
st = doc.styles["Normal"]
st.font.name = "Arial"
rf = st.element.get_or_add_rPr().find(qn("w:rFonts"))
if rf is None:
    rf = OxmlElement("w:rFonts")
    st.element.get_or_add_rPr().append(rf)
for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
    rf.set(qn(a), "Arial")
sec = doc.sections[0]
sec.left_margin = sec.right_margin = Cm(2.5)
sec.top_margin = Cm(2.2)
sec.header.paragraphs[0].add_run().add_picture(BRAND + "/logo/okypy_logo_full.png", width=Inches(1.1))


def P(text, bold=False, size=None, color=None, after=8):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = bold
    if size:
        r.font.size = Pt(size)
    if color:
        r.font.color.rgb = color
    lg = OxmlElement("w:lang")
    lg.set(qn("w:val"), "el-GR")
    r._r.get_or_add_rPr().append(lg)
    p.paragraph_format.space_after = Pt(after)




def H(text):
    p = doc.add_heading(level=1)
    r = p.add_run(text)
    r.font.name = "Arial"
    r.font.color.rgb = BLUE_DEEP


def STEPS(items):
    for i, t in enumerate(items, 1):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.8)
        p.paragraph_format.first_line_indent = Cm(-0.8)
        p.paragraph_format.space_after = Pt(5)
        r = p.add_run(f"{i}.  {t}")
        lg = OxmlElement("w:lang")
        lg.set(qn("w:val"), "el-GR")
        r._r.get_or_add_rPr().append(lg)


P("eSocial: πρόσβαση στα στατιστικά του Facebook και του Instagram", bold=True, size=16, color=BLUE_DEEP)
P("Προς: Marinos Shaxiates, Head of Marketing", after=2)
P("Από: Μάριο Σούζου, Διεύθυνση Οικονομικών", after=2)
P("Ημερομηνία: 15 Δεκεμβρίου 2026", after=14)

P("Για να παίρνει το eSocial τα στατιστικά του Facebook και του Instagram μόνο του κάθε βράδυ, χρειάζεται από εσάς ένα κλειδί πρόσβασης με δικαίωμα ανάγνωσης. Το εκδίδετε εσείς, ως διαχειριστής του λογαριασμού ΟΚΥπΥ στο Meta Business, με τα βήματα που ακολουθούν. Υπολογίστε περίπου μισή ώρα.")
P("Το eSocial χρησιμοποιεί το κλειδί μόνο για να διαβάζει στατιστικά και δημόσια σχόλια. Δεν δημοσιεύει, δεν ανοίγει προσωπικά μηνύματα και δεν αλλάζει τίποτα στη σελίδα. Ένα από τα δικαιώματα, το instagram_manage_comments, επιτρέπει τεχνικά και απάντηση σε σχόλια του Instagram· η Meta δεν το δίνει χωριστά για ανάγνωση. Το eSocial δεν το χρησιμοποιεί για απάντηση. Μπορείτε να το ανακαλέσετε όποτε θέλετε από το ίδιο σημείο όπου το εκδώσατε.")

H("Τι χρειάζεται πριν ξεκινήσετε")
P("Να έχετε πλήρη έλεγχο (διαχειριστής) στο Meta Business του ΟΚΥπΥ. Ο λογαριασμός Instagram @okypy.cy να είναι επαγγελματικός και συνδεδεμένος με τη σελίδα του Facebook. Και τα δύο ισχύουν πιθανότατα ήδη, αφού βγάζετε αναφορές από εκεί.")

H("Βήμα 1: δημιουργείτε μια εφαρμογή για το eSocial")
P("Η Meta δίνει πρόσβαση μόνο σε «εφαρμογές». Η εφαρμογή εδώ είναι απλώς μια εγγραφή με όνομα· δεν εγκαθίσταται τίποτα.")
STEPS(["Ανοίξτε τη διεύθυνση developers.facebook.com και συνδεθείτε με τον λογαριασμό με τον οποίο διαχειρίζεστε το Meta Business.",
       "Πατήστε «My Apps» και μετά «Create App».",
       "Δώστε όνομα «eSocial ΟΚΥπΥ» και email επικοινωνίας το δικό σας.",
       "Όταν ρωτήσει για τον σκοπό (use case), επιλέξτε «Other» και στον τύπο «Business».",
       "Στο πεδίο «Business portfolio» επιλέξτε τον λογαριασμό του ΟΚΥπΥ και ολοκληρώστε.",
       "Από τη σελίδα της εφαρμογής, στο «App settings» > «Basic», σημειώστε το App ID. Το App secret δεν το χρειαζόμαστε."])

H("Βήμα 2: δημιουργείτε έναν χρήστη συστήματος")
P("Ο χρήστης συστήματος είναι ένας λογαριασμός για προγράμματα, όχι για άνθρωπο. Έτσι το κλειδί δεν εξαρτάται από τον προσωπικό σας λογαριασμό και δεν παύει να ισχύει αν αλλάξετε κωδικό.")
STEPS(["Ανοίξτε τη διεύθυνση business.facebook.com/settings.",
       "Στο μενού αριστερά: «Users» > «System users» > «Add».",
       "Όνομα «eSocial», ρόλος «Employee». Ο ρόλος αυτός αρκεί για ανάγνωση."])

H("Βήμα 3: του δίνετε πρόσβαση στη σελίδα και στο Instagram")
STEPS(["Επιλέξτε τον χρήστη «eSocial» και πατήστε «Assign assets».",
       "Στην καρτέλα «Pages» επιλέξτε τη σελίδα «Οργανισμός Κρατικών Υπηρεσιών Υγείας - ΟΚΥπΥ» και ενεργοποιήστε μόνο την προβολή επιδόσεων («View Page performance» ή «Insights»).",
       "Στην καρτέλα «Instagram accounts» επιλέξτε το @okypy.cy και ενεργοποιήστε πάλι μόνο την προβολή επιδόσεων.",
       "Στην καρτέλα «Apps» επιλέξτε την εφαρμογή «eSocial ΟΚΥπΥ».",
       "Αποθηκεύστε."])

H("Βήμα 4: εκδίδετε το κλειδί")
STEPS(["Με επιλεγμένο τον χρήστη «eSocial», πατήστε «Generate new token».",
       "Επιλέξτε την εφαρμογή «eSocial ΟΚΥπΥ».",
       "Στη λήξη επιλέξτε «Never», ώστε να μη χρειάζεται ανανέωση κάθε δύο μήνες.",
       "Στα δικαιώματα επιλέξτε μόνο αυτά: pages_show_list, pages_read_engagement, read_insights, instagram_basic, instagram_manage_insights και, για να έρχονται τα δημόσια σχόλια στα Εισερχόμενα του eSocial, pages_read_user_content και instagram_manage_comments.",
       "Πατήστε «Generate token». Το κλειδί εμφανίζεται μία φορά. Αντιγράψτε το σε ένα αρχείο κειμένου στον υπολογιστή σας."])
P("Το κλειδί είναι σαν κωδικός. Μην το στείλετε με email και μην το γράψετε σε συνομιλία. Δώστε το στον Μάριο Σούζου από κοντά ή με τον τρόπο που θα συμφωνήσετε· θα το καταχωρίσει ο ίδιος στο eSocial, όπου αποθηκεύεται κρυπτογραφημένο και δεν εμφανίζεται ξανά.")

H("Αν κάτι δεν είναι όπως το περιγράφουμε")
P("Η Meta αλλάζει συχνά τα ονόματα των μενού, οπότε μια επιλογή μπορεί να λέγεται λίγο διαφορετικά. Τρία σημεία θέλουν προσοχή, και σε όλα σταματήστε και ενημερώστε μας πριν προχωρήσετε:")
STEPS(["Αν η Meta ζητήσει επαλήθευση επιχείρησης (business verification). Είναι διαδικασία με έγγραφα του Οργανισμού και θέλει μερικές ημέρες.",
       "Αν κάποιο δικαίωμα, συνήθως το instagram_manage_insights ή το instagram_manage_comments, εμφανίζεται κλειδωμένο ή ζητά έλεγχο εφαρμογής (App Review). Για εφαρμογή που διαβάζει μόνο τους λογαριασμούς του ίδιου του Οργανισμού κανονικά δεν χρειάζεται, αλλά δεν το έχουμε επιβεβαιώσει.",
       "Αν στο βήμα 3 η εφαρμογή δεν εμφανίζεται στη λίστα ή στο βήμα 4 δεν μπορεί να επιλεγεί. Ίσως χρειάζεται να προστεθεί ένα προϊόν στην εφαρμογή, και θα σας πούμε ποιο."])

H("Τι μας στέλνετε")
P("Το App ID από το βήμα 1 (δεν είναι μυστικό, μπορεί να σταλεί με email) και το κλειδί από το βήμα 4, με ασφαλή τρόπο. Με αυτά τα δύο δοκιμάζουμε τη σύνδεση από το eSocial και σας ενημερώνουμε για το αποτέλεσμα.")

doc.core_properties.title = "eSocial: πρόσβαση στα στατιστικά του Facebook και του Instagram"
doc.core_properties.author = "ΟΚΥπΥ, Διεύθυνση Οικονομικών"
doc.save(OUT)
print("saved", OUT)
