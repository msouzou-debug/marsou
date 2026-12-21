"""Business rules ported from eSocial_Prototype.html v0.4.

PERMS is the approved access-rights matrix (26/11/2026). The prototype is the single source
of truth, so this table is a literal copy: do not edit it here without a signed-off change.
Column order: admin approver editor contrib inbox viewer spokes.
  y = yes, u = own hospital only, o = own items only, - = no

The spokesperson column and the two spokes.* rows were added on 18/12/2026 at the owner's request: the role reads
everything a read-only user reads and works in the spokesperson's screen; it writes no posts.
The two events.* rows were added on 21/12/2026 at the owner's request ("spokesperson and marketing only").
"""
import re as _re
from datetime import date

SHARED_UNITS = {"central", "shso"}   # head office and organisation-wide items are shared with every hospital
RKEYS = ["admin", "approver", "editor", "contrib", "inbox", "viewer", "spokes"]
RNAMES = {
    "admin": {"el": "Διαχειριστής", "en": "Administrator"},
    "approver": {"el": "Υπεύθυνος έγκρισης", "en": "Approver"},
    "editor": {"el": "Συντάκτης", "en": "Editor"},
    "contrib": {"el": "Συνεργάτης νοσοκομείου", "en": "Hospital contributor"},
    "inbox": {"el": "Χειριστής εισερχομένων", "en": "Inbox agent"},
    "viewer": {"el": "Μόνο ανάγνωση", "en": "Read-only"},
    "spokes": {"el": "Εκπρόσωπος Τύπου", "en": "Spokesperson"},
}
PERMS = [
    ["g", {"el": "Αναρτήσεις και ημερολόγιο", "en": "Posts and calendar"}],
    ["post.view", {"el": "Προβολή ημερολογίου και αναρτήσεων", "en": "View calendar and posts"}, "y y y u y y y"],
    ["post.edit", {"el": "Δημιουργία και αλλαγή προχείρου, υποβολή για έγκριση", "en": "Create and edit drafts, submit for approval"}, "- y y u - - -"],
    ["post.approve", {"el": "Έγκριση, απόρριψη ή αίτημα αλλαγών (όχι για δικές του αναρτήσεις)", "en": "Approve, reject or request changes (not own posts)"}, "- y - - - - -"],
    ["post.external", {"el": "Αποστολή για εξωτερική έγκριση", "en": "Send for external approval"}, "- y y - - - -"],
    ["post.delete", {"el": "Διαγραφή ανάρτησης που δεν έχει δημοσιευτεί", "en": "Delete an unpublished post"}, "- y o o - - -"],
    ["post.pause", {"el": "Αναστολή όλων των δημοσιεύσεων (κρίση)", "en": "Pause all publishing (crisis)"}, "- y - - - - -"],
    ["g", {"el": "Βιβλιοθήκη πολυμέσων", "en": "Media library"}],
    ["lib.view", {"el": "Προβολή αρχείων", "en": "View files"}, "y y y u y y y"],
    ["lib.upload", {"el": "Ανέβασμα αρχείων (υπολογιστής, cloud, Canva)", "en": "Upload files (computer, cloud, Canva)"}, "- y y u - - -"],
    ["lib.edit", {"el": "Αλλαγή περιγραφής και στοιχείων συγκατάθεσης", "en": "Edit description and consent details"}, "- y y o - - -"],
    ["lib.delete", {"el": "Διαγραφή αρχείου (π.χ. όταν ανακαλείται η συγκατάθεση)", "en": "Delete a file (e.g. consent withdrawn)"}, "y y - - - - -"],
    ["g", {"el": "Εκστρατείες και ιδέες", "en": "Campaigns and ideas"}],
    ["camp.view", {"el": "Προβολή εκστρατειών", "en": "View campaigns"}, "y y y u y y y"],
    ["camp.edit", {"el": "Δημιουργία και αλλαγή εκστρατείας, προϋπολογισμός και δαπάνη", "en": "Create and edit campaigns, budget and spend"}, "- y y - - - -"],
    ["idea.add", {"el": "Προσθήκη ιδεών και ψήφος", "en": "Add ideas and vote"}, "- y y u y - -"],
    ["g", {"el": "Εισερχόμενα", "en": "Inbox"}],
    ["inbox.view", {"el": "Προβολή μηνυμάτων και σχολίων", "en": "View messages and comments"}, "- y y u y - -"],
    ["inbox.reply", {"el": "Απάντηση", "en": "Reply"}, "- y y u y - -"],
    ["inbox.assign", {"el": "Ανάθεση, ετικέτες, παραπομπή στο Γραφείο Δικαιωμάτων Ασθενών", "en": "Assign, tag, refer to the Patient Rights Office"}, "- y y - y - -"],
    ["g", {"el": "Στατιστικά και αναφορές", "en": "Statistics and reports"}],
    ["stats.view", {"el": "Προβολή στατιστικών και παρακολούθησης αναφορών", "en": "View statistics and listening"}, "y y y u y y y"],
    ["stats.export", {"el": "Εξαγωγή σε PDF, HTML, Excel, PowerPoint", "en": "Export to PDF, HTML, Excel, PowerPoint"}, "y y y u y y y"],
    ["stats.share", {"el": "Αυτόματη αποστολή και σύνδεσμος κοινοποίησης", "en": "Scheduled e-mail and share link"}, "- y y - - - -"],
    ["stats.import", {"el": "Εισαγωγή αρχείων CSV από τα δίκτυα", "en": "Import network CSV files"}, "- y y - - - -"],
    ["link.edit", {"el": "Αλλαγή σελίδας συνδέσμων", "en": "Edit the link page"}, "- y y - - - -"],
    ["g", {"el": "Εκπρόσωπος Τύπου", "en": "Spokesperson"}],
    ["spokes.view", {"el": "Προβολή ενημέρωσης, δηλώσεων και ερωτήσεων-απαντήσεων", "en": "View the briefing, statements and questions and answers"}, "y y y - y y y"],
    ["spokes.edit", {"el": "Καταγραφή δηλώσεων, ερωτήσεων-απαντήσεων και ερωτημάτων δημοσιογράφων, αποστολή ενημέρωσης", "en": "Record statements, questions and answers and journalists' enquiries; send the brief"}, "y y y - y - y"],
    ["events.view", {"el": "Προβολή εκδηλώσεων και λίστας προσκεκλημένων", "en": "View events and guest lists"}, "y y y - - - y"],
    ["events.edit", {"el": "Καταχώριση εκδηλώσεων, λίστα ενεργειών, προσκεκλημένοι, πρόχειρο πρόσκλησης", "en": "Record events, checklist, guests, invitation draft"}, "y y y - - - y"],
    ["g", {"el": "Διαχείριση", "en": "Administration"}],
    ["admin.users", {"el": "Χρήστες, ρόλοι και νοσοκομεία", "en": "Users, roles and hospitals"}, "y - - - - - -"],
    ["admin.accounts", {"el": "Σύνδεση λογαριασμών δικτύων και διαφημίσεων", "en": "Connect network and ad accounts"}, "y - - - - - -"],
    ["admin.settings", {"el": "Ρυθμίσεις: πρότυπα, ημέρες υγείας, κανόνες δικτύων, χρόνος διατήρησης", "en": "Settings: templates, health days, network rules, retention"}, "y - - - - - -"],
    ["admin.audit", {"el": "Προβολή και εξαγωγή αρχείου ενεργειών", "en": "View and export the activity log"}, "y y - - - - -"],
]
PMAP: dict[str, dict[str, str]] = {}
for _p in PERMS:
    if _p[0] != "g":
        _v = _p[2].split(" ")
        PMAP[_p[0]] = {r: ("" if _v[i] == "-" else _v[i]) for i, r in enumerate(RKEYS)}


