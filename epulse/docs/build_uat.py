"""Builds the ePulse UAT workbook (Greek primary, English columns). Scenarios are in uat_scenarios.py.
Usage: python docs/build_uat.py backend/app/static/docs/ePulse_UAT_v1.1.xlsx
Layout taken from eSocial's UAT workbook, so the two read the same way."""
import sys
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.utils import get_column_letter as CL

OUT = sys.argv[1]
F = "Arial"
BLUE_DEEP, BLUE, GREY, LIGHT = "1B75BB", "069FEC", "58595B", "EAEAEA"
f_norm = Font(name=F, size=10); f_bold = Font(name=F, size=10, bold=True)
f_head = Font(name=F, size=10, bold=True, color="FFFFFF"); f_title = Font(name=F, size=14, bold=True, color=BLUE_DEEP)
f_input = Font(name=F, size=10, color="0000FF"); f_link = Font(name=F, size=10, color="008000"); f_note = Font(name=F, size=9, italic=True, color=GREY)
fill_head = PatternFill("solid", fgColor=BLUE_DEEP); fill_grp = PatternFill("solid", fgColor="EAF5FD"); fill_yel = PatternFill("solid", fgColor="FFFF00")
fill_zebra = PatternFill("solid", fgColor="F7F7F7")
wrap = Alignment(wrap_text=True, vertical="top"); center = Alignment(horizontal="center", vertical="top", wrap_text=True)
thin = Side(style="thin", color="D9D9D9"); box = Border(left=thin, right=thin, top=thin, bottom=thin)

RES = ["Επιτυχία", "Αποτυχία", "Μπλοκαρισμένο", "Δεν έγινε"]
PRIO = ["Κρίσιμο", "Υψηλό", "Μεσαίο"]
SEV = ["Κρίσιμο", "Υψηλό", "Μεσαίο", "Χαμηλό"]
DSTAT = ["Ανοιχτό", "Σε διόρθωση", "Προς επανέλεγχο", "Κλειστό"]

import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from uat_scenarios import M, T  # noqa: E402  (the scenario list lives in uat_scenarios.py)

