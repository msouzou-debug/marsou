"""DEMO DATA. Invented figures so every screen can be shown and tested before the real sources are connected.

    python -m app.demo            fill the tables with demo rows (origin = "demo")
    python -m app.demo --clear    delete every demo row

Nothing here is a measurement of shso.org.cy. Every screen and every report that uses these rows says DEMO DATA.
The overall scale (about 18,000 users and 130,000 page views a month) follows the figures Action Global sent
for November 2026, so charts look plausible; the split between pages, services and districts is made up.
"""
import math
import random
import sys
from datetime import date, timedelta

from sqlalchemy import delete, select

from . import catalog as C
from .common import today
from .db import SessionLocal
from .models import (FACTS, AdStat, Annotation, EventStat, HourStat, Page, PageStat, SearchStat, SiteSearch, Target,
                     TechStat, Totals, Traffic, UxCheck)

DAYS = 430

# (slug, Greek, English, category, weight, yearly trend, appointment-click rate, hospital)
_CLINICS = [
    ("kardiologiki", "Καρδιολογική Κλινική", "Cardiology", "departments", 30, .25, .060, "nicosia"),
    ("kardiologiki-2", "Καρδιολογική Κλινική", "Cardiology", "departments", 16, .10, .055, "limassol"),
    ("orthopaidiki", "Ορθοπαιδική Κλινική", "Orthopaedics", "departments", 26, .15, .052, "nicosia"),
    ("paidiatriki", "Παιδιατρική Κλινική", "Paediatrics", "departments", 24, .05, .041, "makarios"),
    ("maieftiki-gynaikologiki", "Μαιευτική-Γυναικολογική Κλινική", "Obstetrics and Gynaecology", "departments", 22, .12, .047, "makarios"),
    ("ofthalmologiki", "Οφθαλμολογική Κλινική", "Ophthalmology", "departments", 21, .30, .012, "nicosia"),
    ("dermatologiki", "Δερματολογική Κλινική", "Dermatology", "departments", 19, .35, .009, "larnaca"),
    ("ogkologiki", "Ογκολογική Κλινική", "Oncology", "departments", 14, .08, .030, "nicosia"),
    ("nevrologiki", "Νευρολογική Κλινική", "Neurology", "departments", 12, .02, .034, "nicosia"),
    ("ourologiki", "Ουρολογική Κλινική", "Urology", "departments", 11, .06, .038, "limassol"),
    ("cheirourgiki", "Χειρουργική Κλινική", "General Surgery", "departments", 10, -.05, .029, "paphos"),
    ("pathologiki", "Παθολογική Κλινική", "Internal Medicine", "departments", 9, -.10, .026, "famagusta"),
    ("aktinologiko", "Ακτινολογικό Τμήμα", "Radiology", "diagnostics", 18, .20, .022, "nicosia"),
    ("aimatologiko-ergastirio", "Αιματολογικό Εργαστήριο", "Haematology Laboratory", "diagnostics", 13, .10, .008, "limassol"),
    ("kyttarogenetikis", "Εργαστήριο Κυτταρογενετικής", "Cytogenetics Laboratory", "diagnostics", 5, .0, .010, "makarios"),
    ("mikroviologiko-ergastirio", "Μικροβιολογικό Εργαστήριο", "Microbiology Laboratory", "diagnostics", 7, -.08, .006, "larnaca"),
]
# (path, Greek, English, category, weight, trend, appointment rate)
_PAGES = [
    ("/", "Αρχική σελίδα", "Home", "home", 150, .05, .004),
    ("/anazitisi-iatrou/", "Αναζήτηση ιατρού", "Find a doctor", "doctor_search", 290, .18, .030),
    ("/health-centres/", "Κέντρα υγείας", "Health centres", "health_centres", 40, .10, .0),
    ("/patient-and-visitor/iperisies-psixikis-igeias/", "Υπηρεσίες Ψυχικής Υγείας", "Mental Health Services", "mental_health", 34, .45, .004),
    ("/patient-and-visitor/psixiki-igeia-paidion-kai-efivon/", "Ψυχική υγεία παιδιών και εφήβων", "Child and adolescent mental health", "mental_health", 17, .55, .003),
    ("/patient-and-visitor/ypiresia-asthenoforon/", "Υπηρεσία Ασθενοφόρων", "Ambulance Service", "ambulance", 20, .05, .0),
    ("/patient-and-visitor/exoterika-iatreia/", "Εξωτερικά ιατρεία", "Outpatient clinics", "outpatients", 44, .22, .048),
    ("/patient-and-visitor/exoterika-iatreia-orario/", "Ωράριο εξωτερικών ιατρείων", "Outpatient opening hours", "outpatients", 23, .12, .020),
    ("/patient-and-visitor/prosopikoi-iatroi/", "Προσωπικοί ιατροί", "Personal doctors", "personal_doctors", 31, .15, .014),
    ("/patient-and-visitor/tmima-atychimaton/", "Τμήματα Ατυχημάτων και Επειγόντων Περιστατικών", "Accident and Emergency", "other_services", 28, .08, .0),
    ("/patient-and-visitor/fysiotherapeia/", "Φυσιοθεραπεία", "Physiotherapy", "other_services", 12, .28, .011),
    ("/patient-and-visitor/kat-oikon-nosileia/", "Κατ' οίκον νοσηλεία", "Home nursing", "other_services", 8, .20, .006),
    ("/ypiresies-gia-mi-dikaiouchous/", "Υπηρεσίες για μη δικαιούχους του ΓεΣΥ", "Services for non-GHS beneficiaries", "paid_services", 9, .40, .006),
    ("/timokatalogos-ypiresion/", "Τιμοκατάλογος υπηρεσιών", "Price list", "paid_services", 6, .30, .003),
    ("/epikoinonia-okypy/", "Επικοινωνία", "Contact", "contact", 22, .0, .0),
    ("/profil-organismou/", "Ο Οργανισμός", "About SHSO", "about", 10, -.05, .0),
    ("/etisies-ektheseis/", "Ετήσιες εκθέσεις", "Annual reports", "about", 3, .0, .0),
    ("/synitheis-erotiseis/", "Συχνές ερωτήσεις", "Frequently asked questions", "other", 9, .10, .0),
    ("/entypa/", "Έντυπα", "Forms", "other", 8, .05, .0),
    ("/news/", "Νέα", "News", "news", 16, .0, .0),
    ("/news/nea-monada-aimokatharsis-larnaka/", "Νέα μονάδα αιμοκάθαρσης στη Λάρνακα", "New dialysis unit in Larnaca", "news", 7, .0, .0),
    ("/news/anakainisi-tmimatos-epeigonton-pafou/", "Ανακαίνιση του ΤΑΕΠ Πάφου", "Paphos A&E refurbished", "news", 6, .0, .0),
    ("/deltio-typou-ores-episkeptiriou/", "Δελτίο Τύπου: νέες ώρες επισκεπτηρίου", "Press release: new visiting hours", "press", 8, .0, .0),
    ("/deltio-typou-apotelesmata-2025/", "Δελτίο Τύπου: αποτελέσματα 2025", "Press release: 2025 results", "press", 3, .0, .0),
    ("/anakoinosi-efimeries-farmakeion/", "Ανακοίνωση: εφημερίες", "Announcement: on-call rota", "announcements", 12, .05, .0),
    ("/anakoinosi-diakopi-tilefonikou-kentrou/", "Ανακοίνωση: τηλεφωνικό κέντρο", "Announcement: telephone centre", "announcements", 5, .0, .0),
    ("/ekstrateia-emvoliasmos-gripis/", "Εκστρατεία: εμβολιασμός για τη γρίπη", "Campaign: flu vaccination", "campaigns", 14, .0, .008),
    ("/ekstrateia-prolipsi-karkinou-mastou/", "Εκστρατεία: πρόληψη του καρκίνου του μαστού", "Campaign: breast cancer prevention", "campaigns", 11, .0, .015),
    ("/arthra/pos-anagnorizo-to-egkefaliko/", "Πώς αναγνωρίζω το εγκεφαλικό", "How to recognise a stroke", "health_articles", 13, .30, .0),
    ("/arthra/diavitis-ti-prepei-na-xero/", "Διαβήτης: τι πρέπει να ξέρω", "Diabetes: what I need to know", "health_articles", 10, .25, .004),
    ("/arthra/kafsonas-odigies/", "Καύσωνας: οδηγίες προστασίας", "Heatwave: how to stay safe", "health_articles", 6, .0, .0),
    ("/ekdilosi-imerida-psychikis-ygeias/", "Ημερίδα για την ψυχική υγεία", "Mental health conference", "events", 4, .0, .0),
    ("/podcast-dialogoi-ygeias/", "Podcast «Διάλογοι Υγείας»", "Podcast 'Dialogoi Ygeias'", "podcasts", 6, .50, .0),
    ("/job-position/nosileftikoi-leitourgoi/", "Προκήρυξη: νοσηλευτικοί λειτουργοί", "Vacancy: nursing officers", "recruitment", 26, .0, .0),
    ("/job-position/iatrikoi-leitourgoi/", "Προκήρυξη: ιατρικοί λειτουργοί", "Vacancy: medical officers", "recruitment", 15, .0, .0),
    ("/job-position/dioikitikoi-leitourgoi/", "Προκήρυξη: διοικητικοί λειτουργοί", "Vacancy: administrative officers", "recruitment", 12, .0, .0),
]
_DOCTORS = 14  # /doctor/iatros-NN/ : role names, not people (as in eSocial's sample data)

