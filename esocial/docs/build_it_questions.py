"""Builds the questions for the IT Department about installing eSocial (Greek), to be sent by e-mail.

    python docs/build_it_questions.py docs/brand_assets docs/eSocial_Erotimata_Pliroforikis.docx

Server facts come from the eFinance session's read-only check of 30/11/2026 and are marked as such.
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
fr = fp.add_run("eSocial: ερωτήματα προς το Τμήμα Πληροφορικής · 01/12/2026   ")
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


def Q(n, title, ask, why, proposal):
    """One question: a heading that states it, what we ask, why, what we propose, and a box for the answer."""
    run(doc.add_heading(level=2), f"{n}. {title}")
    LINE("Τι ρωτάμε:", ask)
    LINE("Γιατί:", why)
    LINE("Τι προτείνουμε:", proposal)
    t = doc.add_table(rows=1, cols=1)
    t.style = "Table Grid"
    c = t.rows[0].cells[0]
    c.text = ""
    run(c.paragraphs[0], "Απάντηση Πληροφορικής:", bold=True, size=9.5, color=BLUE_DEEP)
    c.add_paragraph()
    c.add_paragraph()
    shade(c, "FFFBE6")
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


# ---------------------------------------------------------------- content
run(doc.add_paragraph(), "eSocial: ερωτήματα προς το Τμήμα Πληροφορικής για την εγκατάσταση", bold=True, size=16, color=BLUE_DEEP)
LINE("Προς:", "Τμήμα Πληροφορικής ΟΚΥπΥ")
LINE("Από:", "[ονοματεπώνυμο], Διεύθυνση Οικονομικών")
LINE("Κοινοποίηση:", "Τμήμα Επικοινωνίας και Μάρκετινγκ")
LINE("Ημερομηνία:", "2 Δεκεμβρίου 2026")
doc.add_paragraph()

P("Το eSocial, το εργαλείο με το οποίο το Τμήμα Επικοινωνίας και Μάρκετινγκ θα σχεδιάζει και θα εγκρίνει τις αναρτήσεις του ΟΚΥπΥ στα μέσα κοινωνικής δικτύωσης, είναι έτοιμο για εγκατάσταση στον διακομιστή όπου λειτουργεί το eFinance. "
  "Θα το χρησιμοποιούν τέσσερα άτομα του Μάρκετινγκ, μόνο από το δίκτυο του ΟΚΥπΥ ή το VPN, και λειτουργεί όπως το eFinance. Χρειαζόμαστε την απάντησή σας σε έξι ερωτήματα. Τα δύο πρώτα χρειάζονται για να ξεκινήσει ο έλεγχος. Παρακαλούμε να απαντήσετε πάνω σε αυτό το έγγραφο έως τις [ημερομηνία].")
P("Σε κάθε ερώτημα γράφουμε τι προτείνουμε. Αν συμφωνείτε, αρκεί να γράψετε «συμφωνούμε» κάτω από το ερώτημα.")

run(doc.add_heading(level=1), "Τα ερωτήματα με μια ματιά")
TABLE(["Α/Α", "Θέμα", "Πόσο επείγει"], [
    ["1", "Όνομα και πιστοποιητικό για τη θύρα 8446", "Για να ξεκινήσει ο έλεγχος"],
    ["2", "Δικαίωμα Mail.Send και Client secret για αποστολή email", "Για να ξεκινήσει ο έλεγχος"],
    ["3", "Χώρος στον δίσκο για φωτογραφίες και βίντεο", "Πριν δοθεί σε χρήση"],
    ["4", "Σύνδεση χρηστών μέσω Active Directory, όταν ρυθμιστεί για το eFinance", "Μπορεί να περιμένει"],
    ["5", "Αποθετήριο κώδικα", "Μπορεί να περιμένει"],
    ["6", "Σύνδεση με τα δίκτυα στη Φάση 2", "Για ενημέρωση"]], [1.2, 10.4, 4.8])

run(doc.add_heading(level=1), "Τι έχει ήδη αποφασιστεί")
P("Τα παρακάτω τα αποφάσισε ο υπεύθυνος του έργου την 1η Δεκεμβρίου 2026 και δεν χρειάζονται απάντηση. Τα γράφουμε για ενημέρωση.")
TABLE(["Θέμα", "Απόφαση"], [
    ["Χρήστες", "Τέσσερα άτομα του Μάρκετινγκ, από τον φυλλομετρητή, στο δίκτυο του ΟΚΥπΥ ή μέσω VPN."],
    ["Πρόσβαση από το διαδίκτυο", "Καμία. Η έγκριση από εξωτερικά πρόσωπα με σύνδεσμο αφαιρέθηκε, άρα το eSocial δεν χρειάζεται να φαίνεται εκτός δικτύου."],
    ["Σύνδεση χρηστών", "Προς το παρόν με όνομα χρήστη και κωδικό του eSocial. Όταν ρυθμιστεί το Active Directory για το eFinance, με τον κωδικό των Windows (ερώτημα 4). Δεν χρειάζεται Entra ID."],
    ["Αποστολή email", "Μέσω Microsoft Graph, όπως το eFinance (δικαίωμα εφαρμογής Mail.Send)."],
    ["Βοηθός σύνταξης", "Όπως το eFinance: κλήση στο Anthropic API μέσω του proxy 10.227.56.240, με δικό του κλειδί. Στέλνεται μόνο το κείμενο της ανάρτησης."],
    ["Αρχείο του Οργανισμού", "Οι δημοσιευμένες αναρτήσεις και το ημερολόγιο ελέγχου καταχωρίζονται στο eArchive (πρωτόκολλο ΚΔ, διατήρηση 10 έτη), που λειτουργεί στον ίδιο διακομιστή. Το eSocial κρατά και δικό του νυχτερινό αντίγραφο ασφαλείας."],
    ["Ειδοποιήσεις στο Teams, αρχεία από OneDrive", "Δεν χρησιμοποιούνται προς το παρόν."],
    ["Θύρες", "Εσωτερικά 127.0.0.1:5009 και προς τα έξω 8446 με TLS. Και οι δύο ήταν ελεύθερες στον έλεγχο της 01/12/2026."]], [4.2, 12.2])

run(doc.add_heading(level=1), "Τι εγκαθιστά το eSocial στον διακομιστή")
P("Το eSocial είναι εφαρμογή ιστού. Στη Φάση 1 δεν δημοσιεύει τίποτα στα δίκτυα και δεν συνδέεται με αυτά. Εγκαθίσταται όπως οι υπόλοιπες εφαρμογές του διακομιστή και δεν αγγίζει καμία από αυτές.")
TABLE(["Στοιχείο", "Τι εγκαθιστά το eSocial"], [
    ["Υπηρεσίες systemd", "esocial (εφαρμογή), esocial-worker (μετατροπή αρχείων, υπενθυμίσεις, αποστολή αναφορών, καταχώριση στο eArchive), esocial-backup.timer (νυχτερινό αντίγραφο)"],
    ["Χρήστης συστήματος", "esocial, χωρίς δικαίωμα σύνδεσης"],
    ["Φάκελοι", "/opt/esocial (πρόγραμμα), /etc/esocial (ρυθμίσεις, δικαιώματα 640), /var/lib/esocial (αρχεία), /var/log/esocial, /var/backups/esocial"],
    ["Βάση δεδομένων", "Μία βάση και ένας ρόλος «esocial» στην υπάρχουσα PostgreSQL 16"],
    ["Γλώσσα", "Python 3.11, που υπάρχει ήδη στον διακομιστή. Δεν χρειάζεται Docker ούτε Node"],
    ["nginx", "Ένα δικό του αρχείο site. Το σενάριο εγκατάστασης δεν κάνει reload στον nginx: το βήμα αυτό το κάνει ο υπεύθυνος του έργου, σε ώρα που θα συμφωνήσουμε"],
    ["Επικοινωνία με άλλα συστήματα", "graph.microsoft.com και login.microsoftonline.com απευθείας· api.anthropic.com μέσω του proxy· eArchive στο 127.0.0.1:5011· αργότερα Active Directory με LDAP και StartTLS"]], [3.6, 12.8])
P("Τα στοιχεία για τον διακομιστή προέρχονται από ελέγχους χωρίς αλλαγές που έγιναν στις 30/11 και 01/12/2026. Παρακαλούμε να μας διορθώσετε όπου δεν ισχύουν.")

run(doc.add_heading(level=1), "Ερωτήματα για να ξεκινήσει ο έλεγχος")
Q(1, "Το eSocial χρειάζεται όνομα και πιστοποιητικό",
  "Ποιο όνομα θα έχει το eSocial; Καλύπτει το εσωτερικό πιστοποιητικό (/etc/nginx/ssl/okypy-internal.crt) αυτό το όνομα, και το εμπιστεύονται οι υπολογιστές της ομάδας;",
  "Οι χρήστες γράφουν κωδικό στο eSocial, άρα η σύνδεση πρέπει να είναι κρυπτογραφημένη. "
  "Σήμερα μόνο οι θύρες 8444 και 10443 χρησιμοποιούν το εσωτερικό πιστοποιητικό, και το eFinance λειτουργεί σε απλό HTTP στη διεύθυνση finance.shso.online:8081.",
  "Όνομα social.shso.online στη θύρα 8446, με το εσωτερικό πιστοποιητικό, και εγγραφή DNS προς τον 10.227.56.22. Αν δεν γίνεται, η εφαρμογή λειτουργεί και σε απλό HTTP στη θύρα 8083, αλλά δεν το συνιστούμε.")
Q(2, "Το eSocial στέλνει email μέσω Microsoft Graph",
  "Έχει η καταχώριση εφαρμογής του eSocial το δικαίωμα εφαρμογής Mail.Send, με συγκατάθεση διαχειριστή (admin consent); Μπορείτε να εκδώσετε Client secret;",
  "Η θυρίδα esocial@shso.org.cy και η καταχώριση εφαρμογής (Client ID f795fc86-9606-4cdd-a935-87f56442f8c5) υπάρχουν ήδη. Το eSocial στέλνει ειδοποιήσεις για έγκριση, υπενθύμιση 24 ωρών και αναφορές στατιστικών με συνημμένα έως 3 MB, σε τέσσερα άτομα, όπως το eFinance. Χωρίς το δικαίωμα και το secret τα μηνύματα μόνο καταγράφονται και δεν φεύγουν. Η αποστολή έχει δοκιμαστεί μόνο σε προσομοίωση.",
  "Να επιβεβαιώσετε το Mail.Send, αν γίνεται περιορισμένο με application access policy στη θυρίδα esocial@shso.org.cy. Το Client secret να δοθεί απευθείας στον υπεύθυνο του έργου, που το γράφει ο ίδιος στο αρχείο ρυθμίσεων του διακομιστή. Όχι με email.")

run(doc.add_heading(level=1), "Ερώτημα πριν δοθεί σε χρήση")
Q(3, "Ο δίσκος δεν χωρά τα βίντεο",
  "Μπορεί να δοθεί στο eSocial ξεχωριστός χώρος αποθήκευσης για τον φάκελο /var/lib/esocial και για τα αντίγραφα ασφαλείας; Πόσος χώρος είναι διαθέσιμος;",
  "Στις 30/11/2026 ο δίσκος του διακομιστή ήταν γεμάτος κατά 89%, με περίπου 6,7 GB ελεύθερα από 61 GB. Το eSocial δέχεται αρχεία έως 4 GB το καθένα και κρατά δεύτερο αντίγραφο όσων βίντεο χρειάζονται μετατροπή σε MP4. "
  "Το eArchive δεν δέχεται βίντεο, άρα τα βίντεο μένουν στο eSocial. Εκατό βίντεο των 500 MB, για παράδειγμα, είναι 50 GB, και το αντίγραφο ασφαλείας άλλα τόσα.",
  "Το μέγεθος δεν έχει οριστεί ακόμη: το Μάρκετινγκ θα δώσει πόσα βίντεο ανεβάζει τον χρόνο. Μέχρι τότε το όριο ανά αρχείο θα είναι χαμηλό, π.χ. 200 MB, ώστε ο έλεγχος να γίνει με τον χώρο που υπάρχει. "
  "Παρακαλούμε να μας πείτε τι είναι εφικτό: επέκταση του δίσκου ή ξεχωριστός τόμος.")

run(doc.add_heading(level=1), "Ερωτήματα που μπορούν να περιμένουν")
Q(4, "Αργότερα το eSocial θα ελέγχει τους κωδικούς στο Active Directory",
  "Όταν ρυθμιστεί η σύνδεση του eFinance με το Active Directory, συμφωνείτε να χρησιμοποιήσει το eSocial τις ίδιες ρυθμίσεις (ίδιος domain controller, ίδιο αρχείο CA);",
  "Το Active Directory δεν έχει ρυθμιστεί ακόμη για το eFinance. Μέχρι τότε οι τέσσερις χρήστες του eSocial έχουν δικό τους κωδικό στο eSocial: ο διαχειριστής δίνει έναν προσωρινό, ο χρήστης ορίζει τον δικό του στην πρώτη σύνδεση, και αποθηκεύεται μόνο σε μορφή hash (scrypt). Μετά από πέντε λάθος προσπάθειες ο λογαριασμός κλειδώνει για 15 λεπτά. "
  "Η σύνδεση με το Active Directory είναι γραμμένη όπως του eFinance: απευθείας σύνδεση ως ο ίδιος ο χρήστης (<όνομα>@ihcis.local), με LDAP στη θύρα 389 και StartTLS πριν σταλεί ο κωδικός, και με έλεγχο του πιστοποιητικού. Δεν έχει δοκιμαστεί στον κατάλογο του ΟΚΥπΥ.",
  "Να μας ενημερώσετε όταν ρυθμιστεί για το eFinance, με το όνομα του domain controller και τη διαδρομή του αρχείου CA. Η αλλαγή στο eSocial είναι μία ρύθμιση και δεν χρειάζεται νέα εγκατάσταση.")
Q(5, "Πού κρατιέται ο κώδικας",
  "Υπάρχει αποθετήριο Gitea του I2P στο οποίο πρέπει να μπει ο κώδικας; Με ποια διεύθυνση και ποια πρόσβαση;",
  "Η περιγραφή απαιτήσεων λέει ότι ο κώδικας κρατιέται στο Gitea του I2P. Σήμερα βρίσκεται σε ιδιωτικό αποθετήριο στο GitHub. Από τον διακομιστή η έξοδος SSH στη θύρα 22 είναι κλειστή, οπότε η μεταφορά γίνεται με scp ή με git μέσω HTTPS.",
  "Να μας δώσετε τη διεύθυνση του Gitea και έναν λογαριασμό, και θα μεταφέρουμε εκεί τον κώδικα με όλο το ιστορικό του.")
Q(6, "Στη Φάση 2 το eSocial θα συνδεθεί με τα δίκτυα",
  "Υπάρχει τρόπος να δέχεται ο διακομιστής κλήσεις από το διαδίκτυο σε μία συγκεκριμένη διεύθυνση HTTPS, μέσω reverse proxy ή DMZ;",
  "Στη Φάση 2 το eSocial θα δημοσιεύει απευθείας και θα δέχεται σχόλια και μηνύματα. Η Meta στέλνει τις ειδοποιήσεις της (webhooks) σε διεύθυνση HTTPS που πρέπει να φαίνεται από το διαδίκτυο. Οι εγκρίσεις της Meta παίρνουν εβδομάδες, γι' αυτό ρωτάμε από τώρα. "
  "Πριν από τη Φάση 2 χρειάζεται και εκτίμηση αντικτύπου (DPIA) για τα εισερχόμενα, με τον Υπεύθυνο Προστασίας Δεδομένων.",
  "Για ενημέρωση προς το παρόν. Θα επανέλθουμε με συγκεκριμένο αίτημα όταν προγραμματιστεί η Φάση 2.")

run(doc.add_heading(level=1), "Πώς γίνεται η εγκατάσταση")
P("Ο υπεύθυνος του έργου μεταφέρει στον διακομιστή ένα αρχείο έκδοσης και εκτελεί ο ίδιος, με sudo, ένα σενάριο εγκατάστασης. Το σενάριο ελέγχει τα αποτυπώματα των αρχείων, παίρνει αντίγραφο της βάσης, επανεκκινεί μόνο τις δύο υπηρεσίες του eSocial, ελέγχει ότι η εφαρμογή απαντά και τυπώνει την εντολή επαναφοράς. "
  "Δεν επανεκκινεί και δεν αλλάζει καμία άλλη εφαρμογή. Το σενάριο δεν έχει εκτελεστεί ακόμη στον πραγματικό διακομιστή και μπορούμε να σας το στείλουμε για έλεγχο πριν από την πρώτη χρήση.")
P("Δεν υπάρχει ξεχωριστό περιβάλλον ελέγχου. Ο έλεγχος αποδοχής από τους χρήστες θα γίνει στον ίδιο διακομιστή, με δοκιμαστικά δεδομένα, πριν δοθεί το eSocial σε χρήση.")
P("Για διευκρινίσεις: [ονοματεπώνυμο], [τηλέφωνο], [email].", after=0)

doc.core_properties.title = "eSocial: ερωτήματα προς το Τμήμα Πληροφορικής για την εγκατάσταση"
doc.core_properties.author = "ΟΚΥπΥ, Διεύθυνση Οικονομικών"
doc.save(OUT)
print("saved", OUT)
