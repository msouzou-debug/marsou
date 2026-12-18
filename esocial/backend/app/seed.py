"""Load data.

  python -m app.seed --reference   units, network accounts, health days (safe for QA and prod)
  python -m app.seed               the above plus the prototype's sample users, posts and files (dev only)

Sample names and e-mails come from the prototype and are not real mailboxes.
"""
import io
import sys
from datetime import date, datetime, timedelta

from sqlalchemy import select

from .common import TZ, today
from .config import settings
from .db import SessionLocal
from .models import (Account, AppSetting, Approval, Asset, Campaign, CampaignBudget, Consent, HealthDay, Idea, IdeaVote,
                     Metric, Post, PostAsset, PostTemplate, PostVersion, ReportSchedule, Unit, User, UserRole)
from .storage import new_key, store

# The nine SHSO hospitals, the ambulance service and primary care. A contributor's Entra group
# is ESOCIAL-CONTRIB-<KEY>, e.g. ESOCIAL-CONTRIB-LCA.
UNITS = [("central", "Κεντρικά", "Head office"), ("shso", "ΟΚΥπΥ (γενικά)", "SHSO (general)"), ("nic", "ΓΝ Λευκωσίας", "Nicosia GH"), ("mak", "Μακάρειο Νοσοκομείο", "Makarios Hospital"),
         ("lim", "ΓΝ Λεμεσού", "Limassol GH"), ("lca", "ΓΝ Λάρνακας", "Larnaca GH"), ("pafos", "ΓΝ Πάφου", "Paphos GH"),
         ("fam", "ΓΝ Αμμοχώστου", "Famagusta GH"), ("tro", "Νοσοκομείο Τροόδους", "Troodos Hospital"),
         ("pol", "Νοσοκομείο Πόλεως Χρυσοχούς", "Polis Chrysochous Hospital"), ("ath", "Νοσοκομείο Αθαλάσσας", "Athalassa Hospital"),
         ("amb", "Υπηρεσία Ασθενοφόρων", "Ambulance Service"), ("pfy", "Κέντρα Υγείας", "Health Centres")]
# (network, name_el, name_en, unit, url, status, sample). SHSO has seven official accounts, all at head office, and no
# hospital-specific ones (owner, 01/12/2026). Facebook, Instagram, LinkedIn, X, TikTok and Threads were confirmed by the
# owner; the YouTube channel "ΟΚΥΠΥ" (@shsocy) was found by web search the same day.
# sample=True rows exist only in dev and test data, to exercise the "own hospital" rules. They are never loaded in production.
ACCOUNTS = [("fb", "ΟΚΥπΥ", "SHSO", "central", "https://www.facebook.com/shsocy/", "manual", False),
            ("ig", "@okypy.cy", None, "central", "https://www.instagram.com/okypy.cy/", "manual", False),
            ("li", "ΟΚΥπΥ - State Health Services Organisation", None, "central", "https://www.linkedin.com/company/13008676/", "manual", False),
            ("x", "@okypycy", None, "central", "https://x.com/okypycy", "manual", False),
            ("yt", "ΟΚΥπΥ", "SHSO", "central", "https://www.youtube.com/@shsocy", "manual", False),
            ("tt", "@okypycy", None, "central", "https://www.tiktok.com/@okypycy", "manual", False),
            ("fb", "ΓΝ Λάρνακας (δείγμα)", "Larnaca GH (sample)", "lca", None, "unconfirmed", True),
            ("fb", "ΓΝ Λεμεσού (δείγμα)", "Limassol GH (sample)", "lim", None, "unconfirmed", True),
            ("gbp", "ΓΝ Λευκωσίας (δείγμα)", "Nicosia GH (sample)", "nic", None, "unconfirmed", True),
            ("th", "@okypy.cy", None, "central", "https://www.threads.com/@okypy.cy", "manual", False),
            ("sp", "Διάλογοι Υγείας (podcast)", "Dialogoi Ygeias (podcast)", "central", "https://open.spotify.com/show/3ut1hRV9Qs50FDsUngUVbF", "manual", False)]