_CH = {"organic_search": .745, "direct": .105, "organic_social": .050, "ai_assistant": .034, "referral": .026, "paid_search": .018, "paid_social": .016, "email": .006}
_SRC = {"organic_search": ("google", "organic"), "direct": ("(direct)", "(none)"), "organic_social": ("facebook", "social"),
        "ai_assistant": ("chatgpt.com", "referral"), "referral": ("gesy.org.cy", "referral"), "paid_search": ("google", "cpc"),
        "paid_social": ("facebook", "paid_social"), "email": ("newsletter", "email")}
_DEV = {"mobile": .68, "desktop": .28, "tablet": .04}
_DIST = {"nicosia": .37, "limassol": .27, "larnaca": .14, "paphos": .10, "famagusta": .05, "abroad": .05, "unknown": .02}
_ENG = {"mobile": (.54, 52), "desktop": (.69, 98), "tablet": (.60, 70)}  # engagement rate, seconds per user
_HOURS = [1, 1, 1, 1, 1, 2, 4, 9, 14, 16, 15, 13, 11, 10, 9, 9, 9, 10, 11, 11, 9, 6, 3, 2]
_BROWSERS = {"Chrome": .52, "Safari": .31, "Samsung Internet": .08, "Edge": .05, "Firefox": .03, "Other": .01}

