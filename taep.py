"""
ΤΑΕΠ — Κοστολόγηση Περιστατικού for non-GESY patients.

eFinance module. Follows the module contract in the eFinance DESIGN.md:
SCHEMA_STATEMENTS / ALTER_STATEMENTS / seed(ctx) / register(app, ctx).

This file is in two halves, deliberately:

  1. The costing engine — pure functions, zero I/O, no framework imports, no
     database access. It is ΟΑΥ's algorithm, not ours. It is the part that must
     survive every future rewrite of everything around it. Do not put a query,
     a request object or a clock in it.
  2. Schema, seed loader and (Phase 2) routes — everything that touches the world.

Comments and identifiers are English per the build brief §2, which differs from the
Greek used elsewhere in eFinance. Raised with Πληροφορικής; brief wins for this module.

Phase 1 scope: halves 1 and 2 minus routes. register() arrives with Phase 2.
"""

import csv
import datetime as dt
import hashlib
import json
import os
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP

ALGORITHM_VERSION = "1.0.0"

# The date the Μονάδα's rulings take effect. Rates before this are not modelled.
RATES_IN_FORCE_FROM = "2026-01-01"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SEED_DIR = os.path.join(BASE_DIR, "seed")


# ===========================================================================
# 1. COSTING ENGINE — pure. No I/O below this line until section 2.
# ===========================================================================

INVESTIGATION = "INVESTIGATION"
TREATMENT = "TREATMENT"

# The weight matrix is ΟΑΥ's and is fixed. It lives here as a constant rather than
# being read from the database at calculation time, so that a stray UPDATE on the
# weight_matrix table cannot silently change every price in the hospital. seed()
# writes this same constant into the table for reference and audit, and
# verify_weight_matrix() checks the two still agree.
#
#   (max investigation category, max treatment category) -> weight
WEIGHT_MATRIX = {
    (1, 1): 4,  (1, 2): 4,  (1, 3): 8,  (1, 4): 8,  (1, 5): 12,
    (2, 1): 4,  (2, 2): 4,  (2, 3): 8,  (2, 4): 12, (2, 5): 12,
    (3, 1): 12, (3, 2): 12, (3, 3): 12, (3, 4): 12, (3, 5): 12,
}

TRIAGE_WEIGHT = 1

# Band labels. Both languages come from the "Care Levels" sheet of the A&E catalogue
# (seed/care_levels.csv) — they are the organisation's own wording, not a translation
# we made. AELEVEL1/2/3 map to weights 4/8/12; TRIAGE to weight 1.
BAND_LABELS_EN = {
    1: "Triage",
    4: "Low cost combination of investigation and treatment",
    8: "Standard cost combination of investigation and treatment",
    12: "High cost combination of investigation and treatment",
}

BAND_LABELS_EL = {
    1: "Διαλογή",
    4: "Συνδυασμός διάγνωσης και θεραπείας χαμηλού κόστους",
    8: "Συνδυασμός διάγνωσης και θεραπείας μέσου κόστους",
    12: "Συνδυασμός διάγνωσης και θεραπείας υψηλού κόστους",
}

# Ruling of Μονάδα Ελέγχου Εσόδων, 22/09/2026, item 4:
#   «δεν έχει τιμή μονάδας, η κοστολόγηση της βαρύτητας (60-120-180) γίνεται
#    βάση του αλγόριθμου ΤΑΕΠ»
#
# There is no per-category unit price. The weight maps straight to an amount, the
# same amount in every hospital and for every financial category. The €15.00 figure
# we derived from the sample document was arithmetic (8 × 15 = 120), not a rate —
# it happens to reproduce this scale, which is why the golden case still holds.
#
WEIGHT_PRICE_SCALE = {
    4: Decimal("60.00"),
    8: Decimal("120.00"),
    12: Decimal("180.00"),
}

# Ruling of 23/09/2026, item 1: «10 ευρώ». Triage is its own amount and is not on the
# 60/120/180 scale — it is not the weight-4 price, nor a unit price times one.
TRIAGE_PRICE = Decimal("10.00")

PRICE_TYPES = ("fixed", "fixed_plus_hourly", "fixed_plus_consumables", "tariff_lookup")

# A row with an examination from the radiology list and no ΤΑΕΠ charge code. Not a type a
# taep_tariff row can carry, which is why it is not in PRICE_TYPES: it exists only on a
# costing line. Decided 12/11/2026 at the request of Παναγιώτα Έλληνα: the two lists on a
# row are independent, and the clerk fills either or both.
RADIOLOGY_ONLY = "radiology_only"

CENT = Decimal("0.01")


class CostingError(Exception):
    """A validation failure the clerk must see, in Greek, per the build brief §10.

    Carries a stable `code` for tests and logs, and `message_el` for the screen.
    """

    def __init__(self, code, message_el):
        super().__init__(f"{code}: {message_el}")
        self.code = code
        self.message_el = message_el


def money(value):
    """Round to two decimals, half-up.

    Python's default is banker's rounding, which would round 0.125 to 0.12 and lose
    a cent against every hand-checked figure the Μονάδα produces. Applied once per
    component, never to an intermediate value, per the brief §13.
    """
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def fold_greek(text):
    """Accent-, case- and final-sigma-insensitive key for Greek text.

    «ΑΚΤΙΝΟΓΡΑΦΙΑ», «ακτινογραφία» and «ακτινογραφια» must all match (brief §11).
    PostgreSQL's unaccent is not available on MySQL, so folding happens here and the
    folded value is what gets stored and compared. eFinance already does the same in
    oayrecon.py; this is that approach, not a second one.
    """
    decomposed = unicodedata.normalize("NFD", (text or "").lower())
    stripped = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    return stripped.replace("\u03c2", "\u03c3").strip()


def money_from_db(value):
    """Turn whatever the driver hands back for a money column into an exact Decimal.

    MySQL's DECIMAL(15,2) comes back as Decimal. SQLite has no decimal type: a
    DECIMAL(15,2) column has NUMERIC affinity, so the string "10.00" is stored and
    returned as the float 10.0. Going through str() keeps two-decimal money exact in
    both modes; never let a float reach the arithmetic.
    """
    if value is None:
        return None
    if isinstance(value, Decimal):
        return money(value)
    return money(Decimal(str(value)))


@dataclass(frozen=True)
class Service:
    """A row of seed/services.csv, as selected on form 1-125."""
    code: str
    service_type: str
    category: int
    description_el: str = ""
    # The catalogue arrived from ΟΑΥ in English and every row still has it. Carried so
    # the picker can search both: the codes are English, and a clerk who knows the
    # English term should not be unable to find the row (UAT 21/10/2026).
    description_en: str = ""


@dataclass(frozen=True)
class Rates:
    """The amounts in force on the examination date.

    weight_amounts maps weight -> amount (the 60/120/180 scale). triage_amount is
    separate and currently unconfirmed. None anywhere means no rate in force, which
    blocks rather than falling back to a default: a silent default is how wrong bills
    get issued (brief §6).

    tariff_applies comes from the financial category, not from a branch in code. The
    Μονάδα ruled that tariff charges arise only where the patient is self-paying —
    600 ΕΠΙ ΠΛΗΡΩΜΗ, 602 ΕΥΡΩΚΑΡΤΑ, 640 ΒΡΕΤΑΝΙΚΕΣ ΒΑΣΕΙΣ.
    """
    weight_amounts: dict = field(default_factory=lambda: dict(WEIGHT_PRICE_SCALE))
    triage_amount: Decimal = TRIAGE_PRICE
    registration_fee: Decimal = Decimal("0.00")
    tariff_applies: bool = False
    weight_rate_id: int = None
    registration_fee_rate_id: int = None
    # Information only, never added to a total. The Μονάδα ruled on 29/09/2026 that the
    # €100 on 600 ΕΠΙ ΠΛΗΡΩΜΗ is a προκαταβολή taken at registration, so it is money the
    # patient has already put down — showing it lets the desk net it off, and hiding it
    # was reported from UAT as the desk having no idea it existed.
    registration_deposit: Decimal = None


@dataclass(frozen=True)
class TariffLine:
    """One optional extra charge, priced from a tariff rather than the weight."""
    tariff_code: str
    description: str
    price_type: str
    base_amount: Decimal = Decimal("0.00")
    hourly_amount: Decimal = None
    quantity: int = 1
    hours: Decimal = None
    consumables_amount: Decimal = None
    consumables_note: str = None
    radiology_cpt: str = None
    radiology_price: Decimal = None


@dataclass(frozen=True)
class CostedLine:
    """A tariff line after pricing. Suppressed lines print at zero with a reason."""
    tariff_code: str
    description: str
    quantity: int
    line_total: Decimal
    suppressed: bool = False
    suppression_reason_el: str = None


@dataclass(frozen=True)
class CostingResult:
    max_investigation_category: int
    max_treatment_category: int
    weight: int
    band_label_en: str
    band_label_el: str
    is_triage_only: bool
    weight_amount_applied: Decimal
    weight_rate_id: int
    registration_fee_applied: Decimal
    registration_fee_rate_id: int
    weight_cost: Decimal
    tariff_total: Decimal
    total_cost: Decimal
    # Shown, never summed. total_cost must not move because a deposit exists — it is
    # money already taken at registration, not a charge arising here.
    registration_deposit: Decimal = None
    lines: tuple = ()
    algorithm_version: str = ALGORITHM_VERSION
    input_hash: str = ""
    warnings_el: tuple = ()
    # Non-empty means the episode may be calculated and shown, but not finalised.
    blocking_issues_el: tuple = ()

    @property
    def can_finalise(self):
        return not self.blocking_issues_el


def resolve_weight(investigation_categories, treatment_categories):
    """The ΟΑΥ rule: maximum category on each side indexes the matrix.

    «λαμβάνεται υπόψη η εκάστοτε μέγιστη κατηγορία» — not the sum, not the count,
    not the average. Triage is never an input; it is the absence of both sides.

    Returns (max_investigation, max_treatment, weight, is_triage_only).
    """
    investigations = list(investigation_categories)
    treatments = list(treatment_categories)

    if not investigations and not treatments:
        return None, None, TRIAGE_WEIGHT, True

    if not investigations:
        raise CostingError(
            "MISSING_INVESTIGATION",
            "Δεν έχει επιλεγεί καμία διαγνωστική παρέμβαση. "
            "Όταν επιλέγονται υπηρεσίες, απαιτείται τουλάχιστον μία διαγνωστική "
            "παρέμβαση και τουλάχιστον μία θεραπεία.",
        )
    if not treatments:
        raise CostingError(
            "MISSING_TREATMENT",
            "Δεν έχει επιλεγεί καμία θεραπεία. "
            "Όταν επιλέγονται υπηρεσίες, απαιτείται τουλάχιστον μία διαγνωστική "
            "παρέμβαση και τουλάχιστον μία θεραπεία.",
        )

    max_investigation = max(investigations)
    max_treatment = max(treatments)

    try:
        weight = WEIGHT_MATRIX[(max_investigation, max_treatment)]
    except KeyError:
        raise CostingError(
            "MATRIX_CELL_MISSING",
            f"Δεν υπάρχει συντελεστής βαρύτητας για τον συνδυασμό "
            f"διαγνωστικής κατηγορίας {max_investigation} και θεραπευτικής "
            f"κατηγορίας {max_treatment}.",
        ) from None
    return max_investigation, max_treatment, weight, False


def price_tariff_line(line):
    """Price one tariff line. Returns a CostedLine.

    Quantity multiplies the base amount. Hours and consumables are charged once per
    line, not per unit — a three-hour infusion is one line with hours=3, not three
    lines. Confirm with the Μονάδα if any tariff is ever billed otherwise.
    """
    if line.price_type not in PRICE_TYPES + (RADIOLOGY_ONLY,):
        raise CostingError(
            "UNKNOWN_PRICE_TYPE",
            f"Άγνωστος τύπος τιμολόγησης «{line.price_type}» για τον κωδικό "
            f"{line.tariff_code}.",
        )
    if line.quantity is None or line.quantity < 1:
        raise CostingError(
            "BAD_QUANTITY",
            f"Η ποσότητα για τον κωδικό {line.tariff_code or line.radiology_cpt} "
            f"πρέπει να είναι "
            f"τουλάχιστον 1.",
        )

    quantity = Decimal(line.quantity)

    # The examination's price, where one was picked. With a charge that has a price of
    # its own the two are added (decided 12/11/2026). The four tariff_lookup charges
    # have no price of their own, so for them it is the examination's price alone, as
    # before.
    exam = (Decimal(line.radiology_price) * quantity
            if line.radiology_price is not None else Decimal("0.00"))

    if line.price_type == RADIOLOGY_ONLY:
        if line.radiology_price is None:
            raise CostingError(
                "MISSING_CPT",
                "Επιλέξτε επιπλέον χρέωση ή εξέταση από τον τιμοκατάλογο "
                "Ακτινοδιαγνωστικής.")
        total = exam

    elif line.price_type == "tariff_lookup":
        if line.radiology_price is None:
            raise CostingError(
                "MISSING_CPT",
                f"Ο κωδικός {line.tariff_code} χρεώνεται ανάλογα με το ανατομικό "
                f"σημείο. Επιλέξτε εξέταση από τον τιμοκατάλογο Ακτινοδιαγνωστικής.",
            )
        total = Decimal(line.radiology_price) * quantity

    elif line.price_type == "fixed_plus_hourly":
        if line.hours is None or Decimal(line.hours) <= 0:
            raise CostingError(
                "MISSING_HOURS",
                f"Ο κωδικός {line.tariff_code} χρεώνεται με ωριαία επιβάρυνση. "
                f"Καταχωρήστε αριθμό ωρών μεγαλύτερο του μηδενός.",
            )
        hourly = Decimal(line.hourly_amount or 0)
        total = (Decimal(line.base_amount) * quantity + hourly * Decimal(line.hours)
                 + exam)

    elif line.price_type == "fixed_plus_consumables":
        consumables = Decimal(line.consumables_amount or 0)
        if consumables > 0 and not (line.consumables_note or "").strip():
            raise CostingError(
                "MISSING_CONSUMABLES_NOTE",
                f"Καταχωρήθηκε ποσό αναλωσίμων για τον κωδικό {line.tariff_code} "
                f"χωρίς αιτιολογία. Η σημείωση αναλωσίμων είναι υποχρεωτική.",
            )
        total = Decimal(line.base_amount) * quantity + consumables + exam

    else:  # fixed
        total = Decimal(line.base_amount) * quantity + exam

    return CostedLine(
        tariff_code=line.tariff_code,
        description=line.description,
        quantity=line.quantity,
        line_total=money(total),
    )


def pick_rate(rate_rows, on_date, entity_code=None):
    """The rate in force on `on_date`, or None.

    A costing must always use the rate in force on the EXAMINATION date, not today's
    (brief §6). An auditor asking in 2031 why a 2026 episode cost €120 gets the answer
    from the data, not from someone's memory.

    rate_rows: dicts with valid_from, valid_to (None = open), amount, id, entity_code.
    A row carrying an entity_code overrides a row with none — a hospital-specific rate
    beats the national one for the same period.
    """
    candidates = []
    for row in rate_rows:
        valid_from = row.get("valid_from")
        valid_to = row.get("valid_to")
        if valid_from is not None and on_date < valid_from:
            continue
        if valid_to is not None and on_date > valid_to:
            continue
        row_entity = row.get("entity_code")
        if row_entity and row_entity != entity_code:
            continue
        candidates.append(row)

    if not candidates:
        return None

    # Hospital-specific first, then the latest period that has started.
    # A row with no valid_from sorts oldest — it has always been in force.
    candidates.sort(
        key=lambda r: (1 if r.get("entity_code") else 0,
                       r.get("valid_from") or dt.date.min),
        reverse=True)

    best = candidates[0]
    ties = [c for c in candidates
            if bool(c.get("entity_code")) == bool(best.get("entity_code"))
            and c.get("valid_from") == best.get("valid_from")]
    if len(ties) > 1:
        raise CostingError(
            "OVERLAPPING_RATES",
            f"Βρέθηκαν {len(ties)} επικαλυπτόμενες τιμές σε ισχύ για την ίδια "
            f"ημερομηνία. Η κοστολόγηση δεν μπορεί να συνεχιστεί μέχρι να "
            f"διορθωθεί ο πίνακας τιμών.",
        )
    return best


def compute_input_hash(service_codes, tariff_lines, financial_category_code, service_date):
    """SHA-256 over the inputs that determine the price (brief §5).

    A recalculation producing a different hash is a new calculation, not an amendment.
    Service codes are sorted so selection order never changes the hash.
    """
    parts = [
        f"algorithm={ALGORITHM_VERSION}",
        f"category={financial_category_code}",
        f"date={service_date}",
        "services=" + ",".join(sorted(service_codes)),
    ]
    for line in sorted(tariff_lines, key=lambda l: (l.tariff_code, l.radiology_cpt or "")):
        parts.append(
            "tariff=" + "|".join(str(v) for v in (
                line.tariff_code, line.price_type, line.quantity,
                line.hours or "", line.consumables_amount or "",
                line.radiology_cpt or "", line.radiology_price or "",
            ))
        )
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


# The four diagnostic interventions whose price lives in the radiology list, each with
# the extra charge that carries it. Selecting the service sets the weight; it adds no
# money. Pairing recorded here rather than inferred from the descriptions, which are
# worded differently on the two sides.
RADIOLOGY_SERVICE_CHARGES = {
    "AED005": "SHSO-ER3",       # Ακτινογραφία
    "AED019": "SHSO-ER4",       # Υπερηχογράφημα
    "AED021": "SHSO-ER5",       # Αξονική Τομογραφία
    "AED020": "SHSO-ER6",       # Μαγνητική τομογραφία
    # SHSO-ER7 is a flat €65, not a tariff_lookup, which is why it is easy to miss when
    # reading the four codes that need an examination. AED021 and AED022 are a deliberate
    # pair: AED021's own description says it EXCLUDES urogenital tomography with
    # contrast, which is exactly what AED022 is.
    "AED022": "SHSO-ER7",       # Τομογραφία Ουροποιογεννητικού με σκιαγραφικό
}
RADIOLOGY_SERVICE_NAMES = {
    "AED005": "Ακτινογραφία",
    "AED019": "Υπερηχογράφημα",
    "AED021": "Αξονική Τομογραφία",
    "AED020": "Μαγνητική τομογραφία",
    "AED022": "Τομογραφία Ουροποιογεννητικού με σκιαγραφικό",
}
# All five are COMPULSORY — Παναγιώτα Έλληνα: AED005 on 03/11/2026, narrowed to that code
# the same day, then widened to AED019, AED020, AED021 and AED022 on 05/11. Every one of
# these services sets the weight and adds no money of its own, so recording one without
# its charge prices the episode without the examination.
RADIOLOGY_CHARGE_COMPULSORY = set(RADIOLOGY_SERVICE_CHARGES)

# Since 12/11/2026 an examination from the radiology list may be entered on its own,
# without its SHSO-ER code. For the four services whose charge is a tariff_lookup, ANY
# examination on the costing then satisfies the compulsory rule — the user's decision,
# taken knowingly: an ultrasound examination also satisfies an X-ray service. Matching
# by modality would need the Μονάδα to place MAMMO, FLUOROSCOPY, DEXA, MRA, CTA and
# «Activities» first. AED022's SHSO-ER7 is a flat €65 with no examination, so it still
# needs its own code.
RADIOLOGY_EXAM_SATISFIES = {
    service for service, charge in RADIOLOGY_SERVICE_CHARGES.items()
    if charge != "SHSO-ER7"}


def calculate(selected_services, rates, tariff_lines=(), financial_category_code=None,
              service_date=None):
    """Price one ΤΑΕΠ episode.

        TOTAL = weight_amount + tariff_total

    The weight amount comes from the 60/120/180 scale, not from a per-category unit
    price — see WEIGHT_PRICE_SCALE. The registration fee is carried but is €0.00 for
    every category under the Μονάδα's ruling of 22/09/2026; see the note there.

    selected_services: iterable of Service. Empty means triage only.
    rates:             the amounts in force on the examination date.
    tariff_lines:      iterable of TariffLine. Only permitted where the financial
                       category is self-paying (rates.tariff_applies).

    Raises CostingError, with a Greek message, rather than returning a wrong number.
    """
    services = list(selected_services)
    lines_in = list(tariff_lines)
    blocking = []
    warnings = []

    unknown = [s.code for s in services
               if s.service_type not in (INVESTIGATION, TREATMENT)]
    if unknown:
        raise CostingError(
            "UNKNOWN_SERVICE_TYPE",
            f"Άγνωστος τύπος υπηρεσίας για τους κωδικούς: {', '.join(sorted(unknown))}.",
        )

    investigation_categories = [s.category for s in services if s.service_type == INVESTIGATION]
    treatment_categories = [s.category for s in services if s.service_type == TREATMENT]

    max_investigation, max_treatment, weight, is_triage_only = resolve_weight(
        investigation_categories, treatment_categories)

    # Triage carries its own amount. It is not the weight-4 amount, and it is not a
    # unit price multiplied by one. The Μονάδα has not yet confirmed it.
    if is_triage_only:
        weight_amount = rates.triage_amount
        missing_what = "το ποσό διαλογής (triage)"
    else:
        weight_amount = (rates.weight_amounts or {}).get(weight)
        missing_what = f"το ποσό για τη βαρύτητα {weight}"

    if weight_amount is None:
        raise CostingError(
            "NO_RATE_IN_FORCE",
            f"Δεν έχει καθοριστεί {missing_what} κατά την ημερομηνία εξέτασης "
            f"(οικονομική κατηγορία {financial_category_code}). Η κοστολόγηση δεν "
            f"μπορεί να ολοκληρωθεί.",
        )

    weight_amount = money(weight_amount)

    # Tariff charges arise only for self-paying categories. Where they do not apply,
    # a supplied line is refused rather than quietly zeroed — the clerk should not
    # have been offered it, and silently dropping it hides a UI fault.
    if lines_in and not rates.tariff_applies:
        raise CostingError(
            "TARIFF_NOT_ALLOWED",
            f"Οι πρόσθετες χρεώσεις τιμοκαταλόγου δεν ισχύουν για την οικονομική "
            f"κατηγορία {financial_category_code}. Εφαρμόζονται μόνο στις κατηγορίες "
            f"που πληρώνει ο ίδιος ο ασθενής.",
        )

    costed_lines = tuple(price_tariff_line(line) for line in lines_in)
    tariff_total = money(sum((l.line_total for l in costed_lines), Decimal("0.00")))

    # Four services carry no money of their own: they set the weight, and the money for
    # the examination comes from the radiology price list through an extra charge. A
    # clerk who records the service and not the charge has priced the episode without
    # the X-ray, which is revenue nobody will notice is missing.
    #
    # Παναγιώτα Έλληνα, 03/11/2026, on AED005, and confirmed compulsory the same day.
    # A blocker, so the costing can still be calculated and read but cannot be
    # finalised — the same treatment the diagnosis has, and for the same reason: the
    # clerk may not have the examination in front of them when they first price it.
    #
    # Only where extra charges are permitted at all. In a category that cannot carry
    # them there is no charge to add, so blocking would strand the episode over
    # something nobody can do anything about.
    if rates.tariff_applies:
        charged = {line.tariff_code for line in lines_in}
        examined = any(line.radiology_cpt for line in lines_in)
        chosen = {s.code for s in services}
        for service_code in sorted(RADIOLOGY_CHARGE_COMPULSORY):
            charge_code = RADIOLOGY_SERVICE_CHARGES[service_code]
            if service_code in RADIOLOGY_EXAM_SATISFIES and examined:
                continue
            if service_code in chosen and charge_code not in charged:
                blocking.append(
                    f"Η υπηρεσία {service_code} "
                    f"({RADIOLOGY_SERVICE_NAMES[service_code]}) έχει επιλεγεί αλλά δεν "
                    f"έχει προστεθεί χρέωση {charge_code} από τον τιμοκατάλογο "
                    f"Ακτινοδιαγνωστικής. Η εξέταση δεν χρεώνεται και η κοστολόγηση "
                    f"δεν μπορεί να οριστικοποιηθεί.")

    if rates.registration_fee is None:
        registration_fee = None
        blocking.append(
            f"Δεν έχει επιβεβαιωθεί τέλος εγγραφής για την οικονομική κατηγορία "
            f"{financial_category_code}."
        )
    else:
        registration_fee = money(rates.registration_fee)

    # The registration fee is NOT in the total. Μονάδα Ελέγχου Εσόδων, 22/10/2026: it is
    # a Ministry of Health charge, taken at registration through the hospital's own
    # system and receipted there, and "δεν συμψηφίζεται με την κοστολόγηση του
    # περιστατικού, δεν επαναχρεώνεται ... και δεν επιστρέφεται στον ασθενή μέσω αυτής"
    # — two distinct financial transactions.
    #
    # This reverses their instruction of 29/09/2026, under which the fee was added. It is
    # still carried on the result: the rate must be confirmed for the category before a
    # costing can be finalised, and the record should say what the category carries even
    # though the costing does not collect it.
    total_cost = (None if registration_fee is None
                  else money(weight_amount + tariff_total))

    return CostingResult(
        max_investigation_category=max_investigation,
        max_treatment_category=max_treatment,
        weight=weight,
        band_label_en=BAND_LABELS_EN[weight],
        band_label_el=BAND_LABELS_EL[weight],
        is_triage_only=is_triage_only,
        weight_amount_applied=weight_amount,
        weight_rate_id=rates.weight_rate_id,
        registration_fee_applied=registration_fee,
        registration_fee_rate_id=rates.registration_fee_rate_id,
        registration_deposit=rates.registration_deposit,
        weight_cost=weight_amount,
        tariff_total=tariff_total,
        total_cost=total_cost,
        lines=costed_lines,
        blocking_issues_el=tuple(blocking),
        input_hash=compute_input_hash(
            [s.code for s in services], lines_in, financial_category_code, service_date),
        warnings_el=tuple(warnings),
    )


# ===========================================================================
# 2. SCHEMA, SEED LOADER — everything below touches the world.
# ===========================================================================
#
# Hospitals are NOT a table here. eFinance already has entities(code, name, type)
# with type='hospital', seeded with the same codes as eMAP and eQuality, plus
# user_entities, user_entity() and can_access_entity(). Episodes carry
# entity_code and reuse that scoping. See docs/adr/001-application-stack.md.
#
# Audit likewise reuses the core activity_log via ctx['log_activity'].

SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS taep_financial_category (
        id INTEGER PRIMARY KEY {AUTO_INCREMENT},
        code_new VARCHAR(10) UNIQUE NOT NULL,
        name_el VARCHAR(200) NOT NULL,
        code_old_ei VARCHAR(10),
        code_old_taep VARCHAR(10),
        note_el TEXT,
        valid_for_ae TINYINT DEFAULT 1,
        -- Ruling 2: tariff charges arise only where the patient pays for themselves
        -- (600, 602, 640). A flag on the row, never a branch in code.
        tariff_applies TINYINT DEFAULT 0,
        requires_payer TINYINT DEFAULT 0,
        payer_el VARCHAR(200),
        fee_status VARCHAR(20) DEFAULT 'UNCONFIRMED',
        active TINYINT DEFAULT 1
    ){ENGINE}""",

    # The ΟΚΥπΥ ICD-10 catalogue, supplied by the Μονάδα Ελέγχου Εσόδων on 26/10/2026.
    # 10.560 codes, each with a Greek and an English description.
    #
    # The diagnosis does not affect the price: the ΟΑΥ algorithm takes the weight from
    # the services chosen, never from the diagnosis. It is recorded because the Μονάδα
    # requires it (22/10/2026), and that is why it blocks finalisation rather than data
    # entry — a clerk admitting a patient may not have one yet.
    """CREATE TABLE IF NOT EXISTS taep_diagnosis (
        code VARCHAR(10) PRIMARY KEY,
        description_el VARCHAR(500) NOT NULL,
        description_en VARCHAR(500),
        -- Code and both descriptions, accent-folded and upper-cased once at seed time.
        -- The 125 services are folded per request, which is fine at that size; folding
        -- 10.560 diagnoses per keystroke measured 250 ms, which is not a type-ahead.
        -- Doing it here turns the search into one LIKE over short strings.
        search_text VARCHAR(1100),
        active TINYINT DEFAULT 1
    ){ENGINE}""",

    """CREATE TABLE IF NOT EXISTS taep_service (
        code VARCHAR(10) PRIMARY KEY,
        service_type VARCHAR(15) NOT NULL,
        category SMALLINT NOT NULL,
        category_code VARCHAR(10),
        description_el VARCHAR(500) NOT NULL,
        description_en VARCHAR(500),
        active TINYINT DEFAULT 1,
        valid_from DATE,
        valid_to DATE
    ){ENGINE}""",

    """CREATE TABLE IF NOT EXISTS taep_weight_matrix (
        id INTEGER PRIMARY KEY {AUTO_INCREMENT},
        investigation_category SMALLINT,
        treatment_category SMALLINT,
        weight SMALLINT NOT NULL,
        band_label_en VARCHAR(200),
        band_label_el VARCHAR(200),
        UNIQUE (investigation_category, treatment_category)
    ){ENGINE}""",

    # Never UPDATE a rate: close the old row (valid_to, closed_by) and insert a new
    # one. The brief §5 asks for a Postgres exclusion constraint to stop two periods
    # for the same key overlapping. MySQL and SQLite have no EXCLUDE, so the unique
    # key below is a backstop only and the real check runs in the application, inside
    # the same transaction as the insert. See ADR-001 consequence (2).
    """CREATE TABLE IF NOT EXISTS taep_rate (
        id INTEGER PRIMARY KEY {AUTO_INCREMENT},
        -- Ruling 4: the amount is a function of the weight alone. It is national and
        -- the same for every financial category, so financial_category_id is NULL on
        -- a WEIGHT_AMOUNT row and reserved for any future category-specific price.
        financial_category_id INT,
        entity_code VARCHAR(10),
        rate_type VARCHAR(25) NOT NULL,   -- WEIGHT_AMOUNT | TRIAGE_AMOUNT | REGISTRATION_FEE | REGISTRATION_DEPOSIT
        weight SMALLINT,                  -- 4, 8 or 12 on a WEIGHT_AMOUNT row; NULL otherwise
        amount DECIMAL(15,2) NOT NULL,
        valid_from DATE NOT NULL,
        valid_to DATE,
        source_document VARCHAR(300),
        created_by INT,
        created_at DATETIME,
        closed_by INT,
        closed_at DATETIME,
        -- series_key identifies the rate series as a NULL-free string, because the
        -- obvious UNIQUE key does not work: financial_category_id and entity_code are
        -- NULL on a national row, and SQL treats NULLs as distinct, so a UNIQUE over
        -- them lets two concurrent changes both insert. Measured: six threads, six
        -- rows with the same valid_from. The NULL columns stay for querying; this
        -- column is the uniqueness guard.
        series_key VARCHAR(120) NOT NULL DEFAULT '',
        UNIQUE (series_key, valid_from)
    ){ENGINE}""",

    """CREATE TABLE IF NOT EXISTS taep_tariff (
        id INTEGER PRIMARY KEY {AUTO_INCREMENT},
        tariff_scope VARCHAR(10) DEFAULT 'GENERAL',
        financial_category_id INT,
        code VARCHAR(20) NOT NULL,
        description_el VARCHAR(500),
        group_el VARCHAR(200),
        tier_label_el VARCHAR(200),
        price_type VARCHAR(30) NOT NULL,
        base_amount DECIMAL(15,2) DEFAULT 0.00,
        hourly_amount DECIMAL(15,2),
        price_raw VARCHAR(300),
        load_status VARCHAR(20) DEFAULT 'OK',
        valid_from DATE,
        valid_to DATE,
        source_document VARCHAR(300),
        active TINYINT DEFAULT 1
    ){ENGINE}""",

    """CREATE TABLE IF NOT EXISTS taep_radiology_tariff (
        id INTEGER PRIMARY KEY {AUTO_INCREMENT},
        cpt_code VARCHAR(20) NOT NULL,
        group_en VARCHAR(100),
        description_en VARCHAR(500),
        description_el VARCHAR(500),
        price_eur DECIMAL(15,2),
        valid_from DATE,
        valid_to DATE,
        active TINYINT DEFAULT 1,
        UNIQUE (cpt_code, valid_from)
    ){ENGINE}""",

    # A ΤΑΕΠ unit is finer-grained than an eFinance entity: Γενικό Νοσοκομείο
    # Λευκωσίας runs two units, adults (1054) and paediatrics (1106), on one entity.
    # The costing-number sequence is per UNIT; access control stays per entity.
    #
    # host_entity_code is effective-dated because the paediatric unit is due to move
    # to Μακάριος ΙΙΙ: close the row and open a new one, never UPDATE in place.
    """CREATE TABLE IF NOT EXISTS taep_unit (
        id INTEGER PRIMARY KEY {AUTO_INCREMENT},
        unit_code VARCHAR(20) NOT NULL,
        name_el VARCHAR(200) NOT NULL,
        taep_number VARCHAR(10) NOT NULL,
        host_entity_code VARCHAR(10) NOT NULL,
        host_valid_from DATE,
        host_valid_to DATE,
        note_el VARCHAR(500),
        active TINYINT DEFAULT 1,
        UNIQUE (unit_code, host_valid_from)
    ){ENGINE}""",

    # The two-week parallel run (brief §15). Every episode is priced by hand as well as
    # by the tool, and the two figures are compared. A separate table rather than columns
    # on the episode: this is a temporary assurance exercise, and when it ends the rows
    # are evidence of how the tool was accepted, not part of a costing.
    """CREATE TABLE IF NOT EXISTS taep_parallel_check (
        id INTEGER PRIMARY KEY {AUTO_INCREMENT},
        episode_id INT NOT NULL UNIQUE,
        manual_amount DECIMAL(15,2) NOT NULL,
        recorded_by INT,
        recorded_at DATETIME,
        note_el VARCHAR(500),
        resolution_el VARCHAR(1000),
        resolved_by INT,
        resolved_at DATETIME
    ){ENGINE}""",

    # Countries for the identification document, from Unicode CLDR so the Greek
    # spellings match what people read elsewhere. A table rather than a constant: the
    # list is reference data like the service catalogue, and the readiness check counts
    # it the same way.
    """CREATE TABLE IF NOT EXISTS taep_country (
        id INTEGER PRIMARY KEY {AUTO_INCREMENT},
        code VARCHAR(2) UNIQUE NOT NULL,
        name_el VARCHAR(120) NOT NULL,
        name_en VARCHAR(120) NOT NULL,
        sort_order INTEGER NOT NULL,
        active TINYINT DEFAULT 1
    ){ENGINE}""",

    # Every costing number ever allocated, one row each, never deleted. A ledger
    # rather than a counter: the UNIQUE key is what makes allocation safe under
    # concurrency, because eFinance's db_execute commits per call and a transaction
    # cannot be held across two of them. See allocate_costing_number().
    """CREATE TABLE IF NOT EXISTS taep_costing_number (
        id INTEGER PRIMARY KEY {AUTO_INCREMENT},
        unit_code VARCHAR(20) NOT NULL,
        sequence_number INT NOT NULL,
        costing_number VARCHAR(30),
        allocated_at DATETIME,
        allocated_by INT,
        episode_id INT,
        -- An administrator may delete a costing (Γιώτα 22/10/2026 — a duplicated
        -- episode number is the case she names). The ledger row stays and is marked
        -- here instead: the series is gapless and a number is never reissued, so the
        -- row has to outlive the episode that held it.
        voided_at DATETIME,
        voided_by INT,
        UNIQUE (unit_code, sequence_number)
    ){ENGINE}""",

    """CREATE TABLE IF NOT EXISTS taep_episode (
        id INTEGER PRIMARY KEY {AUTO_INCREMENT},
        entity_code VARCHAR(10) NOT NULL,   -- for access control
        taep_unit_code VARCHAR(20) NOT NULL, -- for the costing-number sequence
        costing_number VARCHAR(30) UNIQUE,
        episode_number VARCHAR(50),
        financial_category_id INT,
        first_name VARCHAR(100),
        last_name VARCHAR(100),
        date_of_birth DATE,
        gender VARCHAR(10),
        phone VARCHAR(50),
        address VARCHAR(300),
        id_type VARCHAR(30),
        id_number VARCHAR(50),
        id_country VARCHAR(60),
        id_expiry DATE,
        next_of_kin_type VARCHAR(50),
        next_of_kin_details VARCHAR(300),
        comments TEXT,
        -- The ICD-10 code, and the description as it read when it was chosen. The
        -- snapshot is there for the same reason the tariff lines keep one: a catalogue
        -- entry may be reworded later, and the record should say what the clerk saw.
        diagnosis_code VARCHAR(10),
        diagnosis_text VARCHAR(500),
        admission_at DATETIME,
        examination_at DATETIME,
        discharge_at DATETIME,
        status VARCHAR(12) DEFAULT 'DRAFT',
        -- Γιώτα, 22/10/2026: the tool treated every 600 patient as having paid the €100
        -- προκαταβολή. Nothing had been confirmed; the rate on the category only says
        -- what is due. Until somebody ticks this, the deposit is not netted off.
        deposit_confirmed TINYINT DEFAULT 0,
        deposit_receipt VARCHAR(60),
        -- Internal audit, finding Δ1/Α4, answered 19/11/2026. See FINALISE_TICKS.
        declaration_signed TINYINT DEFAULT 0,
        card_copy_kept TINYINT DEFAULT 0,
        admitted_to_ward TINYINT DEFAULT 0,
        -- The patient cannot give their details (coma, multiple injuries). See
        -- PERSONAL_FIELDS.
        details_unavailable TINYINT DEFAULT 0,
        details_unavailable_reason VARCHAR(300),
        -- A finalised costing may be corrected (Μονάδα 22/10/2026) and keeps its
        -- number. The revision counter is what tells the patient's copy apart from the
        -- one that replaced it; the superseded figures live in taep_costing_revision.
        revision INT DEFAULT 1,
        revised_at DATETIME,
        created_by INT,
        created_at DATETIME,
        updated_by INT,
        updated_at DATETIME,
        cancelled_by INT,
        cancelled_at DATETIME,
        cancellation_reason VARCHAR(500),
        UNIQUE (entity_code, episode_number)
    ){ENGINE}""",

    # What a costing said before it was corrected. The patient has the old document, so
    # "what did we tell them, and when did it change" has to be answerable from the
    # record rather than from the clerk's memory.
    """CREATE TABLE IF NOT EXISTS taep_costing_revision (
        id INTEGER PRIMARY KEY {AUTO_INCREMENT},
        episode_id INT NOT NULL,
        revision INT NOT NULL,
        financial_category_id INT,
        weight INT,
        band_label_el VARCHAR(100),
        weight_cost DECIMAL(15,2),
        tariff_total DECIMAL(15,2),
        registration_fee_applied DECIMAL(15,2),
        registration_deposit DECIMAL(15,2),
        total_cost DECIMAL(15,2),
        algorithm_version VARCHAR(20),
        input_hash VARCHAR(64),
        reason_el VARCHAR(500),
        superseded_by INT,
        superseded_at DATETIME,
        UNIQUE (episode_id, revision)
    ){ENGINE}""",

    """CREATE TABLE IF NOT EXISTS taep_episode_service (
        id INTEGER PRIMARY KEY {AUTO_INCREMENT},
        episode_id INT NOT NULL,
        service_code VARCHAR(10) NOT NULL,
        added_by INT,
        added_at DATETIME,
        UNIQUE (episode_id, service_code)
    ){ENGINE}""",

    """CREATE TABLE IF NOT EXISTS taep_episode_tariff_line (
        id INTEGER PRIMARY KEY {AUTO_INCREMENT},
        episode_id INT NOT NULL,
        tariff_id INT,
        radiology_cpt VARCHAR(20),
        description_snapshot VARCHAR(500),
        quantity INT DEFAULT 1,
        hours DECIMAL(15,2),
        consumables_amount DECIMAL(15,2),
        consumables_note VARCHAR(500),
        line_total DECIMAL(15,2),
        suppressed TINYINT DEFAULT 0,
        added_by INT,
        added_at DATETIME
    ){ENGINE}""",

    """CREATE TABLE IF NOT EXISTS taep_costing_result (
        episode_id INT PRIMARY KEY,
        calculated_at DATETIME,
        calculated_by INT,
        max_investigation_category SMALLINT,
        max_treatment_category SMALLINT,
        weight SMALLINT,
        band_label_en VARCHAR(200),
        band_label_el VARCHAR(200),
        is_triage_only TINYINT DEFAULT 0,
        weight_amount_applied DECIMAL(15,2),
        weight_rate_id INT,
        registration_fee_applied DECIMAL(15,2),
        registration_deposit DECIMAL(15,2),
        registration_fee_rate_id INT,
        weight_cost DECIMAL(15,2),
        tariff_total DECIMAL(15,2),
        total_cost DECIMAL(15,2),
        algorithm_version VARCHAR(20),
        input_hash VARCHAR(64)
    ){ENGINE}""",

    # v1: the table exists so that payment, payer invoicing and SAP export are
    # additions rather than migrations. Nothing writes to it yet (brief §2).
    # Money received or returned against a finalised costing. Internal audit Β1/Β2,
    # answered 19/11/2026: receipts were handwritten and refunds a note on the costing,
    # so nothing showed what a patient had paid or was still owed. Rows are voided,
    # never deleted, so the trail survives a mistake.
    """CREATE TABLE IF NOT EXISTS taep_payment (
        id INTEGER PRIMARY KEY {AUTO_INCREMENT},
        episode_id INT NOT NULL,
        kind VARCHAR(10) NOT NULL,
        amount DECIMAL(15,2) NOT NULL,
        method VARCHAR(10) NOT NULL,
        receipt_number VARCHAR(60),
        refund_number VARCHAR(40) UNIQUE,
        paid_at DATETIME,
        note VARCHAR(300),
        recorded_by INT,
        recorded_at DATETIME,
        voided_at DATETIME,
        voided_by INT,
        void_reason VARCHAR(300)
    ){ENGINE}""",

    """CREATE TABLE IF NOT EXISTS taep_settlement (
        episode_id INT PRIMARY KEY,
        status VARCHAR(20),
        settled_at DATETIME,
        settled_by INT,
        reference VARCHAR(100)
    ){ENGINE}""",
]

ALTER_STATEMENTS = [
    # Added after the first installation booted. eFinance runs these in a try/except,
    # so re-running on a database that already has the column is a no-op.
    "ALTER TABLE taep_costing_result ADD COLUMN registration_deposit DECIMAL(15,2)",
    "ALTER TABLE taep_service ADD COLUMN description_en VARCHAR(500)",
    # Μονάδα Ελέγχου Εσόδων and Γιώτα, 22/10/2026.
    "ALTER TABLE taep_episode ADD COLUMN deposit_confirmed TINYINT DEFAULT 0",
    "ALTER TABLE taep_episode ADD COLUMN deposit_receipt VARCHAR(60)",
    "ALTER TABLE taep_episode ADD COLUMN declaration_signed TINYINT DEFAULT 0",
    "ALTER TABLE taep_episode ADD COLUMN card_copy_kept TINYINT DEFAULT 0",
    "ALTER TABLE taep_episode ADD COLUMN admitted_to_ward TINYINT DEFAULT 0",
    "ALTER TABLE taep_episode ADD COLUMN details_unavailable TINYINT DEFAULT 0",
    "ALTER TABLE taep_episode ADD COLUMN details_unavailable_reason VARCHAR(300)",
    "ALTER TABLE taep_episode ADD COLUMN revision INT DEFAULT 1",
    "ALTER TABLE taep_episode ADD COLUMN revised_at DATETIME",
    "ALTER TABLE taep_costing_number ADD COLUMN voided_at DATETIME",
    "ALTER TABLE taep_costing_number ADD COLUMN voided_by INT",
    # ICD-10, 26/10/2026.
    "ALTER TABLE taep_episode ADD COLUMN diagnosis_code VARCHAR(10)",
    "ALTER TABLE taep_episode ADD COLUMN diagnosis_text VARCHAR(500)",
]


class SeedError(Exception):
    """A defect in the master data that must stop the boot rather than be worked around."""


def _read_seed(name):
    path = os.path.join(SEED_DIR, name)
    if not os.path.exists(path):
        raise SeedError(f"Seed file missing: {path}")
    with open(path, encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _decimal_or_none(raw):
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return money(Decimal(raw))
    except Exception:
        return None


def load_services(rows):
    """Validate and normalise services.csv.

    Fails hard on a duplicate code.

    The CSV used in Phase 1 was a corrupted extract that split AET092 across two rows
    three weight bands apart; keeping the last row silently would have priced a
    nasogastric tube as thrombolysis. seed/services.csv is now generated from the
    source catalogue by tools/import_catalogue.py and carries no duplicates, but the
    check stays: a bad extract must stop the boot, not reach a patient's bill.
    """
    seen = {}
    duplicates = []
    services = []

    for row in rows:
        code = (row["code"] or "").strip()
        if not code:
            raise SeedError("services.csv contains a row with no code")
        if code in seen:
            duplicates.append((code, seen[code], row["description_el"]))
            continue
        seen[code] = row["description_el"]

        service_type = (row["service_type"] or "").strip().upper()
        if service_type not in (INVESTIGATION, TREATMENT):
            raise SeedError(f"{code}: unknown service_type {service_type!r}")

        category = int(row["category"])
        limit = 3 if service_type == INVESTIGATION else 5
        if not 1 <= category <= limit:
            raise SeedError(
                f"{code}: category {category} out of range for {service_type} (1..{limit})")

        services.append(Service(
            code=code, service_type=service_type, category=category,
            description_el=(row["description_el"] or "").strip(),
            description_en=(row.get("description_en") or "").strip()))

    if duplicates:
        detail = "; ".join(
            f"{code} used for both {first!r} and {second!r}"
            for code, first, second in duplicates)
        raise SeedError(
            f"Duplicate service codes in services.csv — {detail}. "
            f"Μονάδα Ελέγχου Εσόδων must reassign one code before go-live "
            f"(build brief §9.1). Refusing to load.")

    return services


def verify_weight_matrix(rows):
    """Check seed/weight_matrix.csv still agrees with the WEIGHT_MATRIX constant.

    The constant is authoritative — it is the algorithm. This catches a CSV that has
    drifted from it, which would otherwise be invisible until an auditor asked why a
    price changed.
    """
    from_csv = {}
    for row in rows:
        investigation = row["investigation_category"].strip()
        treatment = row["treatment_category"].strip()
        if investigation == "-" or treatment == "-":
            continue  # the triage row; triage is handled in code, not the matrix
        key = (int(investigation.split()[-1]), int(treatment.split()[-1]))
        from_csv[key] = int(row["weight"])

    if from_csv != WEIGHT_MATRIX:
        differences = sorted(
            set(from_csv.items()) ^ set(WEIGHT_MATRIX.items()))
        raise SeedError(
            f"seed/weight_matrix.csv disagrees with the WEIGHT_MATRIX constant "
            f"in taep.py: {differences}. The matrix is ΟΑΥ's and is not ours to "
            f"change on either side — resolve before loading.")
    return True


def parse_tariff_price(code, price_raw):
    """Classify a price_raw cell from extra_charges.csv into a price_type.

    Returns (price_type, base_amount, hourly_amount, load_status). A cell that cannot
    be parsed into a clean type comes back UNPARSED with a zero amount, so that the
    load report can list it for the Μονάδα rather than the loader guessing. Splitting
    multi-tier prices into separate rows is done here and not by hand (brief §4.3).
    """
    raw = (price_raw or "").strip()
    if not raw:
        return "fixed", None, None, "UNPARSED"

    # Folded so that accents in the source text cannot change how a price is read.
    folded = fold_greek(raw)

    # "Χρέωση ανάλογα με το ανατομικό σημείο..." — price comes from the CPT picker.
    if "ανατομικ" in folded:
        return "tariff_lookup", Decimal("0.00"), None, "OK"

    amounts = [Decimal(m.replace(",", ".")) for m in re.findall(r"\d+(?:[.,]\d+)?", raw)]
    lowered = folded

    if "ανα ωρα" in lowered:
        if len(amounts) >= 2:
            return "fixed_plus_hourly", money(amounts[0]), money(amounts[1]), "OK"
        return "fixed_plus_hourly", None, None, "UNPARSED"

    if "αναλωσ" in lowered:
        # ER13 is a single base plus consumables; ER16 is three tiers plus consumables
        # and needs the tiers named before it can be loaded (brief §9.7).
        if len(amounts) == 1:
            return "fixed_plus_consumables", money(amounts[0]), None, "OK"
        return "fixed_plus_consumables", None, None, "UNPARSED_MULTI_TIER"

    if len(amounts) == 1:
        return "fixed", money(amounts[0]), None, "OK"

    if len(amounts) > 1:
        # e.g. ER2 "15€ / 60€ / 70€" — three distinct tariffs sharing one source row.
        return "fixed", None, None, "UNPARSED_MULTI_TIER"

    return "fixed", None, None, "UNPARSED"


def build_load_report():
    """What the seed files load as. Pure apart from reading the CSVs."""
    services = load_services(_read_seed("services.csv"))
    verify_weight_matrix(_read_seed("weight_matrix.csv"))

    categories = _read_seed("financial_categories.csv")
    levels = _read_seed("care_levels.csv")

    unparsed = []
    for row in _read_seed("extra_charges.csv"):
        price_type, base, hourly, status = parse_tariff_price(row["code"], row["price_raw"])
        if status != "OK":
            unparsed.append({"code": row["code"], "price_raw": row["price_raw"],
                             "status": status})

    return {
        "services_loaded": len(services),
        "investigations": sum(1 for s in services if s.service_type == INVESTIGATION),
        "treatments": sum(1 for s in services if s.service_type == TREATMENT),
        "care_levels": len(levels),
        "categories_total": len(categories),
        "categories_valid_for_ae": sum(1 for c in categories if c["valid_for_ae"] == "TRUE"),
        "categories_with_tariff": [c["code_new"] for c in categories
                                   if c["tariff_applies"] == "TRUE"],
        "tariff_rows_needing_coder_choice": unparsed,
        "radiology_rows": len(_read_seed("radiology_tariff.csv")),
    }


# ---------------------------------------------------------------------------
# Schema rendering and the seed loader
# ---------------------------------------------------------------------------

def render_schema(statement, use_mysql):
    """Fill the {AUTO_INCREMENT} / {ENGINE} placeholders exactly as eFinance's core does.

    The SQLite substitution is "AUTOINCREMENT", not an empty string (app.py:519). Both
    produce valid DDL, but dropping the keyword let the tests run a different schema from
    the one production gets — and this installation is SQLite, so production is the
    branch that was going untested. With the keyword, SQLite never reuses the rowid of a
    deleted row.
    """
    if use_mysql:
        return statement.replace("{AUTO_INCREMENT}", "AUTO_INCREMENT").replace(
            "{ENGINE}", " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4")
    return statement.replace("{AUTO_INCREMENT}", "AUTOINCREMENT").replace("{ENGINE}", "")


def _bool(raw):
    return 1 if str(raw).strip().upper() == "TRUE" else 0


def _money_or_none(raw):
    raw = (raw or "").strip()
    return None if raw == "" else str(money(Decimal(raw)))


def _insert_many(db, table, columns, rows, chunk=200):
    """Insert rows in batches.

    eFinance's db_execute opens a connection per call, which is right for gunicorn but
    means a row-at-a-time seed costs one connection per row — 550 of them for this
    master data, and minutes of wall clock on SQLite where every commit fsyncs. One
    multi-row INSERT per chunk keeps the same contract and the same SQL dialect on both
    MySQL and SQLite.
    """
    if not rows:
        return
    placeholders = "(" + ",".join(["%s"] * len(columns)) + ")"
    prefix = f"INSERT INTO {table} ({', '.join(columns)}) VALUES "
    for start in range(0, len(rows), chunk):
        batch = rows[start:start + chunk]
        sql = prefix + ",".join([placeholders] * len(batch))
        params = tuple(value for row in batch for value in row)
        db(sql, params)


def seed(ctx):
    """Load the master data. Idempotent: each table is filled only if empty.

    Runs at boot under eFinance's init_db lock, per the module contract.
    """
    db = ctx["db_execute"]
    empty = lambda sql: not (db(sql, fetch=True) or [])

    if empty("SELECT id FROM taep_financial_category LIMIT 1"):
        _insert_many(db, "taep_financial_category",
                     ["code_new", "name_el", "code_old_ei", "code_old_taep", "note_el",
                      "valid_for_ae", "tariff_applies", "requires_payer", "payer_el",
                      "fee_status", "active"],
                     [(r["code_new"], r["name_el"], r["code_old_ei"] or None,
                       r["code_old_taep"] or None, r["note_el"] or None,
                       _bool(r["valid_for_ae"]), _bool(r["tariff_applies"]),
                       _bool(r["requires_payer"]), r["payer_el"] or None,
                       r["fee_status"], 1)
                      for r in _read_seed("financial_categories.csv")])

    if empty("SELECT code FROM taep_service LIMIT 1"):
        _insert_many(db, "taep_service",
                     ["code", "service_type", "category", "category_code",
                      "description_el", "description_en", "active"],
                     [(s.code, s.service_type, s.category, f"AECAT{s.category}",
                       s.description_el, s.description_en, 1)
                      for s in load_services(_read_seed("services.csv"))])

    # The ICD-10 catalogue is the one seed file NOT kept in this repository. It is the
    # Μονάδα's Greek translation of 10.560 diagnoses, and the repository is public, so
    # the file is delivered to the server by hand — docs/deployment-runbook.md §1c.
    #
    # Absent, the table stays empty and the readiness check reports it as a blocker,
    # which is correct and loud: a diagnosis is required to finalise, so an empty
    # catalogue means no costing can be completed. Everything else still loads, so one
    # missing file does not stop eFinance from booting.
    if os.path.exists(os.path.join(SEED_DIR, "icd10.csv")) \
            and empty("SELECT code FROM taep_diagnosis LIMIT 1"):
        _insert_many(db, "taep_diagnosis",
                     ["code", "description_el", "description_en", "search_text",
                      "active"],
                     [(row["code"], row["description_el"], row["description_en"],
                       fold_greek(" ".join((row["code"], row["description_el"],
                                            row["description_en"] or ""))), 1)
                      for row in _read_seed("icd10.csv")])

    if empty("SELECT id FROM taep_weight_matrix LIMIT 1"):
        verify_weight_matrix(_read_seed("weight_matrix.csv"))
        _insert_many(db, "taep_weight_matrix",
                     ["investigation_category", "treatment_category", "weight",
                      "band_label_en", "band_label_el"],
                     [(investigation, treatment, weight,
                       BAND_LABELS_EN[weight], BAND_LABELS_EL[weight])
                      for (investigation, treatment), weight
                      in sorted(WEIGHT_MATRIX.items())])

    if empty("SELECT id FROM taep_unit LIMIT 1"):
        _insert_many(db, "taep_unit",
                     ["unit_code", "name_el", "taep_number", "host_entity_code",
                      "host_valid_from", "host_valid_to", "note_el", "active"],
                     [(r["unit_code"], r["name_el"], r["taep_number"],
                       r["host_entity_code"], r["host_valid_from"] or None,
                       r["host_valid_to"] or None, r["note_el"] or None, 1)
                      for r in _read_seed("taep_units.csv")])

    if empty("SELECT id FROM taep_country LIMIT 1"):
        _insert_many(db, "taep_country",
                     ["code", "name_el", "name_en", "sort_order", "active"],
                     [(r["code"], r["name_el"], r["name_en"], int(r["sort_order"]), 1)
                      for r in _read_seed("countries.csv")])

    if empty("SELECT id FROM taep_tariff LIMIT 1"):
        _insert_many(db, "taep_tariff",
                     ["tariff_scope", "code", "description_el", "group_el",
                      "tier_label_el", "price_type", "base_amount", "hourly_amount",
                      "price_raw", "load_status", "active"],
                     [("GENERAL", r["code"], r["description_el"], r["group_el"],
                       r["tier_label_el"] or None, r["price_type"],
                       _money_or_none(r["base_amount"]),
                       _money_or_none(r["hourly_amount"]), r["price_raw"],
                       r["load_status"], 1)
                      for r in _read_seed("tariff.csv")])

    if empty("SELECT id FROM taep_radiology_tariff LIMIT 1"):
        _insert_many(db, "taep_radiology_tariff",
                     ["cpt_code", "group_en", "description_en", "description_el",
                      "price_eur", "active"],
                     [(r["cpt_code"], r["group_en"] or None, r["description_en"],
                       r["description_el"], _money_or_none(r["price_eur"]), 1)
                      for r in _read_seed("radiology_tariff.csv")])

    # The weight scale, triage amount and registration fees as effective-dated rate
    # rows, opened from the Μονάδα's rulings. No valid_to, so these are in force.
    if empty("SELECT id FROM taep_rate LIMIT 1"):
        source = "Μονάδα Ελέγχου Εσόδων 22/09–05/10/2026"
        def rate_row(category_id, rate_type, weight, amount):
            return (category_id, rate_type, weight, amount, RATES_IN_FORCE_FROM, source,
                    rate_series_key(rate_type, category_id, None, weight))

        rates = [rate_row(None, "WEIGHT_AMOUNT", weight, str(amount))
                 for weight, amount in sorted(WEIGHT_PRICE_SCALE.items())]
        rates.append(rate_row(None, "TRIAGE_AMOUNT", None, str(TRIAGE_PRICE)))

        ids = {r["code_new"]: r["id"] for r in db(
            "SELECT id, code_new FROM taep_financial_category", fetch=True)}
        for row in _read_seed("financial_categories.csv"):
            category_id = ids.get(row["code_new"])
            if category_id is None:
                continue
            rates.append(rate_row(category_id, "REGISTRATION_FEE", None,
                                  row["registration_fee_eur"]))
            if row["registration_deposit_eur"]:
                rates.append(rate_row(category_id, "REGISTRATION_DEPOSIT", None,
                                      row["registration_deposit_eur"]))
        _insert_many(db, "taep_rate",
                     ["financial_category_id", "rate_type", "weight", "amount",
                      "valid_from", "source_document", "series_key"], rates)


# ---------------------------------------------------------------------------
# Costing numbers: gapless, per unit, never reused
# ---------------------------------------------------------------------------

NUMBER_ALLOCATION_ATTEMPTS = 8


def allocate_costing_number(ctx, unit_code, now=None, user_id=None, episode_id=None):
    """Allocate the next costing number for a ΤΑΕΠ unit. Gapless, unique, never reused.

    The constraint is eFinance's DB layer: db_execute opens a connection and commits per
    call, so a transaction cannot span two calls. Anything of the form "read the last
    number, then write the next one" therefore races between the read and the write.

    Two attempts at this failed before the current one, and both are worth recording:

      * A counter incremented and read back with a second SELECT issued duplicate
        numbers — four threads, forty allocations, twenty-four distinct numbers.
      * Deriving the next number with a SELECT MAX and claiming it with an INSERT
        guarded by a UNIQUE key was correct but not durable: every loser of a race
        re-read the same MAX and collided again, and at eight threads a thread could
        lose its whole retry budget. Making losers walk upward instead helped but still
        gave up at sixteen threads, and a loser cannot simply jump ahead because
        skipping a number would leave a gap.

    So the read and the write are now ONE statement. MAX is evaluated inside the INSERT,
    under the write lock, so there is no window between deciding the number and taking
    it. The retry loop remains only for the rare engine that lets two such statements
    collide on the UNIQUE key.

    Returns (costing_number, sequence). A cancelled costing keeps its number; the ledger
    row stays and nothing is ever reissued.
    """
    db = ctx["db_execute"]
    unit = db("SELECT taep_number FROM taep_unit WHERE unit_code=%s AND active=1",
              (unit_code,), fetch=True)
    if not unit:
        raise CostingError("UNKNOWN_UNIT", f"Άγνωστη μονάδα ΤΑΕΠ «{unit_code}».")

    taep_number = unit[0]["taep_number"]
    stamp = now or dt.datetime.now()

    for _ in range(NUMBER_ALLOCATION_ATTEMPTS):
        try:
            row_id = db(
                """INSERT INTO taep_costing_number
                   (unit_code, sequence_number, allocated_at, allocated_by, episode_id)
                   SELECT %s, COALESCE(MAX(sequence_number), 0) + 1, %s, %s, %s
                   FROM taep_costing_number WHERE unit_code = %s""",
                (unit_code, stamp, user_id, episode_id, unit_code), lastrowid=True)
        except Exception as exc:
            if _is_duplicate_key(exc):
                continue
            raise

        # Reading back by our own row id is safe: no other session can have it.
        rows = db("SELECT sequence_number FROM taep_costing_number WHERE id=%s",
                  (row_id,), fetch=True)
        sequence = int(rows[0]["sequence_number"])
        costing_number = format_costing_number(taep_number, sequence)
        db("UPDATE taep_costing_number SET costing_number=%s WHERE id=%s",
           (costing_number, row_id))
        return costing_number, sequence

    raise CostingError(
        "NUMBER_ALLOCATION_FAILED",
        f"Δεν ήταν δυνατή η απόδοση αριθμού κοστολόγησης για τη μονάδα "
        f"{unit_code} μετά από {NUMBER_ALLOCATION_ATTEMPTS} προσπάθειες. "
        f"Δοκιμάστε ξανά.",
    )


def _is_duplicate_key(exc):
    """True for a unique-constraint violation on MySQL or SQLite.

    Matched on the message because the module must not import either driver — it runs
    against whichever eFinance is configured for.
    """
    text = str(exc).lower()
    return ("unique constraint failed" in text          # SQLite
            or "duplicate entry" in text                # MySQL
            or getattr(exc, "errno", None) == 1062)     # MySQL ER_DUP_ENTRY


def last_allocated_sequence(ctx, unit_code):
    """The highest sequence issued for a unit, or 0. Reporting only, never allocation."""
    rows = ctx["db_execute"](
        """SELECT COALESCE(MAX(sequence_number), 0) AS last
           FROM taep_costing_number WHERE unit_code = %s""", (unit_code,), fetch=True)
    return int(rows[0]["last"])


# ---------------------------------------------------------------------------
# Queries — the read side the routes sit on
# ---------------------------------------------------------------------------

# Ticks a costing cannot be finalised without, by financial category. Internal audit,
# answered by Παναγιώτα Έλληνα and approved 19/11/2026:
#
#   Δ1  the self-paying patient signs the «Δήλωση για την καταβολή των εξόδων
#       νοσηλείας» — «πρέπει υποχρεωτικά να συμπληρώνεται από τον επί πληρωμή ασθενή».
#   Α4  a «Δικαιούχος Α» category cannot be chosen by mistake, because the clerk must
#       keep a copy of the card. The tick makes that copy a recorded fact.
#
# Required to finalise, not to save: the clerk may enter the episode before the paper
# is in hand.
DECLARATION_CATEGORIES = frozenset({"600"})

# The approved «Δήλωση για καταβολή των εξόδων νοσηλείας» in each language, as issued by
# Ιατρικό Αρχείο on 10/06/2025, printed unchanged. Received 19/11/2026. Served as the
# official PDFs rather than retyped: a legal form is not ours to reword. To add a
# language, put the PDF in seed/declarations/ and a line here.
DECLARATION_LANGUAGES = (
    ("el", "Ελληνικά", "ΔΚΔ-ΕΝ-009"),
    # 01/12/2026: the line left in Greek («Όνομα συνοδού») now reads «Escort’s Name».
    ("en", "English", "ΔΚΔ-ΕΝ-010"),
    ("ru", "Русский", "ΔΚΔ-ΕΝ-045"),
    ("fr", "Français", "ΔΚΔ-ΕΝ-047"),
    # 01/12/2026: a DRAFT translation from the English form, not yet checked by a
    # qualified translator or issued by Ιατρικό Αρχείο. The form says so in red at the
    # top, and «ΣΧΕΔΙΟ» in the name marks it on every button and picker. Replace the
    # PDF and drop the word once the issued version arrives.
    ("ar", "العربية — ΣΧΕΔΙΟ", "σχέδιο"),
)
DECLARATION_DIR = os.path.join(SEED_DIR, "declarations")

# Where each blank sits on each official form, measured from the PDFs on 24/11/2026:
# x, baseline y (points from the bottom) and the width of the dotted line. Παναγιώτα
# Έλληνα asked that the patient only sign. If Ιατρικό Αρχείο reissues a form, these
# must be measured again — test_the_declaration_is_filled_in_on_the_lines checks that
# every blank still lies on a dotted line.
DECLARATION_FIELDS = {
    "el": {"episode": (442.7, 673.0, 72.2), "signer": (231.2, 647.8, 292.0),
           "signer_id": (149.2, 633.3, 132.0), "hospital": (220.4, 589.6, 198.1),
           "hospital2": (131.6, 560.4, 141.2), "name": (150.9, 301.5, 351.9),
           "address": (129.5, 280.9, 371.9), "phone": (169.8, 260.2, 80.1),
           "day": (139.6, 177.5, 44.0), "month": (186.7, 177.5, 38.0),
           "year": (228.8, 177.5, 40.0)},
    "en": {"episode": (429.8, 664.4, 78.5), "signer": (178.0, 638.1, 318.6),
           "signer_id": (137.4, 623.2, 144.0), "hospital": (72.0, 563.6, 216.0),
           "hospital2": (72.0, 533.8, 154.0), "name": (152.8, 303.6, 355.2),
           "address": (118.6, 282.9, 389.3), "phone": (151.6, 262.3, 80.1),
           "day": (104.5, 179.7, 44.0), "month": (151.5, 179.7, 38.0),
           "year": (193.7, 179.7, 40.0)},
    "ru": {"episode": (395.1, 665.7, 72.1), "signer": (230.7, 652.5, 273.2),
           "signer_id": (336.0, 637.9, 132.0), "hospital": (72.0, 579.7, 198.1),
           "hospital2": (382.4, 565.1, 141.1), "name": (150.6, 264.1, 355.1),
           "address": (109.7, 243.4, 395.5), "phone": (194.0, 222.8, 80.1),
           "day": (106.0, 140.2, 44.0), "month": (153.1, 140.2, 38.0),
           "year": (195.2, 140.2, 40.0)},
    "fr": {"episode": (392.2, 665.7, 72.0), "signer": (156.8, 640.5, 292.0),
           "signer_id": (252.9, 627.9, 132.1), "hospital": (72.0, 577.2, 198.1),
           "hospital2": (72.0, 551.9, 141.2), "name": (152.8, 274.0, 355.1),
           "address": (118.6, 253.4, 395.4), "phone": (171.7, 232.7, 80.1),
           "day": (104.5, 150.2, 44.0), "month": (151.5, 150.2, 38.0),
           "year": (193.7, 150.2, 40.0)},
    # Right-to-left: each blank was matched to its run on the rendered page. The date
    # is written left to right as dd/mm/yyyy, the way Western digits read in Arabic.
    "ar": {"episode": (113.3, 641.7, 80.0), "signer": (280.9, 611.6, 198.0),
           "signer_id": (439.5, 593.6, 99.0), "hospital": (223.1, 557.6, 132.0),
           "hospital2": (227.7, 539.6, 135.0), "name": (135.8, 320.0, 352.0),
           "address": (131.8, 299.0, 374.0), "phone": (375.6, 278.0, 99.0),
           "day": (382.7, 194.0, 36.0), "month": (424.9, 194.0, 36.0),
           "year": (464.0, 194.0, 44.0)},
}


RTL_DECLARATIONS = frozenset({"ar"})


def declaration_values(ctx, episode, today=None):
    """What goes on each blank of the declaration for this episode."""
    unit = ctx["db_execute"]("SELECT name_el FROM taep_unit WHERE unit_code=%s",
                             (episode["taep_unit_code"],), fetch=True)
    hospital = (unit[0]["name_el"] if unit else episode["entity_code"]).split(" — ")[0]
    name = " ".join(part for part in (episode["first_name"], episode["last_name"])
                    if part).strip()
    return {
        "episode": episode["episode_number"] or "",
        # The patient signs for themselves. When they cannot (unconscious, a minor),
        # whoever signs writes their own name and ID by hand.
        "signer": "" if _as_int(episode["details_unavailable"]) else name,
        "signer_id": "" if _as_int(episode["details_unavailable"])
                     else (episode["id_number"] or ""),
        "hospital": hospital, "hospital2": hospital,
        "name": name, "address": episode["address"] or "",
        "phone": episode["phone"] or "",
        # Day, month and year each on their own segment of «…/…/…».
        "day": (today or dt.date.today()).strftime("%d"),
        "month": (today or dt.date.today()).strftime("%m"),
        "year": (today or dt.date.today()).strftime("%Y"),
    }


def render_declaration_pdf(ctx, lang, episode):
    """The official declaration with the patient's details printed on its blanks.

    The form itself is not touched: the details are drawn on a transparent page and laid
    over it. Returns the blank form when pypdf is not installed, so printing never
    fails; the caller can tell by comparing with the blank file.
    """
    from io import BytesIO
    path = os.path.join(DECLARATION_DIR, lang + ".pdf")
    with open(path, "rb") as handle:
        blank = handle.read()
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        return blank
    from reportlab.pdfgen import canvas as pdfcanvas

    reader = PdfReader(BytesIO(blank))
    page = reader.pages[0]
    width, height = float(page.mediabox.width), float(page.mediabox.height)
    font, _ = _register_greek_font()
    layer = BytesIO()
    pdf = pdfcanvas.Canvas(layer, pagesize=(width, height), invariant=1)
    pdf.setFillColorRGB(0.05, 0.15, 0.45)
    for field, value in declaration_values(ctx, episode).items():
        if not value or field not in DECLARATION_FIELDS[lang]:
            continue
        x, y, room = DECLARATION_FIELDS[lang][field]
        if lang in RTL_DECLARATIONS and field not in ("day", "month", "year"):
            # Right-to-left: the label is on the right, so the value sits next to it.
            size = 10.0
            while pdf.stringWidth(value, font, size) > room - 4 and size > 6.0:
                size -= 0.5
            pdf.setFont(font, size)
            pdf.drawRightString(x + room - 2, y, value)
        else:
            draw_fitted(pdf, x + 2, y, value, room - 4, font, size=10, floor=6.0)
    pdf.showPage()
    pdf.save()
    # Attach to the writer first, then merge: the order every pypdf version accepts.
    writer = PdfWriter()
    writer.add_page(page)
    writer.pages[0].merge_page(PdfReader(BytesIO(layer.getvalue())).pages[0])
    out = BytesIO()
    writer.write(out)
    return out.getvalue()

# 603–607 are every «ΔΙΚΑΙΟΥΧΟΣ Α» variant valid at the ΤΑΕΠ. Παναγιώτα Έλληνα,
# 24/11/2026, added the categories that rest on a card or a certificate: Ευρωκάρτα
# (602), Καλυπτική βεβαίωση ΥΥ (622), ΕΛΔΥΚ (623), Αιτητές ασύλου (624), Ουκρανοί
# πρόσφυγες (625), ΚεΠΥ Πουρνάρα (628), Βρετανικές Βάσεις (640), Αστυνομική βεβαίωση
# / διατάγματα (641).
CARD_COPY_CATEGORIES = frozenset({"602", "603", "604", "605", "606", "607", "622",
                                  "623", "624", "625", "628", "640", "641"})


def list_ae_categories(ctx):
    """The 23 ΤΑΕΠ-valid categories, for the picker. The other 15 are never offered.

    `prepayment` is the amount taken at registration for this category — the €100
    deposit on 600, or the €10 registration fee on 603, 605 and 608. The entry screen
    uses it to show the confirmation box only where there is something to confirm
    (Παναγιώτα Έλληνα, 23/10/2026: "Το πεδίο της προκαταβολής φαίνεται και σε άλλες
    κατηγορίες εκτός από τον επί πληρωμή — δεν το θέλουμε.")
    """
    rows = ctx["db_execute"](
        """SELECT c.id, c.code_new, c.name_el, c.tariff_applies, c.requires_payer,
                  c.payer_el,
                  (SELECT SUM(r.amount) FROM taep_rate r
                    WHERE r.financial_category_id = c.id
                      AND r.rate_type IN ('REGISTRATION_DEPOSIT', 'REGISTRATION_FEE')
                      AND r.valid_to IS NULL AND r.amount > 0) AS prepayment
           FROM taep_financial_category c
           WHERE c.valid_for_ae = 1 AND c.active = 1
           ORDER BY c.code_new""", fetch=True) or []
    rows = [dict(row) for row in rows]
    for row in rows:
        row["needs_declaration"] = row["code_new"] in DECLARATION_CATEGORIES
        row["needs_card_copy"] = row["code_new"] in CARD_COPY_CATEGORIES
    return rows


def get_category(ctx, category_id):
    rows = ctx["db_execute"](
        "SELECT * FROM taep_financial_category WHERE id=%s", (category_id,), fetch=True)
    return rows[0] if rows else None


DIAGNOSIS_PAGE = 50


def all_diagnoses(ctx):
    """The whole catalogue, by code, for the dropdown list.

    Παναγιώτα Έλληνα, 02/11/2026: the search belongs in its own field and the list in
    its own dropdown, not combined in one widget. A plain <select> cannot fetch more as
    it is scrolled, so it is filled once — 10.560 codes as [code, Greek, English]
    triples is about 600 KB, which is nothing on the hospital network and is fetched
    when the clerk first opens the list rather than on every page load.
    """
    return ctx["db_execute"](
        """SELECT code, description_el, description_en
           FROM taep_diagnosis WHERE active = 1 ORDER BY code""", fetch=True) or []


def list_diagnoses(ctx, page=1, per_page=DIAGNOSIS_PAGE):
    """The catalogue in Greek alphabetical order, one page at a time.

    Παναγιώτα Έλληνα, 02/11/2026: the box should offer a list to scroll as well as a
    search, because a clerk who does not know the term has nothing to type. 10.560 codes
    cannot go in the page, so the list is paged and the box fetches the next page as it
    is scrolled.

    Ordered by code: A00, A01, … B00, … Z99, which is how ICD-10 is published and how
    the Μονάδα asked for it (02/11/2026 — "alphabetically, A B C"). Related diagnoses
    sit together, which ordering on the Greek description would scatter.

    Returns (rows, more). One row past the page is fetched to answer `more` without a
    second COUNT over the whole table.
    """
    page = max(1, _as_int(page) or 1)
    rows = ctx["db_execute"](
        """SELECT code, description_el, description_en
           FROM taep_diagnosis
           WHERE active = 1
           ORDER BY code
           LIMIT %s OFFSET %s""",
        (per_page + 1, (page - 1) * per_page), fetch=True) or []
    return rows[:per_page], len(rows) > per_page


def search_diagnoses(ctx, term, limit=30):
    """ICD-10 by code or by text, in Greek or English, accents optional.

    The whole catalogue is 10.560 rows, far too many to render into a page, so this
    answers a request per keystroke. It matches against the folded column built at seed
    time; folding all 10.560 rows here instead measured 250 ms, which a clerk would feel.

    Ranked, because sorting 51 matches for "pneumonia" by code puts A40.3 first and
    buries J18.9 — the one a clerk typing that word almost always wants — past the
    thirty the box shows. In order: the exact code, then codes beginning with the term,
    then descriptions beginning with it in either language, then the rest.
    """
    needle = fold_greek(term)
    if not needle:
        return []
    rows = ctx["db_execute"](
        """SELECT code, description_el, description_en
           FROM taep_diagnosis
           WHERE active = 1 AND search_text LIKE %s
           ORDER BY code""", ("%" + needle + "%",), fetch=True) or []

    def rank(row):
        folded = fold_greek(row["code"])
        if folded == needle:
            return 0
        if folded.startswith(needle):
            return 1
        if (fold_greek(row["description_el"]).startswith(needle)
                or fold_greek(row["description_en"] or "").startswith(needle)):
            return 2
        return 3

    ordered = sorted(rows, key=lambda row: (rank(row), row["code"]))
    return ordered if limit is None else ordered[:limit]


def search_diagnoses_page(ctx, term, page=1, per_page=DIAGNOSIS_PAGE):
    """A page of the ranked search, so the box can be scrolled past the first page.

    Ranking is over every match, then the page is cut from the result — the clerk must
    not get J18.9 on page four because the first page was chosen before ranking. The
    cost is the same per request as the unpaged search it replaces.
    """
    page = max(1, _as_int(page) or 1)
    ranked = search_diagnoses(ctx, term, limit=None)
    start = (page - 1) * per_page
    return ranked[start:start + per_page], len(ranked) > start + per_page


def get_diagnosis(ctx, code):
    rows = ctx["db_execute"](
        "SELECT code, description_el, description_en FROM taep_diagnosis "
        "WHERE code = %s AND active = 1", ((code or "").strip(),), fetch=True)
    return rows[0] if rows else None


def search_services(ctx, term, limit=25):
    """Accent- and case-insensitive search over code and description.

    MySQL has no unaccent, so the folding happens in Python over the service list. 125
    rows is small enough that this is cheaper than a stored normalised column and a
    migration — revisit only if the catalogue grows by an order of magnitude.
    """
    rows = ctx["db_execute"](
        """SELECT code, service_type, category, description_el, description_en
           FROM taep_service WHERE active = 1 ORDER BY code""", fetch=True) or []
    needle = fold_greek(term)
    if not needle:
        return rows[:limit]

    def matches(row):
        return (needle in fold_greek(row["code"])
                or needle in fold_greek(row["description_el"])
                # The catalogue arrived from ΟΑΥ in English and every row still carries
                # it. UAT 21/10: codes are English, descriptions were Greek only, so a
                # clerk who knew the English term could not find the row.
                or needle in fold_greek(row["description_en"] or ""))

    hits = [r for r in rows if matches(r)]
    # Code matches first: a clerk typing AET043 wants that row at the top.
    hits.sort(key=lambda r: (0 if needle in fold_greek(r["code"]) else 1, r["code"]))
    return hits[:limit]


def list_services(ctx):
    """The whole catalogue, for the pickers. Treatments and investigations separately.

    UAT 21/10 asked for browsable lists rather than search alone: the desk staff are
    secretarial and should not need to know a term before they can look for it.
    """
    rows = ctx["db_execute"](
        """SELECT code, service_type, category, description_el, description_en
           FROM taep_service WHERE active = 1
           ORDER BY category, description_el""", fetch=True) or []
    return {
        TREATMENT: [r for r in rows if r["service_type"] == TREATMENT],
        INVESTIGATION: [r for r in rows if r["service_type"] == INVESTIGATION],
    }


def get_services(ctx, codes):
    """Service rows for the given codes, as engine Service objects."""
    if not codes:
        return []
    placeholders = ",".join(["%s"] * len(codes))
    rows = ctx["db_execute"](
        f"""SELECT code, service_type, category, description_el
            FROM taep_service WHERE code IN ({placeholders})""",
        tuple(codes), fetch=True) or []
    return [Service(r["code"], r["service_type"], int(r["category"]),
                    r["description_el"]) for r in rows]


def rates_in_force(ctx, category_id, on_date, entity_code=None):
    """Build a Rates from the rate rows in force on `on_date`.

    Uses pick_rate per rate type so the examination date, not today, decides — the
    whole point of §6. Returns None for anything with no row in force rather than
    defaulting.
    """
    rows = ctx["db_execute"](
        """SELECT id, rate_type, weight, amount, valid_from, valid_to, entity_code
           FROM taep_rate
           WHERE financial_category_id IS NULL OR financial_category_id = %s""",
        (category_id,), fetch=True) or []

    def of_type(rate_type, weight=None):
        return [r for r in rows if r["rate_type"] == rate_type
                and (weight is None or _as_int(r["weight"]) == weight)]

    weight_amounts, weight_rate_id = {}, None
    for weight in sorted(WEIGHT_PRICE_SCALE):
        chosen = pick_rate(_dated(of_type("WEIGHT_AMOUNT", weight)), on_date, entity_code)
        if chosen:
            weight_amounts[weight] = money_from_db(chosen["amount"])
            weight_rate_id = chosen["id"]

    triage = pick_rate(_dated(of_type("TRIAGE_AMOUNT")), on_date, entity_code)
    fee = pick_rate(_dated(of_type("REGISTRATION_FEE")), on_date, entity_code)
    deposit = pick_rate(_dated(of_type("REGISTRATION_DEPOSIT")), on_date, entity_code)

    category = get_category(ctx, category_id)
    return Rates(
        weight_amounts=weight_amounts,
        triage_amount=money_from_db(triage["amount"]) if triage else None,
        registration_fee=money_from_db(fee["amount"]) if fee else None,
        tariff_applies=bool(category and _as_int(category["tariff_applies"])),
        weight_rate_id=weight_rate_id,
        registration_fee_rate_id=fee["id"] if fee else None,
        registration_deposit=money_from_db(deposit["amount"]) if deposit else None,
    )


def _as_int(value):
    return None if value is None else int(value)


def _dated(rows):
    """Normalise valid_from/valid_to to dates for pick_rate."""
    out = []
    for row in rows:
        row = dict(row)
        row["valid_from"] = _as_date(row.get("valid_from"))
        row["valid_to"] = _as_date(row.get("valid_to"))
        out.append(row)
    return out


def _as_date(value):
    if value is None or isinstance(value, dt.date) and not isinstance(value, dt.datetime):
        return value
    if isinstance(value, dt.datetime):
        return value.date()
    return dt.date.fromisoformat(str(value)[:10])


def list_countries(ctx):
    """Countries for the identification-document field. Cyprus first, then Greek A-Z."""
    return ctx["db_execute"](
        "SELECT code, name_el, name_en FROM taep_country WHERE active = 1 "
        "ORDER BY sort_order", fetch=True) or []


def unit_for_entity(ctx, entity_code, on_date=None):
    """The ΤΑΕΠ units hosted by an entity on a date.

    More than one is normal: Γενικό Νοσοκομείο Λευκωσίας hosts the adult and the
    paediatric unit, so the clerk picks. The host is effective-dated because the
    paediatric unit moves to Μακάριος ΙΙΙ.
    """
    on_date = on_date or dt.date.today()
    rows = ctx["db_execute"](
        """SELECT unit_code, name_el, taep_number, host_valid_from, host_valid_to
           FROM taep_unit WHERE host_entity_code = %s AND active = 1
           ORDER BY unit_code""", (entity_code,), fetch=True) or []
    live = []
    for row in rows:
        valid_from, valid_to = _as_date(row["host_valid_from"]), _as_date(row["host_valid_to"])
        if valid_from and on_date < valid_from:
            continue
        if valid_to and on_date > valid_to:
            continue
        live.append(row)
    return live


def accessible_units(ctx, on_date=None):
    """Every live ΤΑΕΠ unit the signed-in user may record against, with its hospital.

    Until 23/10/2026 the entry screen offered the units of ONE hospital — the single
    code in `ctx["user_entity"]()` — and keyed the new episode to it. That was right
    while every non-central user had exactly one hospital.

    `yiota` moved from `tester` to `cc_manager` on 23/10. `tester` is a central role, so
    her ten entity assignments had been dead configuration; `cc_manager` is not, so they
    now apply. Her list showed Λευκωσία, she could open any of the ten by number, and a
    new episode was keyed to Λευκωσία whichever hospital she was sitting in. The costing
    number is gapless and never reissued, so an episode recorded against the wrong
    hospital is not something anyone can quietly correct afterwards.

    The set comes from the units themselves rather than a new ctx key, filtered by the
    host's own `can_access_entity`:

      * only hospitals that actually run a ΤΑΕΠ unit can host an episode, so the unit
        table is the right universe — there is no sense in offering Κεντρικά Γραφεία;
      * it needs nothing new from eFinance, so it works today rather than after they
        ship something;
      * a clerk with one hospital sees exactly what they saw before.

    The hospital is not a second field on the screen. The clerk picks the unit, and the
    entity follows from it — two fields could disagree, one cannot.
    """
    on_date = on_date or dt.date.today()
    rows = ctx["db_execute"](
        """SELECT u.unit_code, u.name_el, u.taep_number, u.host_entity_code,
                  u.host_valid_from, u.host_valid_to
           FROM taep_unit u WHERE u.active = 1
           ORDER BY u.host_entity_code, u.unit_code""", fetch=True) or []

    can_access = ctx["can_access_entity"]
    live = []
    for row in rows:
        valid_from = _as_date(row["host_valid_from"])
        valid_to = _as_date(row["host_valid_to"])
        if valid_from and on_date < valid_from:
            continue
        if valid_to and on_date > valid_to:
            continue
        if not can_access(row["host_entity_code"]):
            continue
        live.append(row)
    return live


def accessible_entities(ctx, on_date=None):
    """The hospital codes behind accessible_units(), in order, without repeats."""
    return list(dict.fromkeys(unit["host_entity_code"]
                              for unit in accessible_units(ctx, on_date)))


def find_prior_episodes(ctx, id_type, id_number, entity_code=None):
    """Prior episodes for the same identification (screen 1).

    Deliberately NOT scoped to one hospital: a patient who attended Limassol last month
    and Nicosia today is the same patient, and an unpaid prior episode elsewhere is
    exactly what the clerk needs to see. Only non-clinical fields are returned.
    """
    if not (id_number or "").strip():
        return []
    return ctx["db_execute"](
        """SELECT e.id, e.costing_number, e.entity_code, e.examination_at, e.status,
                  e.first_name, e.last_name, e.date_of_birth, e.gender, e.phone,
                  e.address, e.id_type, e.id_number, e.id_country, e.id_expiry,
                  e.next_of_kin_type, e.next_of_kin_details,
                  c.code_new AS category_code, c.name_el AS category_name,
                  r.total_cost
           FROM taep_episode e
           LEFT JOIN taep_financial_category c ON e.financial_category_id = c.id
           LEFT JOIN taep_costing_result r ON r.episode_id = e.id
           WHERE e.id_type = %s AND e.id_number = %s AND e.status <> 'CANCELLED'
           ORDER BY e.examination_at DESC""",
        (id_type, id_number.strip()), fetch=True) or []


def unpaid_self_pay_episodes(prior):
    """Of the prior episodes, the finalised self-pay ones with nothing settled.

    v1 has no settlement data, so "unpaid" means finalised under ΕΠΙ ΠΛΗΡΩΜΗ with no
    settlement row. That is the honest definition until v2 records payment, and the
    warning says so rather than implying a confirmed debt.
    """
    return [p for p in prior
            if p.get("category_code") == "600" and p.get("status") == "FINALISED"]


# ---------------------------------------------------------------------------
# Episode persistence
# ---------------------------------------------------------------------------

EPISODE_FIELDS = (
    "episode_number", "first_name", "last_name", "date_of_birth", "gender", "phone",
    "address", "id_type", "id_number", "id_country", "id_expiry", "next_of_kin_type",
    "next_of_kin_details", "comments", "admission_at", "examination_at", "discharge_at",
    # Whether the €100 προκαταβολή was actually taken, and the receipt it was taken on.
    # Per-episode, not per-category: the category says what is due, this says what
    # happened (Γιώτα 22/10/2026).
    "deposit_confirmed", "deposit_receipt",
    "diagnosis_code", "diagnosis_text",
    "declaration_signed", "card_copy_kept", "admitted_to_ward",
    "details_unavailable", "details_unavailable_reason",
)

EDITABLE_STATUSES = ("DRAFT", "CALCULATED")


# The fields a costing cannot be saved without. Παναγιώτα Έλληνα, 19/11/2026, answering
# the internal audit (finding Δ1, πρόνοια 4.2.3(α)): these were already mandatory in the
# old ΤΑΕΠ software, and phone and address had been too, until clerks learnt to type «.»
# to get past them. So a value is checked for content, not just for being there.
REQUIRED_EPISODE_FIELDS = (
    ("id_number", "Αριθμός ταυτοποίησης"),
    ("id_country", "Χώρα έκδοσης"),
    ("last_name", "Επώνυμο"),
    ("first_name", "Όνομα"),
    ("date_of_birth", "Ημερομηνία γέννησης"),
    ("phone", "Τηλέφωνο"),
    ("address", "Διεύθυνση"),
    ("episode_number", "Αριθμός επεισοδίου"),
    ("admission_at", "Εισαγωγή ασθενούς"),
    ("examination_at", "Εξέταση"),
    ("discharge_at", "Εξιτήριο"),
    ("financial_category_id", "Οικονομική κατηγορία"),
)

# Typed only to get past a mandatory field. Compared after stripping and lower-casing.
_PLACEHOLDERS = {"na", "n/a", "none", "nil", "null", "xx", "xxx", "χχ", "χχχ",
                 "000", "0000", "00000", "κανένα", "δεν έχει", "-", "--", "..."}


def _is_placeholder(value):
    """True for «.», «-», «x», «000» and the like: a value with no content."""
    if value is None:
        return True
    if not isinstance(value, str):
        return False                       # a parsed date or an id is real content
    text = value.strip()
    if not text:
        return True
    if not any(ch.isalnum() for ch in text):
        return True                        # «.», «-», «/», «..»
    if len(text) == 1:
        return True                        # «x», «0», «α»
    return text.lower() in _PLACEHOLDERS


# The personal details a patient who cannot communicate cannot give. Παναγιώτα Έλληνα,
# 24/11/2026: a seriously injured or unconscious patient must still be entered, with
# the episode number and the reason (e.g. «σε κώμα», «πολυτραυματίας»). The episode
# number, the times and the category stay mandatory: the hospital knows them.
PERSONAL_FIELDS = frozenset({"id_number", "id_country", "last_name", "first_name",
                             "date_of_birth", "phone", "address"})


def missing_required_fields(data):
    """The labels of the mandatory fields that are empty or hold a placeholder."""
    unavailable = _as_int(data.get("details_unavailable"))
    if unavailable:
        reason = data.get("details_unavailable_reason") or ""
        if _is_placeholder(reason) or sum(ch.isalpha() for ch in reason) < 4:
            return ["Αιτιολογία για τα στοιχεία που δεν δόθηκαν"]
    missing = [label for key, label in REQUIRED_EPISODE_FIELDS
               if not (unavailable and key in PERSONAL_FIELDS)
               and _is_placeholder(data.get(key))]
    if unavailable:
        return missing
    phone = data.get("phone")
    if "Τηλέφωνο" not in missing and isinstance(phone, str) \
            and sum(ch.isdigit() for ch in phone) < 8:    # 24/11/2026: 8, not 6
        missing.append("Τηλέφωνο")
    address = data.get("address")
    if "Διεύθυνση" not in missing and isinstance(address, str) \
            and sum(ch.isalpha() for ch in address) < 3:
        missing.append("Διεύθυνση")
    return missing


def validate_episode(data):
    """Brief §10. Returns (errors, warnings), both lists of Greek strings.

    Errors block the save; warnings do not. Expired identity documents are common in
    this population, so that one warns.
    """
    errors, warnings = [], []
    now = dt.datetime.now()

    admission = data.get("admission_at")
    examination = data.get("examination_at")
    discharge = data.get("discharge_at")

    for label, value in (("εισαγωγής", admission), ("εξέτασης", examination),
                         ("εξιτηρίου", discharge)):
        if value and value > now:
            errors.append(f"Η ημερομηνία και ώρα {label} δεν μπορεί να είναι "
                          f"στο μέλλον.")

    if admission and examination and examination < admission:
        errors.append("Η ώρα εξέτασης δεν μπορεί να προηγείται της ώρας εισαγωγής.")
    if examination and discharge and discharge < examination:
        errors.append("Η ώρα εξιτηρίου δεν μπορεί να προηγείται της ώρας εξέτασης.")

    date_of_birth = data.get("date_of_birth")
    if date_of_birth:
        if date_of_birth >= now.date():
            errors.append("Η ημερομηνία γέννησης πρέπει να είναι στο παρελθόν.")
        else:
            age = (now.date() - date_of_birth).days // 365
            if age > 110:
                warnings.append(f"Η ημερομηνία γέννησης δίνει ηλικία {age} ετών. "
                                f"Επιβεβαιώστε ότι είναι σωστή.")

    missing = missing_required_fields(data)
    if missing:
        errors.append(
            "Συμπληρώστε τα υποχρεωτικά πεδία (*): %s. Χαρακτήρες όπως «.», «-» ή «x» "
            "δεν γίνονται δεκτοί· το τηλέφωνο χρειάζεται τουλάχιστον 8 ψηφία."
            % ", ".join(missing))

    expiry = data.get("id_expiry")
    if expiry and examination and expiry < examination.date():
        warnings.append("Το έγγραφο ταυτοποίησης είχε λήξει κατά την ημερομηνία "
                        "εξέτασης.")

    # A receipt number without the tick is almost certainly a tick somebody forgot, and
    # a tick is what decides whether €100 comes off the bill.
    if (data.get("deposit_receipt") or "").strip() \
            and not _as_int(data.get("deposit_confirmed")):
        errors.append("Καταχωρήθηκε αριθμός απόδειξης προκαταβολής χωρίς να "
                      "επιβεβαιωθεί η είσπραξη. Επιβεβαιώστε την ή αφαιρέστε τον "
                      "αριθμό.")

    return errors, warnings


def save_episode(ctx, data, entity_code, unit_code, user_id, episode_id=None):
    """Insert or update a DRAFT/CALCULATED episode. Returns the episode id.

    A FINALISED episode is never edited — it is cancelled and re-entered (brief §10).
    """
    db = ctx["db_execute"]
    now = dt.datetime.now()

    category = get_category(ctx, data.get("financial_category_id"))
    if category is None:
        raise CostingError("UNKNOWN_CATEGORY",
                           "Η οικονομική κατηγορία δεν βρέθηκε.")
    # The picker only offers the 23, but a UI filter is not a control (brief §4.4).
    if not _as_int(category["valid_for_ae"]):
        raise CostingError(
            "CATEGORY_NOT_VALID_AT_AE",
            f"Η οικονομική κατηγορία {category['code_new']} "
            f"«{category['name_el']}» δεν ισχύει στα ΤΑΕΠ.")

    # The episode number is unique within a hospital, and until 30/10/2026 the only
    # thing enforcing it was the UNIQUE key — so a clerk retyping a number that already
    # existed got a 500 and lost the form (eFinance session, 29/10). It is also the one
    # mistake Γιώτα named as needing an administrator's delete to undo, which makes
    # catching it before the insert worth more than most.
    number = (data.get("episode_number") or "").strip()
    if number:
        clash = db("""SELECT id FROM taep_episode
                      WHERE entity_code = %s AND episode_number = %s""",
                   (entity_code, number), fetch=True) or []
        clash = [row for row in clash if row["id"] != episode_id]
        if clash:
            raise CostingError(
                "DUPLICATE_EPISODE_NUMBER",
                f"Ο αριθμός επεισοδίου «{number}» χρησιμοποιείται ήδη σε άλλη "
                f"καταχώρηση αυτού του νοσηλευτηρίου. Ελέγξτε τον αριθμό.")

    if episode_id:
        existing = get_episode(ctx, episode_id)
        if existing is None:
            raise CostingError("EPISODE_NOT_FOUND", "Η καταχώρηση δεν βρέθηκε.")
        if existing["status"] not in EDITABLE_STATUSES:
            raise CostingError(
                "EPISODE_NOT_EDITABLE",
                f"Η καταχώρηση είναι «{existing['status']}» και δεν μπορεί να "
                f"τροποποιηθεί. Ακυρώστε την και καταχωρήστε νέα.")
        # The unit, and with it the hospital, may still be corrected while no costing
        # number has been issued. Until 23/10/2026 the UPDATE simply left both out, so
        # changing the unit on the edit screen did nothing and said nothing — harmless
        # while every clerk had one hospital, misleading the moment they have ten.
        #
        # Once a number exists the unit is fixed: the number is derived from the unit's
        # ΟΑΥ code and is never reissued, so moving the episode would leave a Λεμεσός
        # costing carrying a Λευκωσία number.
        moving = unit_code and unit_code != existing["taep_unit_code"]
        if moving and existing["costing_number"]:
            raise CostingError(
                "UNIT_LOCKED",
                f"Η καταχώρηση φέρει ήδη αριθμό κοστολόγησης "
                f"{existing['costing_number']}, που προκύπτει από τη μονάδα "
                f"«{existing['taep_unit_code']}». Η μονάδα δεν αλλάζει πλέον.")

        # Internal audit Α4: a category changed after the first entry is the change
        # that turns a self-paying bill into a €60 one, so it is written down by name.
        if existing["financial_category_id"] != data["financial_category_id"]:
            before = get_category(ctx, existing["financial_category_id"])
            ctx["log_activity"](
                "taep_episode", episode_id, "CATEGORY_CHANGED",
                "Οικονομική κατηγορία %s → %s"
                % (before["code_new"] if before else "—", category["code_new"]))

        assignments = ", ".join(f"{f}=%s" for f in EPISODE_FIELDS)
        db(f"""UPDATE taep_episode SET {assignments}, financial_category_id=%s,
               taep_unit_code=%s, entity_code=%s,
               updated_by=%s, updated_at=%s WHERE id=%s""",
           tuple(data.get(f) for f in EPISODE_FIELDS)
           + (data["financial_category_id"],
              unit_code or existing["taep_unit_code"],
              entity_code if moving else existing["entity_code"],
              user_id, now, episode_id))
        # Same staleness rule as set_episode_services: the financial category decides
        # the price, so an edit after a calculation invalidates it. Deleting the row is
        # what enforces it — the screen cannot show a stale number if there is no number
        # to show. Without this, correcting a category on a CALCULATED episode would
        # leave the old amount sitting there looking authoritative.
        db("DELETE FROM taep_costing_result WHERE episode_id=%s", (episode_id,))
        db("UPDATE taep_episode SET status='DRAFT' WHERE id=%s AND status='CALCULATED'",
           (episode_id,))
        ctx["log_activity"]("taep_episode", episode_id, "UPDATED",
                            f"Ενημέρωση καταχώρησης {episode_id}")
        return episode_id

    columns = ", ".join(EPISODE_FIELDS)
    placeholders = ", ".join(["%s"] * len(EPISODE_FIELDS))
    new_id = db(f"""INSERT INTO taep_episode
                    (entity_code, taep_unit_code, financial_category_id, status,
                     created_by, created_at, {columns})
                    VALUES (%s,%s,%s,'DRAFT',%s,%s,{placeholders})""",
                (entity_code, unit_code, data["financial_category_id"], user_id, now)
                + tuple(data.get(f) for f in EPISODE_FIELDS),
                lastrowid=True)
    ctx["log_activity"]("taep_episode", new_id, "CREATED",
                        f"Νέα καταχώρηση ΤΑΕΠ στη μονάδα {unit_code}")
    return new_id


def get_episode(ctx, episode_id):
    rows = ctx["db_execute"]("SELECT * FROM taep_episode WHERE id=%s",
                             (episode_id,), fetch=True)
    return rows[0] if rows else None


REVISION_FIELDS = ("financial_category_id", "weight", "band_label_el", "weight_cost",
                   "tariff_total", "registration_fee_applied", "registration_deposit",
                   "total_cost", "algorithm_version", "input_hash")


def revise_finalised_episode(ctx, episode_id, data, user_id, reason_el=""):
    """Correct a FINALISED costing in place, keeping its number. Returns the new result.

    Μονάδα Ελέγχου Εσόδων, 22/10/2026: "Ο χρήστης θα πρέπει να έχει τη δυνατότητα
    επεξεργασίας όλων των δεδομένων του ασθενούς, ανεξαρτήτως της κατάστασης στην οποία
    βρίσκεται το περιστατικό." The brief said a finalised costing is cancelled and
    re-entered; this supersedes that.

    I put the obvious objection to them first: the financial category decides the price,
    the number is already issued and the patient is holding a document that says the old
    figure. Their answer was to allow the edit anyway, so the question becomes what
    happens to the price, and they chose: recompute, keep the number, and keep what it
    used to say.

    So:
      * the superseded figures are copied into taep_costing_revision before anything
        changes, which is the only record of what the patient was told;
      * the costing number does not move — it is never reissued, and a corrected costing
        is the same costing;
      * the revision counter goes up, so the reprint is visibly not the document the
        patient already has;
      * the status stays FINALISED. A correction is not an un-finalisation.

    A recalculation that fails leaves the stored result alone: the new one is computed
    before the old one is touched.
    """
    db = ctx["db_execute"]
    now = dt.datetime.now()

    episode = get_episode(ctx, episode_id)
    if episode is None:
        raise CostingError("EPISODE_NOT_FOUND", "Η καταχώρηση δεν βρέθηκε.")
    if episode["status"] != "FINALISED":
        raise CostingError("NOT_FINALISED",
                           "Η αναθεώρηση αφορά μόνο οριστικοποιημένες κοστολογήσεις.")
    if not (reason_el or "").strip():
        raise CostingError(
            "NO_REVISION_REASON",
            "Η αιτιολογία της αναθεώρησης είναι υποχρεωτική. Ο ασθενής κρατά το "
            "προηγούμενο έντυπο και η αιτιολογία είναι η μόνη καταγραφή του γιατί "
            "άλλαξε.")

    category = get_category(ctx, data.get("financial_category_id"))
    if category is None or not _as_int(category["valid_for_ae"]):
        raise CostingError("CATEGORY_NOT_VALID_AT_AE",
                           "Η οικονομική κατηγορία δεν ισχύει στα ΤΑΕΠ.")

    previous = get_calculation(ctx, episode_id)
    revision = _as_int(episode["revision"]) or 1

    # Price the PROPOSED record before writing anything.
    #
    # It used to write first and price after, on the reasoning that price_episode reads
    # the stored episode — and the comment here admitted the record would be
    # inconsistent "for the length of one request". That was wrong: nothing put it back.
    # Moving a finalised costing to a category that does not allow extra charges, while
    # charges were stored, left the episode on the new category with the revision
    # counter advanced, the old category's price still stored, and no revision row at
    # all. Reported by the eFinance session, 29/10/2026, and reproduced before changing
    # anything.
    #
    # There is no transaction to lean on: eFinance's db_execute commits per call. So the
    # order has to do the work — everything that can refuse, refuses first, and the
    # writes that follow cannot fail on their own.
    proposed = dict(episode)
    proposed.update({field: data.get(field) for field in EPISODE_FIELDS})
    proposed["financial_category_id"] = data["financial_category_id"]
    result = price_episode(ctx, episode_id,
                           tariff_lines_for_episode(ctx, episode_id),
                           episode=proposed)

    assignments = ", ".join(f"{field}=%s" for field in EPISODE_FIELDS)
    db(f"""UPDATE taep_episode SET {assignments}, financial_category_id=%s,
           revision=%s, revised_at=%s, updated_by=%s, updated_at=%s
           WHERE id=%s""",
       tuple(data.get(field) for field in EPISODE_FIELDS)
       + (data["financial_category_id"], revision + 1, now, user_id, now, episode_id))

    if previous is not None:
        columns = ["episode_id", "revision"] + list(REVISION_FIELDS) + \
            ["reason_el", "superseded_by", "superseded_at"]
        values = [episode_id, revision] + \
            [previous.get(field) for field in REVISION_FIELDS] + \
            [(reason_el or "").strip() or None, user_id, now]
        db("INSERT INTO taep_costing_revision (%s) VALUES (%s)"
           % (", ".join(columns), ", ".join(["%s"] * len(columns))), tuple(values))
        db("DELETE FROM taep_costing_result WHERE episode_id=%s", (episode_id,))

    store_calculation(ctx, episode_id, result, user_id)
    ctx["log_activity"](
        "taep_episode", episode_id, "REVISED",
        "Αναθεώρηση %d → %d, αριθμός %s, σύνολο %s → %s"
        % (revision, revision + 1, episode["costing_number"],
           previous["total_cost"] if previous else "—", result.total_cost))
    return result


def revise_finalised_services(ctx, episode_id, codes, user_id, reason_el=""):
    """Change the services on a FINALISED costing, keeping its number. Returns the result.

    Παναγιώτα Έλληνα, 05/11/2026: «όταν κάνω επεξεργασία μέσω των καταχωρήσεων δεν μου
    επιτρέπει να αφαιρέσω την ακτινογραφία … αν γίνει λάθος και θα θέλει ο χρήστης να το
    διορθώσει έτσι ώστε να αλλάξει το συνολικό ποσό αυτό πρέπει να μπορεί να γίνεται.»

    Until now a finalised costing could have its patient details and its financial
    category revised but not its services — so an X-ray recorded by mistake was
    permanent, and the total with it. Revising the patient's name does not change the
    price; this does, which is exactly why it goes through the same machinery as the
    rest of a revision rather than quietly replacing the rows:

      * the superseded figures are copied into taep_costing_revision first, because the
        patient is holding a document with the old number on it;
      * the costing number does not move — a corrected costing is the same costing;
      * the revision counter goes up, so a reprint is visibly not what they already have;
      * the status stays FINALISED. A correction is not an un-finalisation;
      * a reason is required, and is the only record of why the figure changed.

    Same ordering discipline as revise_finalised_episode, and for the same reason:
    db_execute commits per call, so there is no transaction to lean on. Everything that
    can refuse — the service mix, the pricing, the compulsory radiology charge — refuses
    before the first write.
    """
    db = ctx["db_execute"]
    now = dt.datetime.now()

    episode = get_episode(ctx, episode_id)
    if episode is None:
        raise CostingError("EPISODE_NOT_FOUND", "Η καταχώρηση δεν βρέθηκε.")
    if episode["status"] != "FINALISED":
        raise CostingError("NOT_FINALISED",
                           "Η αναθεώρηση αφορά μόνο οριστικοποιημένες κοστολογήσεις.")
    if not (reason_el or "").strip():
        raise CostingError(
            "NO_REVISION_REASON",
            "Η αιτιολογία της αναθεώρησης είναι υποχρεωτική. Ο ασθενής κρατά το "
            "προηγούμενο έντυπο και η αιτιολογία είναι η μόνη καταγραφή του γιατί "
            "άλλαξε.")

    codes = check_service_mix(ctx, codes)
    proposed = get_services(ctx, codes)
    result = price_episode(ctx, episode_id,
                           tariff_lines_for_episode(ctx, episode_id),
                           services=proposed)

    previous = get_calculation(ctx, episode_id)
    revision = _as_int(episode["revision"]) or 1

    if previous is not None:
        columns = ["episode_id", "revision"] + list(REVISION_FIELDS) + \
            ["reason_el", "superseded_by", "superseded_at"]
        values = [episode_id, revision] + \
            [previous.get(field) for field in REVISION_FIELDS] + \
            [(reason_el or "").strip() or None, user_id, now]
        db("INSERT INTO taep_costing_revision (%s) VALUES (%s)"
           % (", ".join(columns), ", ".join(["%s"] * len(columns))), tuple(values))
        db("DELETE FROM taep_costing_result WHERE episode_id=%s", (episode_id,))

    db("DELETE FROM taep_episode_service WHERE episode_id=%s", (episode_id,))
    _insert_many(db, "taep_episode_service",
                 ["episode_id", "service_code", "added_by", "added_at"],
                 [(episode_id, code, user_id, now) for code in codes])
    db("""UPDATE taep_episode SET revision=%s, revised_at=%s, updated_by=%s,
          updated_at=%s WHERE id=%s""",
       (revision + 1, now, user_id, now, episode_id))

    store_calculation(ctx, episode_id, result, user_id)
    ctx["log_activity"](
        "taep_episode", episode_id, "REVISED",
        "Αναθεώρηση υπηρεσιών %d → %d, αριθμός %s, σύνολο %s → %s"
        % (revision, revision + 1, episode["costing_number"],
           previous["total_cost"] if previous else "—", result.total_cost))
    return result


def episode_revisions(ctx, episode_id):
    return ctx["db_execute"](
        "SELECT * FROM taep_costing_revision WHERE episode_id=%s ORDER BY revision",
        (episode_id,), fetch=True) or []


def check_service_mix(ctx, codes):
    """The «both kinds or neither» rule, on its own so it can refuse before any write.

    Factored out on 05/11/2026 for the service revision, which has to know the
    selection is acceptable and can be priced before it replaces a finalised one.
    Returns the codes de-duplicated, in the order given.
    """
    db = ctx["db_execute"]
    codes = list(dict.fromkeys(codes))
    if not codes:
        return codes
    kinds = {row["service_type"] for row in db(
        "SELECT service_type FROM taep_service WHERE code IN (%s)"
        % ", ".join(["%s"] * len(codes)), tuple(codes), fetch=True) or []}
    if INVESTIGATION not in kinds:
        raise CostingError(
            "MISSING_INVESTIGATION",
            "Επιλέχθηκε θεραπεία χωρίς διαγνωστική παρέμβαση. Η βαρύτητα "
            "προκύπτει από τις δύο μαζί: επιλέξτε τουλάχιστον μία διαγνωστική "
            "παρέμβαση, ή καμία υπηρεσία καθόλου για χρέωση διαλογής.")
    if TREATMENT not in kinds:
        raise CostingError(
            "MISSING_TREATMENT",
            "Επιλέχθηκε διαγνωστική παρέμβαση χωρίς θεραπεία. Η βαρύτητα "
            "προκύπτει από τις δύο μαζί: επιλέξτε τουλάχιστον μία θεραπεία, ή "
            "καμία υπηρεσία καθόλου για χρέωση διαλογής.")
    return codes


def set_episode_services(ctx, episode_id, codes, user_id):
    """Replace the selected services. Any stored calculation becomes invalid.

    Brief §4.1: adding or removing a service after a calculation invalidates the
    result. Deleting the costing_result row is what enforces that — the UI cannot
    show a stale number because there is no number to show.
    """
    db = ctx["db_execute"]
    now = dt.datetime.now()

    # Both kinds or neither. Παναγιώτα Έλληνα, 23/10/2026: "Ή επιλέγεις κάτι από κάθε
    # κατηγορία ή δεν επιλέγεις τίποτα και οδηγεί σε κόστος διαλογής μόνο."
    #
    # The rule was already in the algorithm, which refused to weight a one-sided
    # selection — but it only bit on Υπολογισμός, by which point the clerk had saved
    # something the tool would not price. It bites on save now, where the mistake is
    # made. The algorithm keeps its own check: this is a second gate, not a move.
    codes = check_service_mix(ctx, codes)

    db("DELETE FROM taep_episode_service WHERE episode_id=%s", (episode_id,))
    _insert_many(db, "taep_episode_service",
                 ["episode_id", "service_code", "added_by", "added_at"],
                 [(episode_id, code, user_id, now) for code in codes])
    db("DELETE FROM taep_costing_result WHERE episode_id=%s", (episode_id,))
    db("UPDATE taep_episode SET status='DRAFT', updated_by=%s, updated_at=%s "
       "WHERE id=%s AND status='CALCULATED'", (user_id, now, episode_id))


def get_episode_service_codes(ctx, episode_id):
    rows = ctx["db_execute"](
        "SELECT service_code FROM taep_episode_service WHERE episode_id=%s "
        "ORDER BY service_code", (episode_id,), fetch=True) or []
    return [r["service_code"] for r in rows]


def store_calculation(ctx, episode_id, result, user_id):
    """Persist a calculation and mark the episode CALCULATED.

    Stores the amounts applied AND the rate_id rows they came from, so the figure can
    be reproduced in 2031 from stored inputs (brief §5).
    """
    db = ctx["db_execute"]
    now = dt.datetime.now()
    db("DELETE FROM taep_costing_result WHERE episode_id=%s", (episode_id,))
    db("""INSERT INTO taep_costing_result
          (episode_id, calculated_at, calculated_by, max_investigation_category,
           max_treatment_category, weight, band_label_en, band_label_el,
           is_triage_only, weight_amount_applied, weight_rate_id,
           registration_fee_applied, registration_fee_rate_id, registration_deposit,
           weight_cost, tariff_total, total_cost, algorithm_version, input_hash)
          VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
       (episode_id, now, user_id, result.max_investigation_category,
        result.max_treatment_category, result.weight, result.band_label_en,
        result.band_label_el, 1 if result.is_triage_only else 0,
        str(result.weight_amount_applied), result.weight_rate_id,
        None if result.registration_fee_applied is None
        else str(result.registration_fee_applied),
        result.registration_fee_rate_id,
        None if result.registration_deposit is None
        else str(result.registration_deposit),
        str(result.weight_cost),
        str(result.tariff_total),
        None if result.total_cost is None else str(result.total_cost),
        result.algorithm_version, result.input_hash))
    db("UPDATE taep_episode SET status='CALCULATED', updated_by=%s, updated_at=%s "
       "WHERE id=%s AND status='DRAFT'", (user_id, now, episode_id))
    ctx["log_activity"]("taep_episode", episode_id, "CALCULATED",
                        f"Βαρύτητα {result.weight}, σύνολο {result.total_cost}")