HEALTH_DAYS = [(2, 4, "Παγκόσμια Ημέρα κατά του Καρκίνου", "World Cancer Day"), (4, 7, "Παγκόσμια Ημέρα Υγείας", "World Health Day"),
               (5, 12, "Διεθνής Ημέρα Νοσηλευτών", "International Nurses Day"), (5, 31, "Παγκόσμια Ημέρα κατά του Καπνίσματος", "World No Tobacco Day"),
               (6, 14, "Παγκόσμια Ημέρα Εθελοντή Αιμοδότη", "World Blood Donor Day"), (9, 29, "Παγκόσμια Ημέρα Καρδιάς", "World Heart Day"),
               (10, 10, "Παγκόσμια Ημέρα Ψυχικής Υγείας", "World Mental Health Day"), (11, 14, "Παγκόσμια Ημέρα Διαβήτη", "World Diabetes Day"),
               (11, 17, "Παγκόσμια Ημέρα Προωρότητας", "World Prematurity Day"), (12, 1, "Παγκόσμια Ημέρα κατά του AIDS", "World AIDS Day"),
               (12, 3, "Διεθνής Ημέρα Ατόμων με Αναπηρία", "International Day of Persons with Disabilities")]
# Dev and UAT users carry role names, not people's names (decided 30/11/2026). Not real mailboxes.
USERS = [("Συντάκτης 1", "editor1@shso.org.cy", [("editor", None)]),
         ("Υπεύθυνος έγκρισης", "approver@shso.org.cy", [("approver", None)]),
         ("Συντάκτης 2 και χειριστής εισερχομένων", "editor2@shso.org.cy", [("editor", None), ("inbox", None)]),
         ("Συνεργάτης ΓΝ Λάρνακας", "contributor.lca@shso.org.cy", [("contrib", "lca")]),
         ("Συνεργάτης ΓΝ Λεμεσού", "contributor.lim@shso.org.cy", [("contrib", "lim")]),
         ("Λειτουργός Δικαιωμάτων Ασθενών", "patient.rights@shso.org.cy", [("inbox", None)]),
         ("Διαχειριστής και υπεύθυνος έγκρισης", "admin@shso.org.cy", [("admin", None), ("approver", None)]),
         ("Χρήστης μόνο για ανάγνωση", "viewer@shso.org.cy", [("viewer", None)]),
         ("Εκπρόσωπος Τύπου", "spokesperson@shso.org.cy", [("spokes", None)])]
