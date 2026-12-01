"""One normalizer per report type -> the same internal schema whatever the
source format (xlsx / xls / xml / pdf) was.

Extraction rules follow the brief exactly (validated on real months):
- Ενδ. summary: Συνολική αμοιβή per category from ΣΥΝΟΠΤΙΚΟΣ ΠΙΝΑΚΑΣ,
  Σύνολο must equal the sum of its lines.
- Claims «all»: HIO REIMB grouped by DR SEGMENT.
- IS Auditor: DRG flag = notna FIRST, then strip()!='' and lower()!='nan'.
- GL: cost-centre map 26001/26002/26003+26007/25801/25501/255xx/25xxx,
  capitation account 51001001.
Numbers: strip separators, coerce, fillna(0).
"""
from __future__ import annotations

import io
import re
import unicodedata
from typing import Optional

import pandas as pd
from lxml import etree

from .models import (Bucket, ClaimsAll, ClinicRow, GLExtract, HOSPITALS,
                     InpatientSummary, ISAuditor, PharmaClaims, PharmacistFee,
                     PHARMACIST_FEE_UNIT_PRICE, ReportType, SimpleReport, SRA,
                     SRALine, XMLActivity, norm_label, strip_accents)
from .numbers import AMOUNT_RE, find_amounts, parse_amount


class ExtractionError(Exception):
    """Plain-language failure the UI shows verbatim."""


# ------------------------------------------------------------ excel utils

def _load_sheets(data: bytes) -> dict[str, pd.DataFrame]:
    head = data[:8]
    engine = "xlrd" if head.startswith(b"\xd0\xcf\x11\xe0") else "openpyxl"
    return pd.read_excel(io.BytesIO(data), sheet_name=None, header=None,
                         engine=engine, dtype=object)


def _find_header(df: pd.DataFrame, needles: list[str], max_rows: int = 40) -> Optional[int]:
    wanted = [norm_label(n) for n in needles]
    for i in range(min(max_rows, len(df))):
        joined = " | ".join(norm_label(str(v)) for v in df.iloc[i]
                            if v is not None and str(v) != "nan")
        if all(w in joined for w in wanted):
            return i
    return None


def _table_at(df: pd.DataFrame, header_row: int) -> pd.DataFrame:
    """DataFrame with real column names from a raw (header=None) sheet."""
    cols = [str(v).strip() if v is not None and str(v) != "nan" else f"_c{j}"
            for j, v in enumerate(df.iloc[header_row])]
    body = df.iloc[header_row + 1:].copy()
    body.columns = cols
    return body.reset_index(drop=True)


def _col(df: pd.DataFrame, *needles: str) -> Optional[str]:
    """First column whose name contains any needle (norm_label comparison:
    accents/case/separators are equivalent — 'HIO_REIMB' matches 'HIO REIMB')."""
    for needle in needles:
        w = norm_label(needle)
        for c in df.columns:
            if w in norm_label(str(c)):
                return c
    return None


# ------------------------------------------------- 2. inpatient summary

def _classify_category(label: str) -> Optional[str]:
    """label is accent-stripped + Greek Ζ->Z.  None = unknown category (kept
    in .other so the Σύνολο assert still holds when ΟΑΥ adds new lines)."""
    if "ΣΥΝΟΛ" in label:
        return "synolo"
    parap = "ΠΑΡΑΠΕΜΠΤΙΚ" in label
    if "ΚΑΝΟΝΙΚ" in label:
        return "kanonika_parap" if parap else "kanonika"
    if "ΕΞΕΙΔΙΚ" in label:
        return "exeid_parap" if parap else "exeidikevmena"
    if "ΓΕΝΝ" in label:                       # Γέννες (births)
        return "gennes"
    if "ΚΑΤΑΛΟΓ" in label or re.search(r"(?:^|[\s\-])Z(?:$|[\s\-])", label):
        return "z_catalogue"
    return None


def extract_inpatient_summary(data: bytes) -> InpatientSummary:
    sheets = _load_sheets(data)
    for _, df in sheets.items():
        anchor = _find_header(df, ["ΣΥΝΟΠΤΙΚΟΣ ΠΙΝΑΚΑΣ"], max_rows=60)
        if anchor is None:
            continue
        # amount column: «Συνολική αμοιβή» header below the anchor, else the
        # last numeric cell per row
        amount_col = None
        for i in range(anchor, min(anchor + 6, len(df))):
            for j, v in enumerate(df.iloc[i]):
                if v is not None and "ΣΥΝΟΛΙΚΗ ΑΜΟΙΒΗ" in _canon_cell(v):
                    amount_col = j
                    break
            if amount_col is not None:
                break
        out = InpatientSummary()
        for i in range(anchor + 1, min(anchor + 30, len(df))):
            row = df.iloc[i]
            label = ""
            raw_label = ""
            for v in row:
                if v is not None and str(v) != "nan" and not _is_number(v):
                    raw_label = str(v).strip()
                    # Greek capital zeta looks like Latin Z — accept either
                    label = strip_accents(raw_label).replace("Ζ", "Z")
                    break
            if not label:
                continue
            if amount_col is not None and _is_number(row.iloc[amount_col]):
                val = parse_amount(row.iloc[amount_col])
            else:
                nums = [parse_amount(v) for v in row if _is_number(v)]
                if not nums:
                    continue  # header row of the block, no amounts
                val = nums[-1]
            cls = _classify_category(label)
            if cls == "synolo":
                out.synolo = val
                break
            if cls:
                setattr(out, cls, round(getattr(out, cls) + val, 2))
            else:
                out.other[raw_label] = round(out.other.get(raw_label, 0.0) + val, 2)
        if abs(out.synolo - out.computed_total) > 0.005:
            raise ExtractionError(
                "Ενδ. summary: το Σύνολο δεν ισούται με το άθροισμα των γραμμών "
                f"(Σύνολο {out.synolo:,.2f} vs άθροισμα {out.computed_total:,.2f})")
        out.by_clinic = _per_clinic_rows(sheets)
        # the file ALSO carries the full per-claim listing below the summary —
        # sum its amount column too: the ΣΥΝΟΠΤΙΚΟΣ covers the month's DRG
        # universe while the listing includes old-period claims paid now
        out.detail_total, out.detail_rows, out.detail_header = \
            _detail_column_sum(df, i)
        if out.detail_total is None:
            # no header matched — profile every numeric column of the
            # listing; the reconciliation resolves against the claims figure
            out.detail_candidates = _detail_column_candidates(df, i)
        return out
    raise ExtractionError("Δεν βρέθηκε ΣΥΝΟΠΤΙΚΟΣ ΠΙΝΑΚΑΣ στο αρχείο Ενδ. summary")


# amount-column headers of the per-claim listing (whitespace collapsed —
# real exports wrap header text with newlines inside the cell)
_DETAIL_NEEDLES = ("ΣΥΝΟΛΙΚΗ ΑΜΟΙΒΗ", "HIO REIMB", "ΑΜΟΙΒΗ ΑΠΟ ΟΑΥ")
# headers that look like amounts but are the WRONG column
_DETAIL_EXCLUDE = ("ΙΑΤΡΩΝ", "ΝΟΣΗΛΕΥΤΗΡΙΟΥ", "TOTAL AMT", "CO-PAY", "COPAY",
                   "VAT", "ΜΟΝΑΔ", "BASE RATE", "ΣΥΜΜΕΤΟΧ")


def _canon_cell(v) -> str:
    return re.sub(r"\s+", " ", strip_accents(str(v))).strip()


def _sum_detail_col(df: pd.DataFrame, header_row: int, j: int
                    ) -> tuple[float, int]:
    total, n = 0.0, 0
    col = df.iloc[header_row + 1:, j]
    for k, cell in zip(col.index, col):
        if not _is_number(cell):
            continue
        labels = " ".join(str(x) for x in df.loc[k]
                          if x is not None and str(x) != "nan"
                          and not _is_number(x))
        up = strip_accents(labels)
        if "ΣΥΝΟΛ" in up or "TOTAL" in up:
            continue                # a printed total row is not a claim
        total += parse_amount(cell)
        n += 1
    return round(total, 2), n


def _detail_column_sum(df: pd.DataFrame, after_row: int
                       ) -> tuple[Optional[float], int, str]:
    """Locate the per-claim listing's amount column BELOW the ΣΥΝΟΠΤΙΚΟΣ
    block and sum it row by row (skipping any printed total).  Returns
    (sum, row count, matched header label) — the label goes to diagnostics
    so a mismatched real-world header can be spotted instantly."""
    # pass 1 — known header names (newline/space differences collapsed)
    for i in range(after_row + 1, len(df)):
        for j, v in enumerate(df.iloc[i]):
            if v is None or str(v) == "nan":
                continue
            c = _canon_cell(v)
            if any(nd in c for nd in _DETAIL_NEEDLES):
                total, n = _sum_detail_col(df, i, j)
                if n:
                    return total, n, c
    # pass 2 — the FIRST wide header row below the block: take the rightmost
    # amount-like column that isn't a known wrong one
    for i in range(after_row + 1, len(df)):
        texts = [(j, _canon_cell(v)) for j, v in enumerate(df.iloc[i])
                 if v is not None and str(v) != "nan" and not _is_number(v)]
        if len(texts) < 6:
            continue
        cands = [(j, c) for j, c in texts
                 if ("ΑΜΟΙΒΗ" in c or "REIMB" in c or "AMOUNT" in c)
                 and not any(x in c for x in _DETAIL_EXCLUDE)]
        if cands:
            j, c = cands[-1]
            total, n = _sum_detail_col(df, i, j)
            if n:
                return total, n, c
        break
    return None, 0, ""


