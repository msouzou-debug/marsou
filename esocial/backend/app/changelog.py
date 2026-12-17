"""What changed in each release, newest first. The first entry is the version the app shows.
Add an entry here with every release; keep each line to what a user would notice."""
LOG = [
    {"v": "1.12", "date": "2026-12-17",
     "el": ["Στο κάτω μέρος του μενού: κοινή χρήση της διεύθυνσης του eSocial, ιστορικό εκδόσεων και πλήρης ανανέωση.",
            "Νέα ανάρτηση: κουμπί «Καθαρισμός» δίπλα στην αποθήκευση. Σε αποθηκευμένο πρόχειρο, στην ίδια θέση είναι η «Διαγραφή»."],
     "en": ["At the bottom of the menu: share the eSocial address, version log and hard refresh.",
            "New post: a “Clear” button beside Save draft. On a saved draft the same spot holds “Delete”."]},
    {"v": "1.11", "date": "2026-12-17",
     "el": ["Δαπάνη από τους διαφημιστικούς λογαριασμούς: ανεβάζετε την αναφορά της πλατφόρμας και αντιστοιχίζετε κάθε καμπάνια με εκστρατεία μία φορά."],
     "en": ["Spend from the ad accounts: upload the platform's report and pair each ad campaign with a campaign once."]},
    {"v": "1.10", "date": "2026-12-17",
     "el": ["Τόνος σχολίων και αναφορών (θετικός, ουδέτερος, αρνητικός) και διαγράμματα τάσεων ανά εβδομάδα."],
     "en": ["Tone of comments and mentions (positive, neutral, negative) and weekly trend charts."]},
    {"v": "1.9", "date": "2026-12-17",
     "el": ["Εισερχόμενα για τα δημόσια σχόλια και παρακολούθηση αναφορών και ειδήσεων."],
     "en": ["Inbox for public comments, and listening for mentions and news."]},
    {"v": "1.8", "date": "2026-12-17",
     "el": ["Ανέβασμα πολλών αρχείων μαζί.", "Ο βοηθός σύνταξης διαβάζει τις εικόνες της ανάρτησης όταν του το ζητήσετε."],
     "en": ["Several files in one upload.", "The writing assistant reads the post's images when you ask it to."]},
    {"v": "1.7", "date": "2026-12-16",
     "el": ["Σύγκριση περιόδων δίπλα δίπλα, με διαφορά σε αριθμό και ποσοστό."],
     "en": ["Period comparison side by side, with the difference as a number and a percentage."]},
    {"v": "1.6", "date": "2026-12-16",
     "el": ["Στατιστικά σε σύγκριση με την προηγούμενη περίοδο, την ίδια περίοδο πέρσι ή δικές σας ημερομηνίες, στην οθόνη, στις εξαγωγές, στα email και στους συνδέσμους κοινής χρήσης."],
     "en": ["Statistics compared with the previous period, the same period last year or your own dates, on screen, in exports, e-mails and share links."]},
    {"v": "1.5", "date": "2026-12-15",
     "el": ["Η εισαγωγή στατιστικών διαβάζει τα αρχεία Excel και zip των δικτύων όπως είναι.", "Δοκιμή σύνδεσης με τη Meta στις ρυθμίσεις."],
     "en": ["The statistics import reads the networks' own Excel and zip files as they are.", "Meta link check in the settings."]},
    {"v": "1.4", "date": "2026-12-03",
     "el": ["Οθόνη ρυθμίσεων σύνδεσης για τον διαχειριστή.", "Έλεγχος όλων των οθονών σε κινητό.", "Το podcast στο Spotify ως όγδοο κανάλι."],
     "en": ["Connection settings screen for the administrator.", "Every screen checked on a phone.", "The Spotify podcast as an eighth channel."]},
    {"v": "1.3", "date": "2026-12-02",
     "el": ["Πρώτη εγκατάσταση στον διακομιστή. Είσοδος με λογαριασμούς του eSocial."],
     "en": ["First install on the server. Sign-in with eSocial's own accounts."]},
]
VERSION = LOG[0]["v"]


def build() -> str:
    """The first characters of the installed build's fingerprint, written by the release script. Empty when run from source."""
    import os

    path = os.path.join(os.path.dirname(__file__), "..", "..", "VERSION")
    try:
        with open(path) as f:
            return f.read().strip()[:7]
    except OSError:
        return ""