# Generic starting texts. Square brackets mark what the editor fills in; a post can't be submitted while any remain.
# Added 18/12/2026 from Marketing's two specimen graphics: the doctor profile card and the equipment card.
TEMPLATES_2 = [
    ("Προφίλ γιατρού", "Doctor profile",
     "Γνωρίστε τους ανθρώπους του ΟΚΥπΥ.\n\nΔρ. [Όνομα και επώνυμο]\n[Ειδικότητα]\n[Νοσοκομείο]\n\n[Δύο προτάσεις για την εμπειρία και το πεδίο του γιατρού]\n\nΓια ραντεβού: [τηλέφωνο ή σύνδεσμος]\nwww.shso.org.cy\n\n#ΟΚΥπΥ #ΓεΣΥ",
     "Meet the people of SHSO.\n\nDr [First and last name]\n[Specialty]\n[Hospital]\n\n[Two sentences on the doctor's experience and field]\n\nFor appointments: [phone or link]\nwww.shso.org.cy\n\n#SHSO #GeSY"),
    ("Νέος εξοπλισμός: «Χτίζουμε σήμερα τη φροντίδα του αύριο»", "Equipment update: “Building tomorrow's care today”",
     "Χτίζουμε σήμερα τη φροντίδα του αύριο.\n\n[Εξοπλισμός] για τις ανάγκες [νοσοκομείο ή Νοσοκομεία του ΟΚΥπΥ].\n\n[Τι αλλάζει για τους ασθενείς, σε μία ή δύο προτάσεις]\n\n[Χρηματοδότηση, αν ισχύει: π.χ. Ευρωπαϊκή Ένωση, NextGenerationEU]\n\n#ΟΚΥπΥ #ΚύπροςΤοΑύριο",
     "Building tomorrow's care today.\n\n[Equipment] for the needs of [hospital or SHSO hospitals].\n\n[What changes for patients, in one or two sentences]\n\n[Funding, if any: e.g. European Union, NextGenerationEU]\n\n#SHSO #CyprusTomorrow"),
]
TEMPLATES = [
    ("Θέσεις εργασίας", "Vacancies",
     "Ο ΟΚΥπΥ ζητά [ειδικότητα] για [νοσοκομείο ή υπηρεσία]. Αιτήσεις γίνονται δεκτές μέχρι τις [ημερομηνία]. Δείτε την προκήρυξη και υποβάλετε αίτηση: [σύνδεσμος]",
     "SHSO is looking for [specialty] at [hospital or service]. Applications close on [date]. Read the notice and apply: [link]"),
    ("Ανακοίνωση για υπηρεσία", "Service notice",
     "Από [ημερομηνία], [υπηρεσία] στο [νοσοκομείο] [τι αλλάζει]. Για πληροφορίες καλέστε στο [τηλέφωνο].",
     "From [date], [service] at [hospital] [what changes]. For information call [phone]."),
    ("Αλλαγή ωραρίου Εξωτερικών Ιατρείων", "Outpatient clinic hours change",
     "Από [ημερομηνία] τα Εξωτερικά Ιατρεία [ειδικότητα] στο [νοσοκομείο] λειτουργούν [ημέρες και ώρες]. Τα ραντεβού που έχετε ήδη κλείσει ισχύουν κανονικά. Για νέο ραντεβού καλέστε στο [τηλέφωνο].",
     "From [date] the [specialty] outpatient clinic at [hospital] is open [days and hours]. Appointments already booked stay as they are. To book, call [phone]."),
    ("Νέα υπηρεσία ή νέος εξοπλισμός", "New service or equipment",
     "Σε λειτουργία [νέα υπηρεσία ή εξοπλισμός] στο [νοσοκομείο]. [Τι σημαίνει για τους ασθενείς, σε μία πρόταση].",
     "[New service or equipment] is now running at [hospital]. [What it means for patients, in one sentence]."),
    ("Ημέρα υγείας", "Health awareness day",
     "Σήμερα είναι η [ονομασία ημέρας]. [Το μήνυμα της ημέρας σε μία πρόταση]. Μάθετε περισσότερα: [σύνδεσμος]",
     "Today is [name of the day]. [The day's message in one sentence]. Find out more: [link]"),
    ("Συμβουλή υγείας", "Health tip",
     "[Θέμα]: [μία απλή συμβουλή σε μία πρόταση]. Αν έχετε απορίες, μιλήστε με τον προσωπικό σας γιατρό.",
     "[Topic]: [one simple tip in one sentence]. If you have questions, talk to your personal doctor."),
    ("Εκδήλωση", "Event",
     "Σας περιμένουμε [ημέρα και ημερομηνία] στις [ώρα], [χώρος], για [εκδήλωση]. Η είσοδος είναι ελεύθερη. Δηλώστε συμμετοχή: [σύνδεσμος]",
     "Join us on [day and date] at [time], [place], for [event]. Entry is free. Register: [link]"),
    ("Αιμοδοσία", "Blood donation",
     "Αιμοδοσία [ημέρα και ημερομηνία], [ώρες], [χώρος]. Χρειάζεται περίπου μισή ώρα. Έχετε μαζί σας την ταυτότητά σας.",
     "Blood donation on [day and date], [hours], [place]. It takes about half an hour. Bring your identity card."),
    ("Ευχαριστίες προς το προσωπικό", "Thanks to staff",
     "Ευχαριστούμε [ομάδα ή τμήμα] του [νοσοκομείο] για [τι έκαναν].",
     "Thank you to [team or department] at [hospital] for [what they did]."),
]


