"""OKYπY's own SAP master data — company codes, the cost-centre master and the
chart of accounts — read straight from the export finance maintains.

This is the piece the ΟΑΥ reports cannot supply.  ΟΑΥ pays a hospital and
names its clinics in English («RENAL DISEASES»); SAP posts to a Greek cost
centre inside one company code («1064003402 ΝΕΦΡΟΛΟΓΙΚΗ-ΘΑΛΑΜΟΣ»), and each
revenue stream has its own HIO account.  Nothing here invents a code: a line
that cannot be matched uniquely comes out blank and is listed for a human.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from .models import norm_label

# ΟΑΥ's F-code -> the SAP company code that posts it.  Read off the master's
# own «Company Codes» sheet; kept here so the mapping is visible and reviewable
# rather than guessed from a name match at run time.
COMPANY_CODES = {
    "F1054": "1020",   # ΓΕΝΙΚΟ ΝΟΣΟΚΟΜΕΙΟ ΛΕΥΚΩΣΙΑΣ -> ΓΝ Λευκωσίας
    "F1050": "1021",   # ΜΑΚΑΡΕΙΟ                     -> ΝΑΜΙΙΙ
    "F1047": "1030",   # ΓΝ ΛΕΜΕΣΟΥ                   -> ΓΝ Λεμεσού
    "F1025": "1031",   # ΓΝ ΠΑΦΟΥ                     -> ΓΝ Πάφου
    "F1055": "1032",   # ΝΟΣΟΚΟΜΕΙΟ ΚΥΠΕΡΟΥΝΤΑΣ       -> Ν Τροόδους (confirmed)
    "F1026": "1033",   # ΝΟΣΟΚΟΜΕΙΟ ΠΟΛΗΣ ΧΡΥΣΟΧΟΥΣ   -> Ν Πόλης Χρυσοχούς
    "F1048": "1040",   # ΓΝ ΛΑΡΝΑΚΑΣ                  -> ΓΝ Λάρνακας
    "F1049": "1041",   # ΓΝ ΑΜΜΟΧΩΣΤΟΥ               -> ΓΝ Αμμοχώστου
}
MENTAL_HEALTH_COMPANY = "1003"          # ΔΥΨΥ — every mental-health unit

# The HIO revenue accounts, by what the line actually is.  Each one is checked
# against the uploaded chart of accounts before it is written.
REVENUE_ACCOUNTS = {
    "inpatient_drg": "412001",      # HIO In-Patient Fees
    "inpatient_daily": "412005",    # HIO Day Care Fees
    "inpatient_z": "412007",        # HIO Catalogue Z Items
    "ae": "412003",                 # HIO TAEP Fees
    "outpatient": "412002",         # HIO Out-Patient Fees
    "capitation": "412000",         # HIO - Capitation Fees
    "quality": "412008",            # HIO Quality Criteria
    "oncall": "412009",             # HIO On-call clinics
    "vaccines": "412010",           # HIO Vaccines
    "pharma": "412006",             # HIO Drugs Phase B
    # NOT one of our revenue accounts: the adults' Personal Doctors belong to
    # ΔΠΦΥ, so a hospital books their money against the intercompany account
    "intercompany": "122112",       # intercompany a/c with ΔΠΦΥ
    # also not revenue: the EOAF settlements are ΟΑΥ's own stock moving
    # through us, and they clear against the drugs liability
    "drugs_hio": "216102",          # Drugs / HIO
}

# ΟΑΥ's English speciality -> the stem SAP uses in the cost-centre name.  Only
# unambiguous pairs are listed; anything else stays unmatched on purpose.
SPECIALTY_GREEK = {
    "CARDIOLOGY": "ΚΑΡΔΙΟΛΟΓΙΚ",
    "GENERAL SURGERY": "ΧΕΙΡΟΥΡΓΙΚΗ",
    "GASTROENTEROLOGY": "ΓΑΣΤΡΕΝΤΕΡΟΛΟΓΙΚ",
    "HAEMATOLOGY": "ΑΙΜΑΤΟΛΟΓΙΚ",
    "HEMATOLOGY": "ΑΙΜΑΤΟΛΟΓΙΚ",
    "RENAL DISEASES": "ΝΕΦΡΟΛΟΓΙΚ",
    "NEPHROLOGY": "ΝΕΦΡΟΛΟΓΙΚ",
    "DERMATO-VENEREOLOGY": "ΔΕΡΜΑΤΟΛΟΓΙΚ",
    "DERMATOLOGY": "ΔΕΡΜΑΤΟΛΟΓΙΚ",
    "NEUROLOGY": "ΝΕΥΡΟΛΟΓΙΚ",
    "NEUROLOGICAL SURGERY": "ΝΕΥΡΟΧΕΙΡΟΥΡΓΙΚ",
    "OBSTETRICS - GYNAECOLOGY": "ΓΥΝΑΙΚΟΛΟΓΙΚ",
    "OBSTETRICS-GYNAECOLOGY": "ΓΥΝΑΙΚΟΛΟΓΙΚ",
    "GYNAECOLOGY": "ΓΥΝΑΙΚΟΛΟΓΙΚ",
    "PAEDIATRICS": "ΠΑΙΔΙΑΤΡΙΚ",
    "PEDIATRICS": "ΠΑΙΔΙΑΤΡΙΚ",
    "OPHTHALMOLOGY": "ΟΦΘΑΛΜΟΛΟΓΙΚ",
    "INTERNAL MEDICINE": "ΠΑΘΟΛΟΓΙΚ",
    # Paphos abbreviates the orthopaedic centres to «ΟΡΘ.», the rest spell
    # «ΟΡΘΟΠΑΙΔΙΚΗ» — the short stem matches both
    "ORTHOPAEDICS": "ΟΡΘ",
    "ORTHOPEDICS": "ΟΡΘ",
    "ANAESTHESIOLOGY": "ΑΝΑΙΣΘΗΣΙΟΛΟΓΙΚ",
    "ANESTHESIOLOGY": "ΑΝΑΙΣΘΗΣΙΟΛΟΓΙΚ",
    "MEDICAL ONCOLOGY": "ΟΓΚΟΛΟΓΙΚ",
    "ONCOLOGY": "ΟΓΚΟΛΟΓΙΚ",
    "UROLOGY": "ΟΥΡΟΛΟΓΙΚ",
    "RESPIRATORY MEDICINE": "ΠΝΕΥΜΟΝΟΛΟΓΙΚ",
    "RHEUMATOLOGY": "ΡΕΥΜΑΤΟΛΟΓΙΚ",
    "OTORHINOLARYNGOLOGY": "ΩΡΛ",
    "PLASTIC SURGERY": "ΠΛΑΣΤΙΚΗ",
    "VASCULAR SURGERY": "ΑΓΓΕΙΟΧΕΙΡΟΥΡΓΙΚ",
    # Nicosia's specialist units (ΟΑΥ: «THORACIC SURGERY / CARDIO SURGERY»,
    # «ORAL AND MAXILLO-FACIAL SURGERY»); a hospital without the unit simply
    # has no such centre and the line stays blank
    "THORACIC SURGERY": "ΚΑΡΔΙΟΘΩΡΑΚΟΧΕΙ",
    "CARDIO SURGERY": "ΚΑΡΔΙΟΘΩΡΑΚΟΧΕΙ",
    "MAXILLO-FACIAL SURGERY": "ΓΝΑΘΟΠΡΟΣΩΠΟΧΕΙΡ",
    "MAXILLOFACIAL SURGERY": "ΓΝΑΘΟΠΡΟΣΩΠΟΧΕΙΡ",
    "NUCLEAR MEDICINE": "ΠΥΡΗΝΙΚΗ",
    "INTENSIVE CARE": "ΜΕΘ",
    # Limassol types its radiology centres with a LATIN AKT, everyone else
    # with the Greek ΑΚΤ — and Kyperounta mixes the two
    "DIAGNOSTIC RADIOLOGY": ("ΑΚΤ", "AKT"),
    "PHYSIOTHERAPY": "ΦΥΣΙΟΘΕΡΑΠΕΥΤΗΡΙΟ",
    # the nurses, midwives and allied professionals ΟΑΥ pays by speciality —
    # each has a unit of its own, so none of them is «outpatient generally».
    # A tuple is tried in order: Paphos calls its midwifery «ΚΟΙΝ ΜΑΙΕΥΤΙΚΗ»,
    # every other hospital «ΚΟΙΝΟΤΙΚΗ ΜΑΙΕΥΤΙΚΗ».
    "PHYSIOTHERAPIST": "ΦΥΣΙΟΘΕΡΑΠΕΥΤΗΡΙΟ",
    "CLINICAL DIETITIAN": "ΔΙΑΙΤΟΛΟΓΙΚΟ-ΕΙ",
    "GENERAL NURSE": "ΚΑΤ'ΟΙΚΟΝ ΝΟΣΗΛΕΙΑ",
    "MIDWIFE": ("ΚΟΙΝ ΜΑΙΕΥΤΙΚΗ", "ΚΟΙΝΟΤΙΚΗ ΜΑΙΕΥΤΙΚΗ"),
    # the quality criteria ΟΑΥ pays for scans are the radiology department's,
    # not the outpatient clinics'
    "MRI CT": ("ΑΚΤ", "AKT"),
    # whole-stream lines, which are not a clinical speciality at all
    "A&E": "ΤΑΕΠ",
    "ACCIDENT & EMERGENCY": "ΤΑΕΠ",
    "ΤΑΕΠ": "ΤΑΕΠ",
    "PHARMA": "ΦΑΡΜΑΚΕΙΟ",
    "ΦΑΡΜΑΚΑ": "ΦΑΡΜΑΚΕΙΟ",
    "HEMODIALYSIS": "ΝΕΦ-ΑΙΜΟΚΑΘΑΡΣΗ",
    "ΑΙΜΟΚΑΘΑΡΣΗ": "ΝΕΦ-ΑΙΜΟΚΑΘΑΡΣΗ",
    # ΟΑΥ pays these two as one number with no speciality of their own —
    # they post to the outpatient clinics generally
    "NURSES MIDWIVES": "ΕΞ.ΙΑΤΡΕΙΑ-ΓΕΝΙΚΑ",
    "ΝΟΣΗΛΕΥΤΕΣ": "ΕΞ.ΙΑΤΡΕΙΑ-ΓΕΝΙΚΑ",
    "ALLIED HEALTH": "ΕΞ.ΙΑΤΡΕΙΑ-ΓΕΝΙΚΑ",
    "ΑΛΛΟΙ ΕΠΑΓΓΕΛΜΑΤΙΕΣ": "ΕΞ.ΙΑΤΡΕΙΑ-ΓΕΝΙΚΑ",
    "INFECTIOUS DISEASES": "ΤΜΗΜΑ ΛΟΙΜΩΞΕΩΝ",
    "ΛΟΙΜΩΞΕΩΝ": "ΤΜΗΜΑ ΛΟΙΜΩΞΕΩΝ",
    # the outpatient bucket's own leftovers — quality criteria, reimbursement
    # adjustments, satellite-supplier cheques, the OS reconciling difference:
    # none is a clinical speciality, all are outpatient
    "OUTPATIENT": "ΕΞ.ΙΑΤΡΕΙΑ-ΓΕΝΙΚΑ",
    "PERSONAL DOCTORS": "ΠΙ ΕΝΗΛΙΚΩΝ",
    "ΠΡΟΣΩΠΙΚΟΙ ΙΑΤΡΟΙ": "ΠΙ ΕΝΗΛΙΚΩΝ",
    # the children's Personal Doctors keep no centre of their own — all three
    # of their streams book to the paediatric OUTPATIENT clinic, whatever the
    # revenue account (longest key wins, so this is read before the plain
    # «Προσωπικοί Ιατροί» above)
    "ΠΡΟΣΩΠΙΚΟΙ ΙΑΤΡΟΙ ΠΑΙΔΙΩΝ": "ΠΑΙΔΙΑΤΡΙΚΗ-ΕΙ",
    # ΟΑΥ bills the hyperbaric chamber's day care under the bare speciality
    # «DOCTOR»; hospitals without such a unit simply have no such centre and
    # the line stays blank, as any unmatched line does
    "DOCTOR": "ΥΠΕΡΒΑΡΙΚΟΣ ΘΑΛΑΜΟΣ",
}

# A speciality whose DAY treatments live in a unit of their own: renal day
# care is dialysis, and it books to the ΑΙΜΟΚΑΘΑΡΣΗ centre rather than to the
# nephrology outpatient clinic the ΗΦ→ΕΙ fallback would otherwise pick.
_VARIANT_STEM = {("ΝΕΦΡΟΛΟΓΙΚ", "daycare"): "ΝΕΦ-ΑΙΜΟΚΑΘΑΡΣΗ"}


# where a stream looks for its centre, in order.  Day treatments prefer the
# ημερήσια φροντίδα centre but fall back to the ΕΙ clinic, not to nothing:
# several hospitals run their day cases out of the outpatient clinic and keep
# no ΗΦ centre at all (Famagusta nephrology, for one).
_VARIANT_CHAIN = {
    "ward": ("ward", "general"),
    "daycare": ("daycare", "clinic", "general"),
    "clinic": ("clinic", "general"),
    "general": ("general",),
}

# which flavour of a clinic's cost centre a stream posts to
_VARIANTS = {
    "ward": ("ΘΑΛ",),               # ΘΑΛΑΜΟΣ / ΘΑΛ Α / Θαλ. Α — inpatient
    "daycare": ("ΗΦ", "Η.Φ."),      # ημερήσια φροντίδα — daily treatments
    "clinic": ("ΕΙ",),              # εξωτερικά ιατρεία — outpatient specialists
    "general": ("ΓΕΝΙΚΑ", "ΓΕΝ"),
}


@dataclass
class CostCentre:
    company: str
    code: str
    name: str


@dataclass
class SapMaster:
    companies: dict = field(default_factory=dict)        # code -> description
    cost_centres: list = field(default_factory=list)     # CostCentre
    accounts: dict = field(default_factory=dict)         # G/L -> long text
    source: str = ""        # the export this came from
    stamp: str = ""         # when it was issued
    embedded: bool = False  # built into the tool, rather than uploaded today

    def account(self, key: str) -> tuple[str, str]:
        """The HIO revenue account for a kind of line, checked against the
        uploaded chart of accounts — an account the chart does not carry is
        NOT written."""
        code = REVENUE_ACCOUNTS.get(key, "")
        if code and code in self.accounts:
            return code, self.accounts[code]
        return "", ""

    def centres_for(self, company: str) -> list:
        return [c for c in self.cost_centres if c.company == company]

    def find_centre(self, company: str, specialty: str,
                    variant: str = "general") -> Optional[CostCentre]:
        """ΟΑΥ's English speciality + the stream's flavour -> one cost centre
        of this company, or None.  Never returns a guess: the stem must match
        and, once the flavour is applied, exactly one centre must remain."""
        stems = _stems_for(specialty)
        if not stems or not company:
            return None
        if len(stems) > 1:
            # the same speciality is named differently from hospital to
            # hospital — take the first spelling that resolves
            for one in stems:
                hit = self._centre_for_stem(company, one, variant)
                if hit:
                    return hit
            return None
        stem = stems[0]
        swap = _VARIANT_STEM.get((stem, variant))
        if swap:
            special = self.find_centre(company, swap, "general")
            if special:
                return special
        return self._centre_for_stem(company, stem, variant)

    def _centre_for_stem(self, company: str, stem: str,
                         variant: str) -> Optional[CostCentre]:
        # the stem must START the centre's name: «ΝΕΥΡΟΧΕΙΡΟΥΡΓΙΚΗ» contains
        # «ΧΕΙΡΟΥΡΓΙΚΗ» but is not general surgery
        hits = [c for c in self.centres_for(company)
                if _fold(c.name).startswith(stem)]
        if not hits:
            return None
        # a centre NAMED exactly as the stem is that stream's own centre —
        # «ΤΑΕΠ» is not «ΚΩΔΙΚΟΠΟΙΗΣΗ ΤΑΕΠ»
        exact = [c for c in hits if _fold(c.name) == stem]
        if len(exact) == 1:
            return exact[0]
        for key in _VARIANT_CHAIN.get(variant, (variant, "general")):
            marks = _VARIANTS.get(key, ())
            picked = [c for c in hits if _has_variant(_tail(c.name, stem), marks)]
            if len(picked) == 1:
                return picked[0]
            if len(picked) > 1:
                # a clinic split across «ΘΑΛ Α» and «ΘΑΛ Β» books to Α — and
                # the master types that Α in both alphabets (Nicosia's
                # orthopaedics wards are «ΘΑΛ A»/«ΘΑΛ B», in Latin)
                alpha = [c for c in picked
                         if _tail(c.name, stem).endswith(("Α", "A"))]
                if len(alpha) == 1:
                    return alpha[0]
                return None       # still ambiguous — a human decides
        return hits[0] if len(hits) == 1 else None


    def why_no_centre(self, company: str, specialty: str,
                      variant: str = "general") -> str:
        """Why a line could not be coded — so the alert is a diagnosis rather
        than a list to stare at."""
        if not company:
            return "χωρίς εταιρεία (no company code)"
        stems = _stems_for(specialty)
        if not stems:
            return "άγνωστη ειδικότητα (speciality not in the dictionary)"
        hits = [c for c in self.centres_for(company)
                if any(_fold(c.name).startswith(one) for one in stems)]
        if not hits:
            return "κανένα κέντρο με αυτό το όνομα (no such centre in SAP)"
        names = ", ".join(c.name for c in hits[:4])
        return f"ασαφές — υποψήφια: {names} (ambiguous)"


def _fold(s: str) -> str:
    return norm_label(str(s)).replace(".", "").replace(" ", "")


# the dictionary keyed the way a label actually normalises: norm_label turns
# «DERMATO-VENEREOLOGY» into «DERMATO VENEREOLOGY», so a hyphenated key would
# otherwise never match the speciality it was written for
_SPEC_NORM = {norm_label(k): v for k, v in SPECIALTY_GREEK.items()}


# longest name first, so «OBSTETRICS GYNAECOLOGY» is not read as
# «GYNAECOLOGY» and the answer does not depend on dictionary order
_SPEC_ORDER = sorted(_SPEC_NORM, key=len, reverse=True)


def _stems_for(specialty: str) -> tuple:
    """The whole label is searched, not a slice of it: ΟΑΥ writes clinics both
    bare («DERMATO-VENEREOLOGY») and inside a sentence («Ειδικοί Ιατροί —
    OPHTHALMOLOGY (OS)»), and any attempt to cut the speciality out first
    mangles the hyphenated ones."""
    up = norm_label(specialty)
    found = _SPEC_NORM.get(up)
    if found is None:
        for name in _SPEC_ORDER:
            if name in up:
                found = _SPEC_NORM[name]
                break
    if found is None:
        return ()
    names = found if isinstance(found, tuple) else (found,)
    return tuple(_fold(n) for n in names)


def _tail(name: str, stem: str) -> str:
    """What follows the speciality's own stem in the centre's name.

    The flavour must be read from THERE, not from the whole name: «ΟΦΘΑΛ»
    contains «ΘΑΛ» and «ΧΕΙΡΟΥΡΓΙΚΗ» contains «ΕΙ», so testing the whole name
    makes every ophthalmology centre look like a ward and every surgery centre
    like an outpatient clinic — and the match is then thrown out as ambiguous."""
    folded = _fold(name)
    i = folded.find(stem)
    return folded[i + len(stem):] if i >= 0 else folded


def _has_variant(name: str, marks: tuple) -> bool:
    folded = _fold(name)
    return any(_fold(m) in folded for m in marks)


_MASTER_SHEETS = ("COMPANY CODES", "COST CENTERS", "COST CENTRES",
                  "CHART OF ACCOUNTS")


def looks_like_sap_master(sheet_names) -> bool:
    seen = {norm_label(str(n)) for n in sheet_names}
    hits = sum(1 for want in _MASTER_SHEETS if any(want in s for s in seen))
    return hits >= 2


def extract_sap_master(data: bytes) -> SapMaster:
    """Read the export as it comes out of SAP: one sheet of company codes, one
    of cost centres, one chart of accounts.  Sheets are found by their headers,
    so a renamed tab still works."""
    head = data[:8]
    engine = "xlrd" if head.startswith(b"\xd0\xcf\x11\xe0") else "openpyxl"
    sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, header=None,
                           engine=engine, dtype=object)
    out = SapMaster()
    for _name, df in sheets.items():
        if df.empty:
            continue
        header_row, cols = _header(df)
        if header_row is None:
            continue

        def col(*needles) -> Optional[int]:
            for needle in needles:
                for j, c in enumerate(cols):
                    if needle in c:
                        return j
            return None

        j_comp = col("COMP CODE", "COMPANY CODE")
        j_centre = col("COST CENTER", "COST CENTRE")
        j_acct = col("G L ACCOUNT", "GL ACCOUNT")
        j_item = col("COMMITMENT ITEM")
        j_name = col("NAME", "ΠΕΡΙΓΡΑΦΗ", "LONG TEXT")
        body = df.iloc[header_row + 1:]
        if j_centre is not None and j_comp is not None:
            for _, row in body.iterrows():
                company, code = _text(row, j_comp), _text(row, j_centre)
                if company and code:
                    out.cost_centres.append(
                        CostCentre(company, code, _text(row, j_name)))
        elif j_item is not None:
            # the G/L ↔ commitment-item sheet: an account list per company, not
            # the chart of accounts and not the company list.  Its «Name» is the
            # commitment item's, so reading it as either would put budget text
            # on the hospitals.  The journal leaves BSEG-FIPOS blank, so skip it.
            continue
        elif j_acct is not None:
            for _, row in body.iterrows():
                acct = _text(row, j_acct)
                if acct:
                    out.accounts[acct] = _text(row, j_name)
        elif j_comp is not None:
            for _, row in body.iterrows():
                company = _text(row, j_comp)
                if company:
                    out.companies[company] = _text(row, j_name)
    out.source = "upload"
    return out


def embedded_master() -> SapMaster:
    """The SAP master the tool carries — the export finance last handed over,
    baked in by tools/embed_sap_master.py.  Used whenever a month's batch does
    not bring a newer one, so the journal is coded even when nobody remembered
    to attach the chart of accounts."""
    from . import sap_embedded as data
    out = SapMaster(source=data.EMBEDDED_SOURCE, stamp=data.EMBEDDED_STAMP,
                    embedded=True)
    for line in data.COMPANIES.splitlines():
        code, _, name = line.partition("|")
        if code:
            out.companies[code] = name
    for line in data.CENTRES.splitlines():
        parts = line.split("|")
        if len(parts) == 3 and parts[0] and parts[1]:
            out.cost_centres.append(CostCentre(*parts))
    for line in data.ACCOUNTS.splitlines():
        code, _, name = line.partition("|")
        if code:
            out.accounts[code] = name
    return out


def master_or_embedded(uploaded: Optional[SapMaster]) -> SapMaster:
    """An uploaded master always wins; the built-in one is the fallback."""
    return uploaded if uploaded is not None else embedded_master()


def _header(df) -> tuple[Optional[int], list]:
    for i in range(min(6, len(df))):
        cols = [norm_label(str(v)) if v is not None and str(v) != "nan" else ""
                for v in df.iloc[i]]
        joined = " | ".join(cols)
        if any(k in joined for k in ("COMP CODE", "COMPANY CODE",
                                     "G L ACCOUNT", "GL ACCOUNT")):
            return i, cols
    return None, []


_NUM = re.compile(r"^\d+(\.0+)?$")


def _text(row, j: Optional[int]) -> str:
    if j is None:
        return ""
    v = row.iloc[j]
    if v is None or str(v) == "nan":
        return ""
    s = str(v).strip()
    return s.split(".")[0] if _NUM.match(s) else s


def company_for(hospital_code: Optional[str]) -> str:
    """The company code that posts this payee's cheque."""
    if not hospital_code:
        return ""
    return COMPANY_CODES.get(hospital_code, MENTAL_HEALTH_COMPANY)
