"""What the SHSO website is made of: service categories, hospitals, health centres, districts, the events ePulse
expects from the site, and the rule that turns a path into a category.

Sources: search-engine results for shso.org.cy read on 03/12/2026 (the site itself could not be opened from the
build environment). Slugs marked verified=False were not seen and are placeholders used only by the demo data.
The CMS connector replaces this with the real page list.
"""
import re

# key: (Greek, English, group)   group: service | content | journey | other
CATEGORIES = {
    "hospitals": ("Νοσοκομεία", "Hospitals", "service"),
    "departments": ("Κλινικές και τμήματα", "Specialist departments", "service"),
    "health_centres": ("Κέντρα υγείας", "Health centres", "service"),
    "personal_doctors": ("Προσωπικοί ιατροί", "Personal doctors", "service"),
    "mental_health": ("Υπηρεσίες ψυχικής υγείας", "Mental health services", "service"),
    "ambulance": ("Υπηρεσία ασθενοφόρων", "Ambulance service", "service"),
    "diagnostics": ("Διαγνωστικές υπηρεσίες", "Diagnostic services", "service"),
    "outpatients": ("Εξωτερικά ιατρεία", "Outpatient clinics", "service"),
    "other_services": ("Άλλες εξειδικευμένες υπηρεσίες", "Other specialised services", "service"),
    "news": ("Νέα", "News", "content"),
    "press": ("Δελτία Τύπου", "Press releases", "content"),
    "announcements": ("Ανακοινώσεις", "Announcements", "content"),
    "campaigns": ("Εκστρατείες ενημέρωσης", "Public information campaigns", "content"),
    "health_articles": ("Άρθρα για την υγεία", "Health awareness articles", "content"),
    "events": ("Εκδηλώσεις", "Events", "content"),
    "podcasts": ("Podcasts", "Podcasts", "content"),
    "recruitment": ("Προκηρύξεις θέσεων", "Recruitment announcements", "content"),
    "doctor_search": ("Αναζήτηση ιατρού", "Doctor search", "journey"),
    "doctors": ("Σελίδες ιατρών", "Doctor pages", "journey"),
    "contact": ("Επικοινωνία", "Contact", "journey"),
    "paid_services": ("Υπηρεσίες επί πληρωμή", "Paid services", "journey"),
    "home": ("Αρχική σελίδα", "Home page", "other"),
    "about": ("Ο Οργανισμός", "About SHSO", "other"),
    "other": ("Άλλες σελίδες", "Other pages", "other"),
}
SERVICE_KEYS = [k for k, v in CATEGORIES.items() if v[2] == "service"]
CONTENT_KEYS = [k for k, v in CATEGORIES.items() if v[2] == "content"]

DISTRICTS = {"nicosia": ("Λευκωσία", "Nicosia"), "limassol": ("Λεμεσός", "Limassol"), "larnaca": ("Λάρνακα", "Larnaca"),
             "paphos": ("Πάφος", "Paphos"), "famagusta": ("Αμμόχωστος", "Famagusta"), "abroad": ("Εξωτερικό", "Abroad"),
             "unknown": ("Άγνωστη περιοχή", "Unknown area")}

# key: (Greek, English, district, slug, slug verified on the site's indexed pages)
HOSPITALS = {
    "nicosia": ("Γενικό Νοσοκομείο Λευκωσίας", "Nicosia General Hospital", "nicosia", "geniko-nosokomeio-lefkosias", True),
    "makarios": ("Νοσοκομείο Αρχιεπισκόπου Μακαρίου ΙΙΙ", "Archbishop Makarios III Hospital", "nicosia", "nosokomeio-archiepiskopou-makareiou-iii", True),
    "athalassa": ("Νοσοκομείο Αθαλάσσας", "Athalassa Hospital", "nicosia", "nosokomeio-athalassas", True),
    "limassol": ("Γενικό Νοσοκομείο Λεμεσού", "Limassol General Hospital", "limassol", "geniko-nosokomeio-lemesou", True),
    "troodos": ("Νοσοκομείο Τροόδους", "Troodos Hospital", "limassol", "nosokomeio-troodous", False),
    "larnaca": ("Γενικό Νοσοκομείο Λάρνακας", "Larnaca General Hospital", "larnaca", "geniko-nosokomeio-larnakas", True),
    "famagusta": ("Γενικό Νοσοκομείο Αμμοχώστου", "Famagusta General Hospital", "famagusta", "geniko-nosokomeio-ammochostou", True),
    "paphos": ("Γενικό Νοσοκομείο Πάφου", "Paphos General Hospital", "paphos", "geniko-nosokomeio-pafou", True),
    "polis": ("Νοσοκομείο Πόλεως Χρυσοχούς", "Polis Chrysochous Hospital", "paphos", "nosokomeio-poleos-chrysochous", False),
}