def get_calculation(ctx, episode_id):
    rows = ctx["db_execute"]("SELECT * FROM taep_costing_result WHERE episode_id=%s",
                             (episode_id,), fetch=True)
    return rows[0] if rows else None


def require_declaration(ctx, episode_id):
    """Refuse to go on with a 600 costing until the signed declaration is confirmed."""
    episode = get_episode(ctx, episode_id)
    category = get_category(ctx, episode["financial_category_id"]) if episode else None
    if category and category["code_new"] in DECLARATION_CATEGORIES \
            and not _as_int(episode["declaration_signed"]):
        raise CostingError(
            "MISSING_DECLARATION",
            "Για επί πληρωμή ασθενή η «Δήλωση για την καταβολή των εξόδων νοσηλείας» "
            "είναι προϋπόθεση για την κοστολόγηση. Εκτυπώστε τη, ζητήστε από τον ασθενή "
            "να την υπογράψει και επιβεβαιώστε το στη διόρθωση στοιχείων.")


def finalise_episode(ctx, episode_id, result, user_id):
    """Allocate the costing number and lock the episode. Returns the number.

    Refuses if the calculation on screen is not the calculation stored — the clerk must
    have pressed Υπολογισμός on exactly what is being finalised, which input_hash
    proves. Also refuses if anything blocks finalisation (an unset registration fee).
    """
    db = ctx["db_execute"]
    episode = get_episode(ctx, episode_id)
    if episode is None:
        raise CostingError("EPISODE_NOT_FOUND", "Η καταχώρηση δεν βρέθηκε.")
    if episode["status"] == "FINALISED":
        raise CostingError(
            "ALREADY_FINALISED",
            f"Η καταχώρηση έχει ήδη οριστικοποιηθεί με αριθμό "
            f"{episode['costing_number']}.")
    # Μονάδα Ελέγχου Εσόδων, 22/10/2026: "Δεν θα επιτρέπεται η ολοκλήρωση της
    # διαδικασίας χωρίς την καταχώριση διάγνωσης." Here rather than on save: a clerk
    # admitting a patient often has no diagnosis yet, and refusing the entry would push
    # them into inventing one. Completing the costing is what requires it.
    #
    # The diagnosis does not touch the price — the ΟΑΥ algorithm takes the weight from
    # the services chosen — so this is a record-keeping rule, not an arithmetic one.
    if not (episode["diagnosis_code"] or "").strip():
        raise CostingError(
            "MISSING_DIAGNOSIS",
            "Η διάγνωση (ICD-10) είναι υποχρεωτική για την οριστικοποίηση. "
            "Καταχωρήστε τη στη διόρθωση στοιχείων.")
    category = get_category(ctx, episode["financial_category_id"])
    code = category["code_new"] if category else None
    if code in DECLARATION_CATEGORIES and not _as_int(episode["declaration_signed"]):
        raise CostingError(
            "MISSING_DECLARATION",
            "Για επί πληρωμή ασθενή η «Δήλωση για την καταβολή των εξόδων νοσηλείας» "
            "είναι υποχρεωτική. Επιβεβαιώστε ότι υπογράφηκε, στη διόρθωση στοιχείων.")
    if code in CARD_COPY_CATEGORIES and not _as_int(episode["card_copy_kept"]):
        raise CostingError(
            "MISSING_CARD_COPY",
            f"Για την κατηγορία {code} απαιτείται αντίγραφο του εγγράφου δικαιούχου "
            f"(κάρτα ή βεβαίωση). Επιβεβαιώστε ότι κρατήθηκε, στη διόρθωση στοιχείων.")
    if episode["status"] == "CANCELLED":
        raise CostingError("EPISODE_CANCELLED", "Η καταχώρηση έχει ακυρωθεί.")

    stored = get_calculation(ctx, episode_id)
    if stored is None:
        raise CostingError(
            "NOT_CALCULATED",
            "Απαιτείται υπολογισμός πριν την οριστικοποίηση.")
    if stored["input_hash"] != result.input_hash:
        raise CostingError(
            "STALE_CALCULATION",
            "Οι υπηρεσίες ή τα στοιχεία άλλαξαν μετά τον υπολογισμό. "
            "Πατήστε «Υπολογισμός» ξανά.")

    assert_finalisable(result)

    now = dt.datetime.now()
    costing_number, sequence = allocate_costing_number(
        ctx, episode["taep_unit_code"], now=now, user_id=user_id, episode_id=episode_id)
    db("""UPDATE taep_episode SET status='FINALISED', costing_number=%s,
          updated_by=%s, updated_at=%s WHERE id=%s""",
       (costing_number, user_id, now, episode_id))
    ctx["log_activity"]("taep_episode", episode_id, "FINALISED",
                        f"Αριθμός {costing_number}, σύνολο {result.total_cost}")
    return costing_number, sequence