def reference(db, samples=False):
    """Safe to run again: adds what is missing, changes nothing that exists. samples=True adds the sample hospital pages."""
    have = set(db.scalars(select(Unit.key)))
    db.add_all(Unit(key=k, name_el=el, name_en=en) for k, el, en in UNITS if k not in have)
    db.flush()
    fresh = not db.scalar(select(Account.id).limit(1))
    if fresh:
        db.add_all(Account(network=n, name_el=el, name_en=en, unit_key=u, url=url, status=st) for n, el, en, u, url, st, smp in ACCOUNTS if samples or not smp)
        db.add_all(HealthDay(month=m, day=d, name_el=el, name_en=en) for m, d, el, en in HEALTH_DAYS)
    else:  # a network added to eSocial later (the podcast, 03/12/2026): load its account once, touch nothing else
        nets = set(db.scalars(select(Account.network)))
        db.add_all(Account(network=n, name_el=el, name_en=en, unit_key=u, url=url, status=st) for n, el, en, u, url, st, smp in ACCOUNTS if not smp and n not in nets)
    if not db.scalar(select(PostTemplate.id).limit(1)):
        db.add_all(PostTemplate(name_el=a, name_en=b, text_el=c, text_en=d) for a, b, c, d in TEMPLATES)
    if not db.get(AppSetting, "_qa_starter"):  # loaded once: a question the desk later deletes does not come back
        from . import faq
        from .models import QaItem
        have = {(r.topic, r.question) for r in db.scalars(select(QaItem))}
        for topic, question, answer in faq.STARTER:
            if (topic, question) not in have:
                db.add(QaItem(topic=topic, question=question, answer=answer, template=True, updated_by="eSocial"))
        db.add(AppSetting(key="_qa_starter", value="1", updated_by="eSocial"))
    if not db.get(AppSetting, "_templates_2"):  # loaded once: a template the users later delete does not come back
        have_t = set(db.scalars(select(PostTemplate.name_el)))
        db.add_all(PostTemplate(name_el=a, name_en=b, text_el=c, text_en=d, card=k) for (a, b, c, d), k in zip(TEMPLATES_2, ("doctor", "equipment")) if a not in have_t)
        db.add(AppSetting(key="_templates_2", value="1", updated_by="eSocial"))
    db.flush()
    return fresh or len(have) < len(UNITS)


def _png(c1, c2):
    from PIL import Image

    im = Image.new("RGB", (800, 500))
    a, b = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (c1, c2))
    px = im.load()
    for x in range(800):
        col = tuple(int(a[i] + (b[i] - a[i]) * x / 799) for i in range(3))
        for y in range(500):
            px[x, y] = col
    buf, th = io.BytesIO(), io.BytesIO()
    im.save(buf, "PNG")
    im.thumbnail((640, 640))
    im.save(th, "JPEG", quality=80)
    return buf.getvalue(), th.getvalue()


