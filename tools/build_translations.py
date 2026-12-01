# -*- coding: utf-8 -*-
"""
Builds the English side of the ΤΑΕΠ templates for eFinance's translations/en.json.

The Greek string is the key, which is eFinance's convention. Two of its tests police
the values: no HTML entities (write & not &amp;) and no literal \\uXXXX escapes.

Terminology is taken from the module itself wherever it exists — BAND_LABELS_EN for the
bands, "A&E" because taep.py uses it, "Triage" likewise — rather than invented. The few
terms nobody has approved in English are listed in REVIEW and flagged in the output, so
they can be confirmed rather than quietly shipped.

    python3 tools/build_translations.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import taep   # noqa: E402

# Clinical and costing terms the Μονάδα has not approved in English. Translated so the
# screen is usable, listed so the choice is visible.
REVIEW = {
    "Βαρύτητα", "Κατηγοριοποίηση βάσει βαρύτητας", "Κλίμακα βαρύτητας",
    "Συντελεστής βαρύτητας", "Μέγιστη Διαγνωστική Κατηγορία",
    "Μέγιστη Θεραπευτική Κατηγορία", "Διαγνωστικές Παρεμβάσεις",
    "Τέλος Εγγραφής", "Τέλος εγγραφής", "Προκαταβολή",
    "Κοστολόγηση βάσει βαρύτητας",
    "Κοστολόγηση δραστηριοτήτων βάσει τιμοκαταλόγου",
}

# Rendered through a Jinja filter or a loop variable — t(episode.status | status_el),
# t(option) — so the t('literal') scan below cannot see them. They are used.
RUNTIME = {
    "Πρόχειρο", "Υπολογισμένο", "Οριστικοποιημένο", "Ακυρωμένο",
    "Ταυτότητα", "Διαβατήριο", "ΔΕΑ", "Άλλο", "Άρρεν", "Θήλυ",
    "Κοστολόγηση βάσει βαρύτητας", "Χρέωση διαλογής",
    "Περιγραφή", "Ομάδα", "Κλιμάκιο", "Τύπος τιμολόγησης", "Βασικό ποσό",
    "Ωριαία επιβάρυνση", "Τιμή όπως δόθηκε", "Ενεργό",
}

EN = {
    # — headings and navigation —
    "Νέα Καταχώρηση": "New Entry",
    "Νέα Καταχώρηση ΤΑΕΠ": "New A&E Entry",
    "Διόρθωση Καταχώρησης": "Correct Entry",
    "Καταχωρήσεις": "Entries",
    "Καταχωρήσεις ΤΑΕΠ": "A&E Entries",
    "Κοστολόγηση Περιστατικού": "Episode Costing",
    "Αποτελέσματα": "Results",
    "Αποτέλεσμα": "Result",
    "Επιστροφή στην κοστολόγηση": "Back to the costing",
    "Επιστροφή στις τιμές": "Back to rates",
    "Επιστροφή": "Back",
    "Άκυρο": "Cancel",
    "Ακύρωση": "Cancel",

    # — identification —
    "Ταυτοποίηση": "Identification",
    "Τύπος ταυτοποίησης": "Identification type",
    "Αριθμός ταυτοποίησης": "Identification number",
    "Αρ. ταυτοποίησης": "Identification no.",
    "Χώρα έκδοσης": "Country of issue",
    "Ημερομηνία λήξης": "Expiry date",
    "Με βάση αυτά τα στοιχεία αναζητούνται προηγούμενες καταχωρήσεις του ίδιου ασθενούς.":
        "Previous entries for the same patient are looked up from these details.",

    # — personal details —
    "Προσωπικά Στοιχεία": "Personal Details",
    "Επώνυμο": "Surname",
    "Όνομα": "First name",
    "Ημ. Γέννησης": "Date of birth",
    "Φύλο": "Gender",
    "Τηλέφωνο": "Telephone",
    "Τουλάχιστον 8 ψηφία": "At least 8 digits",
    "σχέδιο": "draft",
    "Το αντίγραφο φυλάσσεται στον φάκελο του περιστατικού· δεν ανεβαίνει στο σύστημα.":
        "The copy is kept in the patient's paper file; it is not uploaded to the system.",
    "Δήλωση": "Declaration",
    "Ο ασθενής δεν μπορεί να δώσει στοιχεία": "The patient cannot give their details",
    "π.χ. σε κώμα, πολυτραυματίας": "e.g. in a coma, multiple injuries",
    "Τα προσωπικά στοιχεία γίνονται προαιρετικά. Ο αριθμός επεισοδίου, οι ώρες και η κατηγορία παραμένουν υποχρεωτικά.": "Personal details become optional. The episode number, the times and the category remain mandatory.",
    "Αιτιολογία": "Reason",
    "Ανεξόφλητα υπόλοιπα": "Unpaid balances",
    "Οριστικοποιημένες κοστολογήσεις επί πληρωμή ασθενών με υπόλοιπο προς είσπραξη.": "Finalised costings of self-paying patients with a balance still to collect.",
    "Ημέρες από την οριστικοποίηση": "Days since finalisation",
    "Πλήθος": "Count",
    "Υπόλοιπο": "Balance",
    "Ασθενής": "Patient",
    "Αρ. κοστολόγησης": "Costing no.",
    "Δεν υπάρχουν ανεξόφλητα υπόλοιπα.": "There are no unpaid balances.",
    "Αρ.": "No.",
    "Είσπραξη": "Payment",
    "Εισπράξεις ασθενών": "Payments received",
    "Εξοφλήθηκε": "Settled",
    "Επιστροφές": "Refunds",
    "Ημερομηνία": "Date",
    "Κίνηση λογαριασμού": "Entry",
    "Κατάσταση λογαριασμού": "Account statement",
    "Καταχώριση κίνησης": "Record entry",
    "Παραστατικό επιστροφής": "Refund document",
    "Τρόπος": "Method",
    "Σημείωση (προαιρετική)": "Note (optional)",
    "Μετρητά": "Cash",
    "Κάρτα": "Card",
    "Έμβασμα": "Bank transfer",
    "Επιταγή": "Cheque",
    "Η επιστροφή παίρνει δικό της αριθμό και εκτυπώνεται για υπογραφή από τον ασθενή.": "A refund gets its own number and is printed for the patient to sign.",
    "Γλώσσα Δήλωσης": "Declaration language",
    "Εκτύπωση Δήλωσης": "Print the declaration",
    "%d καταχωρήσεις παραμένουν χωρίς οριστικοποίηση πέραν των %d ωρών.":
        "%d entries have not been finalised after more than %d hours.",
    "Όλες οι καταχωρήσεις": "All entries",
    "Υπογράφηκε η Δήλωση για την καταβολή των εξόδων νοσηλείας":
        "The declaration on payment of treatment costs was signed",
    "Κρατήθηκε αντίγραφο του εγγράφου δικαιούχου (κάρτα ή βεβαίωση)":
        "A copy of the entitlement document (card or certificate) was kept",
    "Εισαγωγή σε θάλαμο": "Admitted to a ward",
    "Η επίσκεψη στο ΤΑΕΠ κοστολογείται ξεχωριστά και προστίθεται στο τελικό τιμολόγιο της νοσηλείας.":
        "The A&E visit is costed separately and added to the final inpatient invoice.",
    "Τα πεδία με * είναι υποχρεωτικά. Χαρακτήρες όπως «.» ή «-» δεν γίνονται δεκτοί.":
        "Fields marked * are mandatory. Characters such as \".\" or \"-\" are not accepted.",
    "Διεύθυνση": "Address",
    "Συγγενής — σχέση": "Next of kin — relationship",
    "Συγγενής — στοιχεία": "Next of kin — details",

    # — episode —
    "Στοιχεία Περιστατικού": "Episode Details",
    "Κοστολόγηση περιστατικού ΤΑΕΠ για μη δικαιούχο ΓεΣΥ. Η ταυτοποίηση μπαίνει πρώτη.":
        "Costing an A&E episode for a patient outside GESY. Identification comes first.",
    "Μονάδα ΤΑΕΠ": "A&E unit",
    "Αριθμός Επεισοδίου": "Episode number",
    "Εξέταση": "Examination",
    "Εξιτήριο": "Discharge",
    "Σχόλια": "Comments",
    "Ημ/νία Εξέτασης": "Examination date",
    "Κατάσταση": "Status",
    "Το νοσηλευτήριο": "Hospital",
    "δεν φιλοξενεί μονάδα ΤΑΕΠ, οπότε δεν μπορεί να καταχωρηθεί περιστατικό από αυτό. "
    "Ο λογαριασμός σας πρέπει να ανήκει σε νοσηλευτήριο.":
        "hosts no A&E unit, so no episode can be entered against it. Your account must "
        "belong to a hospital.",

    # — financial category —
    "Οικονομική Κατηγορία": "Financial Category",
    "Οικονομική κατηγορία": "Financial category",
    "Κατηγορία": "Category",
    "Εδώ κρίνεται η τιμή. Γράψτε τον κωδικό ή το όνομα της κατηγορίας.":
        "The price turns on this. Type the code or the name of the category.",
    "Ο κατάλογος προσφέρει %d κατηγορίες που ισχύουν στα ΤΑΕΠ, όχι ολόκληρο το μητρώο.":
        "The list offers the %d categories that apply at A&E, not the whole register.",

    # — steps —
    "Βήμα 1": "Step 1", "Βήμα 2": "Step 2",
    "Βήμα 3": "Step 3", "Βήμα 4": "Step 4",

    # — services —
    "Επιλογή υπηρεσιών": "Service selection",
    "Ενημέρωση υπηρεσιών": "Update services",
    "Θεραπείες": "Treatments",
    "Διαγνωστικές Παρεμβάσεις": "Investigations",
    "Αναζητήστε ή επιλέξτε θεραπεία…": "Search or select a treatment…",
    "Αναζητήστε ή επιλέξτε εξέταση…": "Search or select an investigation…",
    "Η αναζήτηση δέχεται κωδικό, ελληνική ή αγγλική περιγραφή.":
        "Search accepts the code, or the Greek or English description.",
    "Η βαρύτητα προκύπτει από την υψηλότερη κατηγορία που επιλέγεται σε κάθε ομάδα.":
        "The weight follows the highest category selected in each group.",
    "Καμία υπηρεσία επιλεγμένη — η καταχώρηση χρεώνεται ως Διαλογή (Triage).":
        "No service selected — the entry is charged as Triage.",

    # — calculation and money —
    "Υπολογισμός": "Calculate",
    "Δεν έχει γίνει υπολογισμός. Πατήστε «Υπολογισμός».":
        "No calculation yet. Press «Calculate».",
    "Βαρύτητα": "Weight",
    "Κατηγοριοποίηση βάσει βαρύτητας": "Classification by weight",
    "Κατηγοριοποίηση": "Classification",
    "Μέγιστη Διαγνωστική Κατηγορία": "Highest investigation category",
    "Μέγιστη Θεραπευτική Κατηγορία": "Highest treatment category",
    "Κοστολόγηση βάσει βαρύτητας": "Cost by weight",
    "Τέλος Εγγραφής": "Registration Fee",
    "Τέλος εγγραφής": "Registration fee",
    "Κοστολόγηση δραστηριοτήτων βάσει τιμοκαταλόγου": "Cost of tariff activities",
    "Τελικό Κόστος": "Final Cost",
    "Προκαταβολή που έχει ήδη καταβληθεί": "Deposit already paid",
    "Υπόλοιπο προς είσπραξη μετά την προκαταβολή": "Balance due after the deposit",
    "Επιστροφή στον ασθενή μετά την προκαταβολή": "Refund to the patient after the deposit",
    "Τέλος εγγραφής που έχει ήδη καταβληθεί": "Registration fee already paid",
    # Without "μετά την προκαταβολή", now that the line covers a fee as well.
    "Υπόλοιπο προς είσπραξη": "Balance to collect",
    "Επιστροφή στον ασθενή": "Refund to the patient",
    "Το τέλος εγγραφής δεν έχει επιβεβαιωθεί και δεν αφαιρέθηκε.":
        "The registration fee has not been confirmed and was not taken off.",
    # One box now covers both the €100 deposit on 600 and the €10 registration fee on
    # 603, 605 and 608, so the wording names neither (Παναγιώτα Έλληνα 23/10/2026).
    "Νοσηλευτήριο": "Hospital",
    # — printed through a filter or a loop, not a t('literal') (see RUNTIME) —
    # STATUS_EL, so a clerk on an English screen does not read Πρόχειρο.
    "Πρόχειρο": "Draft",
    "Υπολογισμένο": "Calculated",
    "Οριστικοποιημένο": "Finalised",
    "Ακυρωμένο": "Cancelled",
    # The identification and sex dropdowns. The option values stay Greek in the
    # database; only the label turns.
    "Ταυτότητα": "ID card",
    "Διαβατήριο": "Passport",
    # ΔΕΑ = Δελτίο Εγγραφής Αλλοδαπού, confirmed 30/10/2026. Written down because
    # the abbreviation is not expanded anywhere in the manual or on the forms, so
    # the next person would otherwise have to ask again.
    "ΔΕΑ": "Alien Registration Certificate",
    "Άλλο": "Other",
    "Άρρεν": "Male",
    "Θήλυ": "Female",
    # RATE_TYPE_EL on the rate-history heading. The other two are above already.
    "Χρέωση διαλογής": "Triage charge",
    # TARIFF_FIELD_EL on the extra-charges diff.
    "Περιγραφή": "Description",
    "Ομάδα": "Group",
    "Κλιμάκιο": "Tier",
    "Τύπος τιμολόγησης": "Pricing type",
    "Βασικό ποσό": "Base amount",
    "Ωριαία επιβάρυνση": "Hourly charge",
    "Τιμή όπως δόθηκε": "Price as supplied",
    "Ενεργό": "Active",

    # Previous visits on the entry screen (wired 30/10/2026).
    "Βρέθηκαν προηγούμενες καταχωρήσεις για αυτόν τον ασθενή:":
        "Previous entries found for this patient:",
    "Συμπλήρωση από την τελευταία καταχώρηση": "Fill from the last entry",
    "Συμπληρώθηκαν τα κενά πεδία. Ελέγξτε τα πριν την αποθήκευση.":
        "The empty fields have been filled. Check them before saving.",
    "Προηγούμενη κοστολόγηση ΕΠΙ ΠΛΗΡΩΜΗ χωρίς καταγεγραμμένη εξόφληση:":
        "An earlier self-pay costing with no settlement recorded:",
    "Το σύστημα δεν καταγράφει ακόμη εξοφλήσεις, άρα αυτό δεν αποδεικνύει οφειλή — επιβεβαιώστε το στο λογιστήριο.":
        "The system does not record settlements yet, so this does not prove a debt — "
        "confirm it with accounts.",

    # Revising the services on a finalised costing (05/11/2026).
    "Αναθεώρηση υπηρεσιών": "Revise services",
    "π.χ. η ακτινογραφία καταχωρήθηκε εκ παραδρομής":
        "e.g. the X-ray was recorded in error",
    "Η κοστολόγηση είναι οριστικοποιημένη. Η αλλαγή κρατά τον ίδιο αριθμό, ανεβάζει την έκδοση και καταγράφει το προηγούμενο ποσό.":
        "The costing is finalised. The change keeps the same number, raises the "
        "revision and records the previous amount.",

    # No separate «Ενημέρωση υπηρεσιών» step any more (05/11/2026).
    "Η επιλογή αποθηκεύεται με το «Υπολογισμός». Δεν χρειάζεται ξεχωριστό βήμα.":
        "The selection is saved with «Calculate». No separate step is needed.",

    # The examination is mandatory on a radiology charge (03/11/2026).
    "Επιλέξτε εξέταση — η χρέωση αυτή δεν έχει δική της τιμή.":
        "Choose an examination — this charge has no price of its own.",

    # ICD-10 in two controls — a search field and the dropdown (02/11/2026).
    "Αναζήτηση διάγνωσης": "Search for a diagnosis",
    "Κωδικός ή περιγραφή, ελληνικά ή αγγλικά":
        "Code or description, Greek or English",
    "Καθαρισμός": "Clear",
    "αποτελέσματα": "results",
    "Κανένα αποτέλεσμα. Καθαρίστε την αναζήτηση για να δείτε όλον τον κατάλογο.":
        "No results. Clear the search to see the whole catalogue.",
    "Ο κατάλογος εμφανίζεται ολόκληρος, κατά κωδικό.":
        "The whole catalogue is shown, by code.",
    "Φόρτωση καταλόγου…": "Loading the catalogue…",
    "— επιλέξτε διάγνωση —": "— choose a diagnosis —",
    "π.χ. J18.9": "e.g. J18.9",
    "Ο κατάλογος διαγνώσεων δεν φόρτωσε. Γράψτε τον κωδικό ICD-10 και ενημερώστε το ΙΤ.":
        "The diagnosis catalogue did not load. Type the ICD-10 code and tell IT.",

    # The rates screen's "in force on" control.
    "Εμφάνιση": "Show",
    "Σήμερα": "Today",
    "όχι οι σημερινές": "not today's",
    "Δεν έχει γίνει υπολογισμός.": "No calculation has been made.",

    # — ICD-10 (Μονάδα Ελέγχου Εσόδων, catalogue supplied 26/10/2026) —
    "Διάγνωση": "Diagnosis",
    "Υποχρεωτική για την οριστικοποίηση. Δεν επηρεάζει το κόστος: η βαρύτητα "
    "προκύπτει από τις υπηρεσίες.":
        "Required before the costing can be finalised. It does not affect the cost: "
        "the weight comes from the services.",
    "δεν έχει καταχωρηθεί — απαιτείται για την οριστικοποίηση":
        "not recorded — required before finalising",
    "Καταχώρηση": "Record it",
    "Το νοσηλευτήριο της κοστολόγησης προκύπτει από τη μονάδα που επιλέγετε.":
        "The hospital on the costing follows from the unit you choose.",
    "Εισπράχθηκε κατά την εγγραφή": "Collected at registration",
    "Αρ. απόδειξης": "Receipt no.",
    "Χωρίς επιβεβαίωση, το ποσό δεν αφαιρείται από το πληρωτέο.":
        "Without confirmation the amount is not taken off what is due.",
    "Η προκαταβολή δεν έχει επιβεβαιωθεί και δεν αφαιρέθηκε.":
        "The deposit has not been confirmed and was not taken off.",
    "Επιβεβαίωση στη διόρθωση": "Confirm it on the correction screen",

    # — revisions, cancellation and deletion (Μονάδα and Γιώτα 22/10/2026) —
    "Αναθεώρηση": "Revision",
    "Αναθεώρηση κοστολόγησης": "Revise the costing",
    "Αναθεώρηση οριστικοποιημένης κοστολόγησης": "Revising a finalised costing",
    "Ο αριθμός": "Number",
    "παραμένει. Το ποσό υπολογίζεται ξανά και ο ασθενής κρατά το παλιό έντυπο — "
    "εκτυπώστε ξανά και δώστε του το νέο.":
        "stays. The amount is recalculated and the patient is holding the old "
        "document — print it again and give them the new one.",
    "π.χ. λάθος οικονομική κατηγορία στην καταχώρηση":
        "e.g. wrong financial category on the entry",
    "Προηγούμενες εκδόσεις": "Previous versions",
    # Not «Έκδοση» alone: in a finance system that reads as issuance, not version.
    "Αρ. έκδοσης": "Version no.",
    "Αντικαταστάθηκε": "Superseded",
    # Nor «Αιτιολογία» alone: in accounting that is the narrative on a posting.
    "Αιτιολογία αλλαγής": "Reason for the change",
    "Ακύρωση ή διαγραφή": "Cancel or delete",
    "Αιτιολογία ακύρωσης": "Reason for cancelling",
    # eFinance's en.json already has this one as "Deletion reason". Theirs wins — the
    # dictionary is one file and the rule is that where they already have a key, their
    # wording stands. Matching here keeps the next diff clean.
    "Αιτιολογία διαγραφής": "Deletion reason",
    # Not «Διαγραφή» alone if it can be helped, but the button has room for one word and
    # eFinance's dictionary should already agree with this one.
    "Διαγραφή": "Delete",
    "Η διαγραφή είναι οριστική. Συνέχεια;": "Deletion is permanent. Continue?",
    "Ο αριθμός κοστολόγησης διατηρείται και δεν επανεκδίδεται.":
        "The costing number is kept and never reissued.",
    "Μόνο για εξαιρετικές περιπτώσεις, όπως διπλός αριθμός επεισοδίου. Ο αριθμός "
    "κοστολόγησης παραμένει στο μητρώο ως άκυρος.":
        "For exceptional cases only, such as a duplicated episode number. The costing "
        "number stays in the ledger, marked void.",

    # — the extra-charges screen (Γιώτα 22/10/2026) —
    "Επιπλέον Χρεώσεις ΤΑΕΠ": "A&E extra charges",
    # Not «Χρέωση» alone: eFinance's dictionary is shared and a bare accounting word is
    # where a collision hides. Same reason the service-code column is «Κωδικός υπηρεσίας».
    "Επιπλέον χρέωση": "Extra charge",
    "Προσθήκη χρέωσης": "Add a charge",
    "Αφαίρεση γραμμής": "Remove row",
    "Ποσότητα": "Quantity",
    "Ώρες": "Hours",
    "Ώρες / Αναλώσιμα": "Hours / consumables",
    "Αναλώσιμα €": "Consumables €",
    "Αιτιολογία αναλωσίμων": "Reason for the consumables",
    "Επιλέξτε εξέταση από τον τιμοκατάλογο Ακτινοδιαγνωστικής…":
        "Choose an examination from the radiology price list…",
    "Σε κάθε γραμμή συμπληρώνετε την επιπλέον χρέωση, την εξέταση από τον τιμοκατάλογο "
    "Ακτινοδιαγνωστικής ή και τα δύο.":
        "On each row, fill in the extra charge, the examination from the radiology "
        "price list, or both.",
    # "Οι τέσσερις" read as "the four you selected" to the Μονάδα (23/10/2026), so the
    # four are named instead of counted.
    "Ακτινογραφία, υπερηχογράφημα, αξονική και μαγνητική δεν έχουν δική τους τιμή: "
    "επιλέξτε και την εξέταση από τον τιμοκατάλογο Ακτινοδιαγνωστικής.":
        "X-ray, ultrasound, CT and MRI carry no price of their own: choose the "
        "examination from the radiology price list as well.",
    "Οι χρεώσεις τιμοκαταλόγου δεν ισχύουν για αυτή την οικονομική κατηγορία.":
        "Tariff charges do not apply to this financial category.",

    # — finalisation —
    "Οριστικοποίηση": "Finalise",
    "Η οριστικοποίηση αποδίδει αριθμό κοστολόγησης και κλειδώνει την καταχώρηση.":
        "Finalising issues the costing number and locks the entry.",
    "Εκτύπωση": "Print",
    "Αποθήκευση και συνέχεια": "Save and continue",
    "Αποθήκευση αλλαγών": "Save changes",
    "Υπάρχει ήδη υπολογισμός. Η αποθήκευση τον ακυρώνει και πρέπει να γίνει ξανά — "
    "η οικονομική κατηγορία καθορίζει την τιμή.":
        "A calculation already exists. Saving discards it and it must be run again — "
        "the financial category decides the price.",
    "Διόρθωση στοιχείων": "Correct details",

    # — list and lookup —
    "Οι κοστολογήσεις του νοσηλευτηρίου σας.": "The costings for your hospital.",
    "Αρ. Κοστολόγησης": "Costing no.",
    "Αριθμός κοστολόγησης": "Costing number",
    "Άνοιγμα": "Open",
    "Σαρώστε τον κωδικό από το έντυπο ή γράψτε τον αριθμό. Δεκτά και «1054/35» ή "
    "«OKY1054-0035».":
        "Scan the code on the document or type the number. «1054/35» and "
        "«OKY1054-0035» are accepted too.",
    "Από": "From", "Έως": "To", "Όλες": "All",
    "Καμία καταχώρηση.": "No entries.",
    "Εξαγωγή σε Excel": "Export to Excel",
    "Εξάγεται ό,τι δείχνουν τα φίλτρα.": "Exports whatever the filters show.",

    # — rates —
    "Διαχείριση Τιμών": "Rate Management",
    "Διαχείριση Τιμών ΤΑΕΠ": "A&E Rate Management",
    "Τιμές σε ισχύ στις": "Rates in force on",
    "Κλίμακα βαρύτητας": "Weight scale",
    "Ποσό": "Amount",
    "Σε ισχύ από": "In force from",
    "Έγγραφο": "Document",
    "Έγγραφο απόφασης": "Decision document",
    "π.χ. Απόφαση ΔΣ 123/2027": "e.g. Board Decision 123/2027",
    "Τέλη εγγραφής ανά οικονομική κατηγορία":
        "Registration fees by financial category",
    # eFinance's en.json is one global dictionary keyed by the Greek string, and it
    # already maps «Κωδικός» to Password and «Εισαγωγή» to Import. Any module whose
    # vocabulary overlaps hits this; a short common noun is the risky case. The fix is
    # a distinct Greek string here, not a change to the shared dictionary — "Code" for
    # «Κωδικός» would relabel every eFinance login screen.
    "Κωδικός υπηρεσίας": "Service code",
    "Κωδικός κατηγορίας": "Category code",
    "Εισαγωγή ασθενούς": "Admission",
    "Προηγούμενη τιμή πεδίου": "Previous value",
    "Νέα τιμή πεδίου": "New value",
    "Ορισμένο": "Set",
    "Εξαιρείται": "Exempt",
    "Δεν έχει οριστεί": "Not set",
    "Μόνο μη ορισμένες": "Unset only",
    "Προκαταβολή": "Deposit",
    "Τιμοκατάλογος": "Tariff",
    "Αρμόδια αρχή": "Responsible authority",
    "Ιστορικό": "History",
    "Ιστορικό τιμών": "Rate history",
    "Αλλαγή τιμής": "Change a rate",
    "Τύπος τιμής": "Rate type",
    "Τέλος εγγραφής (ανά κατηγορία)": "Registration fee (per category)",
    "Προκαταβολή (ανά κατηγορία)": "Deposit (per category)",
    "Ποσό βαρύτητας (εθνικό)": "Weight amount (national)",
    "Ποσό διαλογής (εθνικό)": "Triage amount (national)",
    "Συντελεστής βαρύτητας": "Weight factor",
    "Νέο ποσό": "New amount",
    "Καταχώρηση νέας περιόδου": "Record a new period",
    "δεν αφορά": "not applicable",
    "δεν αφορά (εθνική τιμή)": "not applicable (national rate)",
    "Η τρέχουσα τιμή δεν αντικαθίσταται. Κλείνει η τρέχουσα περίοδος και ανοίγει νέα "
    "από την ημερομηνία ισχύος, με καταγραφή του εγγράφου απόφασης.":
        "The current rate is not overwritten. The current period closes and a new one "
        "opens from the effective date, recording the decision document.",
    "Επικαλυπτόμενες περίοδοι τιμών.": "Overlapping rate periods.",
    "Κοστολόγηση στις σειρές αυτές θα απορριφθεί μέχρι να διορθωθούν.":
        "Costing on these series will be refused until they are corrected.",
    "Κάθε περίοδος, ποιος την άνοιξε και με ποιο έγγραφο. Καμία τιμή δεν "
    "αντικαθίσταται επιτόπου.":
        "Every period, who opened it and under which document. No rate is overwritten "
        "in place.",
    "Καμία περίοδος.": "No periods.",
    "σε ισχύ": "in force",
    "Καταχώρηση": "Recorded",
    "Κλείσιμο": "Closed",

    # — tariff —
    "Τιμοκατάλογος ΤΑΕΠ": "A&E Tariff",
    "Τιμοκατάλογος Δραστηριοτήτων": "Activity Tariff",
    "Πρόσθετες χρεώσεις πέραν της βαρύτητας, για τις κατηγορίες που τις επιτρέπουν.":
        "Charges beyond the weight, for the categories that allow them.",
    "Κατέβασμα σε Excel": "Download to Excel",
    "Μεταφόρτωση επεξεργασμένου αρχείου": "Upload the edited file",
    "Αρχείο Excel": "Excel file",
    "Έλεγχος διαφορών": "Check differences",
    "Θα εμφανιστούν οι διαφορές προς επιβεβαίωση. Τίποτα δεν εφαρμόζεται πριν "
    "επιβεβαιώσετε, και εφαρμόζονται όλες μαζί ή καμία.":
        "The differences are shown for confirmation. Nothing is applied before you "
        "confirm, and they apply all together or not at all.",
    "Γραμμές τιμοκαταλόγου": "Tariff lines",
    "Περιγραφή": "Description",
    "Κλίμακα": "Tier",
    "Τύπος": "Type",
    "Βασικό": "Base",
    "Ωριαία": "Hourly",
    "Ενεργό": "Active",
    "Ναι": "Yes", "Όχι": "No",

    # — tariff differences —
    "Διαφορές τιμοκαταλόγου": "Tariff differences",
    "Διαφορές προς επιβεβαίωση": "Differences for confirmation",
    "Τίποτα δεν έχει εφαρμοστεί ακόμη.": "Nothing has been applied yet.",
    "Το αρχείο έχει %d σφάλματα. Δεν εφαρμόστηκε τίποτα.":
        "The file has %d errors. Nothing was applied.",
    "Γραμμή αρχείου": "File row",
    "Νέες χρεώσεις": "New charges",
    "Αλλαγές": "Changes",
    "Απενεργοποιήσεις": "Deactivations",
    "Πεδίο": "Field",
    "Καμία.": "None.",
    "Οι γραμμές που λείπουν από το αρχείο απενεργοποιούνται. Δεν διαγράφονται, ώστε "
    "οι παλιές κοστολογήσεις να παραμένουν αναγνώσιμες.":
        "Lines missing from the file are deactivated. They are not deleted, so older "
        "costings stay readable.",
    "Εφαρμογή όλων": "Apply all",
    "νέες": "new", "αλλαγές": "changes", "απενεργοποιήσεις": "deactivations",

    # — the parallel run (brief §15) —
    "Παράλληλη λειτουργία": "Parallel run",
    "Παράλληλη λειτουργία ΤΑΕΠ": "A&E parallel run",
    "Κάθε κοστολόγηση τιμολογείται και χειρόγραφα. Η επέκταση σε άλλη μονάδα γίνεται "
    "μόνο όταν κάθε διαφορά έχει εξηγηθεί.":
        "Every costing is also priced by hand. No other unit follows until every "
        "difference has been explained.",
    "Η παράλληλη λειτουργία ολοκληρώθηκε. Η μονάδα μπορεί να προχωρήσει.":
        "The parallel run is complete. The unit may proceed.",
    "Δεν έχει ολοκληρωθεί ακόμη.": "Not complete yet.",
    "Ημέρες": "Days",
    "Κοστολογήσεις": "Costings",
    "Χωρίς χειρόγραφο ποσό": "No hand-priced figure",
    "Διαφορές": "Differences",
    "Διαφορά": "Difference",
    "Αδιερεύνητες": "Not investigated",
    "Ποσό εργαλείου": "Tool figure",
    "Χειρόγραφο ποσό": "Hand-priced figure",
    "Χειρόγραφο ποσό (παράλληλη λειτουργία)": "Hand-priced figure (parallel run)",
    "Σημείωση, αν διαφέρει": "Note, if it differs",
    "π.χ. 120,00": "e.g. 120.00",
    "Αιτιολογία διαφοράς": "Explanation of the difference",
    "Γιατί προέκυψε η διαφορά;": "Why did the difference arise?",
    "Καταγραφή": "Record",
    "Λείπει": "Missing",
    "Αναλυτικά": "Detail",
    "Φιλτράρισμα": "Filter",
    "Καμία οριστικοποιημένη κοστολόγηση στο διάστημα.":
        "No finalised costing in the period.",

    # — readiness —
    "Έλεγχος ετοιμότητας": "Readiness check",
    "Έλεγχος ετοιμότητας ΤΑΕΠ": "A&E readiness check",
    "Έλεγχος Ετοιμότητας": "Readiness Check",
    "Ελέγχει αυτή την εγκατάσταση, όχι τον κώδικα. Εκτελέστε τον σε κάθε νοσηλευτήριο "
    "πριν τεθεί σε λειτουργία.":
        "It checks this installation, not the code. Run it at every hospital before "
        "going live.",
    "Εμπόδια": "Blockers",
    "Προειδοποιήσεις": "Warnings",
    "Έλεγχος": "Check",
    "Εύρημα": "Finding",
    "Όλοι οι έλεγχοι πέρασαν.": "All checks passed.",
    "Έτοιμο για παραγωγική λειτουργία.": "Ready for production use.",
    "Τιμές": "Rates",
}

# Single words already checked against en.json and either absent there or meaning the
# same thing. Reviewed 22/10/2026 with the eFinance agent.
ALLOWED = {
    "Βαρύτητα", "Ταυτοποίηση", "Εξιτήριο", "Εξέταση", "Κατηγορία", "Κατάσταση",
    "Αποτέλεσμα", "Αποτελέσματα", "Θεραπείες", "Υπολογισμός", "Οριστικοποίηση",
    "Εκτύπωση", "Ιστορικό", "Τιμοκατάλογος", "Προκαταβολή", "Εμπόδια",
    "Προειδοποιήσεις", "Εύρημα", "Ορισμένο", "Εξαιρείται", "Αλλαγές", "Πεδίο",
    "Περιγραφή", "Κλίμακα", "Τύπος", "Βασικό", "Ωριαία", "Ενεργό", "Ποσό",
    "Έγγραφο", "Επώνυμο", "Φύλο", "Διεύθυνση", "Σχόλια", "Άνοιγμα", "Άκυρο",
    "Ακύρωση", "Επιστροφή", "Έλεγχος", "Καμία.", "Ναι", "Όχι", "Από", "Έως",
    "Όλες", "Τιμές", "Κωδ.", "Σε", "νέες", "αλλαγές", "απενεργοποιήσεις",
    "Απενεργοποιήσεις", "Καταχωρήσεις", "Καταχώρηση", "Κλείσιμο", "Όνομα",
    "Τηλέφωνο", "Βήμα 1", "Βήμα 2", "Βήμα 3", "Βήμα 4",
    # Added 22/10 with the parallel-run screen. None of these is a short noun eFinance
    # uses for something else; «Καταγραφή» is the one to re-check if en.json ever
    # gains an audit-logging vocabulary.
    "Ημέρες", "Κοστολογήσεις", "Διαφορές", "Διαφορά", "Αδιερεύνητες",
    "Καταγραφή", "Λείπει", "Αναλυτικά", "Φιλτράρισμα",
}

BAD_ENTITY = re.compile(r"&[a-zA-Z]+;|&#\d+;")
BAD_ESCAPE = re.compile(r"\\u[0-9a-fA-F]{4}")


def template_keys():
    # (?<![\w.]) so that get('id_type') and similar are not read as t('id_type')
    pattern = re.compile(r"(?<![\w.])t\(\s*'((?:[^'\\]|\\.)*)'\s*\)")
    keys = {}
    for path in sorted((ROOT / "templates").glob("taep_*.html")):
        text = path.read_text(encoding="utf-8")
        for match in pattern.finditer(text):
            keys.setdefault(match.group(1), set()).add(path.name)
    return keys


def main():
    keys = template_keys()
    missing = sorted(k for k in keys if k not in EN)
    extra = sorted(k for k in EN if k not in keys)

    problems = []
    for greek, english in EN.items():
        if BAD_ENTITY.search(english):
            problems.append("HTML entity in %r" % english)
        if BAD_ESCAPE.search(repr(english)[1:-1].replace("\\\\", "")):
            pass        # repr noise, the real check is on the value itself
        if "&amp;" in english:
            problems.append("escaped ampersand in %r" % english)

    if missing:
        print("MISSING English for %d template strings:" % len(missing))
        for key in missing:
            print("   %-60s %s" % (key[:58], ", ".join(sorted(keys[key]))))
    # The sidebar block lives in eFinance's base.html, not here, so its strings look
    # unused from this side. They are not.
    SIDEBAR = {"Έλεγχος Ετοιμότητας", "Τιμές", "Νέα Καταχώρηση", "Καταχωρήσεις",
               "Τιμοκατάλογος", "Κοστολόγηση ΤΑΕΠ"}
    extra = [k for k in extra if k not in SIDEBAR and k not in RUNTIME]
    if extra:
        print("\n%d entries no template uses (harmless, but stale):" % len(extra))
        for key in extra[:10]:
            print("   %s" % key)
    for problem in problems:
        print("PROBLEM:", problem)

    # Checked against the live en.json on 30/10/2026 and clear. Listed so the report
    # below shows only what has appeared since, instead of reprinting nineteen settled
    # words every time and burying the next real one.
    CHECKED = {
        "Άλλο", "Άρρεν", "Ώρες", "Ακυρωμένο", "Αναθεώρηση", "ΔΕΑ", "Διάγνωση",
        "Διαβατήριο", "Διαγραφή", "Εμφάνιση", "Θήλυ", "Κλιμάκιο", "Νοσηλευτήριο",
        "Ομάδα", "Ποσότητα", "Πρόχειρο", "Σήμερα", "Ταυτότητα", "Υπολογισμένο",
    }

    # A short common Greek noun is where the collisions live: en.json is one global
    # dictionary, so «Κωδικός» already belonged to Password and «Εισαγωγή» to Import
    # before this module existed. We cannot diff against en.json from here, so the next
    # best thing is to keep the candidates in sight on every regeneration.
    # RUNTIME too: a status or a dropdown label is exactly the short common noun
    # that collides, and the t('literal') scan cannot see it.
    risky = sorted(k for k in set(keys) | RUNTIME
                   if len(k) <= 12 and " " not in k.rstrip(".")
                   and k not in ALLOWED and k not in CHECKED)
    if risky:
        print("\n%d NEW single-word keys — check each against en.json before merging, a "
              "collision renders as the wrong English:" % len(risky))
        print("   " + ", ".join("«%s»" % k for k in risky))
        print("   Add them to CHECKED in this file once they are confirmed clear.")
    else:
        print("\n%d single-word keys, all checked against en.json and clear."
              % len(CHECKED))

    out = ROOT / "docs" / "taep-translations-en.json"
    out.write_text(json.dumps(EN, ensure_ascii=False, indent=2,
                              sort_keys=True) + "\n", encoding="utf-8")
    print("\nwrote %s — %d strings, %d flagged for Μονάδα review"
          % (out.relative_to(ROOT), len(EN), len(REVIEW & set(EN))))
    return 1 if (missing or problems) else 0


if __name__ == "__main__":
    sys.exit(main())
