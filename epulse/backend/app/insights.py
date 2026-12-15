"""Module J and the monthly report: findings and recommendations.

How it stays honest:
1. Every figure is computed in analytics.py. This file turns figures into statements with fixed rules.
2. Every item carries its evidence (the figures it rests on) and its basis: "data", or "hypothesis" when the data
   only suggests it and it needs checking before anyone acts.
3. The assistant (ai.py), when it is switched on, only rewrites the summary paragraphs. Its text is checked: any
   number that is not in the evidence is a reason to throw the paragraph away and keep the rule-written one.
4. Where the data supports fewer than five items, fewer are shown. Nothing is padded.

Texts are written in Greek and English side by side.
"""
from datetime import date

from sqlalchemy.orm import Session

from . import analytics as A
from . import catalog as C

SECTIONS = ["findings", "opportunities", "risks", "utilisation", "revenue", "marketing", "website", "content"]


def n(v, lang: str, d: int = 0) -> str:
    """1234.5 -> '1.234,5' (el) or '1,234.5' (en)."""
    if v is None:
        return "—"
    s = f"{v:,.{d}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".") if lang == "el" else s


def T(el: str, en: str) -> dict:
    return {"el": el, "en": en}


def P(tpl_el: str, tpl_en: str, **kw) -> dict:
    """Fill both templates. A value given as (number, decimals) is formatted per language."""
    out = {}
    for lang, tpl in (("el", tpl_el), ("en", tpl_en)):
        vals = {k: (n(v[0], lang, v[1]) if isinstance(v, tuple) else (v[lang] if isinstance(v, dict) else v)) for k, v in kw.items()}
        out[lang] = tpl.format(**vals)
    return out


def E(el: str, en: str, value, unit: str = "") -> dict:
    return {"label": T(el, en), "value": value, "unit": unit}


TF = {"now": T("Άμεσα (έως 1 μήνα)", "Now (within 1 month)"), "q": T("Σε 1 έως 3 μήνες", "In 1 to 3 months"), "h": T("Σε 3 έως 6 μήνες", "In 3 to 6 months")}


def item(section, key, title, evidence, why, impact, kpi, difficulty="medium", priority="medium", timeframe="q", basis="data") -> dict:
    return {"section": section, "key": key, "title": title, "evidence": evidence, "why": why, "impact": impact, "kpi": kpi,
            "difficulty": difficulty, "priority": priority, "timeframe": TF[timeframe], "basis": basis}


def _lab(table, key) -> dict:
    v = table.get(key)
    return T(v[0], v[1]) if v else T(str(key), str(key))