def _detail_column_candidates(df: pd.DataFrame, after_row: int
                              ) -> list[tuple[str, float, int]]:
    """Pass 3 — no recognisable header at all: profile the listing table
    and sum EVERY numeric-dense column.  The reconciliation resolves the
    right one against the claims figure; the diagnostics list them all."""
    header_row = None
    for i in range(after_row + 1, len(df)):
        populated = sum(1 for v in df.iloc[i]
                        if v is not None and str(v) != "nan")
        if populated >= 6:
            header_row = i
            break
    if header_row is None:
        return []
    out: list[tuple[str, float, int]] = []
    for j in range(df.shape[1]):
        numeric = sum(1 for v in df.iloc[header_row + 1:, j] if _is_number(v))
        if numeric < 10:
            continue
        total, n = _sum_detail_col(df, header_row, j)
        if not n or total == 0:
            continue
        hv = df.iloc[header_row, j]
        label = _canon_cell(hv) if hv is not None and str(hv) != "nan" else ""
        from openpyxl.utils import get_column_letter
        label = f"στήλη {get_column_letter(j + 1)}" + (f" «{label}»" if label else "")
        out.append((label, total, n))
    return out


# «Procedure Class Id» in the Ενδ. per-claim detail table.  ΟΑΥ's per-clinic
# pivot lumps daily treatments and Z-catalogue items together under FIXED
# FEE; this is what tells them apart.
_CLASS_DRG = ("INPATIENT",)
# newer Ενδ. workbooks name the DRG group itself instead of «Inpatient»:
# «MDC-06», «MDC05», «PRE_MDC», and «Error-v2» for an ungroupable claim
_CLASS_DRG_PREFIX = ("MDC", "PREMDC", "ERROR")
_CLASS_DAILY = ("FIXEDFEE", "FIXED FEE")
_CLASS_ZDRUG = ("ZDRUG", "ZPROC", "ZCONSU")


def _classify_procedure_class(value: str) -> Optional[str]:
    up = norm_label(str(value)).replace(" ", "")
    if any(k.replace(" ", "") in up for k in _CLASS_ZDRUG):
        return "z_drugs"
    if any(k.replace(" ", "") in up for k in _CLASS_DAILY):
        return "fixed_fee"      # daily treatments
    if any(k in up for k in _CLASS_DRG) or up.startswith(_CLASS_DRG_PREFIX):
        return "drg"
    return None


def _per_clinic_from_detail(sheets: dict[str, pd.DataFrame]) -> list[ClinicRow]:
    """Per-clinic inpatient split from the per-claim DETAIL table, which
    carries «Procedure Class Id» — the only place the daily treatments
    (FixedFee) and the Z-catalogue items (ZDRUG / ZPROC / ZCONSU) can be told
    apart.  Grouped by «Specialty», summing the per-claim hospital amount."""
    for _, df in sheets.items():
        hr = _find_header(df, ["PROCEDURE CLASS ID"], max_rows=40)
        if hr is None:
            continue
        t = _table_at(df, hr)
        cls = _col(t, "PROCEDURE CLASS ID")
        spec = _col(t, "SPECIALTY", "SPECIALITY", "ΕΙΔΙΚΟΤΗΤΑ", "ΚΛΙΝΙΚΗ")
        amt = _col(t, "HOSPITAL AMOUNT PER CLAIM ACTIVITY",
                   "HOSPITAL AMOUNT", "ΣΥΝΟΛΙΚΗ ΑΜΟΙΒΗ", "ΑΜΟΙΒΗ ΑΠΟ ΟΑΥ")
        if cls is None or amt is None:
            continue
        rows: dict[str, ClinicRow] = {}
        for _, row in t.iterrows():
            if not _is_number(row[amt]):
                continue
            clinic = (str(row[spec]).strip() if spec is not None else "").strip()
            if not clinic or clinic.lower() == "nan":
                clinic = "—"
            if "ΣΥΝΟΛ" in norm_label(clinic) or "TOTAL" in norm_label(clinic):
                continue
            bucket = _classify_procedure_class(row[cls])
            if bucket is None:
                continue
            value = parse_amount(row[amt])
            cr = rows.setdefault(clinic, ClinicRow(clinic=clinic))
            setattr(cr, bucket, round(getattr(cr, bucket) + value, 2))
        for cr in rows.values():
            cr.total = round(cr.drg + cr.fixed_fee + cr.z_drugs, 2)
        out = [cr for cr in rows.values() if cr.total or cr.drg or cr.fixed_fee
               or cr.z_drugs]
        if out:
            out.sort(key=lambda r: -r.total)
            return out
    return []


def _per_clinic_detail_sheet(sheets: dict[str, pd.DataFrame]) -> list[ClinicRow]:
    """Real Ενδ. workbooks carry a «per clinic» pivot: Row Labels | Sum of
    FIXED FEE | Sum of INPATIENTS | Sum of Grand Total — the per-clinic
    detail the By_Clinic_Split tab needs."""
    for _, df in sheets.items():
        hr = _find_header(df, ["ROW LABELS", "FIXED FEE", "GRAND TOTAL"])
        if hr is None:
            continue
        hdr = [norm_label(str(v)) if v is not None else "" for v in df.iloc[hr]]

        def first(needle: str) -> Optional[int]:
            for j, h in enumerate(hdr):
                if needle in h:
                    return j
            return None

        lab = first("ROW LABELS")
        ff, ip, gt = first("FIXED FEE"), first("INPATIENTS"), first("GRAND TOTAL")
        rows: list[ClinicRow] = []
        for i in range(hr + 1, len(df)):
            v = df.iloc[i, lab]
            if v is None or str(v) == "nan":
                continue
            clinic = str(v).strip()
            nl = norm_label(clinic)
            if "GRAND TOTAL" in nl or "ΣΥΝΟΛ" in nl:
                continue
            ffv = parse_amount(df.iloc[i, ff]) if ff is not None else 0.0
            ipv = parse_amount(df.iloc[i, ip]) if ip is not None else 0.0
            gtv = parse_amount(df.iloc[i, gt]) if gt is not None else 0.0
            total = gtv if gtv else round(ffv + ipv, 2)
            if total == 0 and ffv == 0 and ipv == 0:
                continue
            rows.append(ClinicRow(clinic=clinic, fixed_fee=round(ffv, 2),
                                  drg=round(ipv, 2), total=round(total, 2)))
        rows.sort(key=lambda r: -r.total)
        return rows
    return []


def _clinic_key(name: str) -> str:
    """«RENAL DISEASES», «Renal  Diseases» and «RENAL-DISEASES» are one
    clinic written three ways."""
    up = unicodedata.normalize("NFD", str(name)).upper()
    up = "".join(c for c in up if not unicodedata.combining(c))
    return re.sub(r"[^Α-ΩA-Z0-9]", "", up)


def apply_class_split(base: list[ClinicRow],
                      detail: list[ClinicRow]) -> list[ClinicRow]:
    """`base` holds the authoritative per-clinic totals; `detail` only knows
    how to *classify* — which euros are daily treatments and which are
    Z-catalogue drugs/procedures.  Carry that classification across clinic by
    clinic and let the DRG column be what is left of the clinic's own total.

    A clinic whose classified euros exceed its total is left unsplit: that is
    a finding to look at, not something to force into the columns."""
    if not detail:
        return base
    cls: dict[str, list[float]] = {}
    for d in detail:
        cur = cls.setdefault(_clinic_key(d.clinic), [0.0, 0.0])
        cur[0] = round(cur[0] + d.fixed_fee, 2)
        cur[1] = round(cur[1] + d.z_drugs, 2)
    out: list[ClinicRow] = []
    for r in base:
        daily, z = cls.get(_clinic_key(r.clinic), (0.0, 0.0))
        rest = round(r.total - daily - z, 2)
        if (daily or z) and rest >= -0.005:
            out.append(ClinicRow(clinic=r.clinic, drg=max(rest, 0.0),
                                 fixed_fee=daily, z_drugs=z, total=r.total))
        else:
            out.append(r)
    return out


def merge_clinic_rows(a: list[ClinicRow], b: list[ClinicRow]) -> list[ClinicRow]:
    """Two per-clinic views of the same inpatient population (ΟΑΥ's pivot, the
    per-claim detail table, the claims file's per-speciality grouping).  Keep
    the totals from whichever accounts for more of the bucket — a partial
    table must never shrink the split — and borrow the daily/Z classification
    from the other one when only it carries a classification."""
    if not a:
        return b
    if not b:
        return a
    base, other = ((a, b) if round(sum(r.total for r in a), 2)
                   >= round(sum(r.total for r in b), 2) else (b, a))
    if any(r.z_drugs for r in base):
        return base
    if any(r.z_drugs for r in other):
        return apply_class_split(base, other)
    return base


def _per_clinic_rows(sheets: dict[str, pd.DataFrame]) -> list[ClinicRow]:
    """ΟΑΥ's per-clinic pivot carries every clinic's total but lumps daily
    treatments and Z-catalogue items together under FIXED FEE; the per-claim
    detail table carries «Procedure Class Id», which tells those two apart but
    often lists only the fixed-fee side.  Combine them."""
    return merge_clinic_rows(_per_clinic_detail_sheet(sheets),
                             _per_clinic_from_detail(sheets))