class Grant:
    """What a user may do for one permission, after adding up all their roles."""

    def __init__(self, full=False, units=None, own=False):
        self.full, self.units, self.own = full, set(units or ()), own

    def __bool__(self):
        return self.full or bool(self.units) or self.own

    def allows(self, unit_keys=(), is_owner=False) -> bool:
        if self.full:
            return True
        if self.own and is_owner:
            return True
        return bool(self.units & set(unit_keys))


def grant(perm: str, roles: list[tuple[str, str | None]]) -> Grant:
    """roles = [(role, unit_key or None)]. Roles are additive."""
    g = Grant()
    for role, unit in roles:
        v = PMAP.get(perm, {}).get(role, "")
        if v == "y":
            g.full = True
        elif v == "u" and unit:
            g.units.add(unit)
        elif v == "o":
            g.own = True
    return g


# ---------------- networks, formats, files ----------------
NETS = {
    "fb": {"n": "Facebook", "s": "FB", "lim": 63206},
    "ig": {"n": "Instagram", "s": "IG", "lim": 2200},
    "li": {"n": "LinkedIn", "s": "in", "lim": 3000},
    "x": {"n": "X", "s": "X", "lim": 280},
    "yt": {"n": "YouTube", "s": "YT", "lim": 5000},
    "tt": {"n": "TikTok", "s": "TT", "lim": 2200},
    "gbp": {"n": "Google Business Profile", "s": "G", "lim": 1500},
    "th": {"n": "Threads", "s": "Th", "lim": 500},
    "sp": {"n": "Podcast (Spotify)", "s": "Pod", "lim": 4000},  # the episode's title and description; the audio goes up in Spotify for Creators
}
# [key, label, "manual" when it goes out from the phone]
FORMATS = {
    "fb": [["post", {"el": "Ανάρτηση", "en": "Post"}], ["reel", {"el": "Reel", "en": "Reel"}], ["story", {"el": "Story", "en": "Story"}, "manual"]],
    "ig": [["post", {"el": "Ανάρτηση", "en": "Post"}], ["carousel", {"el": "Carousel", "en": "Carousel"}], ["reel", {"el": "Reel", "en": "Reel"}], ["story", {"el": "Story", "en": "Story"}]],
    "li": [["post", {"el": "Ανάρτηση", "en": "Post"}], ["doc", {"el": "Έγγραφο", "en": "Document"}]],
    "x": [["post", {"el": "Ανάρτηση", "en": "Post"}], ["thread", {"el": "Νήμα", "en": "Thread"}]],
    "yt": [["video", {"el": "Βίντεο", "en": "Video"}], ["short", {"el": "Shorts", "en": "Shorts"}]],
    "tt": [["video", {"el": "Βίντεο", "en": "Video"}], ["photo", {"el": "Φωτογραφίες", "en": "Photos"}]],
    "gbp": [["update", {"el": "Ενημέρωση", "en": "Update"}], ["event", {"el": "Εκδήλωση", "en": "Event"}]],
    "th": [["post", {"el": "Ανάρτηση", "en": "Post"}]],
    "sp": [["episode", {"el": "Επεισόδιο", "en": "Episode"}], ["trailer", {"el": "Τρέιλερ", "en": "Trailer"}]],
}
# sample suggestion until 90 days of statistics exist (prototype BEST)
BEST = {"fb": [1, "19:00"], "ig": [3, "20:30"], "li": [2, "09:00"], "x": [0, "12:30"], "yt": [6, "18:00"], "tt": [4, "21:00"], "gbp": [0, "08:00"], "th": [3, "20:00"], "sp": [2, "07:00"]}
EXT = {
    "image": ["jpg", "jpeg", "png", "gif", "webp", "heic", "heif", "bmp", "tif", "tiff", "svg"],
    "video": ["mp4", "mov", "m4v", "avi", "mkv", "webm", "wmv", "mpg", "mpeg", "3gp"],
    "pdf": ["pdf"],
    "doc": ["doc", "docx", "ppt", "pptx", "xls", "xlsx", "odt", "odp", "txt", "zip"],
}
# y = posts natively, w = goes out as a download link, n = not possible
COMPAT = {
    "image": {"fb": "y", "ig": "y", "li": "y", "x": "y", "yt": "n", "tt": "y", "gbp": "y", "th": "y", "sp": "y"},
    "video": {"fb": "y", "ig": "y", "li": "y", "x": "y", "yt": "y", "tt": "y", "gbp": "y", "th": "y", "sp": "y"},
    "pdf": {"fb": "w", "ig": "n", "li": "y", "x": "w", "yt": "n", "tt": "n", "gbp": "n", "th": "w", "sp": "n"},
    "doc": {"fb": "w", "ig": "n", "li": "y", "x": "w", "yt": "n", "tt": "n", "gbp": "n", "th": "w", "sp": "n"},
}
STATUSES = ["draft", "review", "changes", "approved", "scheduled", "published", "failed"]