# (name, platform, start offset in days from the first day, length, daily budget, cpc, conversion rate, landing)
_CAMPAIGNS = [
    ("Εμβολιασμός γρίπης 2025", "facebook", 55, 45, 28, .21, .011, "/ekstrateia-emvoliasmos-gripis/"),
    ("Εμβολιασμός γρίπης 2025", "instagram", 55, 45, 14, .34, .006, "/ekstrateia-emvoliasmos-gripis/"),
    ("Βρες τον ιατρό σου", "google", 120, 310, 22, .38, .052, "/anazitisi-iatrou/"),
    ("Πρόληψη καρκίνου του μαστού", "facebook", 330, 35, 30, .26, .019, "/ekstrateia-prolipsi-karkinou-mastou/"),
    ("Πρόληψη καρκίνου του μαστού", "instagram", 330, 35, 18, .47, .007, "/ekstrateia-prolipsi-karkinou-mastou/"),
    ("Προσλήψεις νοσηλευτών", "facebook", 250, 60, 16, .19, .0, "/job-position/nosileftikoi-leitourgoi/"),
    ("Εξωτερικά ιατρεία", "google", 300, 130, 18, .52, .031, "/patient-and-visitor/exoterika-iatreia/"),
    ("Εμβολιασμός γρίπης 2026", "facebook", 395, 35, 30, .22, .012, "/ekstrateia-emvoliasmos-gripis/"),
]
# (query, path, daily impressions, position, yearly trend of position: negative = improving)
_QUERIES = [
    ("οκυπυ", "/", 420, 1.1, 0), ("shso", "/", 120, 1.2, 0), ("οκυπυ ραντεβού", "/anazitisi-iatrou/", 260, 1.8, 0),
    ("αναζήτηση ιατρού οκυπυ", "/anazitisi-iatrou/", 310, 1.3, 0), ("γενικό νοσοκομείο λευκωσίας", "/hospital/geniko-nosokomeio-lefkosias/", 520, 2.1, 0),
    ("γενικό νοσοκομείο λευκωσίας τηλέφωνο", "/hospital/geniko-nosokomeio-lefkosias/", 240, 1.6, 0),
    ("γενικό νοσοκομείο λεμεσού", "/hospital/geniko-nosokomeio-lemesou/", 430, 2.4, 0), ("νοσοκομείο λάρνακας", "/hospital/geniko-nosokomeio-larnakas/", 300, 2.9, .4),
    ("νοσοκομείο πάφου", "/hospital/geniko-nosokomeio-pafou/", 260, 3.2, 1.5), ("μακάρειο νοσοκομείο", "/hospital/nosokomeio-archiepiskopou-makareiou-iii/", 340, 2.0, 0),
    ("νοσοκομείο αμμοχώστου", "/hospital/geniko-nosokomeio-ammochostou/", 150, 2.6, 0), ("εξωτερικά ιατρεία ραντεβού", "/patient-and-visitor/exoterika-iatreia/", 380, 6.8, -2.5),
    ("εξωτερικά ιατρεία γενικού νοσοκομείου λευκωσίας", "/patient-and-visitor/exoterika-iatreia/", 210, 4.1, -1),
    ("καρδιολόγος γεσυ", "/clinic/kardiologiki/", 640, 11.4, -1.5), ("καρδιολογική κλινική λευκωσία", "/clinic/kardiologiki/", 130, 3.3, -.5),
    ("ορθοπαιδικός γεσυ", "/clinic/orthopaidiki/", 590, 12.9, 0), ("δερματολόγος γεσυ", "/clinic/dermatologiki/", 720, 14.2, 1),
    ("οφθαλμίατρος γεσυ", "/clinic/ofthalmologiki/", 680, 13.1, .5), ("παιδίατρος γεσυ", "/clinic/paidiatriki/", 410, 9.8, 0),
    ("γυναικολόγος γεσυ", "/clinic/maieftiki-gynaikologiki/", 450, 10.6, 0), ("μαστογραφία γεσυ", "/clinic/aktinologiko/", 330, 8.4, -2),
    ("αξονική τομογραφία ραντεβού", "/clinic/aktinologiko/", 190, 7.7, 0), ("ψυχολόγος γεσυ", "/patient-and-visitor/iperisies-psixikis-igeias/", 880, 15.8, -1),
    ("ψυχίατρος γεσυ", "/patient-and-visitor/iperisies-psixikis-igeias/", 470, 12.2, -1), ("ψυχική υγεία εφήβων", "/patient-and-visitor/psixiki-igeia-paidion-kai-efivon/", 230, 9.1, -2),
    ("προσωπικός ιατρός γεσυ", "/patient-and-visitor/prosopikoi-iatroi/", 760, 16.5, 0), ("αλλαγή προσωπικού ιατρού", "/patient-and-visitor/prosopikoi-iatroi/", 350, 18.9, 2),
    ("ασθενοφόρο τηλέφωνο", "/patient-and-visitor/ypiresia-asthenoforon/", 280, 3.4, 0), ("πρώτες βοήθειες λευκωσία", "/patient-and-visitor/tmima-atychimaton/", 250, 5.2, 1),
    ("κέντρο υγείας αγλαντζιάς", "/health-centre/kentro-ygeias-aglantzias/", 140, 1.9, 0), ("κέντρο υγείας λινόπετρας", "/health-centre/kentro-ygeias-linopetras/", 160, 2.2, 0),
    ("κέντρο υγείας έγκωμης", "/health-centre/kentro-ygeias-egkomis/", 110, 2.0, 0), ("κέντρα υγείας ωράριο", "/health-centres/", 200, 5.9, 1.5),
    ("φυσιοθεραπεία γεσυ", "/patient-and-visitor/fysiotherapeia/", 390, 17.3, 0), ("εμβόλιο γρίπης πού γίνεται", "/ekstrateia-emvoliasmos-gripis/", 180, 6.3, -1),
    ("συμπτώματα εγκεφαλικού", "/arthra/pos-anagnorizo-to-egkefaliko/", 540, 9.4, -3), ("διαβήτης συμπτώματα", "/arthra/diavitis-ti-prepei-na-xero/", 610, 19.7, 0),
    ("θέσεις εργασίας οκυπυ", "/job-position/nosileftikoi-leitourgoi/", 330, 1.7, 0), ("προκηρύξεις νοσηλευτών", "/job-position/nosileftikoi-leitourgoi/", 210, 2.8, 0),
    ("private patient cyprus public hospital cost", "/ypiresies-gia-mi-dikaiouchous/", 60, 14.0, 0), ("hospital cyprus tourist", "/ypiresies-gia-mi-dikaiouchous/", 95, 21.0, 0),
    ("τιμοκατάλογος κρατικών νοσηλευτηρίων", "/timokatalogos-ypiresion/", 85, 7.5, 0), ("nicosia general hospital", "/hospital/geniko-nosokomeio-lefkosias/", 170, 1.5, 0),
    ("limassol hospital phone", "/hospital/geniko-nosokomeio-lemesou/", 90, 2.3, 0), ("ώρες επισκεπτηρίου γενικό νοσοκομείο", "/deltio-typou-ores-episkeptiriou/", 150, 3.9, 0),
]
_SITE_TERMS = [("ραντεβού", 30, .0), ("καρδιολόγος", 16, .0), ("αποτελέσματα εξετάσεων", 14, 1.), ("ωράριο", 12, .0), ("τηλέφωνο", 11, .0),
               ("εφημερίες", 10, .0), ("ορθοπαιδικός", 9, .0), ("πιστοποιητικό υγείας", 8, 1.), ("ψυχολόγος", 8, .2), ("εμβόλιο", 7, .0),
               ("ακύρωση ραντεβού", 7, 1.), ("θέσεις εργασίας", 6, .0), ("μαστογραφία", 6, .1), ("οδοντίατρος", 5, 1.), ("τιμοκατάλογος", 4, .0),
               ("parking", 4, 1.), ("φυσιοθεραπεία", 4, .0), ("covid", 3, .2), ("προσωπικός ιατρός", 3, .0), ("έντυπα", 3, .0)]