wb = Workbook()
# ------------------------------------------------------------------ Instructions
ws = wb.active; ws.title = "Οδηγίες"
ws["A1"] = "ePulse: έλεγχος αποδοχής από τους χρήστες (UAT)"; ws["A1"].font = f_title
ws["A2"] = "ePulse user acceptance tests (UAT) · v1.1 · 03/12/2026 · για την εφαρμογή όπως κατασκευάστηκε / for the application as built"; ws["A2"].font = f_note
rows = [
 ("Σκοπός / Purpose", "Οι χρήστες του Μάρκετινγκ, ένας χρήστης της Διοίκησης και ο διαχειριστής ελέγχουν ότι το ePulse κάνει ό,τι ζητά η περιγραφή απαιτήσεων (email «RE: WEBSITE REPORT», 03/12/2026), πριν δοθεί σε χρήση. / Marketing users, one Management user and the administrator confirm ePulse does what the brief asks before it is released for use."),
 ("Περιβάλλον / Environment", "Ο διακομιστής των εφαρμογών του ΟΚΥπΥ, πριν δοθεί το ePulse σε χρήση. Δεν υπάρχει ξεχωριστό περιβάλλον ελέγχου. Η φάση v1 γίνεται με δοκιμαστικά δεδομένα, που φέρουν πάντα την ένδειξη DEMO. Η φάση v1b γίνεται όταν συνδεθούν οι πραγματικές πηγές. Το ePulse μόνο διαβάζει: δεν αλλάζει τίποτα στην ιστοσελίδα ή στους λογαριασμούς Google και Meta. Η ενότητα «Χρήση από κινητό» θέλει ένα iPhone και ένα κινητό Android, στο Wi-Fi του ΟΚΥπΥ ή με VPN. / The SHSO e-apps server, before ePulse is released for use. There is no separate test environment. Phase v1 runs on demo data, always labelled DEMO. Phase v1b runs once the real sources are connected. ePulse only reads: it changes nothing on the website or in the Google and Meta accounts. The module “Use on a phone” needs one iPhone and one Android phone, on SHSO Wi-Fi or over VPN."),
 ("Τι συμπληρώνετε / What to fill in", "Μόνο τα κίτρινα κελιά στο φύλλο «Σενάρια»: Αποτέλεσμα, Ελεγκτής, Ημερομηνία, Σχόλια, Αρ. σφάλματος. Τα σφάλματα καταγράφονται στο φύλλο «Σφάλματα». / Only the yellow cells in “Σενάρια”; log defects in “Σφάλματα”."),
 ("Αποτέλεσμα / Result", "Επιτυχία: έγινε ό,τι λέει η στήλη «Αναμενόμενο». Αποτυχία: κάτι διαφορετικό, με αριθμό σφάλματος. Μπλοκαρισμένο: δεν μπορεί να γίνει (π.χ. λείπει προϋπόθεση). Δεν έγινε: δεν έχει ελεγχθεί ακόμη."),
 ("Σοβαρότητα σφάλματος / Severity", "Κρίσιμο: σταματά βασική εργασία, δείχνει λάθος αριθμό σαν σωστό, παρουσιάζει δοκιμαστικά δεδομένα ως πραγματικά ή εκθέτει προσωπικά δεδομένα. Υψηλό: βασική εργασία γίνεται μόνο με παράκαμψη. Μεσαίο: ενοχλεί αλλά υπάρχει εύκολη λύση. Χαμηλό: εμφάνιση ή κείμενο."),
 ("Κριτήρια έναρξης / Entry criteria", "Το ePulse λειτουργεί στον διακομιστή, οι ελεγκτές έχουν λογαριασμούς με τους τρεις ρόλους, το εγχειρίδιο v1.1 είναι διαθέσιμο, οι αυτόματοι έλεγχοι του προγράμματος περνούν και έχουν δημιουργηθεί δοκιμαστικά δεδομένα. Για τη φάση v1b: έχουν δοθεί οι προσβάσεις ανάγνωσης και ο proxy. / ePulse runs on the server, testers have accounts in the three roles, manual v1.1 is available, the build's automated tests pass and demo data has been created. For phase v1b: read access and the proxy are in place."),
 ("Κριτήρια ολοκλήρωσης / Exit criteria", "Τα ίδια με του eSocial (απόφαση 30/11/2026), προς επιβεβαίωση για το ePulse: όλα τα «Κρίσιμο» σενάρια της φάσης με Επιτυχία, κανένα ανοιχτό σφάλμα «Κρίσιμο», τουλάχιστον 95% του συνόλου με Επιτυχία. Η «Σύνοψη» τα υπολογίζει και δείχνει «ΝΑΙ» όταν ισχύουν και τα τρία. Το ποσοστό αλλάζει στο κίτρινο κελί της «Σύνοψης». / Same as eSocial (decided 30/11/2026), to be confirmed for ePulse: every Critical scenario of the phase passes, no Critical defect is open, at least 95% of all scenarios pass. The Summary works these out and shows “ΝΑΙ” when all three hold. The rate can be changed in the yellow cell of the Summary."),
 ("Υπογραφή / Sign-off", "Υπογράφουν ο ιδιοκτήτης από πλευράς υπηρεσίας (Μάρκετινγκ), ο υπεύθυνος του έργου και το Τμήμα Πληροφορικής, στο φύλλο «Σύνοψη»."),
 ("Αυτόματος έλεγχος / Automated check", "Στήλη «Αυτόματος έλεγχος»: δείχνει αν το σενάριο το καλύπτουν ήδη οι αυτόματοι έλεγχοι του προγράμματος (Ναι, Μερικώς, Όχι). Δεν αντικαθιστά τον έλεγχο από τον χρήστη. Τα «Όχι» θέλουν περισσότερη προσοχή. / “Automated check” column: whether the build's automated tests already cover the scenario. It does not replace the user's check. Give the “Όχι” rows the most attention."),
 ("Χρώματα / Colours", "Κίτρινο: συμπληρώνει ο ελεγκτής. Μπλε κείμενο: δεδομένα. Μαύρο: τύποι. Πράσινο: σύνδεση με άλλο φύλλο."),
]
for i, (k, v) in enumerate(rows, start=4):
    ws.cell(i, 1, k).font = f_bold; c = ws.cell(i, 2, v); c.font = f_norm; c.alignment = wrap
    ws.cell(i, 1).alignment = wrap
ws.column_dimensions["A"].width = 30; ws.column_dimensions["B"].width = 110
for i in range(4, 4 + len(rows)): ws.row_dimensions[i].height = 44