def cancel_episode(ctx, episode_id, reason, user_id):
    """Cancel a costing. The number is retained and never reissued (brief §5)."""
    if not (reason or "").strip():
        raise CostingError("NO_CANCELLATION_REASON",
                           "Η αιτιολογία ακύρωσης είναι υποχρεωτική.")
    episode = get_episode(ctx, episode_id)
    if episode is None:
        raise CostingError("EPISODE_NOT_FOUND", "Η καταχώρηση δεν βρέθηκε.")
    if episode["status"] == "CANCELLED":
        raise CostingError("EPISODE_CANCELLED", "Η καταχώρηση έχει ήδη ακυρωθεί.")

    now = dt.datetime.now()
    ctx["db_execute"](
        """UPDATE taep_episode SET status='CANCELLED', cancelled_by=%s,
           cancelled_at=%s, cancellation_reason=%s WHERE id=%s""",
        (user_id, now, reason.strip(), episode_id))
    ctx["log_activity"]("taep_episode", episode_id, "CANCELLED", reason.strip())


def delete_episode(ctx, episode_id, reason, user_id):
    """Delete a costing outright. Administrator only, and the number ledger survives it.

    Γιώτα, 22/10/2026: "Διαγράφει κοστολογήσεις (σε εξαιρετικά σπάνια περιπτώσεις που
    αυτό είναι απαραίτητο — όπως ίδιος αριθμός επεισοδίου ο οποίος είναι μοναδικός αλλά
    μπορεί ένας άλλος χρήστης να έκανε λάθος κατά την καταχώρηση του)." A duplicate
    episode number is the case, and cancellation does not free it, because the UNIQUE
    key is on (entity_code, episode_number) regardless of status.

    The row in taep_costing_number stays and is marked voided. That is not squeamishness
    about deleting: the sequence is gapless and a number is never reissued, so the ledger
    has to outlive the episode or the next allocation would hand out a number a patient
    is already holding a document for.

    Cancellation remains the normal route. This is for a record that should not exist.
    """
    if not (reason or "").strip():
        raise CostingError("NO_DELETION_REASON",
                           "Η αιτιολογία διαγραφής είναι υποχρεωτική.")
    db = ctx["db_execute"]
    episode = get_episode(ctx, episode_id)
    if episode is None:
        raise CostingError("EPISODE_NOT_FOUND", "Η καταχώρηση δεν βρέθηκε.")

    now = dt.datetime.now()
    number = episode["costing_number"]
    # Logged before the row is gone, so the audit trail still names what was deleted.
    ctx["log_activity"](
        "taep_episode", episode_id, "DELETED",
        "Διαγραφή καταχώρησης %s (επεισόδιο %s, αριθμός %s, κατάσταση %s): %s"
        % (episode_id, episode["episode_number"], number or "—", episode["status"],
           reason.strip()))

    if number:
        db("""UPDATE taep_costing_number SET voided_at=%s, voided_by=%s, episode_id=NULL
              WHERE episode_id=%s""", (now, user_id, episode_id))

    for table in ("taep_parallel_check", "taep_settlement", "taep_costing_result",
                  "taep_episode_tariff_line", "taep_episode_service",
                  "taep_costing_revision"):
        db(f"DELETE FROM {table} WHERE episode_id=%s", (episode_id,))
    db("DELETE FROM taep_episode WHERE id=%s", (episode_id,))
    return number


def assert_finalisable(result):
    """Raise unless the costing may be finalised. Called on the finalise path only.

    Calculation is permissive so the clerk always sees what can be priced;
    finalisation is strict because it allocates a costing number and prints a bill.
    """
    if result.blocking_issues_el:
        raise CostingError("NOT_FINALISABLE", " ".join(result.blocking_issues_el))
    return True


COSTING_NUMBER_PREFIX = "OKY"


def format_costing_number(unit_number, sequence):
    """Build a costing number: OKY<unit><NNNN>.

    Ruling of 23/09/2026: «κωδικός ανά νοσηλευτήριο και μοναδικός αύξων αριθμός».
    The sample document reads OKY1054/0035 — 1054 is the unit's number, 0035 the
    sequence. All eight unit numbers were confirmed on 02/10/2026.

    The number belongs to the ΤΑΕΠ UNIT, not the hospital: Γενικό Νοσοκομείο
    Λευκωσίας runs two units with two numbers, 1054 and 1106.

    The sequence is per unit, gapless, allocated at finalisation and never reused; a
    cancelled costing keeps its number. Allocation is the caller's job — this function
    only formats, so that it stays pure and testable.
    """
    if not str(unit_number).strip():
        raise CostingError(
            "NO_UNIT_NUMBER",
            "Δεν έχει οριστεί κωδικός μονάδας ΤΑΕΠ για τη σύνθεση του αριθμού "
            "κοστολόγησης.",
        )
    if not isinstance(sequence, int) or sequence < 1:
        raise CostingError(
            "BAD_SEQUENCE",
            "Ο αύξων αριθμός κοστολόγησης πρέπει να είναι θετικός ακέραιος.",
        )
    return f"{COSTING_NUMBER_PREFIX}{str(unit_number).strip()}/{sequence:04d}"

COSTING_NUMBER_SEQUENCE_DIGITS = 4


def normalise_costing_number(raw, unit_numbers=None):
    """Canonicalise what someone types or a scanner sends. None if unreadable.

    A scanner sends the number exactly as printed. A person reading it off paper does
    not: they drop the OKY, use a dash, lose a leading zero, or type it in lower case.
    All of those mean the same costing, so all of them resolve.

    Splitting unit from sequence needs care when the separator is missing. Every ΟΑΥ unit
    number in use is four digits, so `unit_numbers` is consulted when given and a
    four-digit unit assumed otherwise. A sequence past 9999 keeps its own digits — the
    split is on the unit, not on a fixed total length.
    """
    if raw is None:
        return None
    text = "".join(ch for ch in str(raw) if ch.isalnum()).upper()
    if text.startswith(COSTING_NUMBER_PREFIX):
        text = text[len(COSTING_NUMBER_PREFIX):]
    if not text.isdigit() or not text:
        return None

    candidates = sorted({str(n).strip() for n in (unit_numbers or ()) if str(n).strip()},
                        key=len, reverse=True)
    for unit in candidates:
        if text.startswith(unit) and len(text) > len(unit):
            sequence = text[len(unit):]
            break
    else:
        # No unit list, or none matched: fall back to the four-digit convention.
        if len(text) <= COSTING_NUMBER_SEQUENCE_DIGITS:
            return None
        unit, sequence = text[:4], text[4:]

    if not sequence.isdigit() or int(sequence) < 1:
        return None
    return "%s%s/%0*d" % (COSTING_NUMBER_PREFIX, unit,
                          COSTING_NUMBER_SEQUENCE_DIGITS, int(sequence))


def find_episode_by_costing_number(ctx, raw):
    """The episode carrying this costing number, or None. Does no access checking.

    Brief §12 wants the printed number to lead back to the record without retyping
    anything. The caller applies the hospital scope — see taep_find, which answers a
    number belonging to another hospital exactly as it answers one that does not exist.
    """
    units = ctx["db_execute"]("SELECT DISTINCT taep_number FROM taep_unit",
                              fetch=True) or []
    number = normalise_costing_number(
        raw, [u["taep_number"] for u in units])
    if number is None:
        return None
    rows = ctx["db_execute"]("SELECT * FROM taep_episode WHERE costing_number=%s",
                             (number,), fetch=True)
    return rows[0] if rows else None


# ---------------------------------------------------------------------------
# The printed document (brief §12)
# ---------------------------------------------------------------------------
#
# reportlab, because that is what eFinance already uses. Rendered deterministically:
# every value comes from stored data, including the generation timestamp, so the same
# episode produces the same bytes. Nothing is read from live rates at print time.

PDF_FONT = "Helvetica"
PDF_FONT_BOLD = "Helvetica-Bold"


def _register_greek_font():
    """Register a font with Greek coverage, falling back to Helvetica.

    reportlab's built-in Type1 fonts are Latin-1 only, so Greek text renders as blanks.
    DejaVuSans ships with matplotlib and most Linux images and covers Greek.
    """
    global PDF_FONT, PDF_FONT_BOLD
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    if PDF_FONT != "Helvetica":
        return PDF_FONT, PDF_FONT_BOLD

    candidates = [
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/TTF/DejaVuSans.ttf",
         "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"),
    ]
    for regular, bold in candidates:
        if os.path.exists(regular) and os.path.exists(bold):
            pdfmetrics.registerFont(TTFont("TaepSans", regular))
            pdfmetrics.registerFont(TTFont("TaepSans-Bold", bold))
            PDF_FONT, PDF_FONT_BOLD = "TaepSans", "TaepSans-Bold"
            break
    return PDF_FONT, PDF_FONT_BOLD