def _is_number(v) -> bool:
    if v is None or isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return v == v
    s = str(v).replace("€", "").strip()   # cells like '€ 0.00'
    return bool(s) and bool(AMOUNT_RE.fullmatch(s) or re.fullmatch(r"-?\d+([.,]\d+)?", s))


# --------------------------------------------------- 3. claims «all»

SEGMENTS = ["Inpatient", "Outpatient Specialists", "A&E", "Nurses-Midwives", "Allied Health"]

_SEGMENT_ALIASES = {
    "INPATIENT": "Inpatient",
    "IS": "Inpatient",
    "IP": "Inpatient",
    "INPATIENT SERVICES": "Inpatient",
    "OUTPATIENT SPECIALISTS": "Outpatient Specialists",
    "OUTPATIENT SPECIALIST": "Outpatient Specialists",
    "OS": "Outpatient Specialists",
    "A&E": "A&E",
    "AE": "A&E",
    "ACCIDENT & EMERGENCY": "A&E",
    "ACCIDENT AND EMERGENCY": "A&E",
    "NURSES-MIDWIVES": "Nurses-Midwives",
    "NURSES MIDWIVES": "Nurses-Midwives",
    "NURSES/MIDWIVES": "Nurses-Midwives",
    "NM": "Nurses-Midwives",
    "ALLIED HEALTH": "Allied Health",
    "ALLIED HEALTH PROFESSIONALS": "Allied Health",
    "AP": "Allied Health",
    "AHP": "Allied Health",
}


def _canon_segment(raw: str) -> str:
    up = norm_label(str(raw))
    if up in _SEGMENT_ALIASES:
        return _SEGMENT_ALIASES[up]
    # keyword fallback for longer / Greek variants
    if "INPATIENT" in up or "ΕΝΔΟΝΟΣΟΚ" in up:
        return "Inpatient"
    if "SPECIALIST" in up or "ΕΙΔΙΚΟΙ" in up:
        return "Outpatient Specialists"
    if "EMERGENCY" in up or "ΕΠΕΙΓ" in up or "ΑΤΥΧΗΜ" in up or "ΤΑΕΠ" in up:
        return "A&E"
    if "NURSE" in up or "MIDWI" in up or "ΝΟΣΗΛΕΥΤ" in up or "ΜΑΙ" == up:
        return "Nurses-Midwives"
    if "ALLIED" in up or "ΑΛΛΟΙ ΕΠΑΓΓΕΛΜ" in up:
        return "Allied Health"
    return str(raw).strip()


def extract_claims_all(data: bytes) -> ClaimsAll:
    if data.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"<"):
        return _extract_claims_xml(data)
    sheets = _load_sheets(data)
    for _, df in sheets.items():
        hr = _find_header(df, ["DR SEGMENT"])
        if hr is None:
            continue
        t = _table_at(df, hr)
        seg_col = _col(t, "DR SEGMENT")
        amt_col = _col(t, "HIO REIMB")
        if seg_col is None or amt_col is None:
            raise ExtractionError("Claims «all»: λείπει στήλη DR SEGMENT ή HIO REIMB")
        t = t[t[seg_col].notna()]
        out = _aggregate_claims(t, seg_col, amt_col)
        # ΟΑΥ sometimes hands over the claims of SEVERAL cheques in one file —
        # a month's own cheque and an earlier one.  Keep each cheque apart so
        # the reconciliation can read the one it is settling.
        pay_col = _col(t, "PAYMENT NO", "PAYMENT NUMBER", "ΑΡ ΠΛΗΡΩΜΗΣ")
        if pay_col is not None:
            keys = t[pay_col].map(_cheque_text)
            cheques = sorted({k for k in keys if k})
            if len(cheques) > 1:
                for cheque in cheques:
                    out.by_cheque[cheque] = _aggregate_claims(
                        t[keys == cheque], seg_col, amt_col)
        return out
    raise ExtractionError("Claims «all»: δεν βρέθηκε στήλη DR SEGMENT")


def _cheque_text(v) -> str:
    text = str(v).strip().split(".")[0]
    return "" if text.lower() in ("", "nan", "none") else text


def _aggregate_claims(t: pd.DataFrame, seg_col: str, amt_col: str) -> ClaimsAll:
    """Every figure the reconciliation reads off the claims file, for whatever
    slice of it is passed in."""
    out = ClaimsAll()
    amounts = t[amt_col].map(parse_amount)
    segs = t[seg_col].map(_canon_segment)
    for seg, s in amounts.groupby(segs):
        out.by_segment[str(seg)] = round(float(s.sum()), 2)
    # keep inpatient row detail for old-claim candidate explanations
    id_col = _col(t, "CLAIM ID")
    date_col = _col(t, "INVOICE DATE")
    if id_col is not None:
        ip_mask = segs == "Inpatient"
        for idx in t.index[ip_mask]:
            out.inpatient_rows.append((
                str(t.at[idx, id_col]),
                str(t.at[idx, date_col]) if date_col is not None else "",
                round(parse_amount(t.at[idx, amt_col]), 2)))
    # CLAIM ID → amount for the outpatient streams (the XML universe)
    if id_col is not None:
        out_mask = ~segs.isin(["Inpatient", "A&E"])
        for idx in t.index[out_mask]:
            cid = str(t.at[idx, id_col]).strip()
            if cid and cid != "nan":
                out.outpatient_by_claim[cid] = round(
                    out.outpatient_by_claim.get(cid, 0.0)
                    + parse_amount(t.at[idx, amt_col]), 2)
    _per_clinic_detail(t, seg_col, amt_col, amounts, out)
    _per_doctor_detail(t, amt_col, amounts, segs, out)
    return out


def _per_doctor_detail(t: pd.DataFrame, amt_col: str, amounts: pd.Series,
                       segs: pd.Series, out: ClaimsAll) -> None:
    """(segment, speciality, doctor) sums off the ROW-LEVEL detail — drives
    the By_Doctor tab; never taken from any ΟΑΥ-printed total."""
    doc_col = _col(t, "ASSOCIATED DOCTOR", "DOCTOR NAME", "ΙΑΤΡΟΣ")
    spec_col = _col(t, "DR SPECIALITY", "SPECIALTY", "SPECIALITY", "ΕΙΔΙΚΟΤΗΤΑ")
    if doc_col is None:
        return
    specs = (t[spec_col].fillna("—").astype(str) if spec_col is not None
             else pd.Series("—", index=t.index))
    docs = t[doc_col].fillna("—").astype(str)
    g = amounts.groupby([segs, specs, docs]).sum()
    out.by_doctor = [(str(s), str(sp), str(d), round(float(v), 2))
                     for (s, sp, d), v in g.items()]
    out.by_doctor.sort(key=lambda r: (r[0], r[1], -r[3]))


def _per_clinic_detail(t: pd.DataFrame, seg_col: str, amt_col: str,
                       amounts: pd.Series, out: ClaimsAll) -> None:
    """Optional per-clinic / per-specialty detail for the By_Clinic_Split tab."""
    clinic_col = _col(t, "CLINIC", "DEPARTMENT", "ΚΛΙΝΙΚΗ")
    spec_col = _col(t, "SPECIALTY", "SPECIALITY", "ΕΙΔΙΚΟΤΗΤΑ")
    ff_col = _col(t, "FIXED FEE", "FF AMOUNT")
    drg_col = _col(t, "DRG AMOUNT", "DRG REIMB")
    if drg_col == ff_col:
        drg_col = None
    seg = t[seg_col].map(_canon_segment)

    ip = t[seg == "Inpatient"]
    group_col = clinic_col or spec_col
    if group_col is not None and not ip.empty:
        for clinic, g in ip.groupby(ip[group_col].fillna("—").astype(str)):
            total = round(float(g[amt_col].map(parse_amount).sum()), 2)
            ff = round(float(g[ff_col].map(parse_amount).sum()), 2) if ff_col else 0.0
            drg = round(float(g[drg_col].map(parse_amount).sum()), 2) if drg_col else 0.0
            if not ff_col and not drg_col:
                ff = 0.0
                drg = 0.0
            out.inpatient_by_clinic.append(
                ClinicRow(clinic=clinic, fixed_fee=ff, drg=drg, total=total))
        out.inpatient_by_clinic.sort(key=lambda r: -r.total)

    if spec_col is not None:
        os_rows = t[seg == "Outpatient Specialists"]
        if not os_rows.empty:
            for spec, g in os_rows.groupby(os_rows[spec_col].fillna("—").astype(str)):
                out.os_by_specialty[str(spec)] = round(float(g[amt_col].map(parse_amount).sum()), 2)


def _extract_claims_xml(data: bytes) -> ClaimsAll:
    root = etree.fromstring(data)
    out = ClaimsAll()
    sums: dict[str, float] = {}
    for el in root.iter():
        tag = etree.QName(el.tag).localname.lower() if isinstance(el.tag, str) else ""
        if tag in ("claim", "record", "row"):
            seg, amt = None, None
            for child in el.iter():
                ctag = etree.QName(child.tag).localname.lower() if isinstance(child.tag, str) else ""
                if ctag in ("drsegment", "segment"):
                    seg = _canon_segment(child.text or "")
                elif "reimb" in ctag:
                    amt = parse_amount(child.text)
            if seg and amt is not None:
                sums[seg] = sums.get(seg, 0.0) + amt
    if not sums:
        raise ExtractionError("Claims XML: δεν βρέθηκαν εγγραφές με segment/amount")
    out.by_segment = {k: round(v, 2) for k, v in sums.items()}
    return out