def sample(db):
    t = today()
    users = {}
    for name, email, roles in USERS:
        u = User(name=name, email=email, username=email.split("@")[0], roles=[UserRole(role=r, unit_key=k, granted_by="seed") for r, k in roles])
        db.add(u)
        users[email.split("@")[0]] = u
    db.add(User(name="Πρώην συνεργάτης (ανενεργός)", email="former.user@shso.org.cy", active=False))
    db.flush()
    ed, ap, lca, lim = users["editor1"], users["approver"], users["contributor.lca"], users["contributor.lim"]
    db.add(ReportSchedule(name="Μηνιαία αναφορά για την ομάδα Μάρκετινγκ", frequency="monthly", formats=["pdf", "xlsx"], lang="el", include_team=True, recipients=[], created_by=users["admin"].id))
    acc = {i + 1: a for i, a in enumerate(db.scalars(select(Account).order_by(Account.id)))}

    def asset(name_el, name_en, c1, c2, unit, alt_el, alt_en, people=False, to=None, tags=(), by=ed, kind="image", fn=None, captions=False):
        key = new_key(unit, fn or "x.png")
        thumb_key = None
        if kind == "image":
            png, th = _png(c1, c2)
            thumb_key = key.rsplit(".", 1)[0] + "_thumb.jpg"
            store().put(key, io.BytesIO(png), "image/png")
            store().put(thumb_key, io.BytesIO(th), "image/jpeg")
            size, mime = len(png), "image/png"
        else:
            data = b"%PDF-1.4\n% sample file from the eSocial seed\n" if kind == "pdf" else b"sample video placeholder"
            store().put(key, io.BytesIO(data), "application/pdf" if kind == "pdf" else "video/mp4")
            size, mime = len(data), "application/pdf" if kind == "pdf" else "video/mp4"
        consent = None
        if people and to:
            consent = Consent(person_ref="SYG-" + str(to.year), form_filename="SYG.pdf", scope="Όλα τα δίκτυα", valid_to=to)
            db.add(consent)
            db.flush()
        a = Asset(name_el=name_el, name_en=name_en, storage_key=key, thumb_key=thumb_key, filename=fn or name_en.lower().replace(" ", "_") + ".png",
                  mime=mime, kind=kind, size=size, source="pc", tags=list(tags), unit_key=unit, alt_el=alt_el, alt_en=alt_en,
                  has_people=people, captions=captions, consent_id=consent.id if consent else None, uploaded_by=by.id)
        db.add(a)
        db.flush()
        return a

    m1 = asset("Παγκόσμια Ημέρα Διαβήτη", "World Diabetes Day", "#1B75BB", "#069FEC", "central", "Μπλε κύκλος, το σύμβολο της Παγκόσμιας Ημέρας Διαβήτη", "Blue circle, the World Diabetes Day symbol", tags=["εκστρατεία", "διαβήτης"])
    m2 = asset("Νέος αξονικός τομογράφος, ΓΝ Λάρνακας", "New CT scanner, Larnaca GH", "#25A3DC", "#8BC53F", "lca", "Ακτινολόγος δίπλα στον νέο αξονικό τομογράφο", "Radiographer next to the new CT scanner", True, t + timedelta(days=210), ["εξοπλισμός"], lca)
    m3 = asset("Η ομάδα του ΤΑΕΠ Λεμεσού", "Limassol A&E team", "#1B75BB", "#8BC53F", "lim", "Η ομάδα του Τμήματος Ατυχημάτων και Επειγόντων Περιστατικών", "The Accident & Emergency team", True, t - timedelta(days=6), ["προσωπικό"], lim)
    m4 = asset("Θέσεις νοσηλευτών", "Nursing vacancies", "#069FEC", "#1B75BB", "central", "Γραφικό με τον τίτλο «Ελάτε στην ομάδα μας»", "Graphic with the title “Join our team”", tags=["προσλήψεις"])
    m5 = asset("Αντιγριπικός εμβολιασμός", "Flu vaccination", "#8BC53F", "#25A3DC", "central", "Νοσηλεύτρια εμβολιάζει ενήλικα σε κέντρο υγείας", "A nurse vaccinates an adult at a health centre", True, t + timedelta(days=14), ["πρόληψη"])
    m7 = asset("Βίντεο: προετοιμασία για τα Εξωτερικά Ιατρεία", "Video: preparing for your outpatient visit", "", "", "central", "Νοσηλεύτρια εξηγεί τα βήματα μιας επίσκεψης στα Εξωτερικά Ιατρεία", "A nurse explains the steps of an outpatient visit", tags=["βίντεο"], kind="video", fn="exoterika_iatreia.mp4", captions=True)
    asset("Οδηγός ασθενούς για τα ΤΑΕΠ (PDF)", "A&E patient guide (PDF)", "", "", "central", "Οδηγός οκτώ σελίδων για όσους έρχονται στα Τμήματα Ατυχημάτων και Επειγόντων Περιστατικών", "Eight-page guide for people coming to Accident & Emergency", tags=["οδηγός", "ΤΑΕΠ"], kind="pdf", fn="odigos_asthenon_TAEP.pdf")

    def camp(el, en, goal_el, goal_en, start, end, status, accs, kpi, target, tags, utm, paid):
        c = Campaign(name_el=el, name_en=en, goal_el=goal_el, goal_en=goal_en, start=start, end=end, owner_id=ed.id, status=status,
                     kpi=kpi, target=target, hashtags=tags, utm=utm, accounts=[acc[i] for i in accs],
                     budgets=[CampaignBudget(network=n, budget=v[0], spent=v[1], paid_clicks=v[2]) for n, v in paid.items()])
        db.add(c)
        db.flush()
        return c

    prev = camp("Πρόληψη", "Prevention", "Περισσότεροι εμβολιασμοί για τη γρίπη και ενημέρωση για τον διαβήτη και το AIDS.", "More flu vaccinations and awareness of diabetes and AIDS.",
                t - timedelta(days=56), t + timedelta(days=35), "active", [1, 2, 3, 4, 6], "reach", 600000, "#Πρόληψη #ΟΚΥπΥ #Υγεία", "prevention", {"fb": [1500, 820, 3110], "ig": [1000, 610, 2240], "tt": [800, 300, 1460]})
    hire = camp("Προσλήψεις νοσηλευτών", "Nurse recruitment", "Αιτήσεις για 120 θέσεις νοσηλευτών.", "Applications for 120 nursing posts.",
                t - timedelta(days=6), t + timedelta(days=19), "active", [1, 3, 7, 8], "clicks", 5000, "#ΘέσειςΕργασίας #Νοσηλευτές #ΟΚΥπΥ", "nurses", {"li": [1200, 150, 410], "fb": [600, 90, 380]})
    camp("Νέες υπηρεσίες", "New services", "Ενημέρωση για νέα ιατρεία και νέο εξοπλισμό στα νοσοκομεία.", "Tell people about new clinics and equipment in our hospitals.",
         t + timedelta(days=5), t + timedelta(days=94), "planned", [1, 2, 7, 8, 9], "reach", 200000, "#ΟΚΥπΥ #ΝέεςΥπηρεσίες", "newservices", {})

    def at(days, hh, mm=0):
        d = t + timedelta(days=days)
        return datetime(d.year, d.month, d.day, hh, mm, tzinfo=TZ)

    ok = {"pd": True, "cl": True, "un": True}

    def post(accs, el, en, media, when, status, owner, c=None, steps=()):
        p = Post(owner_id=owner.id, text_el=el, text_en=en, formats={}, checks=ok if status != "draft" else {}, scheduled_at=when,
                 status=status, campaign_id=c.id if c else None, accounts=[acc[i] for i in accs],
                 asset_links=[PostAsset(asset_id=m.id, position=i) for i, m in enumerate(media)])
        if status != "draft":
            p.submitted_by = owner.id
        db.add(p)
        db.flush()
        if status != "draft":
            db.add(PostVersion(post_id=p.id, version=1, snapshot={"text_el": el, "text_en": en}, created_by=owner.id))
        for action, who, comment in steps:
            db.add(Approval(post_id=p.id, version=1, action=action, user_id=who.id, actor=who.name, comment=comment))
        return p

    p1 = post([1, 2, 3], "Σήμερα είναι η Παγκόσμια Ημέρα Διαβήτη. Δείτε ποια είναι τα πρώτα σημάδια και κλείστε ραντεβού στα διαβητολογικά ιατρεία των νοσοκομείων μας.", "Today is World Diabetes Day. Learn the early signs and book an appointment at our hospitals' diabetes clinics.", [m1], at(-12, 10), "published", ed, prev, [("submit", ed, ""), ("approve", ap, ""), ("published", ed, "")])
    post([7], "Σε λειτουργία ο νέος αξονικός τομογράφος στο Γενικό Νοσοκομείο Λάρνακας. Οι ασθενείς της επαρχίας θα περιμένουν λιγότερο για εξέταση.", "", [m2], at(1, 11), "review", lca, None, [("submit", lca, "")])
    post([1, 2, 4], "Ξεκίνησε η περίοδος της γρίπης. Το αντιγριπικό εμβόλιο είναι ο πιο απλός τρόπος να προστατέψετε εσάς και τους δικούς σας.", "Flu season has started. The flu vaccine is the simplest way to protect yourself and your family.", [m5], at(2, 9, 30), "approved", ed, prev, [("submit", ed, ""), ("approve", ap, "")])
    post([3, 1], "Ο ΟΚΥπΥ προσλαμβάνει νοσηλευτές σε όλες τις επαρχίες. Δείτε τις θέσεις και υποβάλετε αίτηση.", "SHSO is hiring nurses in every district. See the vacancies and apply.", [m4], at(5, 10), "draft", ed, hire)
    post([8], "Ευχαριστούμε την ομάδα του ΤΑΕΠ Λεμεσού για όσα κάνει κάθε μέρα.", "", [m3], at(7, 12), "changes", lim, None, [("submit", lim, ""), ("changes", ap, "Η συγκατάθεση για τη φωτογραφία έληξε. Χρειάζεται νέο έντυπο ή άλλη φωτογραφία.")])
    post([5, 6], "Βίντεο: πώς να προετοιμαστείτε για την επίσκεψή σας στα Εξωτερικά Ιατρεία.", "Video: how to prepare for your outpatient appointment.", [m7], at(9, 17), "approved", ed, None, [("submit", ed, ""), ("approve", ap, "")])
    post([1, 4], "Ο έλεγχος για τον HIV είναι δωρεάν και εμπιστευτικός σε όλα τα νοσοκομεία του ΟΚΥπΥ.", "HIV testing is free and confidential at every SHSO hospital.", [], at(3, 9), "review", ed, prev, [("submit", ed, "")])
    p8 = post([1], "Αλλάζει το ωράριο των Εξωτερικών Ιατρείων Καρδιολογίας.", "Cardiology outpatient clinic hours are changing.", [], at(-6, 8), "published", ed, prev, [("submit", ed, ""), ("approve", ap, ""), ("published", ed, "")])
    post([9], "Νέο ωράριο για τα Εξωτερικά Ιατρεία του ΓΝ Λευκωσίας κατά τις γιορτές.", "New holiday hours for Nicosia GH outpatient clinics.", [], at(18, 8), "draft", ed)
    for p, vals in ((p1, {"fb": (48200, 2310, 640), "ig": (31100, 2900, 410), "li": (9800, 310, 120)}), (p8, {"fb": (22700, 640, 210)})):
        for net, (reach, eng, clicks) in vals.items():
            for m, v in (("reach", reach), ("eng", eng), ("clicks", clicks)):
                db.add(Metric(post_id=p.id, account_id=next(a.id for a in p.accounts if a.network == net), level="post", label=p.text_el[:300], network=net, date=p.scheduled_at.date(), metric=m, value=v, source="sample"))

    from . import inbox as _inbox
    from .db import now as _now
    from datetime import timedelta as _td
    fb = db.scalar(select(Account).where(Account.network == "fb", Account.unit_key == "central"))
    ig = db.scalar(select(Account).where(Account.network == "ig", Account.unit_key == "central"))
    for i, (kind, acc, author, text, url) in enumerate([
            ("comment", fb, "Δείγμα χρήστη Α", "Πότε ανοίγουν τα ραντεβού για τον αντιγριπικό εμβολιασμό στη Λεμεσό;", "https://www.facebook.com/okypy.cy/posts/1?comment_id=1"),
            ("comment", fb, "Δείγμα χρήστη Β", "Περίμενα τέσσερις ώρες στο ΤΑΕΠ χθες. Απαράδεκτο.", "https://www.facebook.com/okypy.cy/posts/1?comment_id=2"),
            ("comment", ig, "deigma_xristi_c", "Παίρνω αντιπηκτικά, μπορώ να κάνω το εμβόλιο;", "https://www.instagram.com/p/sample/c/3"),
            ("comment", ig, "deigma_xristi_d", "Συγχαρητήρια στο προσωπικό της Παιδιατρικής!", "https://www.instagram.com/p/sample/c/4"),
            ("mention", fb, "Δείγμα σελίδας", "Ευχαριστούμε τον ΟΚΥπΥ για τη συνεργασία στην ημερίδα.", "https://www.facebook.com/sample/posts/5"),
            ("news", None, "news.example.cy", "ΟΚΥπΥ: νέο ωράριο στα Εξωτερικά Ιατρεία. Δείγμα είδησης για τις δοκιμές.", "https://news.example.cy/okypy-orario")]):
        _inbox.add(db, kind=kind, source="sample", external_id=f"sample:{i}", text=text, url=url, author=author,
                   network=acc.network if acc else None, account=acc, received_at=_now() - _td(hours=3 * i + 1))

    ideas = [("Σειρά «Γνωρίστε την ομάδα» για κάθε νοσοκομείο", "Σύντομα βίντεο 30 δευτερολέπτων με προσωπικό (χρειάζεται συγκατάθεση).", "", ["ig", "tt", "fb"], ed, [ed, ap, lca]),
             ("Ερωτήσεις και απαντήσεις για το ΓεΣΥ", "Οι πιο συχνές ερωτήσεις από τα εισερχόμενα, μία την εβδομάδα.", "", ["fb", "x", "th"], ed, [ap, lca]),
             ("Ωράρια γιορτών στο Google", "Ενημέρωση ωραρίων Χριστουγέννων σε όλα τα προφίλ Google των νοσοκομείων.", "", ["gbp"], lca, [ed])]
    for title, notes, link, nets, who, voters in ideas:
        db.add(Idea(title=title, notes=notes, link=link, networks=nets, author_id=who.id, unit_key="central",
                    votes=[IdeaVote(user_id=v.id) for v in voters]))