def format_eur(value):
    """Greek money format: full stop for thousands, comma for decimals."""
    if value is None:
        return "—"
    text = f"{money_from_db(value):,.2f}"
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _format_datetime(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value[:16].replace("T", " ")
    if isinstance(value, dt.datetime):
        return value.strftime("%d/%m/%Y %H:%M")
    return value.strftime("%d/%m/%Y")


PAYMENT_KINDS = ("PAYMENT", "REFUND")
PAYMENT_METHODS = (
    ("CASH", "Μετρητά"),
    ("CARD", "Κάρτα"),
    ("TRANSFER", "Έμβασμα"),
    ("CHEQUE", "Επιταγή"),
)


def list_payments(ctx, episode_id):
    """Every payment and refund on a costing, voided ones included, oldest first."""
    return ctx["db_execute"](
        "SELECT * FROM taep_payment WHERE episode_id=%s ORDER BY id",
        (episode_id,), fetch=True) or []


def account_statement(ctx, episode, result):
    """What the patient was charged, what they have paid, and what is left. Audit Β1.

    balance > 0: still owed by the patient; balance < 0: owed back to the patient.
    The deposit counts only once confirmed, by the same rule as deposit_state().
    """
    deposit = deposit_state(episode, result)
    total = (money_from_db(result["total_cost"])
             if result is not None and result.get("total_cost") is not None else None)
    payments = list_payments(ctx, episode["id"])
    active = [p for p in payments if not p["voided_at"]]
    paid = money(sum((money_from_db(p["amount"]) for p in active
                      if p["kind"] == "PAYMENT"), Decimal("0.00")))
    refunded = money(sum((money_from_db(p["amount"]) for p in active
                          if p["kind"] == "REFUND"), Decimal("0.00")))
    taken = deposit["amount"] if deposit["confirmed"] else Decimal("0.00")
    balance = None if total is None else money(total - taken - paid + refunded)
    return {
        "total": total, "deposit": taken, "deposit_kind": deposit["kind"],
        "paid": paid, "refunded": refunded, "balance": balance,
        "payments": payments, "settled": balance is not None and balance == 0,
    }


def _next_refund_number(ctx, entity_code, year):
    """ΕΠ-<hospital>-<year>-<nnnn>. Never reused: voided refunds keep their number."""
    prefix = "ΕΠ-%s-%d-" % (entity_code, year)
    rows = ctx["db_execute"](
        "SELECT refund_number FROM taep_payment WHERE refund_number LIKE %s",
        (prefix + "%",), fetch=True) or []
    used = [int(r["refund_number"][len(prefix):]) for r in rows
            if r["refund_number"][len(prefix):].isdigit()]
    return "%s%04d" % (prefix, (max(used) if used else 0) + 1)


def record_payment(ctx, episode_id, kind, amount, method, receipt_number, note,
                   user_id, paid_at=None):
    """Record money received (PAYMENT) or returned (REFUND). Returns the new row id.

    Only on a finalised costing: before that the amount owed can still change. A payment
    may not exceed what is owed, and a refund may not exceed what is owed back — a typo
    in either would leave a balance nobody can explain.
    """
    db = ctx["db_execute"]
    episode = get_episode(ctx, episode_id)
    if episode is None:
        raise CostingError("EPISODE_NOT_FOUND", "Η καταχώρηση δεν βρέθηκε.")
    if episode["status"] != "FINALISED":
        raise CostingError("NOT_FINALISED",
                           "Εισπράξεις και επιστροφές καταχωρούνται μόνο σε "
                           "οριστικοποιημένη κοστολόγηση.")
    if kind not in PAYMENT_KINDS:
        raise CostingError("BAD_KIND", "Άγνωστο είδος κίνησης.")
    if method not in {code for code, _ in PAYMENT_METHODS}:
        raise CostingError("BAD_METHOD", "Επιλέξτε τρόπο πληρωμής.")
    try:
        text = str(amount).strip().replace(" ", "")
        if "," in text:                  # Greek format: 1.234,50
            text = text.replace(".", "").replace(",", ".")
        value = money(Decimal(text))
    except Exception:
        raise CostingError("BAD_AMOUNT", "Το ποσό δεν είναι έγκυρο.")
    if value <= 0:
        raise CostingError("BAD_AMOUNT", "Το ποσό πρέπει να είναι μεγαλύτερο του μηδενός.")
    receipt_number = (receipt_number or "").strip() or None
    if kind == "PAYMENT" and not receipt_number:
        raise CostingError("MISSING_RECEIPT", "Ο αριθμός απόδειξης είναι υποχρεωτικός.")

    statement = account_statement(ctx, episode, get_calculation(ctx, episode_id))
    balance = statement["balance"] or Decimal("0.00")
    if kind == "PAYMENT" and value > balance:
        raise CostingError(
            "OVERPAYMENT",
            "Το ποσό υπερβαίνει το υπόλοιπο προς είσπραξη (%s €)." % format_eur(
                max(balance, Decimal("0.00"))))
    if kind == "REFUND" and value > -balance:
        raise CostingError(
            "OVER_REFUND",
            "Το ποσό υπερβαίνει ό,τι οφείλεται στον ασθενή (%s €)." % format_eur(
                max(-balance, Decimal("0.00"))))

    now = dt.datetime.now()
    refund_number = (_next_refund_number(ctx, episode["entity_code"], now.year)
                     if kind == "REFUND" else None)
    db("""INSERT INTO taep_payment (episode_id, kind, amount, method, receipt_number,
             refund_number, paid_at, note, recorded_by, recorded_at)
          VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
       (episode_id, kind, str(value), method, receipt_number, refund_number,
        paid_at or now, (note or "").strip()[:300] or None, user_id, now))
    row = db("SELECT MAX(id) AS id FROM taep_payment WHERE episode_id=%s",
             (episode_id,), fetch=True)[0]["id"]
    ctx["log_activity"](
        "taep_episode", episode_id, kind + "_RECORDED",
        "%s %s € · %s%s" % ("Είσπραξη" if kind == "PAYMENT" else "Επιστροφή",
                            format_eur(value), method,
                            " · " + (refund_number or receipt_number or "")))
    return row


def void_payment(ctx, payment_id, user_id, reason):
    """Cancel a payment or refund entered by mistake. The row stays, marked void."""
    db = ctx["db_execute"]
    rows = db("SELECT * FROM taep_payment WHERE id=%s", (payment_id,), fetch=True)
    if not rows:
        raise CostingError("PAYMENT_NOT_FOUND", "Η κίνηση δεν βρέθηκε.")
    payment = rows[0]
    if payment["voided_at"]:
        raise CostingError("ALREADY_VOID", "Η κίνηση έχει ήδη ακυρωθεί.")
    reason = (reason or "").strip()
    if not reason:
        raise CostingError("MISSING_REASON", "Η αιτιολογία ακύρωσης είναι υποχρεωτική.")
    db("UPDATE taep_payment SET voided_at=%s, voided_by=%s, void_reason=%s WHERE id=%s",
       (dt.datetime.now(), user_id, reason[:300], payment_id))
    ctx["log_activity"]("taep_episode", payment["episode_id"], "PAYMENT_VOIDED",
                        "Ακύρωση κίνησης %s: %s" % (payment_id, reason))
    return payment["episode_id"]


def deposit_state(episode, result):
    """What was taken at registration, and what it does to this bill. One rule, read by
    the screen and by the PDF.

    Two amounts arrive here, and both behave the same way:

      * the €100 προκαταβολή on 600;
      * the €10 τέλος εγγραφής on 603, 605 and 608.

    The fee reaching this function is the third instruction about it, so the reasoning
    is written down rather than left to be reconstructed:

      29/09  the Μονάδα said the fee applies and it was ADDED to the total.
      22/10  the Μονάδα said it is a Ministry of Health charge taken at registration,
             "δεν συμψηφίζεται με την κοστολόγηση ... δεν επαναχρεώνεται", so it came
             out of the total entirely.
      23/10  Παναγιώτα Έλληνα: "πρέπει να μπει κάπου το τέλος εγγραφής και να
             αφαιρείται από το σύνολο της κοστολόγησης."

    The third reads as a reversal of the second, and it is not mine to pick between
    them. But there is one treatment that satisfies both, and it is the one the deposit
    already has: the fee is NOT in total_cost — the costing still prices only what the
    ΟΑΥ algorithm priced, per 22/10 — and it is shown beneath the total and subtracted
    to give what the patient actually hands over, per 23/10. Nothing is charged twice
    and nothing is charged that was not.

    That reading is stated in the note back to the Μονάδα. If they meant the fee should
    come out of total_cost itself, it is a two-line change — but it would make the
    stored total disagree with the algorithm, which is why it is not the default guess.

    Γιώτα, 22/10, applies to both amounts: the rate says what is DUE, only the tick on
    the episode says what was TAKEN.

    Returns a dict:
      amount      what registration should have taken, confirmed or not, or None
      kind        'DEPOSIT' or 'FEE' — they are labelled differently to the patient
      confirmed   True once somebody ticked it
      receipt     the receipt number, if one was recorded
      balance     total minus a confirmed amount; None when nothing is netted off
      refund      True when the balance goes back to the patient instead
    """
    deposit = (money_from_db(result["registration_deposit"])
               if result is not None and result.get("registration_deposit") is not None
               else None)
    fee = (money_from_db(result["registration_fee_applied"])
           if result is not None
           and result.get("registration_fee_applied") is not None else None)

    # A category carries one or the other, never both. If that ever changes, the deposit
    # wins and the fee is reported separately rather than silently summed.
    if deposit and deposit > 0:
        amount, kind = deposit, "DEPOSIT"
    elif fee and fee > 0:
        amount, kind = fee, "FEE"
    else:
        amount, kind = None, None

    confirmed = bool(amount is not None and _as_int(episode["deposit_confirmed"]))
    total = (money_from_db(result["total_cost"])
             if result is not None and result.get("total_cost") is not None else None)

    balance = None
    if confirmed and total is not None:
        balance = money(total - amount)
    return {
        "amount": amount,
        "kind": kind,
        "confirmed": confirmed,
        "receipt": episode["deposit_receipt"],
        "balance": None if balance is None else (balance if balance >= 0 else -balance),
        "refund": bool(balance is not None and balance < 0),
    }


def costing_document_data(ctx, episode_id):
    """Everything the printed document needs, read from stored data only."""
    episode = get_episode(ctx, episode_id)
    if episode is None:
        raise CostingError("EPISODE_NOT_FOUND", "Η καταχώρηση δεν βρέθηκε.")
    result = get_calculation(ctx, episode_id)
    if result is None:
        raise CostingError("NOT_CALCULATED", "Δεν υπάρχει αποθηκευμένος υπολογισμός.")

    category = get_category(ctx, episode["financial_category_id"])
    unit = ctx["db_execute"](
        "SELECT name_el, taep_number FROM taep_unit WHERE unit_code=%s",
        (episode["taep_unit_code"],), fetch=True)
    services = ctx["db_execute"](
        """SELECT s.code, s.service_type, s.category, s.description_el
           FROM taep_episode_service es
           JOIN taep_service s ON s.code = es.service_code
           WHERE es.episode_id = %s ORDER BY s.code""", (episode_id,), fetch=True) or []
    lines = ctx["db_execute"](
        """SELECT description_snapshot, quantity, line_total, suppressed
           FROM taep_episode_tariff_line WHERE episode_id = %s ORDER BY id""",
        (episode_id,), fetch=True) or []

    return {
        "episode": episode,
        "result": result,
        "category": category,
        "unit": unit[0] if unit else None,
        "treatments": [s for s in services if s["service_type"] == TREATMENT],
        "investigations": [s for s in services if s["service_type"] == INVESTIGATION],
        "tariff_lines": lines,
        "deposit": deposit_state(episode, result),
        "statement": account_statement(ctx, episode, result),
    }


def draw_costing_qr(pdf, x, y, size, value):
    """Draw the costing number as a QR square with its bottom-left corner at (x, y).

    The payload is the bare number — «OKY1054/0035» — and deliberately not a URL. A
    handheld scanner is a keyboard: it types what it reads into whatever field has
    focus, which is the lookup box on the list screen. A URL would hardcode a hostname
    the module has no business knowing, and would be useless typed into a text input.

    Error level M, so the square survives a smudge or a staple without growing much.
    Measured off the rendered page at 14mm: 22 modules, 0.466mm each. Handheld imaging
    scanners resolve to roughly 0.17mm, so that is a comfortable margin — it is the page
    layout that caps the size, not readability.

    Nothing here is random, so the page stays byte-identical on a second render.
    """
    from reportlab.graphics import renderPDF
    from reportlab.graphics.barcode import qr
    from reportlab.graphics.shapes import Drawing

    widget = qr.QrCodeWidget(value, barLevel="M")
    left, bottom, right, top = widget.getBounds()
    drawing = Drawing(size, size, transform=[size / (right - left), 0, 0,
                                             size / (top - bottom), 0, 0])
    drawing.add(widget)
    renderPDF.draw(drawing, pdf, x, y)


def draw_fitted(pdf, x, y, text, limit, font, size=8, floor=6.0):
    """Draw text at x, shrinking to stay inside `limit` points.

    The printed document has fixed column positions, so a long value — a double-barrelled
    relative, a long category name, an address — used to run past the frame and into the
    margin. Shrinking keeps every character: an identification number on a billing
    document must not lose digits. Below `floor` the text is cut with an ellipsis instead,
    which is visibly wrong and so gets reported, rather than silently bleeding across the
    page.
    """
    text = str(text or "")
    if not text:
        return size
    while size > floor and pdf.stringWidth(text, font, size) > limit:
        size -= 0.25
    if pdf.stringWidth(text, font, size) > limit:
        while len(text) > 1 and pdf.stringWidth(text + "\u2026", font, size) > limit:
            text = text[:-1]
        text += "\u2026"
    pdf.setFont(font, size)
    pdf.drawString(x, y, text)
    return size


def render_refund_pdf(ctx, payment_id):
    """The refund document, numbered, for the patient to sign. Audit Β2, 19/11/2026:
    a refund had been a handwritten note on the costing."""
    from io import BytesIO
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas as pdfcanvas

    rows = ctx["db_execute"]("SELECT * FROM taep_payment WHERE id=%s", (payment_id,),
                             fetch=True)
    if not rows or rows[0]["kind"] != "REFUND":
        raise CostingError("PAYMENT_NOT_FOUND", "Η επιστροφή δεν βρέθηκε.")
    refund = rows[0]
    episode = get_episode(ctx, refund["episode_id"])
    unit = ctx["db_execute"]("SELECT name_el FROM taep_unit WHERE unit_code=%s",
                             (episode["taep_unit_code"],), fetch=True)
    method = dict(PAYMENT_METHODS).get(refund["method"], refund["method"])

    font, font_bold = _register_greek_font()
    buffer = BytesIO()
    pdf = pdfcanvas.Canvas(buffer, pagesize=A4, invariant=1)
    pdf.setTitle("Παραστατικό επιστροφής %s" % refund["refund_number"])
    width, height = A4
    left, right = 20 * mm, width - 20 * mm
    y = height - 25 * mm
    pdf.setFont(font_bold, 13)
    pdf.drawCentredString(width / 2, y, "ΠΑΡΑΣΤΑΤΙΚΟ ΕΠΙΣΤΡΟΦΗΣ ΧΡΗΜΑΤΩΝ")
    y -= 6 * mm
    pdf.setFont(font, 9)
    pdf.drawCentredString(width / 2, y, "ΟΚΥπΥ — %s" % (unit[0]["name_el"] if unit else
                                                      episode["entity_code"]))
    y -= 4 * mm
    pdf.line(left, y, right, y)
    y -= 10 * mm
    lines = [
        ("Αρ. παραστατικού", refund["refund_number"]),
        ("Ημερομηνία", _format_datetime(refund["paid_at"])),
        ("Αρ. κοστολόγησης", episode["costing_number"] or "—"),
        ("Αρ. επεισοδίου", episode["episode_number"] or "—"),
        ("Ασθενής", "%s %s" % (episode["last_name"] or "", episode["first_name"] or "")),
        ("Ταυτοποίηση", "%s %s" % (episode["id_type"] or "", episode["id_number"] or "")),
        ("Ποσό επιστροφής", "%s €" % format_eur(refund["amount"])),
        ("Τρόπος", method),
    ]
    if refund["note"]:
        lines.append(("Σημείωση", refund["note"]))
    for label, value in lines:
        pdf.setFont(font, 10)
        pdf.drawString(left, y, label)
        pdf.setFont(font_bold, 10)
        pdf.drawString(left + 50 * mm, y, str(value))
        y -= 7 * mm
    if refund["voided_at"]:
        y -= 4 * mm
        pdf.setFont(font_bold, 12)
        pdf.drawString(left, y, "ΑΚΥΡΩΘΗΚΕ: %s" % (refund["void_reason"] or ""))
    y -= 20 * mm
    pdf.setFont(font, 9)
    pdf.drawString(left, y, "Παρέλαβα το πιο πάνω ποσό.")
    y -= 18 * mm
    pdf.line(left, y, left + 70 * mm, y)
    pdf.line(right - 70 * mm, y, right, y)
    y -= 4 * mm
    pdf.drawString(left, y, "Υπογραφή ασθενή / παραλήπτη")
    pdf.drawString(right - 70 * mm, y, "Υπογραφή λειτουργού")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def render_costing_pdf(ctx, episode_id):
    """Render the Κοστολόγηση Περιστατικού as A4 PDF bytes."""
    from io import BytesIO
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas as pdfcanvas

    font, font_bold = _register_greek_font()
    data = costing_document_data(ctx, episode_id)
    episode, result = data["episode"], data["result"]

    buffer = BytesIO()
    # invariant=1 stops reportlab stamping /CreationDate and a random document id, so
    # the same episode renders byte-identically (brief §12). Without it two renders of
    # one episode differ, and a stored PDF cannot be checked against a fresh one.
    pdf = pdfcanvas.Canvas(buffer, pagesize=A4, invariant=1)
    pdf.setProducer("OKYpY eFinance TAEP")
    pdf.setTitle(f"Κοστολόγηση Περιστατικού {episode['costing_number'] or ''}")
    width, height = A4
    left, right = 18 * mm, width - 18 * mm

    qr_size = 14 * mm

    def header(page):
        pdf.setFont(font_bold, 13)
        pdf.drawCentredString(width / 2, height - 20 * mm, "ΚΟΣΤΟΛΟΓΗΣΗ ΠΕΡΙΣΤΑΤΙΚΟΥ")
        # Top right, sitting on the rule and clear of the centred title. The
        # human-readable number prints directly underneath it, so the desk can read
        # what the scanner reads.
        if episode["costing_number"]:
            # 1mm clear of the rule below. Drawn flush, the rule crossed the square's
            # quiet zone, which still decoded here but leaves a scanner no margin.
            draw_costing_qr(pdf, right - qr_size, height - 21 * mm, qr_size,
                            episode["costing_number"])
        pdf.line(left, height - 22 * mm, right, height - 22 * mm)
        pdf.setFont(font, 8)
        pdf.drawString(left, height - 26 * mm, "ΟΚΥπΥ — Οργανισμός Κρατικών Υπηρεσιών Υγείας")
        pdf.drawRightString(right, height - 26 * mm,
                            f"Αρ. Κοστολόγησης: {episode['costing_number'] or '—'}")
        return height - 34 * mm

    def footer(page):
        pdf.setFont(font, 7)
        pdf.line(left, 16 * mm, right, 16 * mm)
        # The revision is in the footer on every page, because a corrected costing keeps
        # its number: without it, two documents saying different totals carry the same
        # identifier and nobody can tell which one is current.
        revision = _as_int(episode["revision"]) or 1
        stamp = ("Αναθεώρηση %d · " % revision) if revision > 1 else ""
        pdf.drawString(left, 12 * mm,
                       f"Αρ. Κοστολόγησης {episode['costing_number'] or '—'} · "
                       f"{stamp}"
                       f"Δημιουργήθηκε {_format_datetime(result['calculated_at'])} · "
                       f"Αλγόριθμος {result['algorithm_version']}")
        pdf.drawRightString(right, 12 * mm, f"Σελίδα {page}")

    page = 1
    y = header(page)

    # Block one — personal data. Repeats on every page, as the sample does.
    def personal_block(y):
        pdf.setFont(font_bold, 9)
        pdf.drawString(left, y, "ΠΡΟΣΩΠΙΚΑ ΔΕΔΟΜΕΝΑ")
        y -= 4 * mm
        pdf.setFont(font, 8)
        rows = [
            ("Επώνυμο", episode["last_name"], "Όνομα", episode["first_name"]),
            ("Ημ. Γέννησης", _format_datetime(episode["date_of_birth"]),
             "Φύλο", episode["gender"]),
            ("Τηλέφωνο", episode["phone"], "Οικονομική Κατηγορία",
             f"{data['category']['code_new']} {data['category']['name_el']}"
             if data["category"] else ""),
            ("Διεύθυνση", episode["address"], "", ""),
            ("Ταυτοποίηση", f"{episode['id_type'] or ''} {episode['id_number'] or ''}",
             "Χώρα", episode["id_country"]),
            ("Λήξη Εγγράφου", _format_datetime(episode["id_expiry"]),
             "Αρ. Επεισοδίου", episode["episode_number"]),
            ("Νοσηλευτήριο", data["unit"]["name_el"] if data["unit"] else
             episode["entity_code"], "", ""),
            ("Εισαγωγή", _format_datetime(episode["admission_at"]),
             "Εξέταση", _format_datetime(episode["examination_at"])),
            ("Εξιτήριο", _format_datetime(episode["discharge_at"]), "", ""),
            # Full width: a relative's name plus a contact number does not fit the
            # right-hand column, and shrinking it to fit cost digits off the number.
            ("Συγγενής", f"{episode['next_of_kin_type'] or ''} "
                         f"{episode['next_of_kin_details'] or ''}", "", ""),
        ]
        value_a_x, value_b_x = left + 28 * mm, left + 130 * mm
        gutter = 3 * mm
        for label_a, value_a, label_b, value_b in rows:
            pdf.setFont(font, 8)
            pdf.drawString(left, y, f"{label_a}:")
            # a value in the left column stops short of the right label, or of the frame
            # when the row has no right-hand pair
            limit_a = ((left + 95 * mm) if label_b else right) - value_a_x - gutter
            draw_fitted(pdf, value_a_x, y, value_a, limit_a, font)
            if label_b:
                pdf.setFont(font, 8)
                pdf.drawString(left + 95 * mm, y, f"{label_b}:")
                draw_fitted(pdf, value_b_x, y, value_b, right - value_b_x, font)
            y -= 4 * mm
        if episode["comments"]:
            pdf.setFont(font, 8)
            pdf.drawString(left, y, "Σχόλια:")
            draw_fitted(pdf, value_a_x, y, episode["comments"],
                        right - value_a_x, font)
            y -= 4 * mm
        pdf.setFont(font, 8)
        return y - 2 * mm

    y = personal_block(y)
    pdf.line(left, y, right, y)
    y -= 6 * mm

    # Block two — the services, grouped as the sample groups them.
    pdf.setFont(font_bold, 9)
    pdf.drawString(left, y, "ΚΟΣΤΟΛΟΓΗΣΗ")
    y -= 5 * mm

    for title, rows in (("--------Θεραπείες--------", data["treatments"]),
                        ("--------Διαγνωστικές Παρεμβάσεις--------",
                         data["investigations"])):
        pdf.setFont(font_bold, 8)
        pdf.drawString(left, y, title)
        y -= 4 * mm
        pdf.setFont(font, 8)
        if not rows:
            pdf.drawString(left + 4 * mm, y, "—")
            y -= 4 * mm
        for row in rows:
            if y < 45 * mm:
                footer(page)
                pdf.showPage()
                page += 1
                y = personal_block(header(page))
                pdf.setFont(font, 8)
            pdf.drawString(left + 4 * mm, y,
                           f"{row['code']} - {row['description_el']}")
            y -= 4 * mm
        y -= 2 * mm

    # Itemised tariff lines, above the totals. A patient asked to pay for a lumbar
    # puncture is entitled to see the line (brief §12).
    if data["tariff_lines"]:
        pdf.setFont(font_bold, 8)
        pdf.drawString(left, y, "Δραστηριότητες βάσει τιμοκαταλόγου")
        y -= 4 * mm
        pdf.setFont(font, 8)
        for line in data["tariff_lines"]:
            if y < 45 * mm:
                footer(page)
                pdf.showPage()
                page += 1
                y = personal_block(header(page))
                pdf.setFont(font, 8)
            charge, _, exam = str(line["description_snapshot"] or "").partition("\n")
            label = charge[:78]
            if _as_int(line["suppressed"]):
                label += "  (δεν χρεώνεται)"
            pdf.drawString(left + 4 * mm, y, label)
            pdf.drawRightString(right - 22 * mm, y, f"x{line['quantity']}")
            pdf.drawRightString(right, y, format_eur(line["line_total"]))
            y -= 4 * mm
            if exam:
                # The examination picked on the row (12/11/2026), under its charge.
                pdf.drawString(left + 8 * mm, y, "Εξέταση: " + exam[:72])
                y -= 4 * mm
        y -= 2 * mm

    # Block three — the totals, in the order the brief fixes.
    if y < 60 * mm:
        footer(page)
        pdf.showPage()
        page += 1
        y = personal_block(header(page))

    totals_left = left + 55 * mm
    pdf.line(totals_left, y, right, y)
    y -= 5 * mm

    # The band label goes on its own line under its caption. Side by side it collides
    # with the caption — «Συνδυασμός διάγνωσης και θεραπείας μέσου κόστους» is wider
    # than the space left over, and the two strings overprint. Caught by reading the
    # rendered PDF back rather than by looking at it.
    pdf.setFont(font, 8)
    pdf.drawString(totals_left, y, "Κατηγοριοποίηση βάσει βαρύτητας")
    y -= 4.5 * mm
    pdf.setFont(font_bold, 8)
    pdf.drawString(totals_left + 3 * mm, y,
                   str(result["band_label_el"] or result["band_label_en"] or ""))
    y -= 5.5 * mm

    # The registration fee is not a row here. It is not in the total (see calculate()),
    # and a row that does not add up to the total printed under it is worse than no row
    # at all — somebody would collect it twice.
    money_rows = [
        ("Κοστολόγηση βάσει βαρύτητας €", format_eur(result["weight_cost"])),
        ("Κοστολόγηση δραστηριοτήτων βάσει τιμοκαταλόγου €",
         format_eur(result["tariff_total"])),
    ]
    # The deposit is printed below the total, not inside it: it is money already taken
    # at registration. Adding it to the sum would charge the patient twice. One rule,
    # in deposit_state(), so the document and the screen cannot disagree about whether
    # €100 comes off.
    deposit = data["deposit"]
    pdf.setFont(font, 8)
    amount_column = right - 22 * mm
    for label, value in money_rows:
        # Shrink rather than overprint if a label ever outgrows its column.
        draw_fitted(pdf, totals_left, y, label,
                    amount_column - totals_left - 2 * mm, font)
        pdf.setFont(font, 8)
        pdf.drawRightString(right, y, str(value))
        y -= 4.5 * mm

    pdf.line(totals_left, y + 1 * mm, right, y + 1 * mm)
    y -= 5 * mm
    pdf.setFont(font_bold, 11)
    pdf.drawString(totals_left, y, "Τελικό Κόστος €")
    pdf.drawRightString(right, y, format_eur(result["total_cost"]))

    if deposit["confirmed"]:
        y -= 5 * mm
        pdf.setFont(font, 8)
        receipt = (" (απόδ. %s)" % deposit["receipt"]) if deposit["receipt"] else ""
        paid = ("Τέλος εγγραφής που έχει ήδη καταβληθεί"
                if deposit["kind"] == "FEE"
                else "Προκαταβολή που έχει ήδη καταβληθεί")
        draw_fitted(pdf, totals_left, y, "%s%s €" % (paid, receipt),
                    amount_column - totals_left - 2 * mm, font)
        pdf.setFont(font, 8)
        pdf.drawRightString(right, y, format_eur(deposit["amount"]))
        y -= 4.5 * mm
        # Below the deposit, the difference goes back to the patient. Μονάδα, 22/10/2026:
        # "εάν το συνολικό κόστος είναι χαμηλότερο από €100, επιστρέφεται στον ασθενή η
        # διαφορά". Printing a negative amount to collect, which is what this did, leaves
        # the desk to work out the sign of a refund at the till.
        label = ("Επιστροφή στον ασθενή €" if deposit["refund"]
                 else "Υπόλοιπο προς είσπραξη €")
        pdf.setFont(font_bold, 9)
        draw_fitted(pdf, totals_left, y, label,
                    amount_column - totals_left - 2 * mm, font_bold, size=9)
        pdf.setFont(font_bold, 9)
        pdf.drawRightString(right, y, format_eur(deposit["balance"]))
    elif deposit["amount"]:
        # Due but not confirmed. The patient owes the full amount on this document, and
        # the desk is told why rather than left to wonder where the money went.
        y -= 5 * mm
        pdf.setFont(font, 7.5)
        draw_fitted(pdf, totals_left, y,
                    ("Τέλος εγγραφής" if deposit["kind"] == "FEE" else "Προκαταβολή")
                    + " %s € προβλέπεται για την κατηγορία και δεν έχει "
                    "επιβεβαιωθεί· δεν αφαιρέθηκε."
                    % format_eur(deposit["amount"]),
                    right - totals_left, font, size=7.5)

    # The account statement, once anything has been paid or refunded on this costing
    # (internal audit Β1, 19/11/2026). Absent otherwise, so a document printed at the
    # desk before payment reads as it always has.
    statement = data["statement"]
    if any(not p["voided_at"] for p in statement["payments"]):
        y -= 8 * mm
        pdf.setFont(font_bold, 9)
        pdf.drawString(totals_left, y, "Κατάσταση λογαριασμού")
        pdf.setFont(font, 8)
        for p in statement["payments"]:
            if p["voided_at"]:
                continue
            y -= 4.5 * mm
            label = ("Είσπραξη %s (απόδ. %s)" % (_format_datetime(p["paid_at"]),
                                                p["receipt_number"] or "—")
                     if p["kind"] == "PAYMENT"
                     else "Επιστροφή %s (%s)" % (_format_datetime(p["paid_at"]),
                                                 p["refund_number"]))
            draw_fitted(pdf, totals_left, y, label,
                        amount_column - totals_left - 2 * mm, font)
            pdf.setFont(font, 8)
            sign = "−" if p["kind"] == "PAYMENT" else "+"
            pdf.drawRightString(right, y, "%s %s" % (sign, format_eur(p["amount"])))
        y -= 5 * mm
        balance = statement["balance"]
        pdf.setFont(font_bold, 9)
        pdf.drawString(totals_left, y, "Εξοφλήθηκε" if statement["settled"] else
                       ("Οφείλεται στον ασθενή €" if balance < 0
                        else "Υπόλοιπο προς είσπραξη €"))
        if not statement["settled"]:
            pdf.drawRightString(right, y, format_eur(abs(balance)))

    footer(page)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Rate administration (brief §6, §7 screen 4)
# ---------------------------------------------------------------------------
#
# Never UPDATE a rate. Closing one period and opening the next is the only way to
# change a price: it is permission-gated, it records who and from which document, and
# it must not create an overlap.
#
# PostgreSQL would enforce the no-overlap rule with an exclusion constraint. MySQL and
# SQLite have none (ADR-001 consequence 2), and eFinance's db_execute commits per call
# so the close and the insert cannot share a transaction. So:
#
#   * the UNIQUE key on (category, entity, type, weight, valid_from) stops two rows
#     from starting on the same day, which is what a concurrent change would produce;
#   * the new row is inserted BEFORE the old one is closed, so a failure leaves an
#     overlap rather than a gap. Both block costing, but an overlap is visible in the
#     data and repairable, where a gap silently reads as "no rate set";
#   * verify_rate_periods() re-checks afterwards and is available as a health check.

RATE_TYPES = ("WEIGHT_AMOUNT", "TRIAGE_AMOUNT", "REGISTRATION_FEE",
              "REGISTRATION_DEPOSIT")

# Greek for the codes the screens used to print raw. Reported by the eFinance session,
# 29/10/2026, from the user manual: a clerk was reading DRAFT, WEIGHT_AMOUNT,
# base_amount and taep_service off screens meant for them. The codes stay in the
# database and in the exports, where they are the stable thing to join on.
STATUS_EL = {
    "DRAFT": "Πρόχειρο",
    "CALCULATED": "Υπολογισμένο",
    "FINALISED": "Οριστικοποιημένο",
    "CANCELLED": "Ακυρωμένο",
}

RATE_TYPE_EL = {
    "WEIGHT_AMOUNT": "Κοστολόγηση βάσει βαρύτητας",
    "TRIAGE_AMOUNT": "Χρέωση διαλογής",
    "REGISTRATION_FEE": "Τέλος εγγραφής",
    "REGISTRATION_DEPOSIT": "Προκαταβολή",
}

TARIFF_FIELD_EL = {
    "description_el": "Περιγραφή",
    "group_el": "Ομάδα",
    "tier_label_el": "Κλιμάκιο",
    "price_type": "Τύπος τιμολόγησης",
    "base_amount": "Βασικό ποσό",
    "hourly_amount": "Ωριαία επιβάρυνση",
    "price_raw": "Τιμή όπως δόθηκε",
    "active": "Ενεργό",
}

TABLE_EL = {
    "taep_financial_category": "οικονομικές κατηγορίες",
    "taep_service": "κατάλογος υπηρεσιών",
    "taep_weight_matrix": "πίνακας βαρύτητας ΟΑΥ",
    "taep_unit": "μονάδες ΤΑΕΠ",
    "taep_tariff": "επιπλέον χρεώσεις",
    "taep_radiology_tariff": "τιμοκατάλογος ακτινοδιαγνωστικής",
    "taep_country": "χώρες",
    "taep_diagnosis": "κατάλογος διαγνώσεων ICD-10",
    "taep_episode": "καταχωρήσεις",
    "taep_costing_result": "αποτελέσματα κοστολόγησης",
    "taep_costing_number": "μητρώο αριθμών κοστολόγησης",
}


def table_el(name):
    """A table name as something a clerk can read, with the name kept for IT."""
    label = TABLE_EL.get(name)
    return "%s (%s)" % (label, name) if label else name


def rate_series_key(rate_type, financial_category_id=None, entity_code=None,
                   weight=None):
    """A NULL-free identifier for one rate series. See taep_rate.series_key."""
    return "|".join((
        rate_type,
        "*" if financial_category_id is None else str(financial_category_id),
        "*" if entity_code is None else str(entity_code),
        "*" if weight is None else str(weight),
    ))


def _rate_key_clause(rate_type, financial_category_id, entity_code, weight):
    """SQL fragment and params matching one rate series. NULL needs IS NULL, not =."""
    clauses = ["rate_type = %s"]
    params = [rate_type]
    for column, value in (("financial_category_id", financial_category_id),
                          ("entity_code", entity_code), ("weight", weight)):
        if value is None:
            clauses.append(f"{column} IS NULL")
        else:
            clauses.append(f"{column} = %s")
            params.append(value)
    return " AND ".join(clauses), tuple(params)


def rate_series(ctx, rate_type, financial_category_id=None, entity_code=None,
                weight=None):
    """Every period for one rate series, oldest first. The history an auditor reads."""
    clause, params = _rate_key_clause(rate_type, financial_category_id, entity_code,
                                      weight)
    return ctx["db_execute"](
        f"""SELECT id, rate_type, financial_category_id, entity_code, weight, amount,
                   valid_from, valid_to, source_document, created_by, created_at,
                   closed_by, closed_at
            FROM taep_rate WHERE {clause}
            ORDER BY valid_from, id""", params, fetch=True) or []


def verify_rate_periods(ctx):
    """Every rate series with overlapping or duplicated periods. Empty means healthy.

    The check an exclusion constraint would have done for us. Run it after a change and
    in a health check; a non-empty result means a costing in that series will refuse to
    price rather than pick one arbitrarily.
    """
    rows = ctx["db_execute"](
        """SELECT id, rate_type, financial_category_id, entity_code, weight,
                  valid_from, valid_to
           FROM taep_rate ORDER BY rate_type, financial_category_id, entity_code,
                                   weight, valid_from, id""", fetch=True) or []
    series = {}
    for row in rows:
        key = (row["rate_type"], row["financial_category_id"], row["entity_code"],
               _as_int(row["weight"]))
        series.setdefault(key, []).append(row)

    problems = []
    for key, periods in series.items():
        periods = sorted(periods, key=lambda r: (_as_date(r["valid_from"]), r["id"]))
        for earlier, later in zip(periods, periods[1:]):
            earlier_to = _as_date(earlier["valid_to"])
            later_from = _as_date(later["valid_from"])
            if earlier_to is None or earlier_to >= later_from:
                problems.append({
                    "key": key, "first_id": earlier["id"], "second_id": later["id"],
                    "detail": (f"η περίοδος {earlier['id']} "
                               f"({earlier['valid_from']}–{earlier['valid_to'] or '∞'}) "
                               f"επικαλύπτεται με την {later['id']} "
                               f"(από {later['valid_from']})"),
                })
    return problems


def change_rate(ctx, rate_type, amount, effective_from, user_id,
                financial_category_id=None, entity_code=None, weight=None,
                source_document=None):
    """Close the current period and open a new one from `effective_from`.

    Returns (closed_rate_id or None, new_rate_id). Raises CostingError rather than
    leaving the series in a state a costing would read wrongly.
    """
    db = ctx["db_execute"]

    if rate_type not in RATE_TYPES:
        raise CostingError("UNKNOWN_RATE_TYPE",
                           f"Άγνωστος τύπος τιμής «{rate_type}».")
    if rate_type == "WEIGHT_AMOUNT" and weight is None:
        raise CostingError("WEIGHT_REQUIRED",
                           "Η τιμή βαρύτητας απαιτεί τον συντελεστή βαρύτητας.")
    if rate_type != "WEIGHT_AMOUNT" and weight is not None:
        raise CostingError("WEIGHT_NOT_ALLOWED",
                           f"Ο τύπος τιμής «{rate_type}» δεν φέρει συντελεστή "
                           f"βαρύτητας.")

    # The same rule for the category, which was missing until 30/10/2026.
    #
    # rates_in_force reads `WHERE financial_category_id IS NULL OR = %s`, so a row with
    # no category applies to EVERY category. That is right for the weight and triage
    # amounts, which are the ΟΑΥ scale and the same for everyone. It is wrong for a
    # registration fee or a deposit: saving one with the category box left empty put a
    # €25 fee on all 38 categories, including 609 ΔΙΚΑΙΟΥΧΟΣ Α-ΟΛΑ ΔΩΡΕΑΝ. Reported by
    # the eFinance session on 29/10; reproduced before being fixed.
    #
    # The reverse is just as wrong: a weight amount saved against one category would sit
    # beside the universal one and only one of them can be picked.
    if rate_type in ("REGISTRATION_FEE", "REGISTRATION_DEPOSIT") \
            and financial_category_id is None:
        raise CostingError(
            "CATEGORY_REQUIRED",
            f"Ο τύπος τιμής «{RATE_TYPE_EL.get(rate_type, rate_type)}» αφορά "
            f"συγκεκριμένη οικονομική κατηγορία. Χωρίς κατηγορία θα ίσχυε σε όλες.")
    if rate_type in ("WEIGHT_AMOUNT", "TRIAGE_AMOUNT") \
            and financial_category_id is not None:
        raise CostingError(
            "CATEGORY_NOT_ALLOWED",
            f"Ο τύπος τιμής «{RATE_TYPE_EL.get(rate_type, rate_type)}» είναι η κλίμακα "
            f"του ΟΑΥ και ισχύει για όλες τις κατηγορίες. Μην επιλέγετε κατηγορία.")
    if not (source_document or "").strip():
        raise CostingError(
            "NO_SOURCE_DOCUMENT",
            "Απαιτείται αναφορά στο έγγραφο απόφασης για κάθε αλλαγή τιμής.")

    effective_from = _as_date(effective_from)
    try:
        amount = money(Decimal(str(amount)))
    except Exception:
        raise CostingError("BAD_AMOUNT", f"Μη έγκυρο ποσό «{amount}».") from None
    if amount < 0:
        raise CostingError("BAD_AMOUNT", "Το ποσό δεν μπορεί να είναι αρνητικό.")

    periods = rate_series(ctx, rate_type, financial_category_id, entity_code, weight)
    now = dt.datetime.now()

    # Refuse to open a period that starts inside or before a period already closed:
    # backdating silently rewrites what a past costing would reproduce.
    for period in periods:
        valid_to = _as_date(period["valid_to"])
        if valid_to is not None and effective_from <= valid_to:
            raise CostingError(
                "BACKDATED_INTO_CLOSED_PERIOD",
                f"Η ημερομηνία ισχύος {effective_from} πέφτει μέσα σε κλεισμένη "
                f"περίοδο (έως {valid_to}). Οι αναδρομικές διορθώσεις γίνονται με "
                f"χωριστή απόφαση.")

    open_period = next((p for p in periods if _as_date(p["valid_to"]) is None), None)
    if open_period is not None:
        open_from = _as_date(open_period["valid_from"])
        if effective_from <= open_from:
            raise CostingError(
                "EFFECTIVE_DATE_NOT_AFTER_CURRENT",
                f"Η νέα τιμή πρέπει να ισχύει μετά την {open_from}, που είναι η "
                f"έναρξη της τρέχουσας περιόδου.")

    # Insert first, so a failure leaves an overlap (visible) rather than a gap (silent).
    try:
        new_id = db(
            """INSERT INTO taep_rate (financial_category_id, entity_code, rate_type,
               weight, amount, valid_from, source_document, created_by, created_at,
               series_key)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (financial_category_id, entity_code, rate_type, weight, str(amount),
             effective_from, source_document.strip(), user_id, now,
             rate_series_key(rate_type, financial_category_id, entity_code, weight)),
            lastrowid=True)
    except Exception as exc:
        if _is_duplicate_key(exc):
            raise CostingError(
                "RATE_ALREADY_STARTS_THEN",
                f"Υπάρχει ήδη τιμή που ισχύει από {effective_from} για αυτή τη "
                f"σειρά. Ανανεώστε τη σελίδα και ελέγξτε την τρέχουσα τιμή.") from None
        raise

    closed_id = None
    if open_period is not None:
        closed_id = open_period["id"]
        db("""UPDATE taep_rate SET valid_to=%s, closed_by=%s, closed_at=%s
              WHERE id=%s AND valid_to IS NULL""",
           (effective_from - dt.timedelta(days=1), user_id, now, closed_id))

    problems = verify_rate_periods(ctx)
    relevant = [p for p in problems
                if p["first_id"] == closed_id or p["second_id"] == new_id]
    if relevant:
        raise CostingError(
            "OVERLAPPING_RATE_PERIODS",
            "Η αλλαγή άφησε επικαλυπτόμενες περιόδους τιμών: "
            + "· ".join(p["detail"] for p in relevant))

    ctx["log_activity"]("taep_rate", new_id, "RATE_CHANGED",
                        f"{rate_type} "
                        f"{'βαρύτητα ' + str(weight) if weight else ''} "
                        f"= {amount} από {effective_from} "
                        f"(έγγραφο: {source_document.strip()})")
    return closed_id, new_id


RATE_STATE_SET = "SET"
RATE_STATE_EXEMPT = "EXEMPT"
RATE_STATE_UNCONFIRMED = "UNCONFIRMED"


def rate_overview(ctx, on_date=None):
    """The rate screen: one row per ΤΑΕΠ-valid category with its current fee state.

    Three states must look different, because conflating them is how a wrong bill gets
    issued (UI brief §7): a set value, an exempt €0.00 with the note that justifies it,
    and an unconfirmed value that blocks finalisation.
    """
    on_date = _as_date(on_date or dt.date.today())
    categories = list_ae_categories(ctx)
    overview = []
    for category in categories:
        fee_periods = _dated(rate_series(ctx, "REGISTRATION_FEE", category["id"]))
        current = pick_rate(fee_periods, on_date)
        row = ctx["db_execute"](
            "SELECT note_el, fee_status FROM taep_financial_category WHERE id=%s",
            (category["id"],), fetch=True)[0]

        if current is None:
            state = RATE_STATE_UNCONFIRMED
            amount = None
        elif money_from_db(current["amount"]) == 0 and (row["note_el"] or "").strip():
            state = RATE_STATE_EXEMPT
            amount = Decimal("0.00")
        else:
            state = RATE_STATE_SET
            amount = money_from_db(current["amount"])

        deposit = pick_rate(
            _dated(rate_series(ctx, "REGISTRATION_DEPOSIT", category["id"])), on_date)

        overview.append({
            "category_id": category["id"],
            "code": category["code_new"],
            "name_el": category["name_el"],
            "registration_fee": amount,
            "fee_state": state,
            "valid_from": None if current is None else _as_date(current["valid_from"]),
            "source_document": None if current is None else current["source_document"],
            "note_el": row["note_el"],
            "deposit": None if deposit is None else money_from_db(deposit["amount"]),
            "tariff_applies": bool(_as_int(category["tariff_applies"])),
            "payer_el": category["payer_el"],
        })
    return overview


def weight_scale_overview(ctx, on_date=None):
    """The national weight scale and the triage amount in force, with their periods."""
    on_date = _as_date(on_date or dt.date.today())
    scale = []
    for weight in sorted(WEIGHT_PRICE_SCALE):
        current = pick_rate(_dated(rate_series(ctx, "WEIGHT_AMOUNT", weight=weight)),
                            on_date)
        scale.append({
            "weight": weight,
            "band_label_el": BAND_LABELS_EL[weight],
            "amount": None if current is None else money_from_db(current["amount"]),
            "valid_from": None if current is None else _as_date(current["valid_from"]),
            "source_document": None if current is None else current["source_document"],
        })
    triage = pick_rate(_dated(rate_series(ctx, "TRIAGE_AMOUNT")), on_date)
    scale.append({
        "weight": TRIAGE_WEIGHT,
        "band_label_el": BAND_LABELS_EL[TRIAGE_WEIGHT],
        "amount": None if triage is None else money_from_db(triage["amount"]),
        "valid_from": None if triage is None else _as_date(triage["valid_from"]),
        "source_document": None if triage is None else triage["source_document"],
    })
    return scale


# ---------------------------------------------------------------------------
# Excel: the tariff round trip and the episode export (brief §7)
# ---------------------------------------------------------------------------
#
# openpyxl, already an eFinance dependency. The tariff workbook is downloaded, edited,
# uploaded, shown as a diff and applied in one go — never partially (brief §7).

TARIFF_SHEET = "Τιμοκατάλογος ΤΑΕΠ"
TARIFF_COLUMNS = [
    ("code", "Κωδικός"),
    ("description_el", "Περιγραφή"),
    ("group_el", "Ομάδα"),
    ("tier_label_el", "Κλίμακα"),
    ("price_type", "Τύπος τιμής"),
    ("base_amount", "Βασικό ποσό €"),
    ("hourly_amount", "Ωριαία επιβάρυνση €"),
    ("active", "Ενεργό"),
]


def _workbook_bytes(workbook):
    from io import BytesIO
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def export_tariff_workbook(ctx):
    """The current tariff as a workbook the rates admin edits and uploads back."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    rows = ctx["db_execute"](
        """SELECT code, description_el, group_el, tier_label_el, price_type,
                  base_amount, hourly_amount, active
           FROM taep_tariff ORDER BY code""", fetch=True) or []

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = TARIFF_SHEET
    sheet.append([label for _, label in TARIFF_COLUMNS])
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3864")

    for row in rows:
        sheet.append([
            row["code"], row["description_el"], row["group_el"],
            row["tier_label_el"], row["price_type"],
            None if row["base_amount"] is None else float(money_from_db(row["base_amount"])),
            None if row["hourly_amount"] is None else float(money_from_db(row["hourly_amount"])),
            "ΝΑΙ" if _as_int(row["active"]) else "ΟΧΙ",
        ])

    for column, width in zip("ABCDEFGH", (16, 60, 30, 34, 24, 14, 18, 8)):
        sheet.column_dimensions[column].width = width
    sheet.freeze_panes = "A2"
    for row_index in range(2, sheet.max_row + 1):
        for column in ("F", "G"):
            sheet[f"{column}{row_index}"].number_format = "#,##0.00"

    notes = workbook.create_sheet("Οδηγίες")
    for line in (
        "Επεξεργαστείτε μόνο αυτό το αρχείο και ανεβάστε το ξανά.",
        "",
        "Ο κωδικός ταυτοποιεί τη γραμμή — μην τον αλλάζετε.",
        "Νέος κωδικός σημαίνει νέα χρέωση. Κωδικός που λείπει σημαίνει απενεργοποίηση.",
        "Έγκυροι τύποι τιμής: " + ", ".join(PRICE_TYPES) + ".",
        "Το «Ωριαία επιβάρυνση» αφορά μόνο τον τύπο fixed_plus_hourly.",
        "Ο τύπος tariff_lookup δεν φέρει ποσό· η τιμή προκύπτει από τον τιμοκατάλογο "
        "Ακτινοδιαγνωστικής.",
        "",
        "Μετά το ανέβασμα εμφανίζονται οι διαφορές προς επιβεβαίωση. Τίποτα δεν "
        "εφαρμόζεται πριν επιβεβαιώσετε, και εφαρμόζονται όλες μαζί ή καμία.",
    ):
        notes.append([line])
    notes.column_dimensions["A"].width = 100

    return _workbook_bytes(workbook)


def read_tariff_workbook(data):
    """Parse an uploaded tariff workbook. Returns (rows, errors).

    Validation is strict and reported per row with its spreadsheet row number, because
    "row 34 is wrong" is actionable and "the file is invalid" is not.
    """
    from io import BytesIO
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(BytesIO(data), data_only=True)
    except Exception:
        return [], [{"row": None, "message": "Το αρχείο δεν είναι έγκυρο βιβλίο Excel."}]

    if TARIFF_SHEET in workbook.sheetnames:
        sheet = workbook[TARIFF_SHEET]
    else:
        sheet = workbook.worksheets[0]

    header = [str(c.value or "").strip() for c in sheet[1]]
    expected = [label for _, label in TARIFF_COLUMNS]
    if header[:len(expected)] != expected:
        return [], [{"row": 1, "message":
                     "Οι επικεφαλίδες δεν ταιριάζουν. Κατεβάστε ξανά το αρχείο και "
                     "επεξεργαστείτε εκείνο."}]

    rows, errors, seen = [], [], {}
    for index in range(2, sheet.max_row + 1):
        values = [sheet.cell(index, column).value
                  for column in range(1, len(TARIFF_COLUMNS) + 1)]
        if all(v is None or str(v).strip() == "" for v in values):
            continue

        record = dict(zip([key for key, _ in TARIFF_COLUMNS],
                          [None if v is None else str(v).strip() for v in values]))
        code = record["code"]

        if not code:
            errors.append({"row": index, "message": "Λείπει ο κωδικός."})
            continue
        if code in seen:
            errors.append({"row": index,
                           "message": f"Ο κωδικός {code} εμφανίζεται ξανά "
                                      f"(γραμμή {seen[code]})."})
            continue
        seen[code] = index

        if record["price_type"] not in PRICE_TYPES:
            errors.append({"row": index,
                           "message": f"Μη έγκυρος τύπος τιμής "
                                      f"«{record['price_type']}» για τον {code}."})
            continue

        for field, label in (("base_amount", "βασικό ποσό"),
                             ("hourly_amount", "ωριαία επιβάρυνση")):
            raw = record[field]
            if raw in (None, ""):
                record[field] = None
                continue
            try:
                amount = money(Decimal(str(raw).replace(",", ".")))
            except Exception:
                errors.append({"row": index,
                               "message": f"Μη έγκυρο {label} «{raw}» για τον {code}."})
                record[field] = None
                continue
            if amount < 0:
                errors.append({"row": index,
                               "message": f"Το {label} για τον {code} δεν μπορεί να "
                                          f"είναι αρνητικό."})
            record[field] = amount

        if record["price_type"] == "fixed_plus_hourly" and record["hourly_amount"] is None:
            errors.append({"row": index,
                           "message": f"Ο τύπος fixed_plus_hourly απαιτεί ωριαία "
                                      f"επιβάρυνση ({code})."})
        if record["price_type"] != "tariff_lookup" and record["base_amount"] is None:
            errors.append({"row": index,
                           "message": f"Λείπει το βασικό ποσό για τον {code}."})

        record["active"] = 0 if str(record["active"] or "").upper() in ("ΟΧΙ", "NO",
                                                                        "0", "FALSE") else 1
        record["row"] = index
        rows.append(record)

    return rows, errors


def diff_tariff(ctx, uploaded):
    """What an uploaded tariff would change. Shown before anything is applied.

    Returns added / changed / deactivated, each with enough detail to review: for a
    changed row, both the old and the new value of every field that moved.
    """
    current = {r["code"]: r for r in ctx["db_execute"](
        """SELECT code, description_el, group_el, tier_label_el, price_type,
                  base_amount, hourly_amount, active
           FROM taep_tariff""", fetch=True) or []}

    comparable = ("description_el", "group_el", "tier_label_el", "price_type")
    money_fields = ("base_amount", "hourly_amount")
    added, changed = [], []

    for record in uploaded:
        existing = current.get(record["code"])
        if existing is None:
            added.append(record)
            continue
        differences = {}
        for field in comparable:
            before = (existing[field] or "")
            after = (record[field] or "")
            if before != after:
                differences[field] = (before, after)
        for field in money_fields:
            before = money_from_db(existing[field])
            after = record[field]
            if before != after:
                differences[field] = (before, after)
        if _as_int(existing["active"]) != record["active"]:
            differences["active"] = (_as_int(existing["active"]), record["active"])
        if differences:
            changed.append({"code": record["code"], "row": record["row"],
                            "differences": differences, "record": record})

    uploaded_codes = {r["code"] for r in uploaded}
    deactivated = [r for code, r in sorted(current.items())
                   if code not in uploaded_codes and _as_int(r["active"])]

    return {"added": added, "changed": changed, "deactivated": deactivated}


def apply_tariff(ctx, uploaded, user_id):
    """Apply an uploaded tariff. All of it or none of it (brief §7).

    db_execute commits per call, so "none of it" cannot rely on a rollback. Instead the
    whole file is validated and diffed first and only then written, and nothing in the
    write step can fail on data the diff has already checked. A row that still fails
    stops the run and is reported with what had been applied, rather than being
    swallowed.
    """
    rows, errors = (uploaded, []) if isinstance(uploaded, list) else uploaded
    if errors:
        raise CostingError(
            "TARIFF_FILE_INVALID",
            f"Το αρχείο έχει {len(errors)} σφάλματα και δεν εφαρμόστηκε τίποτα.")
    if not rows:
        raise CostingError("TARIFF_FILE_EMPTY", "Το αρχείο δεν περιέχει γραμμές.")

    difference = diff_tariff(ctx, rows)
    db = ctx["db_execute"]
    now = dt.datetime.now()
    applied = {"added": 0, "changed": 0, "deactivated": 0}

    for record in difference["added"]:
        db("""INSERT INTO taep_tariff (tariff_scope, code, description_el, group_el,
              tier_label_el, price_type, base_amount, hourly_amount, load_status,
              valid_from, source_document, active)
              VALUES ('GENERAL',%s,%s,%s,%s,%s,%s,%s,'OK',%s,%s,%s)""",
           (record["code"], record["description_el"], record["group_el"],
            record["tier_label_el"], record["price_type"],
            None if record["base_amount"] is None else str(record["base_amount"]),
            None if record["hourly_amount"] is None else str(record["hourly_amount"]),
            now.date(), f"Μεταφόρτωση Excel {now:%d/%m/%Y}", record["active"]))
        applied["added"] += 1

    for entry in difference["changed"]:
        record = entry["record"]
        db("""UPDATE taep_tariff SET description_el=%s, group_el=%s, tier_label_el=%s,
              price_type=%s, base_amount=%s, hourly_amount=%s, active=%s,
              source_document=%s WHERE code=%s""",
           (record["description_el"], record["group_el"], record["tier_label_el"],
            record["price_type"],
            None if record["base_amount"] is None else str(record["base_amount"]),
            None if record["hourly_amount"] is None else str(record["hourly_amount"]),
            record["active"], f"Μεταφόρτωση Excel {now:%d/%m/%Y}", record["code"]))
        applied["changed"] += 1

    for record in difference["deactivated"]:
        db("UPDATE taep_tariff SET active=0 WHERE code=%s", (record["code"],))
        applied["deactivated"] += 1

    ctx["log_activity"]("taep_tariff", 0, "TARIFF_UPLOADED",
                        f"Προστέθηκαν {applied['added']}, άλλαξαν "
                        f"{applied['changed']}, απενεργοποιήθηκαν "
                        f"{applied['deactivated']}")
    return applied


def export_parallel_workbook(ctx, entity_code, date_from=None, date_to=None):
    """The parallel run as a workbook the Μονάδα can audit.

    Every derived figure is a formula, not a pasted number: the difference, the counts,
    the largest gap. Somebody checking this is checking our arithmetic as much as the
    tool's, and a column of constants proves nothing.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    rows = parallel_run_rows(ctx, entity_code, date_from, date_to)
    summary = parallel_run_summary(rows)

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Παράλληλη λειτουργία"

    headers = ["Αρ. Κοστολόγησης", "Ημ/νία Εξέτασης", "Μονάδα", "Επώνυμο", "Όνομα",
               "Κατηγορία", "Βαρύτητα", "Ποσό εργαλείου €", "Χειρόγραφο ποσό €",
               "Διαφορά €", "Σημείωση καταχώρησης", "Αιτιολογία διαφοράς"]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3864")
        cell.alignment = Alignment(wrap_text=True, vertical="center")

    for row in rows:
        sheet.append([
            row["costing_number"], _format_datetime(row["examination_at"]),
            row["taep_unit_code"], row["last_name"], row["first_name"],
            row["category_code"], _as_int(row["weight"]),
            None if row["tool_amount"] is None else float(row["tool_amount"]),
            None if row["manual"] is None else float(row["manual"]),
            None,                      # filled with a formula below
            row["note_el"], row["resolution_el"],
        ])

    last = sheet.max_row
    red = Font(color="A31E1E", bold=True)
    for index in range(2, last + 1):
        # The difference is computed by the workbook, so a reviewer can see the
        # arithmetic rather than trust ours.
        sheet[f"J{index}"] = f'=IF(COUNT(H{index}:I{index})=2,I{index}-H{index},"")'
        for column in ("H", "I", "J"):
            sheet[f"{column}{index}"].number_format = "#,##0.00"
        if rows[index - 2]["differs"]:
            sheet[f"J{index}"].font = red

    if last > 1:
        head = last + 2
        sheet.cell(row=head, column=1, value="Σύνοψη").font = Font(bold=True, size=12)
        lines = [
            ("Κοστολογήσεις", f"=COUNTA(A2:A{last})"),
            ("Με χειρόγραφο ποσό", f"=COUNT(I2:I{last})"),
            ("Χωρίς χειρόγραφο ποσό", f"=COUNTA(A2:A{last})-COUNT(I2:I{last})"),
            ("Διαφορές", f'=COUNTIF(J2:J{last},"<>0")-COUNTBLANK(J2:J{last})'),
            ("Μεγαλύτερη διαφορά €", f"=IF(COUNT(J2:J{last})=0,0,"
                                     f"MAX(ABS(J2:J{last})))"),
            ("Σύνολο εργαλείου €", f"=SUM(H2:H{last})"),
            ("Σύνολο χειρόγραφο €", f"=SUM(I2:I{last})"),
            ("Συνολική απόκλιση €", f"=SUM(I2:I{last})-SUM(H2:H{last})"),
        ]
        for offset, (label, formula) in enumerate(lines, start=1):
            sheet.cell(row=head + offset, column=1, value=label).font = Font(bold=True)
            cell = sheet.cell(row=head + offset, column=2, value=formula)
            cell.number_format = "#,##0.00"
        # MAX(ABS(range)) needs array entry in older Excel; say so rather than let a
        # reviewer wonder why one cell shows a different number.
        sheet.cell(row=head + len(lines) + 1, column=1,
                   value="Η «Μεγαλύτερη διαφορά» είναι τύπος πίνακα — σε παλαιότερο "
                         "Excel πατήστε Ctrl+Shift+Enter στο κελί.").font = Font(
            italic=True, size=9)

        verdict = sheet.cell(
            row=head + len(lines) + 3, column=1,
            value=("Η παράλληλη λειτουργία ολοκληρώθηκε."
                   if summary["ready"] else
                   "ΔΕΝ έχει ολοκληρωθεί: " + " ".join(summary["blockers"])))
        verdict.font = Font(bold=True, color="1F7A1F" if summary["ready"] else "A31E1E")

    for column, width in zip("ABCDEFGHIJKL",
                             (20, 18, 12, 18, 16, 12, 10, 16, 18, 14, 34, 44)):
        sheet.column_dimensions[column].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:L{last}"
    return _workbook_bytes(workbook)


def user_label(ctx, user_id):
    """A user id as something a person can read, if the host can tell us.

    Falls back to "#7". Not a required ctx key: the module must not reach into a host's
    user table, and a report with ids in it is still a report — it is just a worse one.
    """
    if user_id in (None, ""):
        return ""
    resolve = ctx.get("user_label")
    if resolve is not None:
        try:
            label = resolve(user_id)
        except Exception:
            label = None                      # a host's lookup must not fail an export
        if label:
            return str(label)
    return "#%s" % user_id


# ---------------------------------------------------------------------------
# Unpaid balances (internal audit Γ1, answered 19/11/2026)
# ---------------------------------------------------------------------------

# Only a self-paying patient owes money personally. Public-health, Ευρωκάρτα and
# Βρετανικές Βάσεις costings are billed to the payer and are not patient debt.
SELF_PAY_CATEGORIES = frozenset({"600"})
AGEING_BUCKETS = ((0, 30, "0–30"), (31, 60, "31–60"), (61, 90, "61–90"),
                  (91, None, "90+"))


def ageing_bucket(days):
    for low, high, label in AGEING_BUCKETS:
        if days >= low and (high is None or days <= high):
            return label
    return AGEING_BUCKETS[0][2]


def receivables(ctx, entity_code, as_of=None):
    """Finalised self-pay costings with money still owed, oldest first.

    Days are counted from finalisation, which is when the patient was handed the bill.
    """
    codes = [entity_code] if isinstance(entity_code, str) else list(entity_code)
    if not codes:
        return []
    as_of = as_of or dt.date.today()
    rows = ctx["db_execute"](
        """SELECT e.*, c.code_new AS category_code, n.allocated_at AS finalised_at
             FROM taep_episode e
             JOIN taep_financial_category c ON c.id = e.financial_category_id
             JOIN taep_costing_number n ON n.episode_id = e.id AND n.voided_at IS NULL
            WHERE e.status = 'FINALISED' AND e.entity_code IN (%s)
            ORDER BY n.allocated_at""" % ", ".join(["%s"] * len(codes)),
        tuple(codes), fetch=True) or []
    owed = []
    for episode in rows:
        if episode["category_code"] not in SELF_PAY_CATEGORIES:
            continue
        statement = account_statement(ctx, episode, get_calculation(ctx, episode["id"]))
        if statement["balance"] is None or statement["balance"] <= 0:
            continue
        finalised = _as_date(episode["finalised_at"]) or as_of
        days = max((as_of - finalised).days, 0)
        owed.append({
            "episode_id": episode["id"], "entity_code": episode["entity_code"],
            "costing_number": episode["costing_number"],
            "patient": "%s %s" % (episode["last_name"] or "", episode["first_name"] or ""),
            "phone": episode["phone"], "address": episode["address"],
            "finalised_on": finalised, "days": days, "bucket": ageing_bucket(days),
            "total": statement["total"], "deposit": statement["deposit"],
            "paid": statement["paid"], "refunded": statement["refunded"],
            "balance": statement["balance"],
        })
    return owed


def receivables_summary(rows):
    """Count and amount per ageing bucket, in bucket order."""
    summary = [{"bucket": label, "count": 0, "amount": Decimal("0.00")}
               for _, _, label in AGEING_BUCKETS]
    index = {item["bucket"]: item for item in summary}
    for row in rows:
        index[row["bucket"]]["count"] += 1
        index[row["bucket"]]["amount"] += row["balance"]
    return summary


def export_receivables_workbook(ctx, entity_code, as_of=None):
    """The unpaid balances as a workbook whose arithmetic is live formulas.

    Inputs (charged, deposit, paid, refunded, finalised date) are values; the balance,
    the days outstanding and the bucket are formulas against a report date the reader
    can change, and the summary sheet totals them with SUMIFS/COUNTIFS. An auditor can
    follow every number back to its row.
    """
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    as_of = as_of or dt.date.today()
    rows = receivables(ctx, entity_code, as_of)
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Σύνοψη"
    detail = workbook.create_sheet("Ανεξόφλητα")
    head = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="0A2C49")

    summary["A1"] = "Ανεξόφλητα υπόλοιπα επί πληρωμή ασθενών ΤΑΕΠ"
    summary["A1"].font = Font(bold=True, size=13)
    summary["A3"] = "Ημερομηνία αναφοράς"
    summary["B3"] = as_of
    summary["B3"].number_format = "DD/MM/YYYY"
    summary["A4"] = "Αλλάξτε την ημερομηνία και οι ημέρες και οι κλίμακες ξαναϋπολογίζονται."

    columns = ["Νοσοκομείο", "Αρ. κοστολόγησης", "Ασθενής", "Τηλέφωνο", "Διεύθυνση",
               "Οριστικοποίηση", "Τελικό κόστος €", "Προκαταβολή €", "Εισπράξεις €",
               "Επιστροφές €", "Υπόλοιπο €", "Ημέρες", "Κλίμακα"]
    for col, title in enumerate(columns, 1):
        cell = detail.cell(row=1, column=col, value=title)
        cell.font, cell.fill = head, fill
    for r, row in enumerate(rows, 2):
        values = [row["entity_code"], row["costing_number"], row["patient"].strip(),
                  row["phone"], row["address"], row["finalised_on"],
                  float(row["total"]), float(row["deposit"]), float(row["paid"]),
                  float(row["refunded"])]
        for col, value in enumerate(values, 1):
            detail.cell(row=r, column=col, value=value)
        detail.cell(row=r, column=6).number_format = "DD/MM/YYYY"
        detail.cell(row=r, column=11, value="=G%d-H%d-I%d+J%d" % (r, r, r, r))
        detail.cell(row=r, column=12, value="=MAX(0,Σύνοψη!$B$3-F%d)" % r)
        detail.cell(row=r, column=13,
                    value='=IF(L{0}<=30,"0–30",IF(L{0}<=60,"31–60",'
                          'IF(L{0}<=90,"61–90","90+")))'.format(r))
        for col in (7, 8, 9, 10, 11):
            detail.cell(row=r, column=col).number_format = "#,##0.00"
    last = max(len(rows) + 1, 2)
    for col, width in zip("ABCDEFGHIJKLM", (12, 18, 28, 14, 30, 13, 14, 14, 14, 14,
                                             14, 9, 10)):
        detail.column_dimensions[col].width = width
    detail.freeze_panes = "A2"

    summary["A6"], summary["B6"], summary["C6"] = "Κλίμακα (ημέρες)", "Πλήθος", "Υπόλοιπο €"
    for cell in (summary["A6"], summary["B6"], summary["C6"]):
        cell.font, cell.fill = head, fill
    for i, (_, _, label) in enumerate(AGEING_BUCKETS):
        r = 7 + i
        summary.cell(row=r, column=1, value=label)
        summary.cell(row=r, column=2,
                     value='=COUNTIFS(Ανεξόφλητα!$M$2:$M${0},A{1})'.format(last, r))
        summary.cell(row=r, column=3,
                     value='=SUMIFS(Ανεξόφλητα!$K$2:$K${0},Ανεξόφλητα!$M$2:$M${0},A{1})'
                     .format(last, r))
        summary.cell(row=r, column=3).number_format = "#,##0.00"
    total_row = 7 + len(AGEING_BUCKETS)
    summary.cell(row=total_row, column=1, value="Σύνολο").font = Font(bold=True)
    summary.cell(row=total_row, column=2, value="=SUM(B7:B%d)" % (total_row - 1))
    summary.cell(row=total_row, column=3, value="=SUM(C7:C%d)" % (total_row - 1))
    summary.cell(row=total_row, column=3).number_format = "#,##0.00"
    summary.cell(row=total_row + 1, column=1, value="Έλεγχος με τις γραμμές")
    summary.cell(row=total_row + 1, column=3,
                 value="=C%d-SUM(Ανεξόφλητα!$K$2:$K$%d)" % (total_row, last))
    summary.column_dimensions["A"].width = 26
    summary.column_dimensions["B"].width = 14
    summary.column_dimensions["C"].width = 16

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def export_episodes_workbook(ctx, entity_code, filters=None):
    """The episode list as a workbook, exporting what the filters show (brief §7)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    episodes = list_episodes(ctx, entity_code, filters, limit=50000)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Καταχωρήσεις ΤΑΕΠ"

    headers = ["Αρ. Κοστολόγησης", "Αρ. Επεισοδίου", "Ημ/νία Εξέτασης", "Επώνυμο",
               "Όνομα", "Τύπος ταυτοπ.", "Αρ. ταυτοποίησης", "Μονάδα ΤΑΕΠ",
               "Κωδ. Κατηγορίας", "Οικονομική Κατηγορία",
               "ICD-10", "Διάγνωση",
               "Καταχωρήθηκε από", "Οριστικοποιήθηκε από",
               # The three inputs to the weight, and the weight. Off the clerk's screen
               # and off the patient's document since 22/10/2026 (Γιώτα), but the Μονάδα
               # asked in the same note to be sure the weight follows the ΟΑΥ algorithm,
               # and that cannot be checked from the weight alone.
               "Μέγ. Διαγν. Κατηγορία", "Μέγ. Θεραπ. Κατηγορία", "Βαρύτητα",
               "Κατηγοριοποίηση", "Τελικό Κόστος €", "Κατάσταση"]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3864")

    status_el = STATUS_EL
    for episode in episodes:
        total = money_from_db(episode["total_cost"])
        sheet.append([
            episode["costing_number"], episode["episode_number"],
            _format_datetime(episode["examination_at"]),
            episode["last_name"], episode["first_name"], episode["id_type"],
            episode["id_number"], episode["taep_unit_code"],
            episode["category_code"], episode["category_name"],
            episode["diagnosis_code"], episode["diagnosis_text"],
            user_label(ctx, episode["created_by"]),
            user_label(ctx, episode["finalised_by"]),
            _as_int(episode["max_investigation_category"]),
            _as_int(episode["max_treatment_category"]),
            _as_int(episode["weight"]),
            episode["band_label_el"],
            None if total is None else float(total),
            status_el.get(episode["status"], episode["status"]),
        ])

    last = sheet.max_row
    for row_index in range(2, last + 1):
        sheet[f"S{row_index}"].number_format = "#,##0.00"

    if last > 1:
        # A live total, so the figure in the workbook is auditable rather than pasted.
        sheet.cell(row=last + 2, column=18, value="Σύνολο").font = Font(bold=True)
        total_cell = sheet.cell(row=last + 2, column=19, value=f"=SUM(S2:S{last})")
        total_cell.font = Font(bold=True)
        total_cell.number_format = "#,##0.00"
        sheet.cell(row=last + 3, column=18, value="Καταχωρήσεις").font = Font(bold=True)
        sheet.cell(row=last + 3, column=19,
                   value=f"=COUNTA(A2:A{last})").font = Font(bold=True)

    for column, width in zip("ABCDEFGHIJKLMNOPQRST",
                             (20, 16, 18, 20, 18, 14, 18, 14, 14, 34,
                              10, 40, 20, 20, 14, 14, 10, 18, 16, 20)):
        sheet.column_dimensions[column].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:T{last}"

    return _workbook_bytes(workbook)


# ---------------------------------------------------------------------------
# Go-live readiness (Phase 4)
# ---------------------------------------------------------------------------

EXPECTED_COUNTS = {
    "taep_financial_category": 38,
    "taep_service": 125,
    "taep_weight_matrix": 15,
    "taep_unit": 8,
    "taep_tariff": 52,
    "taep_radiology_tariff": 305,
    "taep_country": 257,
    "taep_diagnosis": 10560,
}


# The flags the Μονάδα's rulings set, and which of them decide what a clerk can do.
# valid_for_ae and tariff_applies are read by the screens on every request; the other
# two are printed but do not yet change behaviour, so a drift there is worth saying and
# not worth blocking on.
CATEGORY_FLAGS = {
    "valid_for_ae": "blocker",
    "tariff_applies": "blocker",
    "requires_payer": "warning",
    "fee_status": "warning",
}


def category_flag_drift(ctx):
    """Where the live category rows disagree with seed/financial_categories.csv.

    seed() fills a table only when it is empty, which is right: it must never overwrite
    a correction somebody made on purpose. The cost is that a CSV corrected after the
    first install never reaches the server and nothing says so.

    That is how 30/10/2026 happened. Παναγιώτα Έλληνα reported that the extra-charges
    card does not open for 602 ΕΥΡΩΚΑΡΤΑ. The CSV has carried tariff_applies TRUE for
    600, 602 and 640 since the ruling of 22/09, and the screen has a single gate on that
    column, so the live row had to disagree. Nothing had looked.

    Returns (code, column, live_value, csv_value) tuples, empty when they agree. Names
    and codes are deliberately not compared: a difference there is a question for the
    Μονάδα, not drift to be reconciled.
    """
    path = os.path.join(SEED_DIR, "financial_categories.csv")
    if not os.path.exists(path):
        return []
    expected = {row["code_new"]: row for row in _read_seed("financial_categories.csv")}
    columns = sorted(CATEGORY_FLAGS)
    live = ctx["db_execute"](
        "SELECT code_new, %s FROM taep_financial_category" % ", ".join(columns),
        fetch=True) or []

    drift = []
    for row in live:
        want_row = expected.get(row["code_new"])
        if want_row is None:
            continue
        for column in columns:
            if column == "fee_status":
                want = (want_row[column] or "").strip() or None
                have = row[column]
            else:
                want = _bool(want_row[column])
                have = 1 if row[column] else 0
            if want != have:
                drift.append((row["code_new"], column, have, want))
    return drift


def diagnosis_text_drift(ctx, limit=None):
    """Diagnoses whose stored text no longer matches seed/icd10.csv.

    Same cause as category_flag_drift(): seed() fills a table only when it is empty, so
    a corrected catalogue never reaches a server that already holds one.

    It bit on 02/11/2026. The Μονάδα's file had 34 descriptions with a letter typed on
    the wrong keyboard — «Tριχομονάδωση» opening with a Latin T, «Οισοφάγος του Βarrett»
    with a Greek Β. Invisible on screen, because the letters are drawn identically, and
    fatal to the search: fold_greek() does not map between alphabets, so a clerk typing
    «Τριχ» in Greek never found that code at all.

    Returns (code, stored, csv) tuples. search_text is derived, so a row that differs
    needs it rebuilt as well — which is what tools/sync_diagnoses.py does.
    """
    if not os.path.exists(os.path.join(SEED_DIR, "icd10.csv")):
        return []
    expected = {row["code"]: row for row in _read_seed("icd10.csv")}
    live = ctx["db_execute"](
        "SELECT code, description_el, description_en FROM taep_diagnosis",
        fetch=True) or []
    drift = []
    for row in live:
        want = expected.get(row["code"])
        if want is None:
            continue
        if (row["description_el"] != want["description_el"]
                or (row["description_en"] or "") != (want["description_en"] or "")):
            drift.append((row["code"], row["description_el"], want["description_el"]))
            if limit and len(drift) >= limit:
                break
    return drift


def readiness_report(ctx, on_date=None):
    """Whether an installation is fit to issue costings. Returns a list of findings.

    Each finding is {level, check, detail}: 'blocker' means do not go live, 'warning'
    means go live knowing this. An empty list means ready.

    Written for the person doing the rollout, who needs to know whether THIS install is
    sound — not whether the code is correct, which the tests answer.
    """
    db = ctx["db_execute"]
    on_date = _as_date(on_date or dt.date.today())
    findings = []

    def add(level, check, detail):
        findings.append({"level": level, "check": check, "detail": detail})

    # 1. Schema
    for table in list(EXPECTED_COUNTS) + ["taep_episode", "taep_costing_result",
                                          "taep_costing_number", "taep_settlement",
                                          "taep_rate", "taep_episode_service",
                                          "taep_episode_tariff_line"]:
        try:
            db(f"SELECT 1 FROM {table} LIMIT 1", fetch=True)
        except Exception:
            add("blocker", "σχήμα", f"λείπει ο πίνακας {table_el(table)}")

    if any(f["check"] == "σχήμα" for f in findings):
        return findings        # nothing else can be checked without the tables

    # 2. Master data loaded, at the counts the source files hold
    for table, expected in EXPECTED_COUNTS.items():
        actual = db(f"SELECT COUNT(*) AS n FROM {table}", fetch=True)[0]["n"]
        if actual == 0 and table == "taep_diagnosis":
            # Not "the seed has not run": everything else is loaded, so it has. The
            # catalogue is the one seed file delivered by hand, because it is the
            # Μονάδα's translation and this repository is public.
            add("blocker", "δεδομένα",
                "ο κατάλογος διαγνώσεων ICD-10 δεν έχει φορτωθεί. Αντιγράψτε το "
                "icd10.csv στο seed/ και επανεκκινήστε — δείτε "
                "docs/deployment-runbook.md §1c. Χωρίς αυτόν δεν μπορεί να "
                "οριστικοποιηθεί καμία κοστολόγηση.")
        elif actual == 0:
            add("blocker", "δεδομένα",
                f"δεν έχουν φορτωθεί τα δεδομένα: {table_el(table)} — "
                f"δεν έχει εκτελεστεί το seed")
        elif actual != expected:
            add("warning", "δεδομένα",
                f"{table_el(table)}: {actual} γραμμές, αναμενόμενες {expected}")

    # 2b. The category flags in the table must still agree with the CSV the rulings
    # produced. Same shape as the weight-matrix check below, and for the same reason:
    # the behaviour lives in a column, so a column that has drifted is a silent change
    # of rule.
    for code, column, have, want in category_flag_drift(ctx):
        add(CATEGORY_FLAGS[column], "κατηγορίες",
            f"{code}: {column} = {have} στη βάση, {want} στο CSV των αποφάσεων — "
            f"τρέξτε tools/check_category_flags.py")

    # 2c. The catalogue text must still match the file it was seeded from. A corrected
    # description that never reached the server is invisible — the letters are drawn
    # identically — and it breaks the search for that code, silently.
    stale = diagnosis_text_drift(ctx, limit=6)
    if stale:
        codes = ", ".join(code for code, _stored, _want in stale[:5])
        add("blocker", "δεδομένα",
            f"διαγνώσεις με παλιό κείμενο σε σχέση με το icd10.csv ({codes}"
            f"{'…' if len(stale) > 5 else ''}) — η αναζήτηση δεν τις βρίσκει. "
            f"Τρέξτε tools/sync_diagnoses.py")

    # 3. The weight matrix in the table must still agree with the algorithm
    rows = db("SELECT investigation_category i, treatment_category t, weight "
              "FROM taep_weight_matrix", fetch=True) or []
    if {(r["i"], r["t"]): r["weight"] for r in rows} != WEIGHT_MATRIX:
        add("blocker", "αλγόριθμος",
            "ο πίνακας βαρύτητας στη βάση διαφέρει από τον αλγόριθμο στον κώδικα")

    # 4. Rates in force today
    scale = weight_scale_overview(ctx, on_date)
    missing = [str(row["weight"]) for row in scale if row["amount"] is None]
    if missing:
        add("blocker", "τιμές",
            f"δεν υπάρχει ποσό σε ισχύ για τη βαρύτητα {', '.join(missing)}")

    unconfirmed = [row["code"] for row in rate_overview(ctx, on_date)
                   if row["fee_state"] == RATE_STATE_UNCONFIRMED]
    if unconfirmed:
        add("blocker", "τέλη εγγραφής",
            f"δεν έχει οριστεί τέλος εγγραφής για τις κατηγορίες "
            f"{', '.join(unconfirmed)} — οι κοστολογήσεις τους θα μπλοκάρουν")

    # 5. No overlapping rate periods — the check MySQL cannot enforce for us
    for problem in verify_rate_periods(ctx):
        add("blocker", "επικάλυψη τιμών", problem["detail"])

    # 6. Units: a number each, no duplicates, and a host that resolves today
    units = db("SELECT unit_code, name_el, taep_number, host_entity_code "
               "FROM taep_unit WHERE active=1", fetch=True) or []
    numbers = [u["taep_number"] for u in units]
    if len(numbers) != len(set(numbers)):
        add("blocker", "μονάδες ΤΑΕΠ", "δύο μονάδες μοιράζονται τον ίδιο κωδικό")
    for unit in units:
        if not (unit["taep_number"] or "").strip():
            add("blocker", "μονάδες ΤΑΕΠ",
                f"η μονάδα {unit['unit_code']} δεν έχει κωδικό αριθμού κοστολόγησης")
    hosted = {u["unit_code"] for entity in {u["host_entity_code"] for u in units}
              for u in unit_for_entity(ctx, entity, on_date)}
    for unit in units:
        if unit["unit_code"] not in hosted:
            add("warning", "μονάδες ΤΑΕΠ",
                f"η μονάδα {unit['unit_code']} δεν φιλοξενείται σε κανένα "
                f"νοσηλευτήριο στις {on_date} — ελέγξτε τις ημερομηνίες ισχύος")

    # 7. Tariff rows that cannot be priced
    unresolved = db("SELECT code, load_status FROM taep_tariff "
                    "WHERE active=1 AND load_status NOT IN ('OK','SPLIT')",
                    fetch=True) or []
    if unresolved:
        add("warning", "τιμοκατάλογος",
            f"{len(unresolved)} ενεργές γραμμές χωρίς δομημένη τιμή: "
            f"{', '.join(r['code'] for r in unresolved[:6])}")

    # 8. Costing-number sequences must have no gaps
    for unit in units:
        issued = db("""SELECT sequence_number FROM taep_costing_number
                       WHERE unit_code=%s ORDER BY sequence_number""",
                    (unit["unit_code"],), fetch=True) or []
        sequences = [int(r["sequence_number"]) for r in issued]
        if sequences and sequences != list(range(1, len(sequences) + 1)):
            add("blocker", "αριθμοί κοστολόγησης",
                f"η σειρά της μονάδας {unit['unit_code']} έχει κενά")

    # 9. Episodes finalised without a number, or numbered without being finalised
    orphans = db("""SELECT COUNT(*) AS n FROM taep_episode
                    WHERE status='FINALISED' AND (costing_number IS NULL
                          OR costing_number='')""", fetch=True)[0]["n"]
    if orphans:
        add("blocker", "ακεραιότητα",
            f"{orphans} οριστικοποιημένες κοστολογήσεις χωρίς αριθμό")

    premature = db("""SELECT COUNT(*) AS n FROM taep_episode
                      WHERE costing_number IS NOT NULL AND costing_number <> ''
                            AND status NOT IN ('FINALISED','CANCELLED')""",
                   fetch=True)[0]["n"]
    if premature:
        add("blocker", "ακεραιότητα",
            f"{premature} μη οριστικοποιημένες κοστολογήσεις με αριθμό")

    return findings


def readiness_summary(findings):
    """One line per level, for a log or a status page."""
    blockers = [f for f in findings if f["level"] == "blocker"]
    warnings = [f for f in findings if f["level"] == "warning"]
    if not findings:
        return "Έτοιμο για παραγωγική λειτουργία."
    parts = []
    if blockers:
        parts.append(f"{len(blockers)} εμπόδια")
    if warnings:
        parts.append(f"{len(warnings)} προειδοποιήσεις")
    return "Δεν είναι έτοιμο: " + ", ".join(parts) if blockers else \
           "Έτοιμο με " + ", ".join(parts) + "."


# ---------------------------------------------------------------------------
# 3. ROUTES — Phase 2, the clerk path
# ---------------------------------------------------------------------------
#
# Flask is imported inside register() on purpose. The costing engine above must stay
# unit-testable with no framework installed (brief §2), and a module-level import would
# make importing taep at all require Flask.

PERMISSIONS = {
    # Read-only, for the cashier at the till: scan the printed number, see what is owed,
    # take payment. Never creates, prices, finalises or cancels anything.
    "view": "taep.view",
    "create": "taep.create",
    "finalise": "taep.finalise",
    "cancel": "taep.cancel",
    "rates": "taep.rates",
    # Deleting a costing has its own key rather than riding on taep.admin, which is the
    # broadest one in the module. Deletion is the most consequential action behind it —
    # the only one that removes a record — and the eFinance session's point (23/10/2026)
    # stands: it should be possible to grant delete to one person without handing over
    # module administration as well. Cancellation is the normal route and is unaffected.
    "delete": "taep.delete",
    "admin": "taep.admin",
    # Recording money received or returned (audit Β1/Β2, 19/11/2026). Its own key so
    # the cashier, who holds only taep.view, can be granted it without being able to
    # create or price anything. taep.create may record too.
    "payments": "taep.payments",
}

# Everything the module asks of its host. Written down because the module now runs under
# two hosts — eFinance and standalone/host.py — and a key quietly added here would break
# the other one at the first request rather than at import.
REQUIRED_CTX_KEYS = (
    "db_execute",            # %s placeholders, dict rows, commits per call
    "login_required",        # decorator
    "permission_required",   # decorator factory, takes a permission key
    "has_permission",        # key -> bool
    "user_entity",           # the signed-in user's hospital code, or None for central
    "can_access_entity",     # code -> bool
    "log_activity",          # (entity_type, entity_id, action, details)
)

# Supplied if the host has it, never required. The module stores user ids and must not
# query a host's user table — every table it touches starts with taep_, and a test holds
# that line. But the Μονάδα's reports are read by people, and "#7 entered this costing"
# is not a report (Γιώτα 22/10/2026, admin reports per user). A host that can turn an id
# into a name says so here; one that cannot gets "#7" and nothing breaks.
OPTIONAL_CTX_KEYS = (
    "user_label",            # user_id -> display name
)

# The brief §8 lists five roles. They are permission keys here, not new roles:
# eFinance already has roles, a role_permissions table and a user-administration
# screen, so a second set would be two places to get wrong. Add these to eFinance's
# PERMISSIONS_CATALOG and grant them to whichever existing roles the Μονάδα decides.
#
#   taep.create    κωδικοποιητής — create, edit own draft, calculate, print, list
#   taep.finalise  allocate a costing number and lock the episode
#   taep.cancel    hospital_admin — cancel a finalised costing, reason mandatory
#   taep.rates     rates_admin — rates and tariffs, no clinical data
#   taep.admin     system_admin
PERMISSIONS_CATALOG_EL = {
    "taep.view": "ΤΑΕΠ — αναζήτηση και προβολή κοστολόγησης",
    "taep.create": "ΤΑΕΠ — καταχώρηση και κοστολόγηση",
    "taep.finalise": "ΤΑΕΠ — οριστικοποίηση και εκτύπωση",
    # Retired 23/10/2026: cancellation became an administrator action and no route
    # reads this key any more. Kept in the catalogue so a role that still carries it
    # does not point at a key eFinance has never heard of; remove it from
    # PERMISSIONS_CATALOG when the roles have been cleaned up.
    "taep.cancel": "ΤΑΕΠ — ακύρωση κοστολόγησης (δεν χρησιμοποιείται πλέον)",
    "taep.rates": "ΤΑΕΠ — διαχείριση τιμών και τιμοκαταλόγου",
    "taep.delete": "ΤΑΕΠ — διαγραφή κοστολόγησης",
    "taep.admin": "ΤΑΕΠ — διαχείριση συστήματος",
    "taep.payments": "ΤΑΕΠ — καταχώριση εισπράξεων και επιστροφών",
}


def _form_date(value):
    """A stored date as an <input type=date> wants it: YYYY-MM-DD, or empty."""
    value = _as_date(value)
    return value.strftime("%Y-%m-%d") if value else ""


def _form_datetime(value):
    """A stored timestamp as <input type=datetime-local> wants it.

    The seconds must go: Chrome silently ignores a value it cannot parse, which would
    blank the field and look like the edit screen had lost the time.
    """
    if value is None or value == "":
        return ""
    if isinstance(value, str):
        value = _parse_datetime(value)
    return value.strftime("%Y-%m-%dT%H:%M") if value else ""


def _parse_date(raw):
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError:
        raise CostingError("BAD_DATE", f"Μη έγκυρη ημερομηνία «{raw}».")


def _parse_datetime(raw):
    raw = (raw or "").strip().replace("T", " ")
    if not raw:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M"):
        try:
            return dt.datetime.strptime(raw, fmt)
        except ValueError:
            continue
    raise CostingError("BAD_DATETIME", f"Μη έγκυρη ημερομηνία και ώρα «{raw}».")


def _form_to_episode(form):
    """Map the posted form onto episode fields, parsing dates and times."""
    data = {field: (form.get(field) or "").strip() or None
            for field in EPISODE_FIELDS}
    data["date_of_birth"] = _parse_date(form.get("date_of_birth"))
    data["id_expiry"] = _parse_date(form.get("id_expiry"))
    for field in ("admission_at", "examination_at", "discharge_at"):
        data[field] = _parse_datetime(form.get(field))
    category = (form.get("financial_category_id") or "").strip()
    data["financial_category_id"] = int(category) if category.isdigit() else None
    # An unticked checkbox is absent from the post, which is not the same as a field the
    # clerk left blank: absent means "no".
    data["deposit_confirmed"] = 1 if form.get("deposit_confirmed") else 0
    for tick in ("declaration_signed", "card_copy_kept", "admitted_to_ward",
                 "details_unavailable"):
        data[tick] = 1 if form.get(tick) else 0
    if not data["details_unavailable"]:
        data["details_unavailable_reason"] = None
    # diagnosis_text is filled from the catalogue by the caller, never from the post: a
    # description that arrived with the form could say anything.
    data["diagnosis_text"] = None
    return data


def _tariff_line(ctx, code, cpt=None, quantity="1", hours="", consumables="",
                 note=None):
    """One TariffLine, priced from the master rows rather than from what was posted.

    Shared by the form and by the rebuild of stored lines, so a revision of a finalised
    costing is priced by exactly the code that priced it the first time. The amounts
    always come from taep_tariff and taep_radiology_tariff — never from the request.
    """
    db = ctx["db_execute"]
    code = (code or "").strip()
    if not code:
        return _radiology_only_line(ctx, cpt, quantity)
    rows = db("""SELECT code, description_el, price_type, base_amount, hourly_amount
                 FROM taep_tariff WHERE code=%s AND active=1""", (code,), fetch=True)
    if not rows:
        raise CostingError("UNKNOWN_TARIFF",
                           f"Ο κωδικός τιμοκαταλόγου «{code}» δεν βρέθηκε.")
    tariff = rows[0]

    cpt = (cpt or "").strip() or None
    cpt_price = None
    if cpt:
        cpt_rows = db("""SELECT price_eur, description_el, description_en
                           FROM taep_radiology_tariff
                         WHERE cpt_code=%s AND active=1""", (cpt,), fetch=True)
        if not cpt_rows:
            raise CostingError("UNKNOWN_CPT",
                               f"Ο κωδικός CPT «{cpt}» δεν βρέθηκε.")
        cpt_price = money_from_db(cpt_rows[0]["price_eur"])

    quantity_raw = str(quantity or "1").strip()
    hours_raw = str(hours or "").strip()
    consumables_raw = str(consumables or "").strip()

    # The examination is named in the line's description, which is what the printed
    # costing shows. Since 12/11/2026 a charge with its own price can carry an
    # examination too and the row costs both, so a description naming only the charge
    # would print a sum nobody could trace. A newline separates the two, so the PDF can
    # print the examination on its own line instead of losing it to the 78-character cut.
    description = tariff["description_el"]
    if cpt:
        description = "%s\n%s — %s" % (
            description, cpt,
            cpt_rows[0]["description_el"] or cpt_rows[0]["description_en"])

    return TariffLine(
        tariff_code=tariff["code"],
        description=description,
        price_type=tariff["price_type"],
        base_amount=money_from_db(tariff["base_amount"]) or Decimal("0.00"),
        hourly_amount=money_from_db(tariff["hourly_amount"]),
        quantity=int(quantity_raw) if quantity_raw.isdigit() else 0,
        hours=Decimal(hours_raw) if hours_raw else None,
        consumables_amount=Decimal(consumables_raw) if consumables_raw else None,
        consumables_note=(note or None) or None,
        radiology_cpt=cpt,
        radiology_price=cpt_price,
    )


def _radiology_only_line(ctx, cpt, quantity="1"):
    """A costing line carrying an examination and no ΤΑΕΠ charge code."""
    cpt = (cpt or "").strip()
    rows = ctx["db_execute"](
        """SELECT cpt_code, description_el, description_en, price_eur
             FROM taep_radiology_tariff WHERE cpt_code=%s AND active=1""",
        (cpt,), fetch=True) if cpt else None
    if not rows:
        raise CostingError("UNKNOWN_CPT", f"Ο κωδικός CPT «{cpt}» δεν βρέθηκε.")
    exam = rows[0]
    quantity_raw = str(quantity or "1").strip()
    return TariffLine(
        tariff_code="",
        description="%s — %s" % (exam["cpt_code"],
                                 exam["description_el"] or exam["description_en"]),
        price_type=RADIOLOGY_ONLY,
        quantity=int(quantity_raw) if quantity_raw.isdigit() else 0,
        radiology_cpt=exam["cpt_code"],
        radiology_price=money_from_db(exam["price_eur"]),
    )


def tariff_lines_for_episode(ctx, episode_id):
    """Rebuild the stored tariff lines, for a recalculation that has no form behind it."""
    return [_tariff_line(ctx, row["tariff_code"], row["radiology_cpt"],
                         row["quantity"], row["hours"], row["consumables_amount"],
                         row["consumables_note"])
            for row in get_episode_tariff_lines(ctx, episode_id)
            if row["tariff_code"] or row["radiology_cpt"]]


def _tariff_lines_from_form(ctx, form):
    """Build TariffLine objects from the posted tariff rows."""
    db = ctx["db_execute"]
    lines = []
    codes = form.getlist("tariff_code")
    quantities = form.getlist("tariff_quantity")
    hours = form.getlist("tariff_hours")
    consumables = form.getlist("tariff_consumables")
    notes = form.getlist("tariff_note")
    cpts = form.getlist("tariff_cpt")

    def at(values, i, default=""):
        return values[i] if i < len(values) else default

    for i, code in enumerate(codes):
        if not ((code or "").strip() or (at(cpts, i) or "").strip()):
            continue
        lines.append(_tariff_line(ctx, code, at(cpts, i), at(quantities, i, "1"),
                                  at(hours, i), at(consumables, i), at(notes, i)))
    return lines


def _tariff_rows_from_form(form):
    """The posted tariff rows as the screen's template reads them.

    Not TariffLine objects: this exists to put a REFUSED calculation back on the screen
    with the clerk's own rows still in it, so the shape has to match what the stored
    rows look like to the template. price_type comes from the row's own option in the
    posted form — the hidden/shown inputs depend on it — and the money columns are
    empty, because nothing was priced.
    """
    codes = form.getlist("tariff_code")
    cpts = form.getlist("tariff_cpt")
    quantities = form.getlist("tariff_quantity")
    hours = form.getlist("tariff_hours")
    consumables = form.getlist("tariff_consumables")
    notes = form.getlist("tariff_note")
    types = form.getlist("tariff_price_type")

    def at(values, i, default=""):
        return values[i] if i < len(values) else default

    rows = []
    for i, code in enumerate(codes):
        if not ((code or "").strip() or (at(cpts, i) or "").strip()):
            continue
        rows.append({
            "tariff_code": code.strip(),
            "price_type": at(types, i) or None,
            "radiology_cpt": at(cpts, i) or None,
            "quantity": at(quantities, i, "1") or "1",
            "hours": at(hours, i) or None,
            "consumables_amount": at(consumables, i) or None,
            "consumables_note": at(notes, i) or None,
            "line_total": None,
            "suppressed": 0,
        })
    return rows


def store_tariff_lines(ctx, episode_id, lines, costed, user_id):
    """Persist the tariff lines with a description snapshot and the computed total."""
    db = ctx["db_execute"]
    now = dt.datetime.now()
    db("DELETE FROM taep_episode_tariff_line WHERE episode_id=%s", (episode_id,))
    rows = []
    for line, priced in zip(lines, costed):
        tariff = db("SELECT id FROM taep_tariff WHERE code=%s", (line.tariff_code,),
                    fetch=True)
        rows.append((episode_id, tariff[0]["id"] if tariff else None,
                     line.radiology_cpt, (line.description or "")[:500], line.quantity,
                     None if line.hours is None else str(line.hours),
                     None if line.consumables_amount is None
                     else str(line.consumables_amount),
                     line.consumables_note, str(priced.line_total),
                     1 if priced.suppressed else 0, user_id, now))
    _insert_many(db, "taep_episode_tariff_line",
                 ["episode_id", "tariff_id", "radiology_cpt", "description_snapshot",
                  "quantity", "hours", "consumables_amount", "consumables_note",
                  "line_total", "suppressed", "added_by", "added_at"], rows)


def list_tariff_catalogue(ctx):
    """The ΤΑΕΠ extra-charges catalogue, grouped the way the Μονάδα's sheet groups it.

    Four of these codes price by anatomical site rather than by themselves
    (`tariff_lookup`): Ακτινογραφία, Υπερηχογράφημα, Αξονική and Μαγνητική τομογραφία.
    They are worth nothing until an examination is chosen from the radiology price list,
    which is why selecting MRI among the diagnostic interventions added no money
    (Γιώτα, 22/10/2026) — the interventions decide the weight, not the charge.
    """
    rows = ctx["db_execute"](
        """SELECT code, description_el, group_el, tier_label_el, price_type,
                  base_amount, hourly_amount, price_raw, load_status
           FROM taep_tariff WHERE active=1
           ORDER BY group_el, code""", fetch=True) or []
    grouped = {}
    for row in rows:
        grouped.setdefault(row["group_el"] or "—", []).append(row)
    return grouped


def list_radiology_tariff(ctx):
    return ctx["db_execute"](
        """SELECT cpt_code, description_el, description_en, group_en, price_eur
           FROM taep_radiology_tariff WHERE active=1
           ORDER BY group_en, cpt_code""", fetch=True) or []


def get_episode_tariff_lines(ctx, episode_id):
    """The stored lines, as the form posted them, so a recalculation does not lose them.

    The table keeps tariff_id; the form speaks in codes. Joining here rather than in the
    template means one place knows that.
    """
    return ctx["db_execute"](
        """SELECT l.id, t.code AS tariff_code, t.description_el, t.price_type,
                  l.radiology_cpt, l.quantity, l.hours, l.consumables_amount,
                  l.consumables_note, l.line_total, l.suppressed
           FROM taep_episode_tariff_line l
           LEFT JOIN taep_tariff t ON t.id = l.tariff_id
           WHERE l.episode_id = %s
           ORDER BY l.id""", (episode_id,), fetch=True) or []


def price_episode(ctx, episode_id, tariff_lines=(), episode=None, services=None):
    """Calculate an episode from what is stored plus any tariff lines supplied.

    One place builds a CostingResult for an episode, so the costing screen, the
    finalisation check and the PDF can never disagree about the number.

    `episode` prices a proposed version instead of the stored one, without writing it.
    revise_finalised_episode uses it to find out whether a correction can be priced
    *before* committing to it — see the note there.

    `services` does the same for the service list, which is what a revision of the
    services needs: the new total has to be known before the old one is replaced.
    """
    if episode is None:
        episode = get_episode(ctx, episode_id)
    if episode is None:
        raise CostingError("EPISODE_NOT_FOUND", "Η καταχώρηση δεν βρέθηκε.")

    examination = episode["examination_at"]
    on_date = _as_date(examination) if examination else dt.date.today()
    category = get_category(ctx, episode["financial_category_id"])
    rates = rates_in_force(ctx, episode["financial_category_id"], on_date,
                           episode["entity_code"])
    if services is None:
        services = get_services(ctx, get_episode_service_codes(ctx, episode_id))
    return calculate(services, rates, tariff_lines,
                     financial_category_code=category["code_new"] if category else None,
                     service_date=on_date)


def record_parallel_check(ctx, episode_id, manual_amount, user_id, note=None):
    """Record what the episode would have cost priced by hand.

    One figure per episode; recording again replaces it, because a clerk correcting
    their own arithmetic is the normal case and a second row would make the count of
    differences wrong.
    """
    episode = get_episode(ctx, episode_id)
    if episode is None:
        raise CostingError("EPISODE_NOT_FOUND", "Η καταχώρηση δεν βρέθηκε.")
    if episode["status"] != "FINALISED":
        raise CostingError(
            "NOT_FINALISED",
            "Η παράλληλη καταγραφή γίνεται μόνο σε οριστικοποιημένη κοστολόγηση.")

    try:
        amount = money(Decimal(str(manual_amount).replace(",", ".").strip()))
    except Exception:
        raise CostingError("BAD_MANUAL_AMOUNT",
                           "Το χειρόγραφο ποσό δεν είναι έγκυρος αριθμός.")
    if amount < 0:
        raise CostingError("BAD_MANUAL_AMOUNT",
                           "Το χειρόγραφο ποσό δεν μπορεί να είναι αρνητικό.")

    db = ctx["db_execute"]
    now = dt.datetime.now()
    db("DELETE FROM taep_parallel_check WHERE episode_id=%s", (episode_id,))
    db("""INSERT INTO taep_parallel_check
          (episode_id, manual_amount, recorded_by, recorded_at, note_el)
          VALUES (%s,%s,%s,%s,%s)""",
       (episode_id, str(amount), user_id, now, (note or "").strip() or None))
    ctx["log_activity"]("taep_episode", episode_id, "PARALLEL_RECORDED",
                        f"Χειρόγραφο ποσό {amount}")
    return amount


def resolve_parallel_check(ctx, episode_id, resolution, user_id):
    """Record why a difference arose. The brief requires every one investigated."""
    text = (resolution or "").strip()
    if not text:
        raise CostingError("NO_RESOLUTION",
                           "Χρειάζεται αιτιολογία για τη διαφορά.")
    db = ctx["db_execute"]
    rows = db("SELECT id FROM taep_parallel_check WHERE episode_id=%s",
              (episode_id,), fetch=True)
    if not rows:
        raise CostingError("NO_PARALLEL_CHECK",
                           "Δεν υπάρχει χειρόγραφο ποσό για αυτή την καταχώρηση.")
    db("""UPDATE taep_parallel_check SET resolution_el=%s, resolved_by=%s,
          resolved_at=%s WHERE episode_id=%s""",
       (text, user_id, dt.datetime.now(), episode_id))
    ctx["log_activity"]("taep_episode", episode_id, "PARALLEL_RESOLVED", text[:200])


def _inclusive_end(value):
    """A date filter's upper bound, covering the whole of that day.

    «Έως 28/10» means everything that happened on the 28th, but examination_at is a
    date AND time, so comparing it with the bare date compares it with midnight and
    drops the entire day — a filter for one day found nothing at all. Reported by the
    eFinance session, 29/10/2026, and reproduced before changing anything.

    A value that already carries a time is left alone: somebody who asked for
    "up to 14:00" meant it.
    """
    text = str(value or "").strip()
    if len(text) == 10 and text.count("-") == 2:
        return text + " 23:59:59"
    return text or None


def parallel_run_rows(ctx, entity_code, date_from=None, date_to=None):
    """Finalised episodes with their hand-priced figure beside the tool's."""
    where = ["e.entity_code = %s", "e.status = 'FINALISED'"]
    params = [entity_code]
    if date_from:
        where.append("e.examination_at >= %s")
        params.append(date_from)
    if date_to:
        where.append("e.examination_at <= %s")
        params.append(_inclusive_end(date_to))

    rows = ctx["db_execute"](
        f"""SELECT e.id, e.costing_number, e.examination_at, e.taep_unit_code,
                   e.last_name, e.first_name,
                   c.code_new AS category_code, r.weight, r.total_cost,
                   p.manual_amount, p.note_el, p.resolution_el,
                   p.recorded_at, p.resolved_at
            FROM taep_episode e
            LEFT JOIN taep_financial_category c ON e.financial_category_id = c.id
            LEFT JOIN taep_costing_result r ON r.episode_id = e.id
            LEFT JOIN taep_parallel_check p ON p.episode_id = e.id
            WHERE {' AND '.join(where)}
            ORDER BY e.examination_at, e.id""", tuple(params), fetch=True) or []

    out = []
    for row in rows:
        tool = money_from_db(row["total_cost"])
        manual = money_from_db(row["manual_amount"])
        difference = None if (tool is None or manual is None) else money(manual - tool)
        out.append(dict(
            row, tool_amount=tool, manual=manual, difference=difference,
            # Exact, not a tolerance. A cent apart is a difference worth a sentence.
            differs=bool(difference is not None and difference != Decimal("0.00")),
            recorded=manual is not None,
            resolved=bool((row["resolution_el"] or "").strip()),
        ))
    return out