# --------------------------------------------------- 4. pharma claims

def extract_pharma_claims(data: bytes) -> PharmaClaims:
    sheets = _load_sheets(data)
    for _, df in sheets.items():
        hr = _find_header(df, ["TYPE"])
        if hr is None:
            continue
        t = _table_at(df, hr)
        type_col = _col(t, "TYPE")
        amt_col = _col(t, "HIO REIMB")
        if type_col is None or amt_col is None:
            continue
        t = t[t[type_col].notna()]
        out = PharmaClaims()
        amounts = t[amt_col].map(parse_amount)
        for typ, s in amounts.groupby(t[type_col].astype(str).str.strip()):
            out.by_type[str(typ)] = round(float(s.sum()), 2)
        if not (set(map(str.upper, out.by_type)) & {"DRUGS", "CONSUMABLES"}):
            continue
        return out
    raise ExtractionError("Pharma claims: δεν βρέθηκε στήλη TYPE με Drugs/Consumables")


# ----------------------------------------------- 5. pharmacist fee (PDF)

def _stated_unit_prices(text: str) -> list[float]:
    """Every plausible per-package fee stated on a «Τιμή Μονάδας» line, most
    frequent first — the price changes month to month, so it is read, never
    assumed."""
    seen: dict[float, int] = {}
    for line in text.splitlines():
        up = strip_accents(line)
        if "ΤΙΜΗ ΜΟΝΑΔΑΣ" not in up and "UNIT PRICE" not in up:
            continue
        for amt in find_amounts(line):
            if 0.05 <= amt <= 20:
                seen[amt] = seen.get(amt, 0) + 1
    return [a for a, _ in sorted(seen.items(), key=lambda kv: -kv[1])]


def parse_pharmacist_fee_text(text: str) -> PharmacistFee:
    """Parse the Αμοιβή Φαρμακοποιού table: invoice ID, unit price, packages,
    amount.  The unit price is READ from the document (1.60 € historically,
    1.62 € in newer months — it changes): find the (unit, packages, amount)
    triple on a line where packages × unit = amount."""
    best: Optional[PharmacistFee] = None
    for line in text.splitlines():
        amounts = find_amounts(line)
        if len(amounts) < 2:
            continue
        ints = [int(parse_amount(i))
                for i in re.findall(r"\b\d{1,3}(?:[.,]\d{3})+\b|\b\d+\b", line)
                if parse_amount(i) == int(parse_amount(i))]
        invoice = ""
        m = re.search(r"\b(?=\w*\d)([A-Z]{0,4}\d[\w\-/]{3,})\b", line)
        if m and not re.fullmatch(r"[\d.,]+", m.group(1)):
            invoice = m.group(1)
        for pkg in sorted(set(ints), reverse=True):
            if pkg <= 1:
                continue
            for unit in amounts:
                if not 0.05 <= unit <= 20:      # plausible per-package fee
                    continue
                expected = round(pkg * unit, 2)
                for amt in amounts:
                    if amt is unit:
                        continue
                    if abs(amt - expected) < 0.005:
                        cand = PharmacistFee(packages=pkg, unit_price=unit,
                                             amount=amt, invoice_id=invoice)
                        if best is None or cand.packages > best.packages:
                            best = cand
    if best:
        return best
    # fallback: stated total on a Σύνολο line, divided by the unit price.
    # The price is per-month (1,60 € historically, 1,62 € later) — look for a
    # stated «Τιμή Μονάδας» first and only then fall back to the constant, so
    # a month priced differently is never silently converted at 1,60 €.
    total = None
    for line in text.splitlines():
        if "ΣΥΝΟΛ" in strip_accents(line):
            amts = find_amounts(line)
            if amts:
                total = amts[-1]
    if total is not None:
        for unit in _stated_unit_prices(text) + [PHARMACIST_FEE_UNIT_PRICE]:
            pkg = round(total / unit)
            if pkg > 0 and abs(pkg * unit - total) < 0.005:
                return PharmacistFee(packages=pkg, unit_price=unit, amount=total)
    raise ExtractionError(
        "Αμοιβή Φαρμακοποιού: δεν βρέθηκε γραμμή συσκευασίες × τιμή μονάδας = ποσό")


def extract_pharmacist_fee(data: bytes, raw_text: Optional[str] = None) -> PharmacistFee:
    if raw_text is None:
        from .identify import extract_pdf_text
        raw_text, _ = extract_pdf_text(data)
    return parse_pharmacist_fee_text(raw_text)


# --------------------------------------------------------- 1. SRA (PDF)

# SRA code -> (bucket, channel, supporting HIO report).  Keyword fallback
# below handles SRAs whose lines carry no explicit code.  HEMO is an
# adjustment on institutional care; adjust here if a hospital's SRA buckets
# it differently — acceptance fixtures will catch it.
SRA_CODE_MAP: dict[str, tuple[Bucket, str, str]] = {
    "IS": (Bucket.INPATIENT, "Claims", "Ενδ. Πληρωμένες Απαιτήσεις"),
    "AE": (Bucket.AE, "Claims", "Πληρωμένες Απαιτήσεις «all»"),
    "A&E": (Bucket.AE, "Claims", "Πληρωμένες Απαιτήσεις «all»"),
    "OS": (Bucket.OUTPATIENT, "Claims", "Πληρωμένες Απαιτήσεις «all»"),
    "NM": (Bucket.OUTPATIENT, "Claims", "Πληρωμένες Απαιτήσεις «all»"),
    "AP": (Bucket.OUTPATIENT, "Claims", "Πληρωμένες Απαιτήσεις «all»"),
    "PD": (Bucket.OUTPATIENT, "Claims", "Πληρωμένες Απαιτήσεις «all»"),
    "PD-CAP": (Bucket.OUTPATIENT, "Capitation", "Capitation Report"),
    # PD fixed-price items (out-of-office hours, vaccinations) — apart from
    # the daily PD lines so «SRA PD = capitation + claims PD» ties exactly
    "PD-FP": (Bucket.OUTPATIENT, "Fixed price", "—"),
    "PD-KPI": (Bucket.OUTPATIENT, "KPI", "Ποιοτικά Κριτήρια"),
    "KPI": (Bucket.OUTPATIENT, "KPI", "Ποιοτικά Κριτήρια"),
    "MRI": (Bucket.OUTPATIENT, "KPI", "Ποιοτικά Κριτήρια"),
    "CT": (Bucket.OUTPATIENT, "KPI", "Ποιοτικά Κριτήρια"),
    "MRI/CT": (Bucket.OUTPATIENT, "KPI", "Ποιοτικά Κριτήρια"),
    "HEMO": (Bucket.INPATIENT, "Adjustment", "Hemodialysis report"),
    "PHD": (Bucket.PHARMA, "Claims", "Πληρωμένες Απαιτήσεις ΦΑΡΜΑΚΑ"),
    "PHC": (Bucket.PHARMA, "Claims", "Πληρωμένες Απαιτήσεις ΦΑΡΜΑΚΑ"),
    "PHF": (Bucket.PHARMA, "Fee", "Pharmacist Fee Report"),
    # real SRAs pay pharmacy claims as daily «PH - HCP SERVICES» invoices
    "PH": (Bucket.PHARMA, "Claims", "Πληρωμένες Απαιτήσεις ΦΑΡΜΑΚΑ"),
    # pharmacy credit notes / deductions / manual adjustments — kept apart
    # from the daily PH lines so «claims gross = PH − fee» ties exactly
    "PH-ADJ": (Bucket.PHARMA, "Adjustment", "Πληρωμένες Απαιτήσεις ΦΑΡΜΑΚΑ"),
    # ISSUANCES / EOAF settlements: ΟΑΥ books these to the balance-sheet
    # account 11202192 «AR- Unearned Revenue- EOAF», not to the 255xx
    # pharma centres — so they must not pollute the pharma tie
    "PH-EOAF": (Bucket.PHARMA, "EOAF settlement", "—"),
    # A&E-referral and similar A&E adjustments, apart from the daily AE lines
    "AE-ADJ": (Bucket.AE, "Adjustment", "Πληρωμένες Απαιτήσεις «all»"),
    # «ADJ-AE Referral IS» deductions: GL books them against inpatient
    # income (26xxx) — verified to the cent on Apr-2026
    "IS-ADJ": (Bucket.INPATIENT, "Adjustment", "Πληρωμένες Απαιτήσεις «all»"),
    # «ADJ-New Reimb» / COR./REV corrections of the OS reimbursement method
    # — apart from the daily OS lines so claims-vs-SRA ties stay clean
    "OS-ADJ": (Bucket.OUTPATIENT, "Adjustment", "Πληρωμένες Απαιτήσεις «all»"),
    # one-off prior-period settlement cheques (year-end DRG true-up,
    # innovative-antibiotics reimbursement): pass-throughs that belong to
    # earlier periods — kept out of every monthly cross-check
    "IS-PRIOR": (Bucket.INPATIENT, "Prior-period", "—"),
    # «ADJ-PET CT- IS-Adjustment for PET CT»: an inpatient adjustment of the
    # radiology day cases — not the MRI/CT quality criteria its «CT» suggests
    "IS-PETCT": (Bucket.INPATIENT, "Adjustment", "—"),
    "PH-PRIOR": (Bucket.PHARMA, "Prior-period", "—"),
}