# ------------------------------------------------------------------ Scenarios
sc = wb.create_sheet("Σενάρια")
heads = ["Α/Α", "Ενότητα", "Module", "Ρόλος", "Φάση", "Προτεραιότητα", "Προϋποθέσεις", "Βήματα", "Αναμενόμενο αποτέλεσμα", "Test case (EN)", "Expected result (EN)", "Αυτόματος έλεγχος", "Αποτέλεσμα", "Ελεγκτής", "Ημερομηνία", "Σχόλια", "Αρ. σφάλματος"]
widths = [10, 20, 18, 16, 7, 12, 28, 46, 46, 28, 40, 14, 15, 16, 12, 28, 12]
sc["A1"] = "Σενάρια ελέγχου / Test scenarios"; sc["A1"].font = f_title
for j, h in enumerate(heads, 1):
    c = sc.cell(3, j, h); c.font = f_head; c.fill = fill_head; c.alignment = center if j in (1, 5, 6, 12, 13, 15, 17) else wrap
    sc.column_dimensions[CL(j)].width = widths[j-1]
first = 4
for i, t in enumerate(T):
    r = first + i; mod = M[t[0]]
    vals = [f"UAT-{i+1:03d}", mod[0], mod[1], t[1], t[2], t[3], t[4], t[5], t[6], t[7], t[8], t[9], "Δεν έγινε", None, None, None, None]
    for j, v in enumerate(vals, 1):
        c = sc.cell(r, j, v); c.font = f_input if j in (13, 14, 15, 16, 17) else f_norm
        c.alignment = center if j in (1, 5, 6, 12, 13, 15, 17) else wrap; c.border = box
        if j >= 13: c.fill = fill_yel
        elif i % 2: c.fill = fill_zebra
    sc.cell(r, 15).number_format = "DD/MM/YYYY"
last = first + len(T) - 1
# example row note (how to fill)
ex = last + 2
sc.cell(ex, 1, "Παράδειγμα / Example").font = f_bold
for j, v in {13: "Αποτυχία", 14: "Μάρκετινγκ 1", 15: "15/01/2027", 16: "Το μήνυμα εμφανίζεται μόνο στα αγγλικά", 17: "BUG-001"}.items():
    c = sc.cell(ex, j, v); c.font = f_note; c.alignment = wrap
sc.freeze_panes = "B4"; sc.auto_filter.ref = f"A3:{CL(len(heads))}{last}"
dv = DataValidation(type="list", formula1='"' + ",".join(RES) + '"', allow_blank=False); dv.error = "Επιλέξτε από τη λίστα / Choose from the list"
sc.add_data_validation(dv); dv.add(f"M{first}:M{last}")
dvd = DataValidation(type="date", operator="greaterThan", formula1="45658"); dvd.error = "Ημερομηνία ΗΗ/ΜΜ/ΕΕΕΕ"; sc.add_data_validation(dvd); dvd.add(f"O{first}:O{last}")
rng = f"M{first}:M{last}"
sc.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Επιτυχία"'], fill=PatternFill("solid", fgColor="C6EFCE"), font=Font(name=F, color="006100")))
sc.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Αποτυχία"'], fill=PatternFill("solid", fgColor="FFC7CE"), font=Font(name=F, color="9C0006")))
sc.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Μπλοκαρισμένο"'], fill=PatternFill("solid", fgColor="FFEB9C"), font=Font(name=F, color="9C5700")))

# ------------------------------------------------------------------ Defects
df = wb.create_sheet("Σφάλματα")
df["A1"] = "Σφάλματα / Defect log"; df["A1"].font = f_title
dh = ["Αρ. σφάλματος", "Σενάριο", "Ενότητα (αυτόματα)", "Περιγραφή", "Βήματα για αναπαραγωγή", "Σοβαρότητα", "Κατάσταση", "Υπεύθυνος διόρθωσης", "Ημ. καταγραφής", "Ημ. διόρθωσης", "Επανέλεγχος", "Σχόλια"]
dw = [13, 11, 22, 40, 40, 12, 15, 18, 13, 13, 13, 28]
for j, h in enumerate(dh, 1):
    c = df.cell(3, j, h); c.font = f_head; c.fill = fill_head; c.alignment = wrap; df.column_dimensions[CL(j)].width = dw[j-1]
dfirst, dlast = 4, 103
for r in range(dfirst, dlast + 1):
    df.cell(r, 1, f"BUG-{r-dfirst+1:03d}").font = f_norm
    c = df.cell(r, 3, f'=IF(B{r}="","",IFERROR(INDEX(\'Σενάρια\'!$B${first}:$B${last},MATCH(B{r},\'Σενάρια\'!$A${first}:$A${last},0)),"Άγνωστο σενάριο"))')
    c.font = f_link
    for j in (2, 4, 5, 6, 7, 8, 9, 10, 11, 12):
        cc = df.cell(r, j); cc.fill = fill_yel; cc.font = f_input; cc.alignment = wrap; cc.border = box
    df.cell(r, 9).number_format = "DD/MM/YYYY"; df.cell(r, 10).number_format = "DD/MM/YYYY"