def status(db) -> None:
    """What the database holds, so the owner can see whether any sample or test data is in it. Reads only."""
    from sqlalchemy import func

    from .models import Asset, Campaign, Idea, Metric, Post, StatImport
    n = lambda m, *w: db.scalar(select(func.count()).select_from(m).where(*w))  # noqa: E731
    print(f"users: {n(User)}  (with a sample e-mail such as editor1@shso.org.cy: {n(User, User.email.in_([u[0] for u in USERS]))})")
    print(f"accounts: {n(Account)}  (sample hospital pages: {n(Account, Account.status == 'unconfirmed')})")
    print(f"posts: {n(Post)}   media files: {n(Asset)}   campaigns: {n(Campaign)}   ideas: {n(Idea)}")
    print(f"statistics rows: {n(Metric)}  (loaded from files: {n(Metric, Metric.import_id.is_not(None))}, other: {n(Metric, Metric.import_id.is_(None))})   files loaded: {n(StatImport)}")
    for i in db.scalars(select(StatImport).order_by(StatImport.id)):
        print(f"  file: {i.filename[:70]} | {i.level} | {i.date_from} to {i.date_to} | {i.rows} rows")


def main():
    if "--status" in sys.argv:
        with SessionLocal() as db:
            status(db)
        return
    ref_only = "--reference" in sys.argv
    if not ref_only and settings.env == "prod":
        sys.exit("Sample data is not allowed in production. Use --reference.")
    with SessionLocal() as db:
        fresh = reference(db, samples=not ref_only)
        if not ref_only:
            if db.scalar(select(User.id).limit(1)):
                print("Users exist already: sample data skipped.")
            else:
                sample(db)
        db.commit()
        print("Reference data loaded." if fresh else "Reference data was already there.")


if __name__ == "__main__":
    main()