# adjustment markers that split a stream's ADJ/CRN lines from its daily lines
_ADJ_MARKER_RE = re.compile(
    r"ADJ|CRN|CREDIT|CORR|DEDUCTION|ISSUANCE|STOCK|MANUAL|OTC")

# PD fixed-price items paid outside the daily PD invoices
_PD_FP_RE = re.compile(r"OOH|OUT OF HOURS|INFLUENZA|HPV|VAXPRO|VACCIN|ΕΜΒΟΛΙ")

_KEYWORD_CODES = [
    # (accent-stripped keyword(s) all required, code) — most specific first
    (["ΑΜΟΙΒΗ ΦΑΡΜΑΚΟΠΟΙΟΥ"], "PHF"),
    (["PHARMACIST FEE"], "PHF"),
    (["ANTIBIOTIC"], "PH-PRIOR"),  # innovative-antibiotics settlement cheques
    (["NEW REIMB"], "OS"),        # COR./REV corrections of the OS reimb method
    (["HPV"], "PD-FP"),           # vaccination corrections (PD fixed price)
    (["VAXPRO"], "PD-FP"),
    (["INFLUENZA"], "PD-FP"),
    (["ΕΜΒΟΛΙ"], "PD-FP"),
    (["ΑΝΑΛΩΣΙΜ"], "PHC"),
    (["CONSUMABLE"], "PHC"),
    (["ΦΑΡΜΑΚ"], "PHD"),
    (["DRUG"], "PHD"),
    (["ΣΥΝΤΑΓ"], "PHD"),      # χειρόγραφες συνταγές (handwritten prescriptions)
    (["ISSUANCE"], "PHD"),    # EOAF issuances deductions
    (["EOAF"], "PHD"),
    (["OTC"], "PHD"),         # over-the-counter reversals / VAT corrections
    (["PHARMACY"], "PH"),     # PharmacyLine adjustments
    (["ΑΙΜΟΚΑΘΑΡΣ"], "HEMO"),
    (["HEMODIALYSIS"], "HEMO"),
    (["ΚΑΤΑ ΚΕΦΑΛΗΝ"], "PD-CAP"),
    (["CAPITATION"], "PD-CAP"),
    (["ΠΟΙΟΤΙΚΑ"], "KPI"),
    (["MRI"], "MRI"),
    (["ΕΝΔΟΝΟΣΟΚΟΜΕΙΑΚ"], "IS"),
    (["INPATIENT"], "IS"),
    (["ΑΤΥΧΗΜΑΤ"], "AE"),
    (["ΕΠΕΙΓΟΝΤ"], "AE"),
    (["EMERGENCY"], "AE"),
    (["ΤΑΕΠ"], "AE"),
    (["ΝΟΣΗΛΕΥΤ"], "NM"),
    (["ΜΑΙΕΣ"], "NM"),
    (["NURSE"], "NM"),
    (["MIDWI"], "NM"),
    (["ΑΛΛΟΙ ΕΠΑΓΓΕΛΜΑΤ"], "AP"),
    (["ALLIED"], "AP"),
    (["ΠΡΟΣΩΠΙΚΟΙ ΙΑΤΡΟΙ"], "PD"),
    (["PERSONAL DOCTOR"], "PD"),
    (["ΕΙΔΙΚΟΙ ΙΑΤΡΟΙ"], "OS"),
    (["ΕΞΩΝΟΣΟΚΟΜΕΙΑΚ"], "OS"),
    (["OUTPATIENT SPECIALIST"], "OS"),
]


# Invoice descriptions on real SRAs start with the stream code, e.g.
# «AE - HCP SERVICES».  Longer alternatives first; IP is an alias of IS.
_CODE_TOKEN_RE = re.compile(r"\b(A&E|PHD|PHC|PHF|PH|HEMO|MRI|CT|IP|IS|AE|OS|NM|AP|PD)\b")
_CODE_ALIASES = {"IP": "IS"}


def classify_sra_line(code: str, description: str) -> tuple[str, Bucket, str, str]:
    """(canonical code, bucket, channel, source report) for an SRA line."""
    up_desc = strip_accents(description)
    code = (code or "").strip().upper()
    if code not in SRA_CODE_MAP:
        # semantic pre-pass BEFORE the code-token scan: these descriptions
        # carry a misleading stream token («CRN-Packages PH - ...» is a fee
        # correction, «ADJ- IS - Adjustment for Hemodialysis» is the hemo
        # adjustment whose bucket depends on the patient)
        if "PACKAG" in up_desc:
            code = "PHF"        # pharmacist-fee package corrections (CRN)
        elif "HEMODIALY" in up_desc or "ΑΙΜΟΚΑΘΑΡΣ" in up_desc:
            code = "HEMO"
        elif "PET CT" in up_desc or "PETCT" in up_desc:
            code = "IS-PETCT"
    if code not in SRA_CODE_MAP:
        # real SRA lines are invoice-level: the stream code sits inside the
        # description («AE - HCP SERVICES») — take the first code token
        m = _CODE_TOKEN_RE.search(up_desc)
        if m:
            code = _CODE_ALIASES.get(m.group(1), m.group(1))
    if code not in SRA_CODE_MAP:
        for keywords, kcode in _KEYWORD_CODES:
            if all(k in up_desc for k in keywords):
                code = kcode
                break
    if code in SRA_CODE_MAP:
        # refine PD: capitation vs FFS by description
        if code == "PD" and ("ΚΑΤΑ ΚΕΦΑΛΗΝ" in up_desc or "CAPITATION" in up_desc):
            code = "PD-CAP"
        elif code == "PD" and ("KPI" in up_desc or "ΠΟΙΟΤΙΚ" in up_desc):
            code = "PD-KPI"
        elif code == "PD" and _PD_FP_RE.search(up_desc):
            # fixed-price PD items (OOH, vaccinations) — apart from the
            # daily lines so «SRA PD = capitation + claims PD» ties exactly
            code = "PD-FP"
        # credit notes / corrections split away from the daily claim lines,
        # so «SRA PH = claims gross + fee» and «SRA AE = GL 25801» tie exactly
        elif (code == "IS" and _ADJ_MARKER_RE.search(up_desc)
                and "YEAR END" in up_desc):
            # «ADJ-DRG- IS - Year End Adj.»: prior-year settlement, not part
            # of the month's inpatient claims
            code = "IS-PRIOR"
        elif (code in ("PH", "PHD", "PHC") and _ADJ_MARKER_RE.search(up_desc)
                and ("ISSUANCE" in up_desc or "EOAF" in up_desc)):
            code = "PH-EOAF"
        elif code in ("PH", "PHD", "PHC") and _ADJ_MARKER_RE.search(up_desc):
            code = "PH-ADJ"
        elif (code in ("AE", "A&E", "IS") and _ADJ_MARKER_RE.search(up_desc)
                and "REFERRAL" in up_desc and re.search(r"\bIS\b", up_desc)):
            # «ADJ-AE Referral IS»: an inpatient-income deduction (GL 26xxx)
            code = "IS-ADJ"
        elif code in ("AE", "A&E") and _ADJ_MARKER_RE.search(up_desc):
            code = "AE-ADJ"
        elif code == "OS" and _ADJ_MARKER_RE.search(up_desc):
            code = "OS-ADJ"
        b, ch, src = SRA_CODE_MAP[code]
        return code, b, ch, src
    # unknown line: park in Outpatient and let the zero-checks surface it
    return code or "??", Bucket.OUTPATIENT, "Unmapped", "—"


_SUPPLIER_CODE_RE = re.compile(r"\bF1\d{3}\b")

# leading invoice date on wrapped/adjustment lines («30/04/2026 CRN-Packages …»)
_LEAD_DATE_RE = re.compile(r"^\s*(\d{1,2}/\d{1,2}/\d{4})")


# CRN-Packages corrections vs the fee invoice itself (both carry code PHF)
_CORRECTION_RE = re.compile(r"CRN|COR\.|CORRECTION|ADJ")


def parse_sra_supplier(text: str) -> tuple[Optional[str], Optional[str], str]:
    """(provider F-code, printed payee label, cheque number) from an SRA
    header — WITHOUT parsing the payment lines.

    ΟΑΥ pays OKYπY units that are not one of the 8 hospitals (the mental
    health services), each on its own cheque; identification needs the code
    and the cheque to group a multi-provider batch.  The payee text wraps
    across two header lines («...INCOME-MENTAL / HEALTH-F1070 Payment
    Currency: EUR»), so the label is stitched back together."""
    head = text.splitlines()[:20]
    code = None
    label = None
    for i, raw in enumerate(head):
        m = _SUPPLIER_CODE_RE.search(raw)
        if m:
            code = m.group(0)
            here = raw[:m.start()]
            before = head[i - 1] if i else ""
            joined = f"{before} {here}".strip()
            joined = re.sub(r"\b(?:PAYMENT|CURRENCY|DATE|CHEQUE|NO)\b.*", "",
                            strip_accents(joined)).strip(" -:")
            label = re.sub(r"\s{2,}", " ", joined) or None
            break
    cheque = ""
    cm = _CHEQUE_RE.search(strip_accents(text))
    if cm:
        cheque = cm.group(1)
    return code, label, cheque