# The eleven centres whose pages were seen in search results, plus one unverified in Paphos so the demo covers every
# district. SHSO runs 36 to 38 centres (its own pages disagree); the CMS connector brings the full list.
HEALTH_CENTRES = {
    "aglantzia": ("Κέντρο Υγείας Αγλαντζιάς", "Aglantzia Health Centre", "nicosia", "kentro-ygeias-aglantzias", True),
    "egkomi": ("Κέντρο Υγείας Έγκωμης", "Engomi Health Centre", "nicosia", "kentro-ygeias-egkomis", True),
    "idalion": ("Κέντρο Υγείας Ιδαλίου", "Dali Health Centre", "nicosia", "kentro-ygeias-idaliou", True),
    "evrychou": ("Κέντρο Υγείας Ευρύχου", "Evrychou Health Centre", "nicosia", "kentro-ygeias-evrychou", True),
    "palaichori": ("Κέντρο Υγείας Παλαιχωρίου", "Palaichori Health Centre", "nicosia", "kentro-ygeias-palaichoriou", True),
    "agros": ("Κέντρο Υγείας Αγρού", "Agros Health Centre", "limassol", "kentro-ygeias-agrou", True),
    "omodos": ("Κέντρο Υγείας Ομόδους", "Omodos Health Centre", "limassol", "kentro-ygeias-omodous", True),
    "pachna": ("Κέντρο Υγείας Πάχνας", "Pachna Health Centre", "limassol", "kentro-ygeias-pachnas", True),
    "linopetra": ("Κέντρο Υγείας Λινόπετρας", "Linopetra Health Centre", "limassol", "kentro-ygeias-linopetras", True),
    "larnaca_old": ("Κέντρο Υγείας Λάρνακας (Παλαιό Νοσοκομείο)", "Larnaca Health Centre (Old Hospital)", "larnaca", "kentro-ygeias-palaio-nosokomeio-larnakas", True),
    "kofinou": ("Κέντρο Υγείας Κοφίνου", "Kofinou Health Centre", "larnaca", "kentro-ygeias-kofinou", True),
    "ormideia": ("Κέντρο Υγείας Ορμήδειας", "Ormideia Health Centre", "larnaca", "kentro-ygeias-ormideias", True),
    "pafos_hc": ("Κέντρο Υγείας Πάφου", "Paphos Health Centre", "paphos", "kentro-ygeias-pafou", False),
}

CHANNELS = {"organic_search": ("Οργανική αναζήτηση", "Organic search"), "direct": ("Απευθείας", "Direct"),
            "organic_social": ("Κοινωνικά δίκτυα (οργανικά)", "Organic social"), "paid_search": ("Αναζήτηση επί πληρωμή", "Paid search"),
            "paid_social": ("Κοινωνικά δίκτυα επί πληρωμή", "Paid social"), "referral": ("Παραπομπές από άλλους ιστότοπους", "Referral"),
            "ai_assistant": ("Βοηθοί τεχνητής νοημοσύνης", "AI assistants"), "email": ("Email", "Email"), "other": ("Άλλη πηγή", "Other")}
DEVICES = {"mobile": ("Κινητό", "Mobile"), "desktop": ("Υπολογιστής", "Desktop"), "tablet": ("Tablet", "Tablet")}
LANGS = {"el": ("Ελληνικά", "Greek"), "en": ("Αγγλικά", "English")}