def kind_of(name: str, mime: str = "") -> str:
    e = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    mime = mime or ""
    if mime.startswith("image/") or e in EXT["image"]:
        return "image"
    if mime.startswith("video/") or e in EXT["video"]:
        return "video"
    if mime == "application/pdf" or e == "pdf":
        return "pdf"
    return "doc"


def _dmy(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def consent_state(has_people: bool, valid_to: date | None, today: date, staff: bool = False) -> dict:
    """na | staff | none | expired | soon (30 days or less) | ok"""
    if not has_people:
        return {"k": "na", "el": "Δεν εικονίζονται πρόσωπα", "en": "No identifiable people"}
    if staff and (valid_to is None or valid_to < today):  # a form still in force is shown as it is; the tick covers the rest
        return {"k": "staff", "el": "Προσωπικό ΟΚΥπΥ· η συγκατάθεση τηρείται στο Μάρκετινγκ", "en": "SHSO staff; consent is held by Marketing"}
    if valid_to is None:
        return {"k": "none", "el": "Δεν υπάρχει συγκατάθεση", "en": "No consent on file"}
    days = (valid_to - today).days
    dt = _dmy(valid_to)
    if days < 0:
        return {"k": "expired", "el": f"Η συγκατάθεση έληξε στις {dt}", "en": f"Consent expired on {dt}"}
    if days <= 30:
        return {"k": "soon", "el": f"Η συγκατάθεση λήγει σε {days} ημέρες", "en": f"Consent expires in {days} days", "days": days}
    return {"k": "ok", "el": f"Συγκατάθεση σε ισχύ έως {dt}", "en": f"Consent valid until {dt}"}


def blockers(text_el: str, nets_per_account: list[str], files: list[dict], formats: dict, checks: dict, today: date) -> list[dict]:
    """Reasons a post can't be submitted. Port of the prototype's blockers().

    nets_per_account: one network key per chosen account.
    files: [{name, kind, has_people, valid_to, alt, captions}]
    """
    b: list[dict] = []

    def add(el, en):
        m = {"el": el, "en": en}
        if m not in b:
            b.append(m)

    if not nets_per_account:
        add("Επιλέξτε τουλάχιστον έναν λογαριασμό.", "Choose at least one account.")
    if _re.search(r"\[[^\[\]\n]{1,80}\]", text_el or ""):  # added to the prototype's rules: a template field left unfilled
        add("Συμπληρώστε τα σημεία του κειμένου που είναι ακόμη σε αγκύλες [ ].", "Fill in the parts of the text still in square brackets [ ].")
    if len((text_el or "").strip()) < 10:
        add("Γράψτε το κείμενο στα ελληνικά.", "Write the Greek text.")
    for a in files:
        c = consent_state(a["has_people"], a.get("valid_to"), today, a.get("staff", False))
        nm = "«" + a["name"] + "»"
        if c["k"] in ("expired", "none"):
            add(f"{nm}: δεν μπορεί να χρησιμοποιηθεί. {c['el']}.", f"{nm}: can't be used. {c['en']}.")
        if not a.get("alt"):
            add(f"{nm}: λείπει η περιγραφή (alt text). Συμπληρώστε τη στη βιβλιοθήκη.", f"{nm}: the description (alt text) is missing. Add it in the library.")
        if a["kind"] == "video" and not a.get("captions"):
            add(f"{nm}: το βίντεο χρειάζεται υπότιτλους.", f"{nm}: the video needs captions.")

    def cnt(k):
        return sum(1 for a in files if a["kind"] == k)

    visual = cnt("image") + cnt("video")
    docs = cnt("pdf") + cnt("doc")
    for n in nets_per_account:
        N, lim = NETS[n]["n"], NETS[n]["lim"]
        if len(text_el or "") > lim:
            add(f"{N}: το κείμενο ξεπερνά τους {lim} χαρακτήρες.", f"{N}: the text is over {lim} characters.")
        if n in ("ig", "tt") and not visual:
            add(f"{N}: χρειάζεται εικόνα ή βίντεο.", f"{N}: needs an image or video.")
        if n == "yt" and not cnt("video"):
            add("YouTube: χρειάζεται βίντεο.", "YouTube: needs a video.")
        if n == "x" and (cnt("image") > 4 or cnt("video") > 1 or (cnt("video") and cnt("image"))):
            add("X: έως 4 εικόνες ή 1 βίντεο ανά ανάρτηση.", "X: up to 4 images or 1 video per post.")
        if n == "ig" and visual > 10:
            add("Instagram: έως 10 εικόνες ή βίντεο ανά ανάρτηση.", "Instagram: up to 10 images or videos per post.")
        if n == "li" and docs > 1:
            add("LinkedIn: ένα έγγραφο (PDF, Word, PowerPoint) ανά ανάρτηση.", "LinkedIn: one document (PDF, Word, PowerPoint) per post.")
    for n in dict.fromkeys(nets_per_account):
        f = (formats or {}).get(n) or FORMATS[n][0][0]
        N = NETS[n]["n"]
        if f in ("reel", "short") and not cnt("video"):
            add(f"{N}: το {'Reel' if f == 'reel' else 'Shorts'} χρειάζεται βίντεο.", f"{N}: a {'Reel' if f == 'reel' else 'Short'} needs a video.")
        if f == "story" and not visual:
            add(f"{N}: το Story χρειάζεται εικόνα ή βίντεο.", f"{N}: a Story needs an image or video.")
        if f == "carousel" and visual < 2:
            add(f"{N}: το carousel χρειάζεται τουλάχιστον 2 εικόνες ή βίντεο.", f"{N}: a carousel needs at least 2 images or videos.")
        if n == "li" and f == "doc" and not docs:
            add("LinkedIn: η μορφή «Έγγραφο» χρειάζεται PDF, Word ή PowerPoint.", "LinkedIn: the Document format needs a PDF, Word or PowerPoint file.")
        if n == "tt" and f == "photo" and not cnt("image"):
            add("TikTok: η μορφή «Φωτογραφίες» χρειάζεται εικόνες.", "TikTok: the Photos format needs images.")
    if any(not (checks or {}).get(k) for k in ("pd", "cl", "un")):
        add("Σημειώστε και τους τρεις ελέγχους.", "Tick all three checks.")
    return b


def camp_calc(kpi: str, target: float, start: date, end: date, stats: dict, paid: dict, planned: int, account_nets: list[str], today: date) -> dict:
    """Port of campCalc(). stats = {net: [posts, reach, eng, clicks]}, paid = {net: [budget, spent, paid_clicks]}."""
    s, p = list(stats.values()), list(paid.values())
    tot = lambda rows, i: sum(r[i] for r in rows)  # noqa: E731
    r = {"posts": tot(s, 0), "reach": tot(s, 1), "eng": tot(s, 2), "clicks": tot(s, 3), "budget": tot(p, 0), "spent": tot(p, 1), "paidClicks": tot(p, 2)}
    r["planned"] = planned
    r["kpiVal"] = r[kpi]
    r["kpiPct"] = r["kpiVal"] / target if target else 0
    span = (end - start).days
    r["timePct"] = max(0.0, min(1.0, (today - start).days / span)) if span > 0 else (1.0 if today >= end else 0.0)
    r["cpc"] = r["spent"] / r["paidClicks"] if r["paidClicks"] else 0
    r["nets"] = list(dict.fromkeys([*account_nets, *paid.keys(), *stats.keys()]))
    return r