def build(db: Session, f: A.F) -> dict:
    """All module figures for the period, then the rules. Returns items grouped by section plus the summary."""
    base = dict(start=f.start, end=f.end, compare=f.compare if f.compare != "none" else "prev")
    m = {k: A.run(db, k, A.F(**base, ui="el")) for k in "abdeghi"}
    m["c"] = A.run(db, "c", A.F(**base, ui="el"))
    m["f"] = A.run(db, "f", A.F(**base, ui="el"))
    if "funnel" not in m["d"]:  # no events in the period: the appointment rules find nothing to say
        m["d"].update(funnel=[{"key": key, "value": None, "prev": None, "rate_from_previous": None, "measured": False} for key, _ in A.STAGES],
                      devices=[], cards=[], pages=[], friction=[], series=[], sessions=None, overall_rate=None)
    k = {c["key"]: c for c in m["a"]["kpis"]}
    items: list[dict] = []
    add = items.append
    ch = m["a"]["channels"]
    dev = {d["device"]: d for d in m["b"]["devices"]}
    svc = m["c"]["rows"]
    fun = {s["key"]: s for s in m["d"]["funnel"]}

    # ------------------------------------------------ findings
    s = k["sessions"]
    if s["delta"] is not None:
        up = s["delta"] >= 0
        add(item("findings", "traffic",
                 P("Οι επισκέψεις {dir} κατά {d}% σε σχέση με την προηγούμενη περίοδο", "Sessions {dir} by {d}% against the previous period",
                   dir=T("αυξήθηκαν" if up else "μειώθηκαν", "rose" if up else "fell"), d=(abs(s["delta"]), 1)),
                 [E("Επισκέψεις", "Sessions", s["value"]), E("Προηγούμενη περίοδος", "Previous period", s["prev"]),
                  E("Μεταβολή σε σχέση με πέρσι", "Change on last year", s["yoy"], "%")],
                 T("Δείχνει αν μεγαλώνει ή μικραίνει το κοινό που φτάνει στην ιστοσελίδα.", "It shows whether the audience reaching the website is growing or shrinking."),
                 T("Ενημερωτικό εύρημα: δίνει το μέτρο για όλα τα υπόλοιπα.", "For information: it sets the scale for everything else."),
                 T("Επισκέψεις ανά μήνα", "Sessions per month"), "low", "low", "now"))
    if ch:
        top = ch[0]
        add(item("findings", "channel",
                 P("{c}: {p}% των επισκέψεων", "{c}: {p}% of sessions", c=_lab(C.CHANNELS, top["key"]), p=(top["share"], 1)),
                 [E(*C.CHANNELS.get(c["key"], (c["key"], c["key"])), c["share"], "%") for c in ch[:4]],
                 T("Η κύρια πηγή επισκέψεων καθορίζει πού αξίζει να δοθεί προσοχή πρώτα.", "The main traffic source decides where attention pays off first."),
                 T("Ενημερωτικό εύρημα.", "For information."), T("Μερίδιο επισκέψεων ανά πηγή", "Share of sessions by source"), "low", "low", "now"))
    if "mobile" in dev and "desktop" in dev and dev["mobile"]["engagement_rate"] is not None:
        tot = sum(d["sessions"] for d in dev.values()) or 1
        gap = round((dev["desktop"]["engagement_rate"] or 0) - dev["mobile"]["engagement_rate"], 1)
        add(item("findings", "mobile",
                 P("{p}% των επισκέψεων γίνονται από κινητό", "{p}% of sessions come from mobile phones", p=(dev["mobile"]["sessions"] / tot * 100, 1)),
                 [E("Ποσοστό αλληλεπίδρασης στο κινητό", "Engagement rate on mobile", dev["mobile"]["engagement_rate"], "%"),
                  E("Ποσοστό αλληλεπίδρασης σε υπολογιστή", "Engagement rate on desktop", dev["desktop"]["engagement_rate"], "%"),
                  E("Διαφορά", "Gap", gap, "pp")],
                 T("Οι περισσότεροι πολίτες βλέπουν την ιστοσελίδα από το τηλέφωνο. Ό,τι δεν δουλεύει καλά εκεί, δεν δουλεύει για την πλειονότητα.",
                   "Most people see the website on a phone. What does not work well there does not work for the majority."),
                 T("Κάθε βελτίωση στο κινητό αγγίζει τα δύο τρίτα των επισκεπτών.", "Any improvement on mobile reaches two thirds of visitors."),
                 T("Ποσοστό αλληλεπίδρασης στο κινητό", "Engagement rate on mobile"), "medium", "high" if gap >= 8 else "medium", "q"))
    services = [r for r in svc if r["key"] in C.SERVICE_KEYS]
    if services:
        t0, tot = services[0], sum(r["views"] for r in services) or 1
        add(item("findings", "top_service",
                 P("Περισσότερο ενδιαφέρον: {s}", "Most interest: {s}", s=_lab(C.CATEGORIES, t0["key"])),
                 [E(*C.CATEGORIES[r["key"]][:2], r["views"]) for r in services[:4]] + [E("Μερίδιο της πρώτης στις προβολές υπηρεσιών", "Share of the first in service views", round(t0["views"] / tot * 100, 1), "%")],
                 T("Οι προβολές ανά υπηρεσία δείχνουν τι αναζητά το κοινό, όχι πόσοι τελικά εξυπηρετήθηκαν.", "Views per service show what the public looks for, not how many were served."),
                 T("Ενημερωτικό εύρημα.", "For information."), T("Προβολές ανά κατηγορία υπηρεσίας", "Views per service category"), "low", "low", "now"))
    if fun["submit"]["value"]:
        add(item("findings", "requests",
                 P("{r} αιτήματα ραντεβού από την ιστοσελίδα", "{r} appointment requests sent from the website", r=(fun["submit"]["value"], 0)),
                 [E("Κλικ στο κουμπί ραντεβού", "Appointment button clicks", fun["intent"]["value"]), E("Φόρμες που ξεκίνησαν", "Forms started", fun["start"]["value"]),
                  E("Αιτήματα που στάλθηκαν", "Requests sent", fun["submit"]["value"]), E("Ολοκλήρωση φόρμας", "Form completion", fun["submit"]["rate_from_previous"], "%")],
                 T("Το αίτημα δεν είναι ραντεβού. Δείχνει πρόθεση. Πόσα έγιναν ραντεβού δεν φαίνεται από την ιστοσελίδα.", "A request is not an appointment. It shows intent. How many became appointments cannot be seen from the website."),
                 T("Ενημερωτικό εύρημα.", "For information."), T("Αιτήματα ραντεβού ανά μήνα", "Appointment requests per month"), "low", "medium", "now"))
    ai = m["e"].get("ai_sessions")
    if ai and ai["value"]:
        add(item("findings", "ai",
                 P("{v} επισκέψεις ήρθαν από βοηθούς τεχνητής νοημοσύνης", "{v} sessions came from AI assistants", v=(ai["value"], 0)),
                 [E("Επισκέψεις από βοηθούς ΤΝ", "Sessions from AI assistants", ai["value"]), E("Μεταβολή", "Change", ai["delta"], "%")],
                 T("Όλο και περισσότεροι ρωτούν έναν βοηθό αντί να ψάξουν στο Google. Ό,τι γράφει η ιστοσελίδα για ωράρια και τηλέφωνα είναι αυτό που θα τους απαντήσει ο βοηθός.",
                   "More people ask an assistant where they used to search on Google. What the website says about hours and phone numbers is what the assistant will repeat."),
                 T("Σωστά και ενημερωμένα στοιχεία επικοινωνίας μειώνουν τις λάθος πληροφορίες προς το κοινό.", "Correct, current contact details reduce wrong information reaching the public."),
                 T("Επισκέψεις από βοηθούς ΤΝ", "Sessions from AI assistants"), "low", "medium", "q"))

    # ------------------------------------------------ opportunities
    low = m["e"].get("low_ctr") or []
    if low:
        missed = sum(r["missed_clicks"] for r in low[:5])
        add(item("opportunities", "low_ctr",
                 P("Αναζητήσεις όπου ο ΟΚΥπΥ εμφανίζεται αλλά δεν τον επιλέγουν («{q}»)", "Searches where SHSO appears but is not chosen ('{q}')", q=low[0]["query"]),
                 [E(f"«{r['query']}»: εμφανίσεις", f"'{r['query']}': impressions", r["impressions"]) for r in low[:3]]
                 + [E("CTR της πρώτης", "CTR of the first", low[0]["ctr"], "%"), E("Κλικ που χάνονται (εκτίμηση, 5 πρώτες)", "Clicks missed (estimate, first 5)", missed)],
                 T("Η σελίδα φαίνεται στα αποτελέσματα, αλλά ο τίτλος και η περιγραφή της δεν απαντούν σε αυτό που ψάχνει ο πολίτης.",
                   "The page shows in the results, but its title and description do not answer what the person is looking for."),
                 T("Η εκτίμηση συγκρίνει το CTR με το συνηθισμένο για την ίδια θέση. Είναι ένδειξη μεγέθους, όχι πρόβλεψη.", "The estimate compares the CTR with the usual one for the same position. It indicates scale; it is not a forecast."),
                 T("CTR των συγκεκριμένων αναζητήσεων", "CTR of these searches"), "low", "high", "now"))
    st = m["e"].get("striking") or []
    if st:
        add(item("opportunities", "striking",
                 P("{c} αναζητήσεις με μεγάλη ζήτηση βρίσκονται στη 2η σελίδα του Google", "{c} high-demand searches sit on Google's second page", c=(len(st), 0)),
                 [E(f"«{r['query']}»: θέση", f"'{r['query']}': position", r["position"], "pos") for r in st[:4]],
                 T("Από τη θέση 8 έως 20 λίγοι κάνουν κλικ. Μια καλύτερη σελίδα για το θέμα μπορεί να ανεβεί στην πρώτη.", "Few people click between positions 8 and 20. A better page on the topic can reach the first page."),
                 T("Περισσότερες επισκέψεις σε υπηρεσίες που ήδη ζητά το κοινό.", "More visits to services the public already looks for."),
                 T("Μέση θέση και κλικ των αναζητήσεων αυτών", "Average position and clicks of these searches"), "medium", "high", "q"))
    for r in [x for x in svc if x.get("flag_low_interaction") and x["key"] in C.SERVICE_KEYS][:2]:
        add(item("opportunities", f"low_int_{r['key']}",
                 P("{s}: πολλές προβολές, λίγες επαφές", "{s}: many views, few contacts", s=_lab(C.CATEGORIES, r["key"])),
                 [E("Προβολές", "Views", r["views"]), E("Κλικ για ραντεβού", "Appointment clicks", r["appointment_clicks"]), E("Κλικ επικοινωνίας", "Contact clicks", r["contact_clicks"]),
                  E("Ποσοστό επαφής ανά επίσκεψη", "Contacts per session", r["interaction_rate"], "%")],
                 T("Ο κόσμος φτάνει στη σελίδα αλλά δεν κάνει το επόμενο βήμα. Συχνά φταίει ότι το τηλέφωνο ή το κουμπί δεν φαίνεται.",
                   "People reach the page but do not take the next step. Often the phone number or the button is hard to find."),
                 T("Υπόθεση: σαφέστερη επόμενη ενέργεια θα φέρει περισσότερες επαφές. Να ελεγχθεί πρώτα αν η υπηρεσία δέχεται ραντεβού από την ιστοσελίδα.",
                   "Hypothesis: a clearer next step will bring more contacts. First check that the service takes appointments through the website."),
                 T("Ποσοστό επαφής ανά επίσκεψη στη σελίδα", "Contacts per session on the page"), "low", "high", "now", "hypothesis"))
    dv = {d["device"]: d for d in m["d"]["devices"]}
    if "mobile" in dv and "desktop" in dv and dv["mobile"]["completion"] and dv["desktop"]["completion"] and dv["desktop"]["completion"] - dv["mobile"]["completion"] >= 5:
        add(item("opportunities", "mobile_form",
                 T("Η φόρμα ραντεβού ολοκληρώνεται λιγότερο συχνά στο κινητό", "The appointment form is completed less often on mobile"),
                 [E("Ολοκλήρωση στο κινητό", "Completion on mobile", dv["mobile"]["completion"], "%"), E("Ολοκλήρωση σε υπολογιστή", "Completion on desktop", dv["desktop"]["completion"], "%"),
                  E("Φόρμες που ξεκίνησαν στο κινητό", "Forms started on mobile", dv["mobile"]["starts"])],
                 T("Η φόρμα ζητά πολλά στοιχεία. Στο τηλέφωνο αυτό κουράζει και πολλοί την εγκαταλείπουν.", "The form asks for a lot. On a phone that is tiring and many give up."),
                 P("Αν το κινητό έφτανε το ποσοστό του υπολογιστή, θα στέλνονταν περίπου {x} αιτήματα παραπάνω την περίοδο (εκτίμηση).",
                   "If mobile reached the desktop rate, about {x} more requests would be sent in the period (estimate).",
                   x=(dv["mobile"]["starts"] * (dv["desktop"]["completion"] - dv["mobile"]["completion"]) / 100, 0)),
                 T("Ολοκλήρωση φόρμας στο κινητό", "Form completion on mobile"), "medium", "high", "q"))
    nores = [r for r in m["i"]["site_search"] if (r["no_result_rate"] or 0) >= 50]
    if nores:
        add(item("opportunities", "site_search",
                 P("Η αναζήτηση της ιστοσελίδας δεν βρίσκει τίποτα για «{t}»", "The website's own search finds nothing for '{t}'", t=nores[0]["term"]),
                 [E(f"«{r['term']}»: αναζητήσεις", f"'{r['term']}': searches", r["searches"]) for r in nores[:4]],
                 T("Όταν κάποιος γράφει κάτι στην αναζήτηση, λέει με δικά του λόγια τι χρειάζεται.", "When people type into the search box they say in their own words what they need."),
                 T("Μια σελίδα ή μια απάντηση για κάθε τέτοιο θέμα λύνει την απορία χωρίς τηλεφώνημα.", "A page or an answer for each of these topics settles the question without a phone call."),
                 T("Αναζητήσεις χωρίς αποτέλεσμα", "Searches with no result"), "low", "medium", "now"))

    # ------------------------------------------------ risks
    if ch and ch[0]["share"] and ch[0]["share"] >= 65:
        add(item("risks", "dependency",
                 P("Η ιστοσελίδα εξαρτάται από μία πηγή: {c}", "The website depends on one source: {c}", c=_lab(C.CHANNELS, ch[0]["key"])),
                 [E("Μερίδιο", "Share", ch[0]["share"], "%")],
                 T("Μια αλλαγή στον τρόπο που το Google δείχνει αποτελέσματα μπορεί να μειώσει απότομα τις επισκέψεις.", "A change in how Google shows results can cut visits sharply."),
                 T("Προστατεύει την πρόσβαση του κοινού στις πληροφορίες.", "It protects the public's access to information."),
                 T("Μερίδιο της μεγαλύτερης πηγής", "Share of the largest source"), "high", "medium", "h"))
    losing = m["e"].get("losing") or []
    if losing:
        add(item("risks", "losing",
                 P("{c} σελίδες χάνουν κλικ από το Google", "{c} pages are losing clicks from Google", c=(len(losing), 0)),
                 [E(r["title"], r["title"], r["change"]) for r in losing[:4]],
                 T("Αν συνεχιστεί, οι υπηρεσίες αυτές θα φαίνονται λιγότερο σε όσους τις ψάχνουν.", "If it continues, these services will be seen less by people looking for them."),
                 T("Έγκαιρη διόρθωση πριν χαθεί η θέση.", "Early correction before the position is lost."),
                 T("Κλικ από Google στις σελίδες αυτές", "Clicks from Google on these pages"), "medium", "medium", "q"))
    if "booking_system" in m["d"]["missing"]:
        add(item("risks", "blind_booking",
                 T("Δεν μετριέται πόσα αιτήματα γίνονται τελικά ραντεβού", "How many requests become appointments is not measured"),
                 [E("Αιτήματα που στάλθηκαν", "Requests sent", fun["submit"]["value"]), E("Ραντεβού που έκλεισαν", "Appointments booked", None)],
                 T("Χωρίς αυτό, καμία απόφαση για την ιστοσελίδα δεν μπορεί να συνδεθεί με πραγματική εξυπηρέτηση.", "Without it no decision about the website can be tied to people actually served."),
                 T("Χρειάζεται μηνιαίο συγκεντρωτικό αρχείο από το σύστημα ραντεβού, χωρίς στοιχεία ασθενών.", "It needs a monthly aggregated file from the booking system, with no patient details."),
                 T("Ποσοστό αιτημάτων που έγιναν ραντεβού", "Share of requests that became appointments"), "high", "high", "h"))
    high = [i for i in m["i"]["top10"] if i["severity"] == "high"]
    if high:
        add(item("risks", "ux_high",
                 P("{c} σοβαρά προβλήματα σε σελίδες με πολλές επισκέψεις", "{c} serious problems on high-traffic pages", c=(len(high), 0)),
                 [E(f"{i['title']}: {C.UX_CHECKS[i['check']][0]}", f"{i['title']}: {C.UX_CHECKS[i['check']][1]}", i["views"]) for i in high[:4]],
                 T("Ο αριθμός δίπλα σε κάθε σελίδα είναι οι προβολές της στην περίοδο: τόσες φορές συνάντησε κάποιος το πρόβλημα.",
                   "The figure next to each page is its views in the period: that many times someone met the problem."),
                 T("Λιγότεροι πολίτες που δεν βρίσκουν αυτό που ψάχνουν.", "Fewer people failing to find what they came for."),
                 T("Σοβαρά ευρήματα ελέγχου", "Serious check findings"), "medium", "high", "now"))
    add(item("risks", "privacy",
             T("Η φόρμα ραντεβού ζητά αριθμό ταυτότητας και ημερομηνία γέννησης", "The appointment form asks for ID number and date of birth"),
             [E("Αιτήματα που στάλθηκαν", "Requests sent", fun["submit"]["value"])],
             T("Τα στοιχεία αυτά δεν πρέπει να φτάνουν σε εργαλεία μέτρησης ή διαφήμισης. Αν φτάνουν δεν φαίνεται από εδώ.",
               "These details must never reach analytics or advertising tools. Whether they do cannot be seen from here."),
             T("Υπόθεση προς έλεγχο: ο ανάδοχος της ιστοσελίδας να επιβεβαιώσει γραπτώς ποιες ετικέτες (tags) φορτώνουν στις σελίδες με φόρμα και πότε.",
               "Hypothesis to check: the website contractor should confirm in writing which tags load on pages with a form, and when."),
             T("Γραπτή επιβεβαίωση και έλεγχος ετικετών", "Written confirmation and tag audit"), "low", "high", "now", "hypothesis"))
    er = k["engagement_rate"]
    if er["delta"] is not None and er["delta"] <= -3:
        add(item("risks", "engagement",
                 P("Το ποσοστό αλληλεπίδρασης έπεσε κατά {d}%", "The engagement rate fell by {d}%", d=(abs(er["delta"]), 1)),
                 [E("Τώρα", "Now", er["value"], "%"), E("Προηγούμενη περίοδος", "Previous period", er["prev"], "%")],
                 T("Περισσότεροι φεύγουν χωρίς να διαβάσουν ή να κάνουν κάτι.", "More people leave without reading or doing anything."),
                 T("Να βρεθεί ποιες σελίδες ευθύνονται πριν γίνει τάση.", "Find which pages are responsible before it becomes a trend."),
                 T("Ποσοστό αλληλεπίδρασης", "Engagement rate"), "medium", "medium", "q"))

    # ------------------------------------------------ service utilisation
    for r in [x for x in svc if x.get("flag_low_visibility")][:4]:
        add(item("utilisation", f"visibility_{r['key']}",
                 P("{s}: υπάρχει ζήτηση, αλλά η σελίδα δεν φαίνεται στο Google", "{s}: there is demand, but the page is hard to find on Google", s=_lab(C.CATEGORIES, r["key"])),
                 [E("Εμφανίσεις στο Google", "Impressions on Google", r["impressions"]), E("Μέση θέση", "Average position", r["position"], "pos"), E("Κλικ", "Clicks", r["clicks"])],
                 T("Ο κόσμος ψάχνει την υπηρεσία, αλλά βρίσκει πρώτα άλλους.", "People search for the service but find others first."),
                 T("Καλύτερη θέση σημαίνει ότι περισσότεροι δικαιούχοι μαθαίνουν ότι η υπηρεσία προσφέρεται από τον ΟΚΥπΥ.", "A better position means more beneficiaries learn that SHSO offers the service."),
                 T("Μέση θέση και κλικ της κατηγορίας", "Average position and clicks of the category"), "medium", "high", "q"))
    phone = next((c["value"] for c in m["d"]["cards"] if c["key"] == "phone_click"), 0)
    if phone and fun["submit"]["value"] is not None and phone > (fun["submit"]["value"] or 0):
        add(item("utilisation", "phone",
                 T("Το τηλέφωνο παραμένει ο κύριος τρόπος επικοινωνίας", "The telephone is still the main way people get in touch"),
                 [E("Κλικ σε τηλέφωνο", "Telephone clicks", phone), E("Αιτήματα ραντεβού με φόρμα", "Appointment requests by form", fun["submit"]["value"])],
                 T("Αν οι περισσότεροι τηλεφωνούν, το τηλέφωνο κάθε υπηρεσίας πρέπει να είναι σωστό, να φαίνεται ψηλά και να πατιέται από το κινητό.",
                   "If most people call, each service's number must be correct, near the top of the page and tappable on a phone."),
                 T("Λιγότερες χαμένες κλήσεις και λιγότερος φόρτος στο τηλεφωνικό κέντρο από λάθος αριθμούς.", "Fewer lost calls and less load on the switchboard from wrong numbers."),
                 T("Κλικ σε τηλέφωνο ανά υπηρεσία", "Telephone clicks per service"), "low", "medium", "now"))
    exits = [p for p in m["b"]["exits"] if (p["exit_rate"] or 0) >= 55 and p["path"] != "/"][:3]
    if exits:
        add(item("utilisation", "exits",
                 P("Σελίδες υπηρεσιών όπου οι περισσότεροι φεύγουν ({t})", "Service pages where most people leave ({t})", t=exits[0]["title"]),
                 [E(p["title"], p["title"], p["exit_rate"], "%") for p in exits],
                 T("Μπορεί να βρήκαν αυτό που ήθελαν. Μπορεί και όχι. Αξίζει να ελεγχθεί με το μάτι τι δείχνει η σελίδα.", "They may have found what they wanted. Or not. The page is worth a look."),
                 T("Υπόθεση: ένας σύνδεσμος προς το επόμενο βήμα κρατά τον επισκέπτη στη διαδρομή.", "Hypothesis: a link to the next step keeps the visitor on the path."),
                 T("Ποσοστό εξόδου", "Exit rate"), "low", "medium", "now", "hypothesis"))

    # ------------------------------------------------ revenue (where applicable)
    h = {c["key"]: c for c in m["h"]["kpis"]}
    if h["paid_views"]["value"]:
        add(item("revenue", "paid_pages",
                 T("Οι σελίδες για υπηρεσίες επί πληρωμή έχουν ενδιαφέρον, αλλά λίγα ερωτήματα", "Pages on paid services draw interest but few enquiries"),
                 [E("Προβολές", "Views", h["paid_views"]["value"]), E("Μεταβολή", "Change", h["paid_views"]["delta"], "%"),
                  E("Ερωτήματα", "Enquiries", h["paid_enquiries"]["value"]), E("Ερωτήματα ανά επίσκεψη", "Enquiries per session", h["enquiry_rate"]["value"], "%")],
                 T("Αφορά έσοδα από μη δικαιούχους. Το ενδιαφέρον υπάρχει. Αν οδηγεί σε έσοδα δεν μπορεί να ειπωθεί χωρίς στοιχεία από τις Οικονομικές Υπηρεσίες.",
                   "It concerns income from non-beneficiaries. The interest is there. Whether it leads to income cannot be said without figures from Finance."),
                 T("Υπόθεση: σαφής τιμοκατάλογος και τρόπος επικοινωνίας θα αυξήσουν τα ερωτήματα. Δεν γίνεται εκτίμηση εσόδων.", "Hypothesis: a clear price list and contact route will raise enquiries. No income is estimated."),
                 T("Ερωτήματα για υπηρεσίες επί πληρωμή", "Paid-service enquiries"), "low", "medium", "q", "hypothesis"))
    deep = [i for i in m["i"]["issues"] if i["check"] == "deep_page" and any(s in i["path"] for s in ("timokatalog", "dikaiouch"))]
    if deep:
        add(item("revenue", "paid_deep",
                 T("Ο τιμοκατάλογος και οι πληροφορίες για μη δικαιούχους βρίσκονται βαθιά στο μενού", "The price list and the information for non-beneficiaries are buried in the menu"),
                 [E(i["title"], i["title"], i["value"], "clicks") for i in deep],
                 T("Όποιος θέλει να πληρώσει για μια υπηρεσία πρέπει πρώτα να βρει πόσο κοστίζει.", "Someone willing to pay for a service first has to find what it costs."),
                 T("Λιγότερα βήματα μέχρι την πληροφορία.", "Fewer steps to the information."), T("Προβολές των σελίδων αυτών", "Views of these pages"), "low", "medium", "now"))
    if m["h"]["abroad_share"]:
        add(item("revenue", "abroad",
                 P("{p}% των επισκέψεων έρχονται από το εξωτερικό", "{p}% of sessions come from abroad", p=(m["h"]["abroad_share"], 1)),
                 [E("Επισκέψεις από το εξωτερικό", "Sessions from abroad", h["abroad_sessions"]["value"]), E("Επισκέψεις στα αγγλικά", "Sessions in English", h["english_sessions"]["value"])]
                 + [E(c["key"], c["key"], c["value"]) for c in m["h"]["countries"][:3]],
                 T("Επισκέπτες, εργαζόμενοι από άλλες χώρες και Κύπριοι του εξωτερικού χρειάζονται πληροφορίες στα αγγλικά.", "Visitors, foreign workers and Cypriots abroad need information in English."),
                 T("Υπόθεση: πλήρεις αγγλικές σελίδες για τα νοσοκομεία και τις χρεώσεις θα εξυπηρετήσουν αυτό το κοινό. Η ζήτηση να επιβεβαιωθεί με τα γραφεία εξυπηρέτησης.",
                   "Hypothesis: complete English pages for hospitals and charges would serve this audience. Confirm the demand with the patient service desks."),
                 T("Επισκέψεις και ερωτήματα στα αγγλικά", "Sessions and enquiries in English"), "medium", "low", "h", "hypothesis"))
    add(item("revenue", "no_finance",
             T("Δεν υπάρχουν οικονομικά στοιχεία για να μετρηθεί αποτέλεσμα", "There are no financial figures to measure a result"),
             [E("Έσοδα που συνδέονται με την ιστοσελίδα", "Revenue linked to the website", None, "€")],
             T("Οι επισκέψεις δεν είναι έσοδα. Για να φανεί σχέση χρειάζονται μηνιαία στοιχεία ανά υπηρεσία.", "Visits are not income. Showing a link needs monthly figures per service."),
             T("Με μηνιαίο αρχείο εσόδων από μη δικαιούχους ανά υπηρεσία, το ePulse θα δείχνει πραγματικά έσοδα δίπλα στο ενδιαφέρον.",
               "With a monthly file of non-beneficiary income per service, ePulse will show actual revenue next to interest."),
             T("Έσοδα από μη δικαιούχους ανά υπηρεσία", "Non-beneficiary income per service"), "medium", "medium", "h", "hypothesis"))

    # ------------------------------------------------ marketing priorities
    camps = m["g"].get("campaigns") or []
    bad = [c for c in camps if c["inefficient"]]
    good = sorted([c for c in camps if c["cost_per_conversion"] and not c["inefficient"]], key=lambda c: c["cost_per_conversion"])
    if bad:
        b = bad[0]
        add(item("marketing", "inefficient",
                 P("Εκστρατεία με ακριβό αποτέλεσμα: «{c}» ({p})", "Campaign with a costly result: '{c}' ({p})", c=b["campaign"], p=b["platform"].capitalize()),
                 [E("Δαπάνη", "Spend", b["cost"], "€"), E("Κόστος ανά κλικ", "Cost per click", b["cpc"], "€"), E("Κόστος ανά μετατροπή", "Cost per conversion", b["cost_per_conversion"], "€"),
                  E("CTR", "CTR", b["ctr"], "%")],
                 T("Τα χρήματα αυτά αποδίδουν λιγότερο από τις υπόλοιπες εκστρατείες.", "This money returns less than the other campaigns."),
                 T("Αλλαγή κοινού ή μηνύματος, ή μεταφορά του ποσού σε εκστρατεία που αποδίδει.", "Change the audience or message, or move the amount to a campaign that performs."),
                 T("Κόστος ανά μετατροπή", "Cost per conversion"), "low", "high", "now"))
    if good and bad:
        g = good[0]
        add(item("marketing", "shift",
                 P("Χαμηλότερο κόστος ανά μετατροπή: «{c}» ({p})", "Lowest cost per conversion: '{c}' ({p})", c=g["campaign"], p=g["platform"].capitalize()),
                 [E("Κόστος ανά μετατροπή", "Cost per conversion", g["cost_per_conversion"], "€"), E("Δαπάνη", "Spend", g["cost"], "€"), E("Μετατροπές", "Conversions", g["conversions"])],
                 T("Δείχνει πού ένα επιπλέον ευρώ φέρνει περισσότερα.", "It shows where one more euro brings more."),
                 T("Υπόθεση: μεταφορά μέρους του ποσού εδώ θα φέρει περισσότερες μετατροπές με τα ίδια χρήματα. Να δοκιμαστεί για έναν μήνα.",
                   "Hypothesis: moving part of the amount here brings more conversions for the same money. Try it for one month."),
                 T("Μετατροπές με την ίδια συνολική δαπάνη", "Conversions at the same total spend"), "low", "medium", "now", "hypothesis"))
    if camps:
        add(item("marketing", "first_party",
                 T("Η απόδοση των διαφημίσεων να μετριέται με τα αιτήματα της ιστοσελίδας", "Measure advertising by requests on the website"),
                 [E("Εκστρατείες στην περίοδο", "Campaigns in the period", len(camps))],
                 T("Η Meta περιορίζει τα δεδομένα μετατροπών για διαφημιζόμενους στον χώρο της υγείας, και στοιχεία υγείας δεν πρέπει να στέλνονται σε πλατφόρμες διαφήμισης.",
                   "Meta restricts conversion data for health advertisers, and health information must not be sent to advertising platforms."),
                 T("Το κόστος ανά αίτημα υπολογίζεται εδώ, από δαπάνη και αιτήματα, χωρίς να φεύγει τίποτα προς τα έξω. Προϋπόθεση: κάθε διαφήμιση να έχει UTM.",
                   "Cost per request is worked out here, from spend and requests, with nothing sent out. Condition: every ad carries UTM tags."),
                 T("Κόστος ανά αίτημα ραντεβού", "Cost per appointment request"), "medium", "high", "q"))

    # ------------------------------------------------ website improvements
    from sqlalchemy import select as _select
    from .models import Page as _Page
    en_titles = dict(db.execute(_select(_Page.path, _Page.title_en)).all())
    for i in m["i"]["top10"][:5]:
        add(item("website", f"ux_{i['check']}_{i['path']}",
                 P("{t}: {c}", "{t}: {c}", t=T(i["title"], en_titles.get(i["path"]) or i["title"]), c=_lab(C.UX_CHECKS, i["check"])),
                 [E("Προβολές στην περίοδο", "Views in the period", i["views"]), E("Βαθμός προτεραιότητας", "Priority score", i["score"])],
                 T(i["detail"] or "—", i["detail"] or "—") if i["origin"] != "demo" else T(i["detail"], "(demo) " + C.UX_CHECKS[i["check"]][1]),
                 T("Ο βαθμός συνδυάζει τη σοβαρότητα με το πόσοι βλέπουν τη σελίδα.", "The score combines severity with how many people see the page."),
                 _lab(C.UX_CHECKS, i["check"]), {"broken_link": "low", "missing_alt": "low", "no_cta": "low", "slow_page": "high"}.get(i["check"], "medium"),
                 "high" if i["severity"] == "high" else "medium", "now" if i["severity"] == "high" else "q"))

    # ------------------------------------------------ content strategy
    rows = [r for r in m["f"]["rows"] if r["views"] >= 50 and r["effectiveness"] is not None]
    if rows:
        best, worst = max(rows, key=lambda r: r["effectiveness"]), min(rows, key=lambda r: r["effectiveness"])
        add(item("content", "best",
                 P("Αποδίδει περισσότερο: {c}", "Performs best: {c}", c=_lab(C.CATEGORIES, best["key"])),
                 [E("Δείκτης αποτελεσματικότητας (100 = μέσος όρος)", "Effectiveness index (100 = average)", best["effectiveness"]), E("Προβολές", "Views", best["views"]),
                  E("Ποσοστό αλληλεπίδρασης", "Engagement rate", best["engagement_rate"], "%")],
                 T("Το κοινό διαβάζει αυτό το περιεχόμενο και μένει.", "The public reads this content and stays."),
                 T("Περισσότερο περιεχόμενο αυτού του είδους, με σύνδεσμο προς τη σχετική υπηρεσία.", "More content of this kind, with a link to the related service."),
                 T("Προβολές και αλληλεπίδραση της κατηγορίας", "Views and engagement of the category"), "low", "medium", "q"))
        if worst["key"] != best["key"]:
            add(item("content", "worst",
                     P("Αποδίδει λιγότερο: {c}", "Performs least: {c}", c=_lab(C.CATEGORIES, worst["key"])),
                     [E("Δείκτης αποτελεσματικότητας", "Effectiveness index", worst["effectiveness"]), E("Προβολές", "Views", worst["views"]), E("Σελίδες", "Pages", worst["pages"])],
                     T("Γράφεται, αλλά διαβάζεται λίγο.", "It gets written but little read."),
                     T("Να εξεταστεί αν το κοινό το βρίσκει (τίτλοι, κοινοποίηση στα κοινωνικά δίκτυα) πριν γραφτεί περισσότερο.", "Check whether the audience finds it (titles, sharing on social media) before writing more."),
                     T("Προβολές ανά δημοσίευση", "Views per item"), "low", "low", "q"))
    topics = m["f"]["topics"]
    if topics:
        add(item("content", "topics",
                 T("Θέματα που ζητά το κοινό και δεν καλύπτονται καλά", "Topics the public asks for that are not well covered"),
                 [E(f"«{t['topic']}»" + (" (Google)" if t["source"] == "google" else " (αναζήτηση ιστοσελίδας)"), f"'{t['topic']}'" + (" (Google)" if t["source"] == "google" else " (site search)"), t["evidence"])
                  for t in topics[:6]],
                 T("Ο αριθμός είναι εμφανίσεις στο Google ή αναζητήσεις στην ιστοσελίδα. Είναι πραγματική ζήτηση, όχι εικασία.", "The figure is impressions on Google or searches on the site. It is real demand, not a guess."),
                 T("Ένα άρθρο ή μια σελίδα ανά θέμα, γραμμένη απλά, με σύνδεσμο προς την υπηρεσία.", "One article or page per topic, plainly written, linking to the service."),
                 T("Κλικ από Google στα νέα κείμενα", "Clicks from Google on the new pages"), "medium", "medium", "q"))
    soc = sum(r["social"] or 0 for r in m["f"]["rows"])
    vw = sum(r["views"] for r in m["f"]["rows"])
    if vw and any(r["social"] is not None for r in m["f"]["rows"]):
        add(item("content", "social",
                 P("{p}% των προβολών περιεχομένου έρχονται από κοινωνικά δίκτυα", "{p}% of content views come from social media", p=(soc / vw * 100, 1)),
                 [E("Προβολές περιεχομένου", "Content views", vw), E("Από κοινωνικά δίκτυα", "From social media", soc)],
                 T("Δείχνει πόσο δουλεύουν μαζί οι αναρτήσεις και η ιστοσελίδα.", "It shows how well posts and the website work together."),
                 T("Κάθε ανάρτηση στο eSocial με σύνδεσμο και UTM προς τη σχετική σελίδα.", "Each post in eSocial with a link and UTM tags to the related page."),
                 T("Προβολές περιεχομένου από κοινωνικά δίκτυα", "Content views from social media"), "low", "low", "now"))

    order = {"high": 0, "medium": 1, "low": 2}
    by_section = {s: sorted([i for i in items if i["section"] == s], key=lambda i: order[i["priority"]])[:5] for s in SECTIONS}
    plan = sorted([i for s in SECTIONS[1:] for i in by_section[s]], key=lambda i: (order[i["priority"]], {"low": 0, "medium": 1, "high": 2}[i["difficulty"]]))[:12]
    demo = any(m[x].get("demo") for x in m)
    missing = sorted({x for mod in m.values() for x in mod.get("missing") or []})
    return {"period": m["a"]["period"], "sections": by_section, "plan": plan, "summary": summary(m, k, fun, ch), "demo": demo, "missing": missing, "modules": m}