df.freeze_panes = "B4"
for col, lst in (("F", SEV), ("G", DSTAT), ("K", RES)):
    d = DataValidation(type="list", formula1='"' + ",".join(lst) + '"', allow_blank=True); df.add_data_validation(d); d.add(f"{col}{dfirst}:{col}{dlast}")
d = DataValidation(type="list", formula1=f"='Σενάρια'!$A${first}:$A${last}", allow_blank=True); df.add_data_validation(d); d.add(f"B{dfirst}:B{dlast}")

# ------------------------------------------------------------------ Summary
sm = wb.create_sheet("Σύνοψη", 1)
sm["A1"] = "Σύνοψη ελέγχου / Test summary"; sm["A1"].font = f_title
sm["A2"] = "Όλα τα κελιά υπολογίζονται από τα φύλλα «Σενάρια» και «Σφάλματα». / Every cell is calculated from the Scenarios and Defects sheets."; sm["A2"].font = f_note
sm["A3"] = "Φάση προς έλεγχο / Phase under test"; sm["A3"].font = f_bold
sm["B3"] = "v1"; sm["B3"].font = f_input; sm["B3"].fill = fill_yel; sm["B3"].alignment = center
pdv = DataValidation(type="list", formula1='"v1,v1b"'); sm.add_data_validation(pdv); pdv.add("B3")
sm["C3"] = "← v1: με δοκιμαστικά δεδομένα, γίνεται τώρα. v1b: με τις πραγματικές συνδέσεις. / v1 on demo data, now. v1b with the real connections"; sm["C3"].font = f_note
S = "'Σενάρια'!"; rs = lambda col: f"{S}${col}${first}:${col}${last}"
hdr = ["Ενότητα / Module", "Σενάρια", "Επιτυχία", "Αποτυχία", "Μπλοκαρισμένο", "Δεν έγινε", "% επιτυχίας"]
for j, h in enumerate(hdr, 1):
    c = sm.cell(5, j, h); c.font = f_head; c.fill = fill_head; c.alignment = center
r = 6
for key in M:
    sm.cell(r, 1, f"{M[key][0]} / {M[key][1]}").font = f_norm
    sm.cell(r, 2, f'=COUNTIFS({rs("B")},"{M[key][0]}",{rs("E")},$B$3)').font = f_link
    for j, res in enumerate(RES, 3):
        sm.cell(r, j, f'=COUNTIFS({rs("B")},"{M[key][0]}",{rs("E")},$B$3,{rs("M")},"{res}")').font = f_link
    c = sm.cell(r, 7, f"=IFERROR(C{r}/B{r},0)"); c.number_format = "0.0%"; c.font = f_norm
    r += 1
tot = r
sm.cell(tot, 1, "Σύνολο / Total").font = f_bold
for j in range(2, 7):
    c = sm.cell(tot, j, f"=SUM({CL(j)}6:{CL(j)}{tot-1})"); c.font = f_bold
c = sm.cell(tot, 7, f"=IFERROR(C{tot}/B{tot},0)"); c.number_format = "0.0%"; c.font = f_bold
for j in range(1, 8): sm.cell(tot, j).fill = PatternFill("solid", fgColor=LIGHT)
# by priority
pr = tot + 2
for j, h in enumerate(["Προτεραιότητα / Priority", "Σενάρια", "Επιτυχία", "Αποτυχία", "Μπλοκαρισμένο", "Δεν έγινε", "% επιτυχίας"], 1):
    c = sm.cell(pr, j, h); c.font = f_head; c.fill = fill_head; c.alignment = center
for k, p in enumerate(PRIO, 1):
    rr = pr + k
    sm.cell(rr, 1, p).font = f_norm
    sm.cell(rr, 2, f'=COUNTIFS({rs("F")},"{p}",{rs("E")},$B$3)').font = f_link
    for j, res in enumerate(RES, 3):
        sm.cell(rr, j, f'=COUNTIFS({rs("F")},"{p}",{rs("E")},$B$3,{rs("M")},"{res}")').font = f_link
    c = sm.cell(rr, 7, f"=IFERROR(C{rr}/B{rr},0)"); c.number_format = "0.0%"