def parallel_run_summary(rows, required_days=14, on_date=None):
    """Whether the parallel run has done its job yet (brief §15).

    The gate is not "two weeks have passed". It is that every episode in the window was
    priced both ways and every difference was explained. A fortnight with three
    unexplained differences has not proved anything.
    """
    dates = sorted({_as_date(r["examination_at"]) for r in rows
                    if r["examination_at"]} - {None})
    days = len(dates)
    recorded = [r for r in rows if r["recorded"]]
    differences = [r for r in recorded if r["differs"]]
    unexplained = [r for r in differences if not r["resolved"]]
    missing = [r for r in rows if not r["recorded"]]

    blockers = []
    if days < required_days:
        blockers.append(
            f"Η παράλληλη λειτουργία καλύπτει {days} ημέρες από τις "
            f"{required_days} που απαιτούνται.")
    if missing:
        blockers.append(
            f"{len(missing)} κοστολογήσεις δεν έχουν χειρόγραφο ποσό.")
    if unexplained:
        blockers.append(
            f"{len(unexplained)} διαφορές δεν έχουν διερευνηθεί.")

    return {
        "episodes": len(rows),
        "recorded": len(recorded),
        "missing": len(missing),
        "differences": len(differences),
        "unexplained": len(unexplained),
        "days": days,
        "required_days": required_days,
        "blockers": blockers,
        "ready": not blockers,
        "largest": max((abs(r["difference"]) for r in differences),
                       default=Decimal("0.00")),
    }


