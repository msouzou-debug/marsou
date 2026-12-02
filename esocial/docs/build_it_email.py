"""Builds the cover e-mail text for the IT questions, as a Word document (Greek).

    python docs/build_it_email.py docs/brand_assets docs/eSocial_Email_Pliroforikis.docx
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


P("Κείμενο email προς το Τμήμα Πληροφορικής", bold=True, size=14, color=BLUE_DEEP)
P("Προς: [διεύθυνση Τμήματος Πληροφορικής]", after=2)
P("Κοινοποίηση: [Τμήμα Επικοινωνίας και Μάρκετινγκ]", after=2)
P("Θέμα: eSocial: έξι ερωτήματα για την εγκατάσταση στον διακομιστή του eFinance", after=2)
P("Συνημμένο: eSocial_Erotimata_Pliroforikis.docx", after=14)
P("Καλημέρα σας,")
P("Το eSocial είναι έτοιμο για εγκατάσταση στον διακομιστή όπου λειτουργεί το eFinance. Θα το χρησιμοποιούν τέσσερα άτομα του Μάρκετινγκ, μόνο από το δίκτυο του ΟΚΥπΥ. Στο συνημμένο θα βρείτε έξι ερωτήματα, με την πρότασή μας στο καθένα, και όσα έχουν ήδη αποφασιστεί.")
P("Για να ξεκινήσει ο έλεγχος χρειαζόμαστε τα δύο πρώτα: ένα όνομα με πιστοποιητικό για τη θύρα 8446 και το δικαίωμα αποστολής email για την καταχώριση εφαρμογής που υπάρχει ήδη. Η σύνδεση με το Active Directory μπορεί να περιμένει μέχρι να ρυθμιστεί για το eFinance.")
P("Παρακαλώ απαντήστε πάνω στο έγγραφο έως τις [ημερομηνία]. Όπου συμφωνείτε, αρκεί να γράψετε «συμφωνούμε» κάτω από το ερώτημα.")
P("Αν θέλετε να δείτε το σενάριο εγκατάστασης πριν από την πρώτη χρήση, σας το στέλνω.")
P("Ευχαριστώ,", after=2)
P("[ονοματεπώνυμο]", after=2)
P("Διεύθυνση Οικονομικών, ΟΚΥπΥ", after=2)
P("[τηλέφωνο]")
doc.core_properties.title = "eSocial: κείμενο email προς το Τμήμα Πληροφορικής"
doc.core_properties.author = "ΟΚΥπΥ, Διεύθυνση Οικονομικών"
doc.save(OUT)
print("saved", OUT)