_UX = [("/anazitisi-iatrou/", "slow_page", "high", 5.8, "LCP 5,8 s στο κινητό"), ("/", "slow_page", "medium", 3.4, "LCP 3,4 s στο κινητό"),
       ("/hospital/geniko-nosokomeio-lefkosias/", "slow_page", "medium", 4.1, "LCP 4,1 s στο κινητό"),
       ("/entypa/", "broken_link", "high", 7, "7 σύνδεσμοι σε αρχεία PDF δεν ανοίγουν"), ("/etisies-ektheseis/", "broken_link", "medium", 2, "2 σύνδεσμοι δεν ανοίγουν"),
       ("/patient-and-visitor/prosopikoi-iatroi/", "broken_link", "medium", 3, "3 σύνδεσμοι δεν ανοίγουν"),
       ("/clinic/dermatologiki/", "no_cta", "high", None, "Δεν υπάρχει κουμπί ή τηλέφωνο για ραντεβού"), ("/clinic/ofthalmologiki/", "no_cta", "high", None, "Το τηλέφωνο για ραντεβού βρίσκεται στο τέλος της σελίδας"),
       ("/patient-and-visitor/iperisies-psixikis-igeias/", "no_cta", "high", None, "Δεν φαίνεται πού απευθύνεται κάποιος για πρώτη επίσκεψη"),
       ("/doctor/iatros-01/", "form_length", "medium", 9, "Η φόρμα ραντεβού έχει 9 πεδία"), ("/hospital/geniko-nosokomeio-pafou/", "greek_only_en", "medium", None, "Η αγγλική σελίδα έχει ελληνικό κείμενο"),
       ("/clinic/kardiologiki/", "greek_only_en", "low", None, "Η αγγλική σελίδα έχει ελληνικό κείμενο"), ("/news/", "missing_alt", "medium", 18, "18 εικόνες χωρίς εναλλακτικό κείμενο"),
       ("/", "missing_alt", "low", 4, "4 εικόνες χωρίς εναλλακτικό κείμενο"), ("/timokatalogos-ypiresion/", "deep_page", "medium", 5, "5 κλικ από την αρχική σελίδα"),
       ("/ypiresies-gia-mi-dikaiouchous/", "deep_page", "medium", 4, "4 κλικ από την αρχική σελίδα"), ("/health-centres/", "mobile", "medium", None, "Ο πίνακας δεν χωρά στην οθόνη του κινητού"),
       ("/patient-and-visitor/exoterika-iatreia-orario/", "mobile", "high", None, "Το ωράριο είναι εικόνα και δεν διαβάζεται στο κινητό"),
       ("/synitheis-erotiseis/", "readability", "low", None, "Μεγάλες προτάσεις, πολλοί τεχνικοί όροι"), ("/deltio-typou-apotelesmata-2025/", "missing_title", "low", None, "Λείπει η περιγραφή της σελίδας"),
       ("/clinic/pathologiki/", "heading", "low", None, "Δύο επικεφαλίδες πρώτου επιπέδου"), ("/en/", "lang_attr", "low", None, "Η αγγλική αρχική δηλώνει γλώσσα «el»")]