def sra_sum_in_period(sra, codes: list[str], year: Optional[int],
                      month: Optional[int], current: bool = True,
                      corrections_only: bool = False) -> float:
    """Sum SRA lines of the given codes whose invoice date falls IN (current)
    or OUTSIDE (current=False) the service month.  ΟΑΥ's ledger books
    corrections in the month they belong to, so this split is what makes the
    GL fee account reconcile.  corrections_only skips the fee invoice itself
    (older SRAs pay it as its own PHF line)."""
    total = 0.0
    for l in sra.lines:
        if l.code not in codes:
            continue
        if corrections_only and not _CORRECTION_RE.search(strip_accents(l.description)):
            continue
        m = _LEAD_DATE_RE.match(l.date or "")
        in_period = False
        if m and year and month:
            d, mo, y = m.group(1).split("/")
            in_period = (int(y) == year and int(mo) == month)
        if in_period == current:
            total += l.amount
    return round(total, 2)

_CHEQUE_RE = re.compile(
    r"(?:ΑΡ\.?\s*ΕΠΙΤΑΓΗΣ|ΕΠΙΤΑΓΗ|CHEQUE(?:\s*NO\.?)?|ΑΡ\.?\s*ΠΛΗΡΩΜΗΣ|PAYMENT\s*(?:NO|REF)\.?)"
    r"\s*[:.]?\s*#?(\d{4,})", re.IGNORECASE)

# trailing '-' = credit; integer part optional — ΟΑΥ prints cents-only
# amounts as «.26»
_AMT = r"-?(?:\d{1,3}(?:[.,]\d{3})*|\d+)?[.,]\d{2}-?"

_LINE_RE = re.compile(
    rf"^\s*(?P<code>[A-Z][A-Z&/\-]{{0,7}})?\s*(?P<desc>.*?)\s+(?P<amount>{_AMT})\s*€?\s*$")

# real SRA line: Invoice Date | Invoice No | Description | Invoice Total |
# Currency | Amount Paid — e.g.
# «01/03/2026 5636247 AE - HCP SERVICES 22,101.00 EUR 22,101.00»
_INVOICE_LINE_RE = re.compile(
    rf"^\s*(?P<date>\d{{1,2}}/\d{{1,2}}/\d{{4}})\s+(?P<inv>\d{{4,}})\s+(?P<desc>.+?)\s+"
    rf"(?P<total>{_AMT})\s+(?P<cur>[A-Z]{{3}})\s+(?P<paid>{_AMT})\s*$")


_DOCTOR_CODE_RE = re.compile(r"\b([A-Z]\d{3,5})\b")


def _doctor_code(desc: str, raw_lines: list, n: int) -> str:
    """ΟΑΥ's doctor code for a line, «D2012».

    Some lines carry it inside the description («PD-KPIs-08-2026-ADULT-D1233»);
    on the per-doctor OS adjustments the description column is too narrow and
    the code wraps onto the next printed line («Met D2012»).  Only a WRAPPED
    fragment is read — a line that parses as an invoice row of its own is the
    next payment, not this one's tail."""
    m = _DOCTOR_CODE_RE.search(desc or "")
    if m:
        return m.group(1)
    for nxt in raw_lines[n + 1:n + 3]:
        if not nxt.strip():
            break
        if _INVOICE_LINE_RE.match(nxt) or _LINE_RE.match(nxt):
            break                       # a row of its own, not a continuation
        m = _DOCTOR_CODE_RE.search(nxt)
        if m:
            return m.group(1)
    return ""


def parse_sra_text(text: str) -> SRA:
    """Parse every SRA line: code, description, amount; plus cheque number and
    stated total.  Never guesses an amount — lines without a parseable amount
    are ignored, and the SRA-vs-cheque zero-check catches any loss."""
    from .identify import find_hospital, find_service_period

    cheque = ""
    m = _CHEQUE_RE.search(strip_accents(text))
    if m:
        cheque = m.group(1)

    # supplier F-code from the header block («...INCOME-LARN-F1085») — the
    # first F1xxx before the invoice lines; satellite suppliers (health
    # centres) carry codes outside the 8 hospitals
    supplier = None
    for raw in text.splitlines()[:20]:
        sm = _SUPPLIER_CODE_RE.search(raw)
        if sm:
            supplier = sm.group(0)
            break

    lines: list[SRALine] = []
    stated_total: Optional[float] = None
    raw_lines = text.splitlines()
    for n, raw in enumerate(raw_lines):
        line = raw.rstrip()
        if not line.strip():
            continue
        up = strip_accents(line)
        # invoice-level line (the real SRA format) takes priority
        inv = _INVOICE_LINE_RE.match(line)
        if inv:
            desc = inv.group("desc").strip()
            amount = parse_amount(inv.group("paid"))  # Amount Paid column
            canon, bucket, channel, src = classify_sra_line("", desc)
            lines.append(SRALine(code=canon,
                                 description=f"{desc} ({inv.group('date')} #{inv.group('inv')})",
                                 amount=amount, bucket=bucket, channel=channel,
                                 source_report=src, date=inv.group("date"),
                                 doctor=_doctor_code(desc, raw_lines, n)))
            continue
        m = _LINE_RE.match(line)
        if not m:
            continue
        amount = parse_amount(m.group("amount"))
        desc = (m.group("desc") or "").strip()
        code = (m.group("code") or "").strip()
        if re.search(r"(ΓΕΝΙΚΟ\s+)?ΣΥΝΟΛΟ|(?:GRAND\s+)?TOTAL", up) and "ΥΠΟΣΥΝΟΛ" not in up and "SUBTOTAL" not in up:
            stated_total = amount  # keep the LAST total line (grand total)
            continue
        if "ΥΠΟΣΥΝΟΛ" in up or "SUBTOTAL" in up:
            continue
        # wrapped-row fragments: a continuation line like «se 12.25» carries
        # a spilled amount from the row above — counting it double-counts
        letters = re.sub(r"[^A-Za-zΑ-Ωα-ωΆ-Ώά-ώ]", "", (code or "") + desc)
        if len(letters) < 3:
            continue
        canon, bucket, channel, src = classify_sra_line(code, desc or code)
        dm = _LEAD_DATE_RE.match((code + " " + desc).strip())
        lines.append(SRALine(code=canon, description=desc or canon, amount=amount,
                             bucket=bucket, channel=channel, source_report=src,
                             date=dm.group(1) if dm else "",
                             doctor=_doctor_code(desc or code, raw_lines, n)))
    if not lines:
        raise ExtractionError("SRA: δεν αναγνωρίστηκαν γραμμές πληρωμής στο PDF")
    if stated_total is None:
        raise ExtractionError("SRA: δεν βρέθηκε γραμμή Σύνολο (stated cheque total)")
    sra = SRA(cheque_no=cheque or "UNKNOWN", stated_total=stated_total, lines=lines)
    for l in sra.lines:
        l.cheque = sra.cheque_no
    sra.hospital_code = find_hospital(text)
    sra.supplier_code = supplier
    sra.year, sra.month = find_service_period(text)
    return sra


def extract_sra(data: bytes, raw_text: Optional[str] = None) -> SRA:
    if raw_text is None:
        from .identify import extract_pdf_text
        raw_text, _ = extract_pdf_text(data)
    return parse_sra_text(raw_text)


def merge_sras(sras: list[SRA], hospital_code: Optional[str] = None) -> SRA:
    """A month can be settled by several cheques: merge multiple SRAs into
    one logical SRA.  Lines are concatenated (tagged with their cheque so the
    workbook keeps the audit trail), totals summed, and .parts keeps the
    per-cheque tie-out for gate 4.

    Cheques whose SRA header carries a supplier F-code that is neither the
    batch hospital nor any of the 8 OKYπY hospitals (satellite health
    centres, e.g. F1085) get code SAT — they count in the cash but sit
    outside the hospital's claims/GL files.  A cheque made out to ANOTHER
    OKYπY hospital is NOT a satellite: it is a mixed batch and must trip
    validation gate 2 instead of being silently reclassified."""
    def _is_sat(s: SRA) -> bool:
        return (hospital_code is not None and s.supplier_code is not None
                and s.supplier_code != hospital_code
                and s.supplier_code not in HOSPITALS)

    if len(sras) == 1:
        s = sras[0]
        s.parts = [(s.cheque_no, s.lines_total, s.stated_total)]
        if _is_sat(s):
            for l in s.lines:
                l.code, l.channel = "SAT", "Satellite"
        return s
    lines: list[SRALine] = []
    parts: list[tuple[str, float, float]] = []
    for s in sras:
        sat = _is_sat(s)
        for l in s.lines:
            lines.append(SRALine(
                code="SAT" if sat else l.code, date=l.date, cheque=s.cheque_no,
                description=f"{l.description} [επ. {s.cheque_no}]",
                amount=l.amount, bucket=l.bucket,
                channel="Satellite" if sat else l.channel,
                source_report=f"SRA δορυφορικού παροχέα {s.supplier_code}" if sat
                              else l.source_report))
        parts.append((s.cheque_no, s.lines_total, s.stated_total))
    cheques = [s.cheque_no for s in sras]
    label = "+".join(cheques) if len(cheques) <= 2 else \
        "+".join(cheques[:2]) + f"+{len(cheques) - 2}"
    merged = SRA(cheque_no=label,
                 stated_total=round(sum(s.stated_total for s in sras), 2),
                 lines=lines, parts=parts)
    merged.hospital_code = next((s.hospital_code for s in sras if s.hospital_code), None)
    dated = next(((s.year, s.month) for s in sras if s.year), (None, None))
    merged.year, merged.month = dated
    return merged