# Internal audit, finding Α1 (answered 19/11/2026): nothing showed a costing that was
# started and never completed. A DRAFT or CALCULATED episode older than this is listed
# as unfinished. 24 hours is an assumption: one full set of shifts has passed, so the
# patient has almost certainly left.
UNFINISHED_AFTER_HOURS = 24


def _unfinished_cutoff():
    return dt.datetime.now() - dt.timedelta(hours=UNFINISHED_AFTER_HOURS)


def count_unfinished(ctx, entity_code):
    """How many costings in these hospitals were started and not finalised in time."""
    codes = [entity_code] if isinstance(entity_code, str) else list(entity_code)
    if not codes:
        return 0
    rows = ctx["db_execute"](
        """SELECT COUNT(*) AS n FROM taep_episode
            WHERE entity_code IN (%s) AND status IN ('DRAFT', 'CALCULATED')
              AND created_at <= %%s""" % ", ".join(["%s"] * len(codes)),
        tuple(codes) + (_unfinished_cutoff(),), fetch=True)
    return int(rows[0]["n"] or 0) if rows else 0


def list_episodes(ctx, entity_code, filters=None, limit=200):
    """Screen 3, scoped to the hospitals the user may see.

    A Λεμεσός clerk never sees a Λευκωσία episode. `entity_code` may be one code or a
    list of them: a user assigned to several hospitals is entitled to all of them, and
    showing only the first under-reported their own work — they could already open any
    of the others by costing number, so the narrow list was inconsistent rather than
    safe (reported by the eFinance session, 22–23/10/2026).
    """
    filters = filters or {}
    codes = [entity_code] if isinstance(entity_code, str) else list(entity_code)
    if not codes:
        return []
    where = ["e.entity_code IN (%s)" % ", ".join(["%s"] * len(codes))]
    params = list(codes)

    if filters.get("date_from"):
        where.append("e.examination_at >= %s")
        params.append(filters["date_from"])
    if filters.get("date_to"):
        where.append("e.examination_at <= %s")
        params.append(_inclusive_end(filters["date_to"]))
    if filters.get("category_id"):
        where.append("e.financial_category_id = %s")
        params.append(filters["category_id"])
    if filters.get("id_number"):
        where.append("e.id_number = %s")
        params.append(filters["id_number"].strip())
    if filters.get("status"):
        where.append("e.status = %s")
        params.append(filters["status"])
    if filters.get("unfinished"):
        where.append("e.status IN ('DRAFT', 'CALCULATED') AND e.created_at <= %s")
        params.append(_unfinished_cutoff())

    return ctx["db_execute"](
        f"""SELECT e.id, e.costing_number, e.episode_number, e.examination_at,
                   e.first_name, e.last_name, e.id_type, e.id_number, e.status,
                   e.taep_unit_code, e.entity_code, e.diagnosis_code, e.diagnosis_text,
                   c.code_new AS category_code,
                   c.name_el AS category_name, r.weight, r.total_cost,
                   r.max_investigation_category, r.max_treatment_category,
                   r.band_label_el, e.created_by, e.revision,
                   -- Who finalised it. There is no finalised_by column and there does
                   -- not need to be: the number ledger records who the number was
                   -- allocated to, which is the same act.
                   n.allocated_by AS finalised_by
            FROM taep_episode e
            LEFT JOIN taep_financial_category c ON e.financial_category_id = c.id
            LEFT JOIN taep_costing_result r ON r.episode_id = e.id
            LEFT JOIN taep_costing_number n ON n.episode_id = e.id
            WHERE {' AND '.join(where)}
            ORDER BY e.examination_at DESC, e.id DESC
            LIMIT {int(limit)}""", tuple(params), fetch=True) or []