def _pick(rng, weights: dict):
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def build_pages() -> list[dict]:
    rows = []
    for path, el, en, cat, w, tr, ar in _PAGES:
        rows.append(dict(path=path, title_el=el, title_en=en, category=cat, w=w, tr=tr, ar=ar, hospital=None, health_centre=None, district=None))
    for k, (el, en, dist, slug, _) in C.HOSPITALS.items():
        w = {"nicosia": 62, "limassol": 48, "makarios": 36, "larnaca": 30, "paphos": 26, "famagusta": 14, "athalassa": 9, "troodos": 6, "polis": 5}[k]
        prefix = "/clinic/" if k == "athalassa" else "/hospital/"
        rows.append(dict(path=f"{prefix}{slug}/", title_el=el, title_en=en, category="mental_health" if k == "athalassa" else "hospitals",
                         w=w, tr=.08, ar=.012, hospital=k, health_centre=None, district=dist))
    for k, (el, en, dist, slug, _) in C.HEALTH_CENTRES.items():
        rows.append(dict(path=f"/health-centre/{slug}/", title_el=el, title_en=en, category="health_centres", w=5 + len(k) % 7, tr=.1, ar=.0,
                         hospital=None, health_centre=k, district=dist))
    for slug, el, en, cat, w, tr, ar, hosp in _CLINICS:
        h = C.HOSPITALS[hosp]
        rows.append(dict(path=f"/clinic/{slug}/", title_el=f"{el} · {h[0]}", title_en=f"{en} · {h[1]}", category=cat, w=w, tr=tr, ar=ar,
                         hospital=hosp, health_centre=None, district=h[2]))
    for i in range(1, _DOCTORS + 1):
        rows.append(dict(path=f"/doctor/iatros-{i:02d}/", title_el=f"Ιατρός {i} (δείγμα)", title_en=f"Doctor {i} (sample)", category="doctors",
                         w=22 - i, tr=.1, ar=.085, hospital=None, health_centre=None, district=None))
    for r in rows:
        r["paid"] = r["category"] == "paid_services"
    return rows