# The tracking plan. key: (Greek, English, GA4 event name ePulse reads, funnel stage or None, what it is)
# Stage order for the appointment journey: search -> intent -> start -> submit -> complete
EVENTS = {
    "doctor_search": ("Αναζητήσεις ιατρού", "Doctor searches", "doctor_search", "search", "A search on /anazitisi-iatrou/"),
    "hospital_search": ("Αναζητήσεις νοσοκομείου", "Hospital searches", "hospital_search", "search", "Hospital picked from the hospitals list or menu"),
    "hc_search": ("Αναζητήσεις κέντρου υγείας", "Health centre searches", "health_centre_search", "search", "Centre picked from the health-centres directory"),
    "appointment_click": ("Κλικ στο κουμπί ραντεβού", "Appointment button clicks", "appointment_click", "intent", "Click on any 'Request an appointment' button"),
    "appointment_start": ("Έναρξη φόρμας ραντεβού", "Appointment form started", "appointment_form_start", "start", "First field of the appointment form filled"),
    "appointment_submit": ("Αιτήματα ραντεβού", "Appointment requests sent", "appointment_form_submit", "submit", "Appointment request form sent (a request, not a kept appointment)"),
    "booking_complete": ("Ραντεβού που έκλεισαν", "Appointments booked", "booking_complete", "complete", "Needs a feed from the booking system: the website cannot see it"),
    "external_booking": ("Μετάβαση σε εξωτερικό σύστημα ραντεβού", "External booking system referrals", "external_booking_click", "intent", "Click on a link to a booking system outside the site"),
    "phone_click": ("Κλικ σε τηλέφωνο", "Telephone clicks", "phone_click", None, "Click on a tel: link"),
    "email_click": ("Κλικ σε email", "Email clicks", "email_click", None, "Click on a mailto: link"),
    "contact_submit": ("Φόρμα επικοινωνίας", "Main contact form sent", "contact_form_submit", None, "General contact form"),
    "doctor_contact": ("Φόρμα επικοινωνίας με ιατρό", "Doctor contact form sent", "doctor_contact_submit", None, "Contact form on a doctor page"),
    "hospital_contact": ("Φόρμα επικοινωνίας με νοσοκομείο", "Hospital contact form sent", "hospital_contact_submit", None, "Contact form on a hospital page"),
    "paid_enquiry": ("Ερωτήματα για υπηρεσίες επί πληρωμή", "Paid-service enquiries", "paid_service_enquiry", None, "Enquiry sent from a paid-services page"),
    "directions_click": ("Κλικ σε οδηγίες πρόσβασης", "Directions clicks", "directions_click", None, "Click on a map or 'how to find us' link"),
    "file_download": ("Λήψεις αρχείων", "File downloads", "file_download", None, "PDF or form downloaded"),
    "ai_assistant": ("Χρήση του ψηφιακού βοηθού", "AI assistant opened", "ai_assistant_open", None, "The site's assistant opened"),
}
APPOINTMENT_EVENTS = ["appointment_click", "appointment_start", "appointment_submit", "external_booking"]
CONTACT_EVENTS = ["phone_click", "email_click", "contact_submit", "doctor_contact", "hospital_contact"]
KEY_EVENTS = ["appointment_submit", "contact_submit", "doctor_contact", "hospital_contact", "paid_enquiry"]

# key: (Greek, English, weight used to rank improvements)
UX_CHECKS = {
    "broken_link": ("Σύνδεσμοι που δεν ανοίγουν", "Broken links", 5),
    "slow_page": ("Αργή φόρτωση σελίδας", "Slow page load", 5),
    "mobile": ("Προβλήματα στο κινητό", "Mobile experience problems", 4),
    "missing_alt": ("Εικόνες χωρίς εναλλακτικό κείμενο", "Images without alternative text", 3),
    "missing_title": ("Σελίδες χωρίς τίτλο ή περιγραφή", "Pages without title or description", 3),
    "heading": ("Λάθος σειρά επικεφαλίδων", "Heading structure problems", 2),
    "readability": ("Δυσνόητο κείμενο", "Hard-to-read text", 3),
    "no_cta": ("Σελίδα υπηρεσίας χωρίς σαφή επόμενη ενέργεια", "Service page without a clear next step", 4),
    "greek_only_en": ("Αγγλική σελίδα με ελληνικό κείμενο", "English page with Greek text", 3),
    "deep_page": ("Σελίδα πολύ βαθιά στο μενού", "Page too many clicks from home", 2),
    "form_length": ("Φόρμα με πολλά πεδία", "Form with many fields", 3),
    "lang_attr": ("Δεν δηλώνεται η γλώσσα της σελίδας", "Page language not declared", 2),
    "third_party_tag": ("Κώδικας τρίτων στη σελίδα", "Third-party code on the page", 0),
}