def summary(m, k, fun, ch) -> dict:
    """The executive summary, written by rule: what the numbers mean, in a few sentences."""
    out = {}
    for lang in ("el", "en"):
        el = lang == "el"
        s, parts = k["sessions"], []
        if s["delta"] is not None:
            parts.append((f"Την περίοδο αυτή η ιστοσελίδα δέχθηκε {n(s['value'], lang)} επισκέψεις, {n(abs(s['delta']), lang, 1)}% "
                          f"{'περισσότερες' if s['delta'] >= 0 else 'λιγότερες'} από την προηγούμενη.") if el else
                         (f"In this period the website received {n(s['value'], lang)} sessions, {n(abs(s['delta']), lang, 1)}% "
                          f"{'more' if s['delta'] >= 0 else 'fewer'} than the previous one."))
        elif s["value"] is None:  # a monthly file: page views only
            parts.append((f"Την περίοδο αυτή οι σελίδες της ιστοσελίδας είχαν {n(k['views']['value'], lang)} προβολές. Επισκέψεις, πηγές επισκεπτών και "
                          "συσκευές δεν μετριούνται ακόμη, γιατί τα στοιχεία προέρχονται από μηνιαίο αρχείο του Google Analytics.") if el else
                         (f"In this period the website's pages had {n(k['views']['value'], lang)} views. Sessions, traffic sources and devices are not "
                          "measured yet, because the figures come from a monthly Google Analytics file."))
        else:
            parts.append(f"Την περίοδο αυτή η ιστοσελίδα δέχθηκε {n(s['value'], lang)} επισκέψεις." if el else f"In this period the website received {n(s['value'], lang)} sessions.")
        if ch:
            parts.append((f"Η κύρια πηγή είναι: {C.CHANNELS[ch[0]['key']][0].lower()} ({n(ch[0]['share'], lang, 1)}%).") if el else
                         (f"The main source is {C.CHANNELS[ch[0]['key']][1].lower()} ({n(ch[0]['share'], lang, 1)}%)."))
        if fun["submit"]["value"]:
            parts.append((f"Στάλθηκαν {n(fun['submit']['value'], lang)} αιτήματα ραντεβού. Από όσους ξεκίνησαν τη φόρμα, την ολοκλήρωσε το {n(fun['submit']['rate_from_previous'], lang, 1)}%.") if el else
                         (f"{n(fun['submit']['value'], lang)} appointment requests were sent. Of those who started the form, {n(fun['submit']['rate_from_previous'], lang, 1)}% completed it."))
        if "booking_system" in m["d"]["missing"]:
            parts.append("Πόσα από αυτά έγιναν ραντεβού δεν μετριέται ακόμη." if el else "How many of them became appointments is not measured yet.")
        flagged = [r for r in m["c"]["rows"] if r.get("flag_low_visibility") or r.get("flag_low_interaction")]
        if flagged:
            names = ", ".join(C.CATEGORIES[r["key"]][0 if el else 1] for r in flagged[:3])
            parts.append((f"Υπηρεσίες που χρειάζονται προσοχή: {names}.") if el else (f"Services that need attention: {names}."))
        high = len([i for i in m["i"]["top10"] if i["severity"] == "high"])
        if high:
            parts.append((f"Ο έλεγχος της ιστοσελίδας βρήκε {high} σοβαρά προβλήματα σε σελίδες με πολλές επισκέψεις.") if el else
                         (f"The website check found {high} serious problems on high-traffic pages."))
        out[lang] = " ".join(parts)
    return out


def facts(payload: dict) -> list:
    """Every number that appears in the evidence and the headline figures: the only numbers the assistant may use."""
    nums = []
    for sec in payload["sections"].values():
        for it in sec:
            nums += [e["value"] for e in it["evidence"] if isinstance(e["value"], (int, float))]
    for c in payload["modules"]["a"]["kpis"]:
        nums += [v for v in (c["value"], c["prev"], c["delta"], c["yoy"]) if isinstance(v, (int, float))]
    for s in payload["modules"]["d"]["funnel"]:
        nums += [v for v in (s["value"], s["rate_from_previous"]) if isinstance(v, (int, float))]
    return nums


def for_period(db: Session, start: date, end: date) -> dict:
    return build(db, A.F(start, end))