# --------------------------------------------------------- GL extract

def extract_gl(data: bytes, hospital_code: str) -> GLExtract:
    sheets = _load_sheets(data)
    candidates = []
    for name, df in sheets.items():
        hr = _find_header(df, ["VENDOR_CODE", "EURO_AMOUNT"])
        if hr is not None:
            candidates.append((name, df, hr))
    # prefer the org-wide «ALL OKYPY MM.YY» sheet: real workbooks put
    # per-stream detail sheets (A&E clinic pivot, per-hospital copies)
    # FIRST, and reading one of those instead zeroes every other bucket
    candidates.sort(key=lambda c: 0 if "ALL OKYPY" in norm_label(c[0]) else 1)
    for _, df, hr in candidates[:1]:
        t = _table_at(df, hr)
        vc = _col(t, "VENDOR_CODE")
        cc = _col(t, "COST_CENTER", "COST_CENTRE")
        acc = _col(t, "ACCOUNT")
        amt = _col(t, "EURO_AMOUNT")
        t = t[t[vc].astype(str).str.strip().str.upper() == hospital_code.upper()]
        out = GLExtract()
        for _, row in t.iterrows():
            amount = parse_amount(row[amt])
            account = str(row[acc]).strip().split(".")[0] if acc else ""
            centre = str(row[cc]).strip().split(".")[0] if cc else ""
            if account == "51001001":
                out.capitation += amount
            elif account == "11202192":
                out.unearned_eoaf += amount
            elif centre == "26001":
                out.regular_drg += amount
            elif centre == "26002":
                out.specialized += amount
            elif centre == "26003":
                out.z_catalogue_only += amount
            elif centre == "26007":
                # per diem / zero-cost-weight DRGs — the daily treatments,
                # kept apart from the Z-catalogue proper (the .z_catalogue
                # property still returns 26003+26007 for the existing check)
                out.per_diem += amount
            elif centre == "25801":
                out.ae += amount
            elif centre == "25501":
                out.pharmacist_fee += amount
            elif centre.startswith("255"):
                out.pharma_other += amount
                # the Β' φάσης share: everything booked to the centre,
                # co-payments included — that is the figure finance reconciles
                if centre == "25511":
                    out.pharma_phase_b += amount
            elif centre.startswith("25"):
                out.outpatient += amount
            else:
                # a cost centre the map doesn't know: keep it AND remember
                # which centre it was, so the reconciliation can show it
                # instead of silently absorbing another hospital's coding
                out.other += amount
                key = centre or (account or "—")
                out.other_centres[key] = round(
                    out.other_centres.get(key, 0.0) + amount, 2)
        for attr in ("regular_drg", "specialized", "z_catalogue_only", "per_diem",
                     "ae", "pharmacist_fee", "pharma_other", "pharma_phase_b",
                     "outpatient",
                     "capitation", "unearned_eoaf", "other"):
            setattr(out, attr, round(getattr(out, attr), 2))
        return out
    raise ExtractionError("GL extract: δεν βρέθηκαν στήλες VENDOR_CODE / EURO_AMOUNT")


# --------------------------------------------------------- IS Auditor

def extract_is_auditor(data: bytes, hospital_code: str) -> ISAuditor:
    sheets = _load_sheets(data)
    for _, df in sheets.items():
        hr = _find_header(df, ["BILLING PROVIDER NAME", "DRG ID"])
        if hr is None:
            continue
        t = _table_at(df, hr)
        prov = _col(t, "BILLING PROVIDER NAME")
        drg_id = _col(t, "DRG ID")
        drg_ff = _col(t, "DRG/FF TOTAL AMOUNT")
        proc = _col(t, "PROCEDURES TOTAL AMOUNT")
        cat = _col(t, "INVOICE CATEGORY")
        # filter to the hospital by full provider name — real names are long
        # forms («ΓΕΝΙΚΟ ΝΟΣΟΚΟΜΕΙΟ ΑΜΜΟΧΩΣΤΟΥ (ΟΚΥπΥ)»), so match by
        # distinctive tokens; Nicosia explicitly excludes Makarios
        from .models import hospital_name_matches
        t = t[t[prov].map(lambda v: v is not None
                          and hospital_name_matches(hospital_code, str(v)))]
        # DRG flag: .notna() FIRST, then strip()!='' and lower()!='nan'
        # (pandas StringDtype represents missing as the string 'nan' after astype)
        ids = t[drg_id]
        drg_mask = ids.notna()
        as_str = ids.astype(str).str.strip()
        drg_mask &= (as_str != "") & (as_str.str.lower() != "nan")
        out = ISAuditor()
        if drg_ff:
            out.drg_fees = round(float(t.loc[drg_mask, drg_ff].map(parse_amount).sum()), 2)
        if proc:
            # Z-catalogue = ALL Procedures Total Amount (DRG rows + standalone ZD/ZF/ZC)
            out.z_catalogue = round(float(t[proc].map(parse_amount).sum()), 2)
        if cat:
            cats = t[cat].map(lambda v: strip_accents(str(v)))
            amounts = (t[drg_ff].map(parse_amount) if drg_ff else 0)
            normal_mask = cats.str.contains("ΚΑΝΟΝΙΚ|NORMAL", regex=True, na=False)
            spec_mask = cats.str.contains("ΕΞΕΙΔΙΚ|SPECIAL", regex=True, na=False)
            out.normal = round(float(amounts[normal_mask & drg_mask].sum()), 2)
            out.specialised = round(float(amounts[spec_mask & drg_mask].sum()), 2)
        out.inpatient_total = round(out.drg_fees + out.z_catalogue, 2)
        return out
    raise ExtractionError("IS Auditor: δεν βρέθηκαν στήλες Billing Provider Name / DRG Id")


# --------------------------------------------------------- XML activity

def extract_xml_activity(data: bytes) -> XMLActivity:
    root = etree.fromstring(data)
    total = 0.0
    claims = set()
    by_payment: dict[str, float] = {}
    by_claim: dict[str, float] = {}
    professionals: dict[str, str] = {}
    found = False

    def _local(el) -> str:
        return etree.QName(el.tag).localname.lower() if isinstance(el.tag, str) else ""

    # group per <Claim>: each carries ClaimPaymentNumber (the SRA cheque that
    # paid it) — the join key for the payment-number gate
    for claim in root.iter():
        if _local(claim) != "claim":
            continue
        pay = ""
        prof_id = prof_name = ""
        amt = 0.0
        has_amount = False
        for el in claim.iter():
            tag = _local(el)
            if tag == "activityreimbursementamount":
                amt += parse_amount(el.text)
                has_amount = True
            elif tag == "claimid" and el.text:
                claims.add(el.text.strip())
            elif tag == "claimpaymentnumber" and el.text:
                pay = el.text.strip()
            elif tag == "professionalid" and el.text:
                prof_id = el.text.strip()
            elif tag == "professionalname" and el.text:
                prof_name = el.text.strip()
        if prof_id and prof_name:
            professionals[prof_id] = prof_name
        total += amt
        if has_amount:
            found = True
            by_payment[pay] = round(by_payment.get(pay, 0.0) + amt, 2)
            cid = next((e.text.strip() for e in claim.iter()
                        if _local(e) == "claimid" and e.text), "")
            if cid:
                by_claim[cid] = round(by_claim.get(cid, 0.0) + amt, 2)
    if not found:
        # flat exports without a <Claim> wrapper: sum what's there
        for el in root.iter():
            tag = _local(el)
            if tag == "activityreimbursementamount":
                total += parse_amount(el.text)
                found = True
            elif tag == "claimid" and el.text:
                claims.add(el.text.strip())
    if not found:
        raise ExtractionError("XML activity: δεν βρέθηκαν πεδία ActivityReimbursementAmount")
    window = {}
    for el in root.iter():
        tag = _local(el)
        if tag in ("claimsdatefrom", "claimsdateto") and el.text:
            window[tag] = el.text.strip()[:10]
    return XMLActivity(total=round(total, 2), n_claims=len(claims),
                       by_payment=by_payment, by_claim=by_claim,
                       date_from=window.get("claimsdatefrom", ""),
                       date_to=window.get("claimsdateto", ""),
                       by_professional=professionals)