# Figures the agency reported by e-mail for November 2026. Shown as a reference card, never mixed with ePulse figures.
BASELINE = {"month": "2026-11", "source": ("Αναφορά της Action Global Communications (email 03/12/2026)", "Action Global Communications report (e-mail of 03/12/2026)"),
            "figures": {"views": 133454, "users": 18297, "new_users": 13428, "returning_users": 8125, "organic_search": 14403, "direct": 2007,
                        "organic_social": 985, "ai_assistant": 685, "appointment_requests": 653, "doctor_contact": 199, "hospital_contact": 44, "contact_submit": 54,
                        "top_page_views": 26084}, "top_page": "/anazitisi-iatrou/"}

ROLES = {"admin": ("Διαχειριστής", "Administrator"), "analyst": ("Μάρκετινγκ", "Marketing"), "management": ("Διοίκηση (μόνο ανάγνωση)", "Management (read only)")}
# what each role may do
PERMS = {"view": {"admin", "analyst", "management"}, "export": {"admin", "analyst", "management"},
         "report": {"admin", "analyst"}, "annotate": {"admin", "analyst"}, "sync": {"admin", "analyst"},
         "sources": {"admin"}, "users": {"admin"}, "audit": {"admin"}}

_HC = {v[3]: k for k, v in HEALTH_CENTRES.items()}
_HO = {v[3]: k for k, v in HOSPITALS.items()}
_RULES = [  # first match wins
    (r"^/$", "home"), (r"^/anazitisi-iatrou", "doctor_search"), (r"^/doctor/", "doctors"),
    (r"^/hospital/", "hospitals"), (r"^/greeting/", "hospitals"), (r"^/pos-na-mas-vreite", "hospitals"),
    (r"^/health-centres?/", "health_centres"), (r"^/job-position/|^/theseis-ergasias", "recruitment"),
    (r"psixikis|psychikis|athalassas", "mental_health"), (r"asthenofor", "ambulance"),
    (r"ergastiri|aktinolog|aimatolog|kyttarogenet|diagnost|mikroviolog", "diagnostics"),
    (r"exoterika-iatreia", "outpatients"), (r"prosopik(os|oi)-iatr", "personal_doctors"),
    (r"^/clinic/", "departments"), (r"^/patient-and-visitor/", "other_services"),
    (r"mi-dikaiouch|epi-pliromi|timokatalog", "paid_services"),
    (r"^/news/|^/nea/", "news"), (r"deltio-typou|deltia-typou", "press"), (r"anakoinos", "announcements"),
    (r"ekstrateia|pagkosmia-imera", "campaigns"), (r"podcast|dialogoi-ygeias", "podcasts"), (r"ekdilos", "events"),
    (r"^/arthra/|symvoules-ygeias", "health_articles"),
    (r"epikoinonia", "contact"), (r"profil-organismou|etisies-ektheseis|dioikitiko-symvoulio", "about"),
]


def normalise(path: str) -> tuple[str, str]:
    """('/en/hospital/x/?a=1') -> ('/hospital/x/', 'en'). Query strings are dropped: they can carry personal data."""
    p = (path or "/").split("?")[0].split("#")[0]
    lang = "en" if p == "/en" or p.startswith("/en/") else "el"
    if lang == "en":
        p = p[3:] or "/"
    if not p.endswith("/") and "." not in p.rsplit("/", 1)[-1]:
        p += "/"
    return p[:300], lang


def classify(path: str) -> dict:
    """Category, hospital, health centre and district for a Greek path, from the path alone."""
    out = {"category": "other", "hospital": None, "health_centre": None, "district": None, "paid": False}
    for rx, cat in _RULES:
        if re.search(rx, path):
            out["category"] = cat
            break
    slug = path.rstrip("/").rsplit("/", 1)[-1]
    if slug in _HC:
        out["health_centre"], out["district"] = _HC[slug], HEALTH_CENTRES[_HC[slug]][2]
    for s, k in _HO.items():
        if s in path or s.replace("geniko-nosokomeio-", "") + "-" in slug + "-" and path.startswith("/clinic/"):
            out["hospital"], out["district"] = k, HOSPITALS[k][2]
            break
    out["paid"] = out["category"] == "paid_services"
    return out


def label(table: dict, key, lang: str) -> str:
    v = table.get(key)
    return (v[0] if lang == "el" else v[1]) if v else (key or "")