def clear(db) -> None:
    for m in FACTS.values():
        db.execute(delete(m).where(m.origin == "demo"))
    db.execute(delete(UxCheck).where(UxCheck.origin == "demo"))
    db.execute(delete(Page).where(Page.origin == "demo"))
    db.execute(delete(Annotation).where(Annotation.created_by == "demo"))


def generate(db, days: int = DAYS, end: date | None = None, seed: int = 7) -> dict:
    rng = random.Random(seed)
    clear(db)
    end = end or today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    pages = build_pages()
    known = set(db.scalars(select(Page.path)))
    db.add_all(Page(origin="demo", **{k: v for k, v in p.items() if k not in ("w", "tr", "ar")}) for p in pages if p["path"] not in known)
    wsum = sum(p["w"] for p in pages)
    camp_by_day = lambda i: [c for c in _CAMPAIGNS if c[2] <= i < c[2] + c[3]]  # noqa: E731
    out = {m: [] for m in ("totals", "traffic", "page_stats", "event_stats", "hour_stats", "tech_stats", "search_stats", "site_search", "ad_stats")}
    month_acc: dict[date, dict] = {}
    for i in range(days):
        d = start + timedelta(days=i)
        prog = i / days
        season = {8: .78, 12: .86, 1: 1.08, 10: 1.07, 11: 1.06}.get(d.month, 1.0) * (.55 if (d.month, d.day) in ((12, 25), (1, 1), (8, 15)) else 1)
        S = 560 * (1 + .22 * prog) * [1.22, 1.17, 1.12, 1.08, 1.0, .66, .58][d.weekday()] * season * rng.uniform(.93, 1.07)
        camps = camp_by_day(i)
        # ---- traffic cells
        cells: dict[tuple, float] = {}
        n = 110
        for _ in range(n):
            ch = _pick(rng, _CH)
            if ch in ("paid_search", "paid_social") and not [c for c in camps if (c[1] == "google") == (ch == "paid_search")]:
                ch = "organic_search"
            dev, dist = _pick(rng, _DEV), _pick(rng, _DIST)
            lang = "en" if rng.random() < (.55 if dist == "abroad" else .07) else "el"
            camp = ""
            if ch in ("paid_search", "paid_social"):
                camp = rng.choice([c for c in camps if (c[1] == "google") == (ch == "paid_search")])[0]
            elif ch == "email":
                camp = "Ενημερωτικό δελτίο"
            cells[(ch, dev, lang, dist, camp)] = cells.get((ch, dev, lang, dist, camp), 0) + S / n * rng.uniform(.7, 1.3)
        tot = dict(users=0, new_users=0, sessions=0, engaged_sessions=0, engagement_sec=0.0, views=0)
        for (ch, dev, lang, dist, camp), s in cells.items():
            s = max(1, round(s))
            er, sec = _ENG[dev]
            er *= {"paid_social": .62, "organic_social": .8, "ai_assistant": 1.12, "direct": .95}.get(ch, 1)
            users = max(1, round(s * .9))
            row = dict(users=users, new_users=round(users * {"direct": .45, "email": .3}.get(ch, .72)), sessions=s, engaged_sessions=round(s * min(er, .95)),
                       engagement_sec=round(users * sec * rng.uniform(.85, 1.15), 1), views=round(s * rng.uniform(5.6, 7.4)))
            src, med = _SRC[ch]
            if ch == "organic_social" and rng.random() < .3:
                src = "instagram"
            if ch == "ai_assistant" and rng.random() < .35:
                src = rng.choice(["gemini.google.com", "copilot.microsoft.com", "perplexity.ai"])
            out["traffic"].append(dict(date=d, channel=ch, source=src, medium=med, campaign=camp, device=dev, lang=lang,
                                       country="Cyprus" if dist != "abroad" else rng.choice(["United Kingdom", "Greece", "Germany", "Israel"]),
                                       district=dist, **row))
            for k in tot:
                tot[k] += row[k]
        day_users = round(tot["users"] * .94)
        t = dict(grain="day", date=d, users=day_users, new_users=round(day_users * .7), returning_users=round(day_users * .36), sessions=tot["sessions"],
                 engaged_sessions=tot["engaged_sessions"], engagement_sec=tot["engagement_sec"], views=tot["views"])
        out["totals"].append(t)
        m = month_acc.setdefault(d.replace(day=1), dict.fromkeys(("users", "new_users", "returning_users", "sessions", "engaged_sessions", "engagement_sec", "views"), 0))
        for k in m:
            m[k] += t[k]
        # ---- pages and events
        V = tot["views"]
        for p in pages:
            boost = 1.0
            for c in camps:
                if c[7] == p["path"]:
                    boost += 2.2 if p["category"] == "campaigns" else .3
            if p["category"] in ("news", "press", "announcements", "events") and p["w"] < 13:
                boost *= .25 + 3.0 * math.exp(-((i - (hash(p["path"]) % days)) % days) / 12)  # a burst, then a long tail
            if p["category"] == "recruitment":
                boost *= 1.9 if 240 <= i < 320 else .6
            v = V * p["w"] / wsum * (1 + p["tr"] * (prog - .5) * 2) * boost * rng.uniform(.8, 1.2)
            if v < .6:
                continue
            org = .55 if p["category"] in ("news", "press", "campaigns") else .78
            for dev, dshare in (("mobile", .7), ("desktop", .3)):
                for ch, cshare in (("organic_search", org), ("direct", (1 - org) * .5), ("organic_social", (1 - org) * .5)):
                    pv = round(v * dshare * cshare * rng.uniform(.85, 1.15))
                    if pv <= 0 or (p["w"] < 8 and ch != "organic_search" and rng.random() < .5):
                        continue
                    er, sec = _ENG[dev]
                    if p["category"] in ("health_articles", "mental_health"):
                        sec *= 1.6
                    sess = max(1, round(pv / rng.uniform(1.15, 1.5)))
                    ent = round(sess * (.75 if p["category"] in ("health_articles", "hospitals", "recruitment", "campaigns") else .4))
                    out["page_stats"].append(dict(date=d, path=p["path"], device=dev, lang="en" if rng.random() < .08 else "el", channel=ch, views=pv,
                                                  users=max(1, round(sess * .9)), sessions=sess, engaged_sessions=round(sess * er), engagement_sec=round(sess * .9 * sec, 1),
                                                  entrances=ent, exits=round(sess * (.62 if p["path"] in ("/entypa/", "/patient-and-visitor/prosopikoi-iatroi/") else .38))))
            dev = "mobile" if rng.random() < .68 else "desktop"
            mob = .78 if dev == "mobile" else 1.3  # the form converts worse on a phone

            def ev(name, cnt, _p=p, _dev=dev):
                cnt = int(cnt) + (1 if rng.random() < cnt - int(cnt) else 0)
                if cnt > 0:
                    out["event_stats"].append(dict(date=d, event=name, path=_p["path"], device=_dev, lang="el", channel="organic_search", count=cnt))
            if p["ar"]:
                clicks = v * p["ar"]
                ev("appointment_click", clicks)
                if p["category"] in ("doctors", "doctor_search", "departments", "outpatients"):
                    ev("appointment_start", clicks * .55 * mob)
                    ev("appointment_submit", clicks * .24 * mob)
                if p["category"] == "outpatients":
                    ev("external_booking", clicks * .3)
            if p["category"] == "doctor_search":
                ev("doctor_search", v * .34)
            if p["category"] == "doctors":
                ev("doctor_contact", v * .012)
            if p["category"] == "hospitals":
                ev("hospital_search", v * .22), ev("hospital_contact", v * .0022), ev("directions_click", v * .05)
            if p["category"] == "health_centres":
                ev("hc_search", v * .3), ev("directions_click", v * .07)
            if p["category"] in C.SERVICE_KEYS or p["category"] in ("contact", "doctors"):
                ev("phone_click", v * (.07 if p["category"] != "mental_health" else .018)), ev("email_click", v * .008)
            if p["category"] == "contact":
                ev("contact_submit", v * .012)
            if p["category"] == "paid_services":
                ev("paid_enquiry", v * .014)
            if p["path"] in ("/entypa/", "/etisies-ektheseis/", "/timokatalogos-ypiresion/"):
                ev("file_download", v * .3)
            if p["path"] == "/":
                ev("ai_assistant", v * .03)
        # ---- hours, browsers
        hs = sum(_HOURS)
        out["hour_stats"] += [dict(date=d, hour=h, sessions=round(tot["sessions"] * w / hs * rng.uniform(.85, 1.15))) for h, w in enumerate(_HOURS)]
        for b, w in _BROWSERS.items():
            for dev, dw in _DEV.items():
                if dev == "tablet" and b not in ("Safari", "Chrome"):
                    continue
                share = w * dw * (1.6 if (b == "Safari") == (dev != "desktop") and b in ("Safari", "Samsung Internet") else 1) * (0 if b == "Samsung Internet" and dev == "desktop" else 1)
                u = round(day_users * share)
                if u:
                    out["tech_stats"].append(dict(date=d, browser=b, device=dev, users=u))
        # ---- Google search
        for q, path, imp, pos, drift in _QUERIES:
            p_now = max(1.0, pos + drift * (prog - .5) * 2)
            im = round(imp * .33 * (1 + .2 * prog) * [1.15, 1.12, 1.08, 1.05, 1, .8, .75][d.weekday()] * rng.uniform(.8, 1.2))
            ctr = min(.6, .38 / p_now ** 1.05) * (.45 if q in ("καρδιολόγος γεσυ", "δερματολόγος γεσυ", "προσωπικός ιατρός γεσυ", "διαβήτης συμπτώματα") else 1)
            out["search_stats"].append(dict(date=d, query=q, path=path, device="", clicks=round(im * ctr * rng.uniform(.85, 1.15)), impressions=im,
                                            position_sum=round(im * p_now * rng.uniform(.95, 1.05), 1)))
        for term, w, nores in _SITE_TERMS:
            s = round(w * S / 600 * rng.uniform(.5, 1.5) / 3)
            if s:
                out["site_search"].append(dict(date=d, term=term, searches=s, no_results=round(s * nores)))
        for name, plat, _, _, budget, cpc, cr, landing in camps:
            cost = budget * rng.uniform(.8, 1.1)
            clicks = round(cost / (cpc * rng.uniform(.85, 1.15)))
            imp = round(clicks / (.031 if plat == "google" else .011) * rng.uniform(.9, 1.1))
            out["ad_stats"].append(dict(date=d, platform=plat, campaign=name, landing=landing, impressions=imp, reach=round(imp * (.9 if plat == "google" else .46)),
                                        clicks=clicks, cost=round(cost, 2), conversions=round(clicks * cr * rng.uniform(.6, 1.4), 1), engagements=0 if plat == "google" else round(imp * .018)))
    out["totals"] += [dict(grain="month", date=k, **{**v, "users": round(v["users"] * .86), "new_users": round(v["new_users"] * .89), "returning_users": round(v["returning_users"] * .62)})
                      for k, v in month_acc.items()]
    for name, model in FACTS.items():
        rows = out[name]
        for j in range(0, len(rows), 5000):
            db.execute(model.__table__.insert(), [dict(origin="demo", **r) for r in rows[j:j + 5000]])
    db.add_all(UxCheck(origin="demo", path=p, check=c, severity=s, value=v, detail=t) for p, c, s, v, t in _UX)
    db.add_all(UxCheck(origin="demo", path="/", check="third_party_tag", severity="ok", value=v, detail=t) for v, t in
               ((96, "Google Tag Manager: σε 96 σελίδες, από τις οποίες 16 με φόρμα"), (96, "Meta Pixel: σε 96 σελίδες, από τις οποίες 16 με φόρμα"), (16, "reCAPTCHA: σε 16 σελίδες, από τις οποίες 16 με φόρμα")))
    db.add_all([Annotation(date=start + timedelta(days=120), text="Έναρξη εκστρατείας «Βρες τον ιατρό σου» (δείγμα)", created_by="demo"),
                Annotation(date=start + timedelta(days=330), text="Εκστρατεία πρόληψης καρκίνου του μαστού (δείγμα)", created_by="demo")])
    for kpi, val in (("appointment_requests", 800), ("engagement_rate", 62), ("organic_clicks", 16000)):
        if not db.get(Target, kpi):
            db.add(Target(kpi=kpi, value=val, updated_by="demo"))
    return {k: len(v) for k, v in out.items()}


if __name__ == "__main__":
    with SessionLocal() as s:
        if "--clear" in sys.argv:
            clear(s)
            print("Demo rows deleted.")
        else:
            print("DEMO DATA written:", generate(s))
        s.commit()