def register(app, ctx):
    """Register the ΤΑΕΠ routes. Called by eFinance at boot."""
    from flask import (abort, flash, jsonify, redirect, render_template, request,
                       session, url_for, Response)

    db = ctx["db_execute"]
    login_required = ctx["login_required"]
    permission_required = ctx["permission_required"]
    has_permission = ctx.get("has_permission")

    # Everything the templates need from a host, defaulted so the module can be hosted
    # by anything that supplies ctx. setdefault throughout: eFinance already provides
    # t() and has_permission(), and its versions must win — a module must not quietly
    # replace its host's translation function.
    #
    # Money is formatted in one place, in the Greek convention, so no template can
    # invent its own and no total can print differently from the PDF.
    app.jinja_env.filters.setdefault("eur", format_eur)
    # No translation table outside eFinance: the Greek is the key, so returning it
    # unchanged is the correct identity rather than a stub.
    app.jinja_env.globals.setdefault("t", lambda text: text)
    # Greek for the codes the screens used to print raw (29/10/2026). Filters rather
    # than lookups in the template, so one place decides and an unknown code falls back
    # to itself instead of rendering blank.
    app.jinja_env.filters.setdefault(
        "status_el", lambda code: STATUS_EL.get(code, code))
    app.jinja_env.filters.setdefault(
        "rate_type_el", lambda code: RATE_TYPE_EL.get(code, code))
    app.jinja_env.filters.setdefault(
        "tariff_field_el", lambda name: TARIFF_FIELD_EL.get(name, name))
    app.jinja_env.filters.setdefault("table_el", table_el)
    app.jinja_env.filters.setdefault(
        "user_el", lambda user_id: user_label(ctx, user_id))
    if ctx.get("has_permission") is not None:
        app.jinja_env.globals.setdefault("has_permission", ctx["has_permission"])

    def user_id():
        return session.get("user_id")

    def active_entity():
        entity = ctx["user_entity"]()
        if not entity:
            abort(403)
        return entity

    def resolve_diagnosis(data, errors):
        """Turn the posted code into a code plus the catalogue's own description.

        A code the catalogue does not know is refused rather than stored: a diagnosis
        nobody can look up is worse than none, and the Μονάδα made it mandatory so that
        the record means something.
        """
        code = (data.get("diagnosis_code") or "").strip()
        if not code:
            data["diagnosis_code"] = None
            data["diagnosis_text"] = None
            return
        found = get_diagnosis(ctx, code)
        if found is None:
            errors.append("Η διάγνωση «%s» δεν βρέθηκε στον κατάλογο ICD-10." % code)
            return
        data["diagnosis_code"] = found["code"]
        data["diagnosis_text"] = found["description_el"]

    def may_edit(episode):
        """Γιώτα, 22/10/2026: a ΤΑΕΠ user may edit every field, "μόνο για κοστολογήσεις
        που έχουν γίνει από τον ίδιο". An administrator may edit any of them.

        Viewing is not narrowed by this: the list stays the hospital's, so a colleague
        can answer a patient at the desk. Only changing a figure is personal.
        """
        if has_permission is not None and has_permission(PERMISSIONS["admin"]):
            return True
        return episode["created_by"] == user_id()

    def permission_any(*keys):
        """Accept any one of several permissions.

        eFinance's permission_required takes a single key and bounces a failure to the
        dashboard. There is no equivalent landing page inside this module — someone
        without taep.view may not see the list either — so this answers 403 rather than
        redirecting them into a loop.
        """
        from functools import wraps

        def decorator(view):
            @wraps(view)
            def wrapper(*args, **kwargs):
                # Fail closed. has_permission is part of the ctx contract, but if a host
                # ever omits it the right answer is a visible 403 on the read screens,
                # not patient data shown to anyone with a session.
                if has_permission is not None and any(has_permission(k) for k in keys):
                    return view(*args, **kwargs)
                abort(403)
            return wrapper
        return decorator

    # Read-only screens: the clerk who enters costings and the cashier who reads them
    # both reach these. Everything that writes stays on its own key.
    READ = (PERMISSIONS["view"], PERMISSIONS["create"])

    def episode_or_404(episode_id):
        """Hospital scoping returns 404, not 403 — brief §13. A Limassol clerk must
        not learn that a Nicosia episode exists."""
        episode = get_episode(ctx, episode_id)
        if episode is None or not ctx["can_access_entity"](episode["entity_code"]):
            abort(404)
        return episode

    # -- Screen 1: Νέα Καταχώρηση ------------------------------------------
    @app.route("/taep/nea", methods=["GET", "POST"])
    @login_required
    @permission_required(PERMISSIONS["create"])
    def taep_new():
        entity = active_entity()
        # Every unit the user may record against, not only their primary hospital's.
        units = accessible_units(ctx)
        by_code = {unit["unit_code"]: unit for unit in units}
        categories = list_ae_categories(ctx)
        countries = list_countries(ctx)

        def back(form):
            return render_template("taep_new.html", declaration_languages=DECLARATION_LANGUAGES,
                                   categories=categories,
                                   units=units, countries=countries, entity=entity,
                                   form=form)

        if request.method == "POST":
            try:
                data = _form_to_episode(request.form)
            except CostingError as exc:
                flash(exc.message_el, "danger")
                return back(request.form)

            errors, warnings = validate_episode(data)
            resolve_diagnosis(data, errors)
            unit_code = (request.form.get("taep_unit_code") or "").strip()
            if not unit_code:
                errors.append("Επιλέξτε μονάδα ΤΑΕΠ.")
            elif unit_code not in by_code:
                # Covers both "no such unit" and "not yours", deliberately with one
                # message: which of the two it is, is not the clerk's business.
                errors.append("Η μονάδα ΤΑΕΠ δεν είναι διαθέσιμη σε εσάς.")

            if errors:
                for message in errors:
                    flash(message, "danger")
                return back(request.form)

            # The hospital comes from the unit, never from the session. A clerk with two
            # hospitals used to key every episode to their primary one whichever desk
            # they were sitting at, and a costing number is never reissued.
            unit_entity = by_code[unit_code]["host_entity_code"]
            try:
                episode_id = save_episode(ctx, data, unit_entity, unit_code, user_id())
            except CostingError as exc:
                flash(exc.message_el, "danger")
                return back(request.form)

            for message in warnings:
                flash(message, "warning")
            return redirect(url_for("taep_costing", episode_id=episode_id))

        return back({})

    # -- Prior-episode lookup (called on blur of the identification number) -
    @app.route("/taep/declaration/<lang>")
    @login_required
    @permission_any(*READ)
    def taep_declaration(lang):
        """The blank declaration in one language, opened for printing (audit Δ1)."""
        if lang not in {code for code, _, _ in DECLARATION_LANGUAGES}:
            abort(404)
        path = os.path.join(DECLARATION_DIR, lang + ".pdf")
        if not os.path.exists(path):
            abort(404)
        with open(path, "rb") as handle:
            body = handle.read()
        return Response(body, mimetype="application/pdf", headers={
            "Content-Disposition": 'inline; filename="declaration-%s.pdf"' % lang})

    @app.route("/taep/<int:episode_id>/declaration/<lang>")
    @login_required
    @permission_any(*READ)
    def taep_declaration_filled(episode_id, lang):
        """The declaration with this patient's details on it (24/11/2026)."""
        episode = episode_or_404(episode_id)
        if lang not in DECLARATION_FIELDS:
            abort(404)
        body = render_declaration_pdf(ctx, lang, episode)
        ctx["log_activity"]("taep_episode", episode_id, "DECLARATION_PRINTED", lang)
        return Response(body, mimetype="application/pdf", headers={
            "Content-Disposition":
                'inline; filename="declaration-%s-%s.pdf"' % (episode_id, lang)})

    @app.route("/taep/api/prior")
    @login_required
    @permission_required(PERMISSIONS["create"])
    def taep_prior():
        prior = find_prior_episodes(ctx, request.args.get("id_type", ""),
                                    request.args.get("id_number", ""))
        unpaid = unpaid_self_pay_episodes(prior)
        latest = prior[0] if prior else None
        return jsonify({
            "count": len(prior),
            "unpaid": [{"costing_number": u["costing_number"],
                        "entity_code": u["entity_code"],
                        "examination_at": str(u["examination_at"] or ""),
                        "total_cost": str(u["total_cost"] or "")} for u in unpaid],
            "prefill": None if latest is None else {
                field: str(latest[field] or "") for field in
                ("first_name", "last_name", "date_of_birth", "gender", "phone",
                 "address", "id_country", "id_expiry", "next_of_kin_type",
                 "next_of_kin_details")},
        })

    # -- Service search ----------------------------------------------------
    @app.route("/taep/api/services")
    @login_required
    @permission_required(PERMISSIONS["create"])
    def taep_service_search():
        hits = search_services(ctx, request.args.get("q", ""))
        return jsonify([{"code": h["code"], "service_type": h["service_type"],
                         "category": int(h["category"]),
                         "description_el": h["description_el"],
                         "description_en": h["description_en"] or ""} for h in hits])

    # -- Diagnosis search (ICD-10) ----------------------------------------
    @app.route("/taep/api/diagnoses")
    @login_required
    @permission_required(PERMISSIONS["create"])
    def taep_diagnosis_search():
        # No term: the alphabetical list to scroll. A term: the ranked search. Both
        # paged, because the box asks for the next page as the clerk scrolls
        # (Παναγιώτα Έλληνα, 02/11/2026 — a search and a list, not one or the other).
        term = request.args.get("q", "")
        page = request.args.get("page", 1)
        if request.args.get("all"):
            # Pairs, not objects, and the Greek description only: the list shows that,
            # and the English is only ever needed by the search, which runs here. Dumped
            # directly rather than through jsonify because jsonify escapes every Greek
            # letter to \uXXXX — six bytes instead of two, which turned 1,2 MB into
            # 3,5 MB. ensure_ascii is a property of the host's app config, so it is set
            # for this response rather than changed globally.
            payload = json.dumps(
                {"all": [[row["code"], row["description_el"]]
                         for row in all_diagnoses(ctx)]},
                ensure_ascii=False, separators=(",", ":"))
            return Response(payload, mimetype="application/json")
        if (term or "").strip():
            hits, more = search_diagnoses_page(ctx, term, page)
        else:
            hits, more = list_diagnoses(ctx, page)
        return jsonify({
            "results": [
                {"id": hit["code"],
                 "code": hit["code"],
                 "description_el": hit["description_el"],
                 "description_en": hit["description_en"] or "",
                 # Select2 reads `text`; it is what lands in the box once chosen, and
                 # what is stored as the snapshot, so the two cannot drift.
                 "text": "%s — %s" % (hit["code"], hit["description_el"])}
                for hit in hits],
            "pagination": {"more": more}})

    # -- Screen 2: Κοστολόγηση --------------------------------------------
    def render_costing(episode, tariff_lines=None):
        """The costing screen.

        `tariff_lines` overrides what is stored, so a refused calculation can be shown
        back with the rows the clerk had typed still in place. Reported by Παναγιώτα
        Έλληνα, 03/11/2026: adding «Ακτινογραφία» without choosing an examination was
        refused — correctly — but the redirect threw the row away, so the charge had to
        be entered again from nothing. The refusal is right; losing the work is not.
        """
        category = get_category(ctx, episode["financial_category_id"])
        selected = get_services(ctx, get_episode_service_codes(ctx, episode["id"]))
        stored = get_calculation(ctx, episode["id"])
        return render_template(
            "taep_costing.html", episode=episode, category=category,
            selected=selected, result=stored,
            investigations=[s for s in selected if s.service_type == INVESTIGATION],
            treatments=[s for s in selected if s.service_type == TREATMENT],
            catalogue=list_services(ctx),
            selected_codes={s.code for s in selected},
            TREATMENT=TREATMENT, INVESTIGATION=INVESTIGATION,
            tariff_allowed=bool(category and _as_int(category["tariff_applies"])),
            tariff_catalogue=list_tariff_catalogue(ctx),
            radiology=list_radiology_tariff(ctx),
            radiology_charges=RADIOLOGY_SERVICE_CHARGES,
            tariff_lines=(get_episode_tariff_lines(ctx, episode["id"])
                          if tariff_lines is None else tariff_lines),
            deposit=deposit_state(episode, stored),
            statement=(account_statement(ctx, episode, stored)
                       if episode["status"] == "FINALISED" else None),
            payment_methods=PAYMENT_METHODS, may_pay=may_pay(),
            declaration_categories=DECLARATION_CATEGORIES,
            declaration_languages=DECLARATION_LANGUAGES,
            revisions=episode_revisions(ctx, episode["id"]),
            may_edit=may_edit(episode))

    @app.route("/taep/<int:episode_id>")
    @login_required
    @permission_any(*READ)
    def taep_costing(episode_id):
        return render_costing(episode_or_404(episode_id))

    @app.route("/taep/<int:episode_id>/services", methods=["POST"])
    @login_required
    @permission_required(PERMISSIONS["create"])
    def taep_set_services(episode_id):
        episode = episode_or_404(episode_id)
        if episode["status"] not in EDITABLE_STATUSES:
            flash("Η καταχώρηση δεν μπορεί να τροποποιηθεί.", "danger")
            return redirect(url_for("taep_costing", episode_id=episode_id))
        try:
            set_episode_services(ctx, episode_id,
                                 request.form.getlist("service_code"), user_id())
        except CostingError as exc:
            flash(exc.message_el, "danger")
        return redirect(url_for("taep_costing", episode_id=episode_id))

    @app.route("/taep/<int:episode_id>/revise-services", methods=["POST"])
    @login_required
    @permission_required(PERMISSIONS["create"])
    def taep_revise_services(episode_id):
        """Change the services on a finalised costing. Needs a reason; keeps the number."""
        episode = episode_or_404(episode_id)
        if not may_edit(episode):
            flash("Μπορείτε να τροποποιήσετε μόνο τις δικές σας κοστολογήσεις.",
                  "danger")
            return redirect(url_for("taep_costing", episode_id=episode_id))
        try:
            revise_finalised_services(
                ctx, episode_id, request.form.getlist("service_code"), user_id(),
                reason_el=request.form.get("revision_reason", ""))
        except CostingError as exc:
            flash(exc.message_el, "danger")
            return redirect(url_for("taep_costing", episode_id=episode_id))
        flash("Οι υπηρεσίες αναθεωρήθηκαν και το σύνολο υπολογίστηκε ξανά.", "success")
        return redirect(url_for("taep_costing", episode_id=episode_id))

    @app.route("/taep/<int:episode_id>/calculate", methods=["POST"])
    @login_required
    @permission_required(PERMISSIONS["create"])
    def taep_calculate(episode_id):
        episode = episode_or_404(episode_id)
        if episode["status"] not in EDITABLE_STATUSES:
            flash("Η καταχώρηση δεν μπορεί να τροποποιηθεί.", "danger")
            return redirect(url_for("taep_costing", episode_id=episode_id))
        posted = _tariff_rows_from_form(request.form)
        # What this press actually delivered, recorded before anything can refuse it.
        # Added 10/11/2026: a 602 costing came back with its two radiology charges gone
        # and 0,00 against the price list. The same steps work here, every script
        # eFinance adds to the page has been read and ruled out, and the server
        # provably received the services from that press and no charge rows. The one
        # thing left unseen is the request itself, so it is written down — counts and
        # codes only, nothing about the patient.
        codes = request.form.getlist("tariff_code")
        cpts = request.form.getlist("tariff_cpt")
        rows_seen = ", ".join(
            "%s/%s" % (code or "∅", (cpts[i] if i < len(cpts) else "") or "—")
            for i, code in enumerate(codes)) or "καμία"
        ctx["log_activity"](
            "taep_episode", episode_id, "CALCULATE_POSTED",
            "υπηρεσίες %d%s · γραμμές χρέωσης %d (%s)"
            % (len(request.form.getlist("service_code")),
               "" if request.form.get("services_posted") else " (χωρίς επιλογή)",
               len(codes), rows_seen))
        try:
            # The service selection arrives with this post, not from a separate button.
            # Παναγιώτα Έλληνα, 05/11/2026: the old «Ενημέρωση υπηρεσιών» step was easy
            # to miss, and missing it priced the episode as triage only — a valid number
            # with nothing on screen to say the selection had never been saved.
            #
            # Guarded by services_posted, because an empty multiple-select sends
            # nothing: without it, a post that is not about services at all would read
            # as "the clerk cleared them".
            if request.form.get("services_posted"):
                set_episode_services(ctx, episode_id,
                                     request.form.getlist("service_code"), user_id())
            # Παναγιώτα Έλληνα, 24/11/2026: the signed declaration is a condition of
            # costing a self-paying patient at all, not only of finalising — «να
            # αποτελεί προϋπόθεση για να προχωρήσουν, καθώς φαίνεται οι γραφείς μας
            # δεν το κάνουν». The services are saved first, so nothing is lost.
            require_declaration(ctx, episode_id)
            lines = _tariff_lines_from_form(ctx, request.form)
            result = price_episode(ctx, episode_id, lines)
            store_calculation(ctx, episode_id, result, user_id())
            store_tariff_lines(ctx, episode_id, lines, result.lines, user_id())
        except CostingError as exc:
            # Rendered, not redirected: a redirect would lose the rows the clerk typed,
            # and they would have to enter the charge again to read the same message.
            flash(exc.message_el, "danger")
            return render_costing(episode, tariff_lines=posted)

        for warning in result.warnings_el:
            flash(warning, "warning")
        for blocker in result.blocking_issues_el:
            flash(blocker, "warning")
        return redirect(url_for("taep_costing", episode_id=episode_id))

    @app.route("/taep/<int:episode_id>/finalise", methods=["POST"])
    @login_required
    @permission_required(PERMISSIONS["finalise"])
    def taep_finalise(episode_id):
        episode_or_404(episode_id)
        try:
            # The Οριστικοποίηση form posts the button and nothing else, so the tariff
            # rows that Υπολογισμός posted are not here. Rebuilding from an empty form
            # gave a different input_hash from the stored calculation and
            # finalise_episode refused as stale — for ever, since pressing Υπολογισμός
            # again stored the same correct hash. No episode with an extra charge could
            # be finalised at all, which is every self-pay patient who had one.
            # Reported by the eFinance session on 29/10/2026 while writing the manual.
            #
            # store_tariff_lines() wrote those lines in the same request that stored the
            # calculation, so reading them back reproduces exactly what was priced. The
            # staleness check keeps its meaning — the services still come from the
            # episode, so a selection changed after the calculation is still caught, and
            # a test holds that.
            lines = _tariff_lines_from_form(ctx, request.form) \
                or tariff_lines_for_episode(ctx, episode_id)
            result = price_episode(ctx, episode_id, lines)
            number, _ = finalise_episode(ctx, episode_id, result, user_id())
        except CostingError as exc:
            flash(exc.message_el, "danger")
            return redirect(url_for("taep_costing", episode_id=episode_id))
        flash(f"Η κοστολόγηση οριστικοποιήθηκε με αριθμό {number}.", "success")
        return redirect(url_for("taep_print", episode_id=episode_id))

    # -- Print -------------------------------------------------------------
    @app.route("/taep/<int:episode_id>/print")
    @login_required
    @permission_any(*READ)
    def taep_print(episode_id):
        episode = episode_or_404(episode_id)
        if episode["status"] != "FINALISED":
            flash("Μόνο οριστικοποιημένες κοστολογήσεις εκτυπώνονται.", "warning")
            return redirect(url_for("taep_costing", episode_id=episode_id))
        pdf = render_costing_pdf(ctx, episode_id)
        # Logged because taep.view can reach this: a reprint changes nothing and
        # allocates no number, but handing out a second priced document is worth being
        # able to account for.
        ctx["log_activity"]("taep_episode", episode_id, "PRINTED",
                            episode["costing_number"] or "")
        filename = f"{episode['costing_number'].replace('/', '-')}.pdf"
        return Response(pdf, mimetype="application/pdf", headers={
            "Content-Disposition": f'inline; filename="{filename}"'})

    # -- Payments and refunds (audit Β1/Β2, 19/11/2026) --------------------
    def may_pay():
        return ctx["has_permission"](PERMISSIONS["create"]) \
            or ctx["has_permission"](PERMISSIONS["payments"])

    def payment_or_404(payment_id):
        rows = ctx["db_execute"]("SELECT * FROM taep_payment WHERE id=%s",
                                 (payment_id,), fetch=True)
        if not rows:
            abort(404)
        episode_or_404(rows[0]["episode_id"])        # the hospital check
        return rows[0]

    @app.route("/taep/<int:episode_id>/payments", methods=["POST"])
    @login_required
    @permission_any(PERMISSIONS["create"], PERMISSIONS["payments"])
    def taep_record_payment(episode_id):
        episode_or_404(episode_id)
        form = request.form
        try:
            record_payment(ctx, episode_id, form.get("kind"), form.get("amount"),
                           form.get("method"), form.get("receipt_number"),
                           form.get("note"), user_id())
            flash("Η κίνηση καταχωρήθηκε.", "success")
        except CostingError as exc:
            flash(exc.message_el, "danger")
        return redirect(url_for("taep_costing", episode_id=episode_id) + "#statement")

    @app.route("/taep/payments/<int:payment_id>/void", methods=["POST"])
    @login_required
    @permission_required(PERMISSIONS["admin"])
    def taep_void_payment(payment_id):
        payment = payment_or_404(payment_id)
        try:
            void_payment(ctx, payment_id, user_id(), request.form.get("reason"))
            flash("Η κίνηση ακυρώθηκε.", "success")
        except CostingError as exc:
            flash(exc.message_el, "danger")
        return redirect(url_for("taep_costing", episode_id=payment["episode_id"])
                        + "#statement")

    @app.route("/taep/payments/<int:payment_id>/refund")
    @login_required
    @permission_any(*READ, PERMISSIONS["payments"])
    def taep_refund_document(payment_id):
        payment = payment_or_404(payment_id)
        if payment["kind"] != "REFUND":
            abort(404)
        pdf = render_refund_pdf(ctx, payment_id)
        ctx["log_activity"]("taep_episode", payment["episode_id"], "REFUND_PRINTED",
                            payment["refund_number"] or "")
        return Response(pdf, mimetype="application/pdf", headers={
            "Content-Disposition": 'inline; filename="refund-%s.pdf"' % payment_id})

    # -- Screen 3: Λίστα Καταχωρήσεων -------------------------------------
    @app.route("/taep/list")
    @login_required
    @permission_any(*READ)
    def taep_list():
        active_entity()                  # a user with no hospital reaches nothing
        # Every hospital the user may see, not only their primary one. They could
        # already open any of these by costing number; the list was the inconsistent
        # half (eFinance session, 23/10/2026).
        entity = accessible_entities(ctx)
        filters = {
            "date_from": request.args.get("date_from") or None,
            "date_to": request.args.get("date_to") or None,
            "category_id": request.args.get("category_id") or None,
            "id_number": request.args.get("id_number") or None,
            "status": request.args.get("status") or None,
            "unfinished": request.args.get("unfinished") or None,
        }
        return render_template(
            "taep_list.html", episodes=list_episodes(ctx, entity, filters),
            unfinished_count=count_unfinished(ctx, entity),
            unfinished_hours=UNFINISHED_AFTER_HOURS,
            categories=list_ae_categories(ctx), filters=filters,
            # Only worth a column when there is more than one hospital in the list.
            show_hospital=len(entity) > 1,
            # Only the filters actually set, so the export link carries no "None".
            export_args={key: value for key, value in filters.items() if value})

    # -- Edit an episode that has not been finalised ----------------------
    @app.route("/taep/<int:episode_id>/edit", methods=["GET", "POST"])
    @login_required
    @permission_required(PERMISSIONS["create"])
    def taep_edit(episode_id):
        """Correct the patient's details before the number is issued.

        The engine always supported this — save_episode takes an episode_id and refuses
        a FINALISED one. What was missing was a screen, so a mistyped phone number or
        the wrong financial category meant cancelling and starting again (UAT 21/10).
        """
        episode = episode_or_404(episode_id)
        entity = active_entity()
        # The episode's own hospital is always offered, even if the unit has since
        # closed or moved: correcting a patient's telephone number must not quietly
        # require moving the costing to another hospital.
        units = accessible_units(ctx)
        if episode["taep_unit_code"] not in {u["unit_code"] for u in units}:
            units = units + (unit_for_entity(ctx, episode["entity_code"]) or [])
        categories = list_ae_categories(ctx)
        countries = list_countries(ctx)

        if not may_edit(episode):
            # Γιώτα 22/10/2026: own costings only, unless administrator.
            flash("Η κοστολόγηση καταχωρήθηκε από άλλον χρήστη. Η διόρθωση γίνεται "
                  "από εκείνον ή από διαχειριστή.", "danger")
            return redirect(url_for("taep_costing", episode_id=episode_id))

        if episode["status"] == "CANCELLED":
            flash("Η καταχώρηση είναι ακυρωμένη και δεν τροποποιείται.", "warning")
            return redirect(url_for("taep_costing", episode_id=episode_id))

        if request.method == "POST":
            try:
                data = _form_to_episode(request.form)
            except CostingError as exc:
                flash(exc.message_el, "danger")
                return render_template("taep_new.html", declaration_languages=DECLARATION_LANGUAGES,
                                   categories=categories,
                                       units=units, countries=countries, entity=entity,
                                       form=request.form, episode=episode)

            errors, warnings = validate_episode(data)
            resolve_diagnosis(data, errors)
            unit_code = (request.form.get("taep_unit_code") or "").strip()
            if not unit_code:
                errors.append("Επιλέξτε μονάδα ΤΑΕΠ.")
            elif unit_code not in {u["unit_code"] for u in units}:
                errors.append("Η μονάδα ΤΑΕΠ δεν είναι διαθέσιμη σε εσάς.")
            elif (unit_code != episode["taep_unit_code"]
                    and episode["costing_number"]):
                # save_episode refuses this too, but a finalised episode is revised
                # rather than saved and never reaches it. The number is derived from
                # the unit's ΟΑΥ code and never reissued, so moving the episode would
                # leave a Λεμεσός costing carrying a Λευκωσία number.
                errors.append(
                    "Η καταχώρηση φέρει ήδη αριθμό κοστολόγησης %s, που προκύπτει "
                    "από τη μονάδα «%s». Η μονάδα δεν αλλάζει πλέον."
                    % (episode["costing_number"], episode["taep_unit_code"]))

            if errors:
                for message in errors:
                    flash(message, "danger")
                return render_template("taep_new.html", declaration_languages=DECLARATION_LANGUAGES,
                                   categories=categories,
                                       units=units, countries=countries, entity=entity,
                                       form=request.form, episode=episode)

            finalised = episode["status"] == "FINALISED"
            try:
                if finalised:
                    # Keeps the number, supersedes the figures, stays FINALISED.
                    result = revise_finalised_episode(
                        ctx, episode_id, data, user_id(),
                        reason_el=request.form.get("revision_reason") or "")
                else:
                    moved_to = next((u["host_entity_code"] for u in units
                                     if u["unit_code"] == unit_code), entity)
                    save_episode(ctx, data, moved_to, unit_code, user_id(),
                                 episode_id=episode_id)
            except CostingError as exc:
                flash(exc.message_el, "danger")
                return render_template("taep_new.html", declaration_languages=DECLARATION_LANGUAGES,
                                   categories=categories,
                                       units=units, countries=countries, entity=entity,
                                       form=request.form, episode=episode)

            for message in warnings:
                flash(message, "warning")
            if finalised:
                flash("Η κοστολόγηση αναθεωρήθηκε. Ο αριθμός %s παραμένει· το νέο "
                      "σύνολο είναι %s €. Εκτυπώστε ξανά και δώστε το νέο έντυπο "
                      "στον ασθενή."
                      % (episode["costing_number"], format_eur(result.total_cost)),
                      "warning")
            else:
                flash("Τα στοιχεία ενημερώθηκαν. Ο υπολογισμός πρέπει να γίνει ξανά.",
                      "success")
            return redirect(url_for("taep_costing", episode_id=episode_id))

        # The stored episode fills the same form the entry screen uses.
        form = {field: (episode[field] if episode[field] is not None else "")
                for field in EPISODE_FIELDS}
        form["taep_unit_code"] = episode["taep_unit_code"]
        form["financial_category_id"] = episode["financial_category_id"]
        for field in ("date_of_birth", "id_expiry"):
            form[field] = _form_date(episode[field])
        for field in ("admission_at", "examination_at", "discharge_at"):
            form[field] = _form_datetime(episode[field])
        return render_template("taep_new.html", declaration_languages=DECLARATION_LANGUAGES,
                                   categories=categories, units=units,
                               countries=countries, entity=entity, form=form,
                               episode=episode)

    # -- Lookup by costing number -----------------------------------------
    @app.route("/taep/find")
    @login_required
    @permission_any(*READ)
    def taep_find():
        """Scan or type the printed number, land on the costing.

        Gated on the same permission as the list, so it grants nobody anything new.
        If the cashier at the till is not the clerk who entered the episode, they need
        a view-only key of their own — that is a permission the Μονάδα would have to
        approve, not one to invent here.
        """
        raw = (request.args.get("number") or "").strip()
        if not raw:
            flash("Δώστε αριθμό κοστολόγησης.", "warning")
            return redirect(url_for("taep_list"))

        episode = find_episode_by_costing_number(ctx, raw)
        # One answer for "no such number" and for "another hospital's number". A clerk
        # in Λεμεσός must not learn that a Λευκωσία costing exists — brief §13.
        if episode is None or not ctx["can_access_entity"](episode["entity_code"]):
            flash(f"Δεν βρέθηκε κοστολόγηση με αριθμό «{raw}».", "warning")
            return redirect(url_for("taep_list"))
        return redirect(url_for("taep_costing", episode_id=episode["id"]))

    # -- The two-week parallel run (brief §15) -----------------------------
    @app.route("/taep/<int:episode_id>/parallel", methods=["POST"])
    @login_required
    @permission_required(PERMISSIONS["finalise"])
    def taep_parallel_record(episode_id):
        """What the clerk would have charged by hand, recorded beside what we charged."""
        episode_or_404(episode_id)
        try:
            record_parallel_check(ctx, episode_id,
                                  request.form.get("manual_amount"), user_id(),
                                  request.form.get("note"))
        except CostingError as exc:
            flash(exc.message_el, "danger")
            return redirect(url_for("taep_costing", episode_id=episode_id))
        flash("Το χειρόγραφο ποσό καταγράφηκε.", "success")
        return redirect(url_for("taep_costing", episode_id=episode_id))

    @app.route("/taep/parallel")
    @login_required
    @permission_required(PERMISSIONS["admin"])
    def taep_parallel():
        entity = active_entity()
        date_from = request.args.get("date_from") or None
        date_to = request.args.get("date_to") or None
        rows = parallel_run_rows(ctx, entity, date_from, date_to)
        return render_template(
            "taep_parallel.html", rows=rows,
            summary=parallel_run_summary(rows), entity=entity,
            filters={"date_from": date_from, "date_to": date_to},
            export_args={k: v for k, v in
                         (("date_from", date_from), ("date_to", date_to)) if v})

    @app.route("/taep/parallel/<int:episode_id>/resolve", methods=["POST"])
    @login_required
    @permission_required(PERMISSIONS["admin"])
    def taep_parallel_resolve(episode_id):
        episode_or_404(episode_id)
        try:
            resolve_parallel_check(ctx, episode_id,
                                   request.form.get("resolution"), user_id())
        except CostingError as exc:
            flash(exc.message_el, "danger")
            return redirect(url_for("taep_parallel"))
        flash("Η διαφορά καταγράφηκε ως διερευνημένη.", "success")
        return redirect(url_for("taep_parallel"))

    @app.route("/taep/parallel/export")
    @login_required
    @permission_required(PERMISSIONS["admin"])
    def taep_parallel_export():
        entity = active_entity()
        data = export_parallel_workbook(ctx, entity,
                                        request.args.get("date_from") or None,
                                        request.args.get("date_to") or None)
        stamp = dt.date.today().strftime("%Y%m%d")
        return Response(data, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={
            "Content-Disposition":
                f'attachment; filename="taep-parallel-{entity}-{stamp}.xlsx"'})

    # -- Screen 4: Διαχείριση Τιμών ---------------------------------------
    @app.route("/taep/rates")
    @login_required
    @permission_required(PERMISSIONS["rates"])
    def taep_rates():
        on_date = _parse_date(request.args.get("on_date")) or dt.date.today()
        only_unset = request.args.get("only_unset") == "1"
        overview = rate_overview(ctx, on_date)
        if only_unset:
            overview = [r for r in overview if r["fee_state"] == RATE_STATE_UNCONFIRMED]
        return render_template(
            "taep_rates.html", overview=overview, on_date=on_date,
            today=dt.date.today(),
            scale=weight_scale_overview(ctx, on_date), only_unset=only_unset,
            problems=verify_rate_periods(ctx),
            states={"SET": RATE_STATE_SET, "EXEMPT": RATE_STATE_EXEMPT,
                    "UNCONFIRMED": RATE_STATE_UNCONFIRMED})

    @app.route("/taep/rates/change", methods=["POST"])
    @login_required
    @permission_required(PERMISSIONS["rates"])
    def taep_rate_change():
        try:
            category = (request.form.get("financial_category_id") or "").strip()
            weight = (request.form.get("weight") or "").strip()
            change_rate(
                ctx,
                rate_type=request.form.get("rate_type", ""),
                amount=request.form.get("amount", ""),
                effective_from=_parse_date(request.form.get("effective_from")),
                user_id=user_id(),
                financial_category_id=int(category) if category.isdigit() else None,
                weight=int(weight) if weight.isdigit() else None,
                source_document=request.form.get("source_document", ""))
        except CostingError as exc:
            flash(exc.message_el, "danger")
            return redirect(url_for("taep_rates"))
        flash("Η νέα τιμή καταχωρήθηκε. Η προηγούμενη περίοδος έκλεισε.", "success")
        return redirect(url_for("taep_rates"))

    @app.route("/taep/rates/history")
    @login_required
    @permission_required(PERMISSIONS["rates"])
    def taep_rate_history():
        category = (request.args.get("financial_category_id") or "").strip()
        weight = (request.args.get("weight") or "").strip()
        rate_type = request.args.get("rate_type", "REGISTRATION_FEE")
        periods = rate_series(
            ctx, rate_type,
            financial_category_id=int(category) if category.isdigit() else None,
            weight=int(weight) if weight.isdigit() else None)
        return render_template("taep_rate_history.html", periods=periods,
                               rate_type=rate_type)

    # -- Tariff administration --------------------------------------------
    @app.route("/taep/tariff")
    @login_required
    @permission_required(PERMISSIONS["rates"])
    def taep_tariff():
        rows = db("""SELECT code, description_el, group_el, tier_label_el, price_type,
                            base_amount, hourly_amount, active, load_status
                     FROM taep_tariff ORDER BY code""", fetch=True) or []
        return render_template("taep_tariff.html", tariffs=rows)

    @app.route("/taep/tariff/download")
    @login_required
    @permission_required(PERMISSIONS["rates"])
    def taep_tariff_download():
        return Response(
            export_tariff_workbook(ctx),
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition":
                     f'attachment; filename="timokatalogos_taep_'
                     f'{dt.date.today():%Y%m%d}.xlsx"'})

    @app.route("/taep/tariff/upload", methods=["POST"])
    @login_required
    @permission_required(PERMISSIONS["rates"])
    def taep_tariff_upload():
        """Parse and diff. Nothing is written here — the diff is confirmed separately."""
        upload = request.files.get("workbook")
        if upload is None or not upload.filename:
            flash("Επιλέξτε αρχείο Excel.", "warning")
            return redirect(url_for("taep_tariff"))

        data = upload.read()
        rows, errors = read_tariff_workbook(data)
        if errors:
            return render_template("taep_tariff_diff.html", errors=errors,
                                   difference=None, payload=None)

        session["taep_tariff_upload"] = [
            {k: (str(v) if isinstance(v, Decimal) else v) for k, v in row.items()}
            for row in rows]
        return render_template("taep_tariff_diff.html", errors=[],
                               difference=diff_tariff(ctx, rows), payload=True)

    @app.route("/taep/tariff/apply", methods=["POST"])
    @login_required
    @permission_required(PERMISSIONS["rates"])
    def taep_tariff_apply():
        staged = session.pop("taep_tariff_upload", None)
        if not staged:
            flash("Δεν υπάρχει αρχείο προς εφαρμογή. Ανεβάστε το ξανά.", "warning")
            return redirect(url_for("taep_tariff"))
        rows = [{**row,
                 "base_amount": None if row["base_amount"] is None
                 else money(Decimal(row["base_amount"])),
                 "hourly_amount": None if row["hourly_amount"] is None
                 else money(Decimal(row["hourly_amount"]))}
                for row in staged]
        try:
            applied = apply_tariff(ctx, rows, user_id())
        except CostingError as exc:
            flash(exc.message_el, "danger")
            return redirect(url_for("taep_tariff"))
        flash(f"Εφαρμόστηκε: {applied['added']} νέες, {applied['changed']} αλλαγές, "
              f"{applied['deactivated']} απενεργοποιήσεις.", "success")
        return redirect(url_for("taep_tariff"))

    # -- Excel export of the list -----------------------------------------
    @app.route("/taep/list/export")
    @login_required
    @permission_required(PERMISSIONS["create"])
    def taep_list_export():
        active_entity()
        entity = accessible_entities(ctx)
        filters = {key: request.args.get(key) or None
                   for key in ("date_from", "date_to", "category_id", "id_number",
                               "status")}
        return Response(
            export_episodes_workbook(ctx, entity, filters),
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition":
                     f'attachment; filename="katachoriseis_taep_'
                     f'{dt.date.today():%Y%m%d}.xlsx"'})

    # -- Unpaid balances (audit Γ1, 19/11/2026) ----------------------------
    @app.route("/taep/receivables")
    @login_required
    @permission_any(*READ, PERMISSIONS["payments"])
    def taep_receivables():
        active_entity()
        entity = accessible_entities(ctx)
        rows = receivables(ctx, entity)
        return render_template("taep_receivables.html", rows=rows,
                               summary=receivables_summary(rows),
                               show_hospital=len(entity) > 1, today=dt.date.today())

    @app.route("/taep/receivables/export")
    @login_required
    @permission_any(*READ, PERMISSIONS["payments"])
    def taep_receivables_export():
        active_entity()
        ctx["log_activity"]("taep_report", 0, "RECEIVABLES_EXPORTED", "")
        return Response(
            export_receivables_workbook(ctx, accessible_entities(ctx)),
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition":
                     f'attachment; filename="anexoflita_taep_{dt.date.today():%Y%m%d}.xlsx"'})

    # -- Go-live readiness ------------------------------------------------
    @app.route("/taep/readiness")
    @login_required
    @permission_required(PERMISSIONS["admin"])
    def taep_readiness():
        findings = readiness_report(ctx)
        return render_template("taep_readiness.html", findings=findings,
                               summary=readiness_summary(findings),
                               blockers=[f for f in findings if f["level"] == "blocker"],
                               warnings=[f for f in findings if f["level"] == "warning"])

    # -- Cancellation and deletion: administrators only --------------------
    #
    # Παναγιώτα Έλληνα, 23/10/2026, on seeing the cancellation box on her screen: "Θα
    # ήταν σωστό να το βλέπουν μόνο οι admin." Hiding the box would not have been an
    # answer — the route would still have accepted a post from anyone holding
    # taep.cancel — so the key changes here as well as in the template.
    #
    # taep.cancel is therefore no longer read by any route. It stays in PERMISSIONS
    # because eFinance's PERMISSIONS_CATALOG already lists it and a key that vanishes
    # from a catalogue is worse than one that does nothing; the note to eFinance asks
    # them to retire it.
    @app.route("/taep/<int:episode_id>/cancel", methods=["POST"])
    @login_required
    @permission_required(PERMISSIONS["admin"])
    def taep_cancel(episode_id):
        episode_or_404(episode_id)
        try:
            cancel_episode(ctx, episode_id, request.form.get("reason", ""), user_id())
        except CostingError as exc:
            flash(exc.message_el, "danger")
            return redirect(url_for("taep_costing", episode_id=episode_id))
        flash("Η κοστολόγηση ακυρώθηκε. Ο αριθμός διατηρείται.", "success")
        return redirect(url_for("taep_list"))

    @app.route("/taep/<int:episode_id>/delete", methods=["POST"])
    @login_required
    @permission_required(PERMISSIONS["delete"])
    def taep_delete(episode_id):
        """Its own key, taep.delete (30/10/2026). Cancellation is the normal route.

        The case she names is a duplicated episode number, which cancellation cannot
        free because the UNIQUE key does not care about status.
        """
        episode_or_404(episode_id)
        try:
            number = delete_episode(ctx, episode_id, request.form.get("reason", ""),
                                    user_id())
        except CostingError as exc:
            flash(exc.message_el, "danger")
            return redirect(url_for("taep_costing", episode_id=episode_id))
        if number:
            flash("Η καταχώρηση διαγράφηκε. Ο αριθμός %s παραμένει στο μητρώο ως "
                  "άκυρος και δεν επανεκδίδεται." % number, "warning")
        else:
            flash("Η καταχώρηση διαγράφηκε.", "success")
        return redirect(url_for("taep_list"))