crit_row = pr + 1
# defects
dr = pr + len(PRIO) + 2
D = "'Σφάλματα'!"; drs = lambda col: f"{D}${col}${dfirst}:${col}${dlast}"
for j, h in enumerate(["Σφάλματα / Defects", "Σύνολο", "Ανοιχτά (όχι «Κλειστό»)"], 1):
    c = sm.cell(dr, j, h); c.font = f_head; c.fill = fill_head; c.alignment = center
for k, s in enumerate(SEV, 1):
    rr = dr + k
    sm.cell(rr, 1, s).font = f_norm
    sm.cell(rr, 2, f'=COUNTIFS({drs("F")},"{s}")').font = f_link
    sm.cell(rr, 3, f'=COUNTIFS({drs("F")},"{s}",{drs("G")},"<>Κλειστό")').font = f_link
# exit criteria
ec = dr + len(SEV) + 2
sm.cell(ec, 1, "Κριτήρια ολοκλήρωσης / Exit criteria").font = f_bold
checks = [
 ("Όλα τα «Κρίσιμο» σενάρια της φάσης με Επιτυχία", f'=IF(AND(B{crit_row}>0,C{crit_row}=B{crit_row}),"Ναι","Όχι")'),
 ("Κανένα ανοιχτό σφάλμα «Κρίσιμο»", f'=IF(C{dr+1}=0,"Ναι","Όχι")'),
 ("Τουλάχιστον 95% του συνόλου με Επιτυχία", f'=IF(G{tot}>=$B${ec+5},"Ναι","Όχι")'),
]
for k, (lab, fml) in enumerate(checks, 1):
    sm.cell(ec + k, 1, lab).font = f_norm; c = sm.cell(ec + k, 2, fml); c.font = f_bold; c.alignment = center
sm.cell(ec + 4, 1, "Έτοιμο για υπογραφή / Ready for sign-off").font = f_bold
c = sm.cell(ec + 4, 2, f'=IF(COUNTIF(B{ec+1}:B{ec+3},"Ναι")=3,"ΝΑΙ","ΟΧΙ")'); c.font = Font(name=F, size=12, bold=True); c.alignment = center
sm.cell(ec + 5, 1, "Ελάχιστο ποσοστό επιτυχίας (όπως στο eSocial, προς επιβεβαίωση) / Minimum pass rate (as eSocial, to be confirmed)").font = f_norm
c = sm.cell(ec + 5, 2, 0.95); c.number_format = "0%"; c.font = f_input; c.fill = fill_yel; c.alignment = center
sm.conditional_formatting.add(f"B{ec+1}:B{ec+4}", FormulaRule(formula=[f'OR(B{ec+1}="Ναι",B{ec+1}="ΝΑΙ")'], fill=PatternFill("solid", fgColor="C6EFCE")))
sm.conditional_formatting.add(f"B{ec+1}:B{ec+4}", FormulaRule(formula=[f'OR(B{ec+1}="Όχι",B{ec+1}="ΟΧΙ")'], fill=PatternFill("solid", fgColor="FFC7CE")))
# sign-off
so = ec + 7
for j, h in enumerate(["Υπογραφή / Sign-off", "Ονοματεπώνυμο", "Ημερομηνία", "Υπογραφή"], 1):
    c = sm.cell(so, j, h); c.font = f_head; c.fill = fill_head
for k, who in enumerate(["Υπεύθυνος από πλευράς υπηρεσίας (Στρατηγικός Σχεδιασμός και Μάρκετινγκ)", "Υπεύθυνος έργου", "Τμήμα Πληροφορικής"], 1):
    sm.cell(so + k, 1, who).font = f_norm
    for j in (2, 3, 4):
        cc = sm.cell(so + k, j); cc.fill = fill_yel; cc.font = f_input; cc.border = box
    sm.cell(so + k, 3).number_format = "DD/MM/YYYY"; sm.row_dimensions[so + k].height = 26
for col, w in zip("ABCDEFG", [52, 26, 14, 24, 15, 12, 12]): sm.column_dimensions[col].width = w

for w in wb.worksheets:
    w.sheet_view.showGridLines = False
    w.page_setup.orientation = "landscape"; w.page_setup.paperSize = 9; w.page_setup.fitToWidth = 1; w.page_setup.fitToHeight = 0
    w.sheet_properties.pageSetUpPr.fitToPage = True
wb.save(OUT); print("saved", OUT, "| scenarios:", len(T))