def extract_activity_table(data: bytes) -> XMLActivity:
    """The activity export flattened into a spreadsheet: one row per ACTIVITY,
    the claim-level fields repeated on each row.  Produces exactly what the
    XML path produces, so every downstream check is format-agnostic."""
    for _name, df in _load_sheets(data).items():
        hr = _find_header(df, ["CLAIMID", "ACTIVITYREIMBURSEMENTAMOUNT"])
        if hr is None:
            hr = _find_header(df, ["CLAIM ID", "ACTIVITY REIMBURSEMENT AMOUNT"])
        if hr is None:
            continue
        t = _table_at(df, hr)
        amt = _col(t, "ACTIVITYREIMBURSEMENTAMOUNT", "ACTIVITY REIMBURSEMENT AMOUNT")
        cid = _col(t, "CLAIMID", "CLAIM ID")
        pay = _col(t, "CLAIMPAYMENTNUMBER", "CLAIM PAYMENT NUMBER")
        pid = _col(t, "PROFESSIONALID", "PROFESSIONAL ID")
        pname = _col(t, "PROFESSIONALNAME", "PROFESSIONAL NAME")
        out = XMLActivity()
        claims: set[str] = set()
        for _, row in t.iterrows():
            if amt is None or not _is_number(row[amt]):
                continue
            a = parse_amount(row[amt])
            out.total = round(out.total + a, 2)
            key = str(row[cid]).strip().split(".")[0] if cid else ""
            if key and key.lower() != "nan":
                claims.add(key)
                out.by_claim[key] = round(out.by_claim.get(key, 0.0) + a, 2)
            p = str(row[pay]).strip().split(".")[0] if pay else ""
            if p.lower() == "nan":
                p = ""
            out.by_payment[p] = round(out.by_payment.get(p, 0.0) + a, 2)
            if pid is not None and pname is not None:
                code, name = str(row[pid]).strip(), str(row[pname]).strip()
                if code and code.lower() != "nan" and name.lower() != "nan":
                    out.by_professional[code] = name
        out.n_claims = len(claims)
        dfrom, dto = _col(t, "CLAIMSDATEFROM"), _col(t, "CLAIMSDATETO")
        for col, attr in ((dfrom, "date_from"), (dto, "date_to")):
            if col is not None:
                vals = [str(v)[:10] for v in t[col] if str(v) not in ("nan", "None")]
                if vals:
                    setattr(out, attr, vals[0])
        if out.total or out.by_claim:
            return out
    raise ExtractionError(
        "Activity export: δεν βρέθηκαν στήλες ClaimId / ActivityReimbursementAmount")


# ------------------------------------- capitation / quality / hemo (any fmt)

def extract_simple_report(data: bytes, raw_text: Optional[str] = None) -> SimpleReport:
    """Conditional reports reduce to a total (+ labelled lines when present)."""
    fmt_is_pdf = data[:4] == b"%PDF"
    if fmt_is_pdf or raw_text is not None:
        if raw_text is None:
            from .identify import extract_pdf_text
            raw_text, _ = extract_pdf_text(data)
        return _simple_from_text(raw_text)
    if data.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"<"):
        root = etree.fromstring(data)
        return _simple_from_text("\n".join(root.itertext()))
    sheets = _load_sheets(data)
    # prefer summing an AMOUNT column over any printed total — ΟΑΥ totals
    # are verified, never trusted
    for _, df in sheets.items():
        hr = _find_header(df, ["AMOUNT"])
        if hr is None:
            continue
        t = _table_at(df, hr)
        amt_col = _col(t, "AMOUNT")
        if amt_col is None:
            continue
        stated = None
        col_sum = 0.0
        lines = []
        for _, row in t.iterrows():
            cells = [v for v in row if v is not None and str(v) != "nan"]
            labels = [str(v) for v in cells if not _is_number(v)]
            up = strip_accents(" ".join(labels))
            if "ΣΥΝΟΛ" in up or "TOTAL" in up:
                nums = [parse_amount(v) for v in cells if _is_number(v)]
                if nums:
                    stated = nums[-1]
                continue
            if _is_number(row[amt_col]):
                v = parse_amount(row[amt_col])
                col_sum += v
                if labels:
                    lines.append((labels[0], round(v, 2)))
        # no detail rows at all -> the printed total is all there is
        total = round(col_sum, 2) if lines else (stated if stated is not None else 0.0)
        return SimpleReport(total=round(total, 2), lines=lines,
                            stated_total=stated)
    lines = []
    total = None
    for _, df in sheets.items():
        for _, row in df.iterrows():
            cells = [v for v in row if v is not None and str(v) != "nan"]
            nums = [parse_amount(v) for v in cells if _is_number(v)]
            labels = [str(v) for v in cells if not _is_number(v)]
            if not nums:
                continue
            label = labels[0] if labels else ""
            if "ΣΥΝΟΛ" in strip_accents(label) or "TOTAL" in strip_accents(label):
                total = nums[-1]
            elif label:
                lines.append((label, nums[-1]))
    stated = total
    computed = round(sum(v for _, v in lines), 2)
    # when both a printed total and detail lines exist, the SUM wins and the
    # printed value is kept for the check; a lone printed total stands
    total = computed if lines else (total or 0.0)
    return SimpleReport(total=round(total, 2), lines=lines, stated_total=stated)


_DOCTOR_LINE_RE = re.compile(r"\s*(D\d{3,5})\s+([^/]+?)\s*/")


_AGE_BAND_RE = re.compile(r"^\s*(\d{1,3})\s*-\s*(\d{1,3})\s+years", re.I)


def _doctor_cohorts(text: str) -> dict:
    """How much capitation each cohort earned — «child» and «adult».

    ΟΑΥ prints each Personal Doctor's age bands right under the doctor's own
    total: a children's doctor carries the 0-3 / 4-7 / 8-14 bands, an adults'
    doctor the 18-50 / 51-70 / 71-999 ones.  The 15-17 band appears on both
    registers, so it decides nothing on its own and is ignored here."""
    out: dict = {}
    code = ""
    bands: list = []

    def flush() -> None:
        if not code or not bands:
            return
        kind = ("child" if any(lo < 15 for lo, _hi in bands)
                else "adult" if any(lo >= 18 for lo, _hi in bands) else "")
        if kind:
            out[code] = kind

    for raw in text.splitlines():
        m = _DOCTOR_LINE_RE.match(raw)
        if m:
            flush()
            code, bands = m.group(1), []
            continue
        b = _AGE_BAND_RE.match(raw)
        if b:
            bands.append((int(b.group(1)), int(b.group(2))))
    flush()
    return out


def _doctor_rows(text: str) -> list[tuple[str, float]]:
    """«Dxxxx ΟΝΟΜΑ / ...  Συνολικός 11,141.40 €» rows, summed per doctor
    across invoices — capitation per-doctor detail for the By_Doctor tab."""
    sums: dict[str, float] = {}
    order: list[str] = []
    for raw in text.splitlines():
        m = _DOCTOR_LINE_RE.match(raw)
        if not m:
            continue
        amts = find_amounts(raw)
        if not amts:
            continue
        key = f"{m.group(1)} {m.group(2).strip()}"
        if key not in sums:
            order.append(key)
        sums[key] = round(sums.get(key, 0.0) + amts[-1], 2)
    return [(k, sums[k]) for k in order]


def _cohort_totals(rows: list, text: str) -> dict:
    """The per-doctor sums added up per cohort.  A doctor whose age bands do
    not say which register they keep is left out — the split is then reported
    as incomplete rather than guessed."""
    kinds = _doctor_cohorts(text)
    out: dict = {}
    for key, amount in rows:
        kind = kinds.get(key.split()[0] if key else "")
        if kind:
            out[kind] = round(out.get(kind, 0.0) + amount, 2)
    return out


def _simple_from_text(text: str) -> SimpleReport:
    # invoice-level rows first (real capitation reports: «5729128 F1049 ...
    # STANDARD 31/03/2026 5,174.80 €» followed by per-doctor and per-age
    # detail that must NOT be double-counted)
    invoice_rows: list[tuple[str, float]] = []
    for raw in text.splitlines():
        up = strip_accents(raw)
        if re.search(r"\b\d{6,}\b", raw) and "STANDARD" in up:
            amts = find_amounts(raw)
            if amts:
                invoice_rows.append((raw.strip()[:60], amts[-1]))
    if invoice_rows:
        rows = _doctor_rows(text)
        return SimpleReport(total=round(sum(v for _, v in invoice_rows), 2),
                            lines=invoice_rows, by_doctor=rows,
                            by_cohort=_cohort_totals(rows, text))
    lines: list[tuple[str, float]] = []
    total = None
    for raw in text.splitlines():
        amts = find_amounts(raw)
        if not amts:
            continue
        up = strip_accents(raw)
        if "ΣΥΝΟΛ" in up or "TOTAL" in up:
            total = amts[-1]
        else:
            label = AMOUNT_RE.sub("", raw).strip(" .:€")
            if label:
                lines.append((label, amts[-1]))
    stated = total
    computed = round(sum(v for _, v in lines), 2)
    total = computed if lines else (total or 0.0)
    rows = _doctor_rows(text)
    return SimpleReport(total=round(total, 2), lines=lines, stated_total=stated,
                        by_doctor=rows, by_cohort=_cohort_totals(rows, text))


# ------------------------------------------------------------- dispatcher

def extract(report_type: ReportType, data: bytes, hospital_code: Optional[str] = None,
            raw_text: Optional[str] = None):
    if report_type == ReportType.SRA:
        return extract_sra(data, raw_text)
    if report_type == ReportType.INPATIENT_SUMMARY:
        return extract_inpatient_summary(data)
    if report_type == ReportType.CLAIMS_ALL:
        return extract_claims_all(data)
    if report_type == ReportType.PHARMA_CLAIMS:
        return extract_pharma_claims(data)
    if report_type == ReportType.PHARMACIST_FEE:
        return extract_pharmacist_fee(data, raw_text)
    if report_type == ReportType.GL_EXTRACT:
        return extract_gl(data, hospital_code)
    if report_type == ReportType.IS_AUDITOR:
        return extract_is_auditor(data, hospital_code)
    if report_type == ReportType.XML_ACTIVITY:
        # ΟΑΥ ships the activity export as XML for the hospitals and as a
        # flattened SPREADSHEET for the mental-health units — same fields
        return (extract_activity_table(data) if data[:4] == b"PK\x03\x04"
                or data[:8].startswith(b"\xd0\xcf\x11\xe0")
                else extract_xml_activity(data))
    return extract_simple_report(data, raw_text)
