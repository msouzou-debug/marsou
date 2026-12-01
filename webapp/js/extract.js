/* Format-agnostic normalizers — JS port of recon/extract.py.
 * Extraction rules follow the brief exactly; see CLAUDE.md. */
'use strict';

class ExtractionError extends Error {}

/* ------------------------------------------------------------- helpers */

function tableAt(rows, headerRow) {
  const cols = rows[headerRow].map((v, j) =>
    (v != null && cellText(v) !== 'nan' ? cellText(v).trim() : `_c${j}`));
  return { cols, body: rows.slice(headerRow + 1) };
}

function colIndex(cols, ...needles) {
  // normLabel comparison: 'HIO_REIMB' matches the 'HIO REIMB' needle
  for (const needle of needles) {
    const w = normLabel(needle);
    for (let j = 0; j < cols.length; j++) {
      if (normLabel(cols[j]).includes(w)) return j;
    }
  }
  return null;
}

/* ------------------------------------------------- inpatient summary */

function classifyCategory(label) {
  /* label is accent-stripped + Greek Ζ->Z.  null = unknown category, kept in
   * .other so the Σύνολο assert still holds when ΟΑΥ adds new lines. */
  if (label.includes('ΣΥΝΟΛ')) return 'synolo';
  const parap = label.includes('ΠΑΡΑΠΕΜΠΤΙΚ');
  if (label.includes('ΚΑΝΟΝΙΚ')) return parap ? 'kanonikaParap' : 'kanonika';
  if (label.includes('ΕΞΕΙΔΙΚ')) return parap ? 'exeidParap' : 'exeidikevmena';
  if (label.includes('ΓΕΝΝ')) return 'gennes';   // Γέννες (births)
  if (label.includes('ΚΑΤΑΛΟΓ') || /(?:^|[\s-])Z(?:$|[\s-])/.test(label)) return 'zCatalogue';
  return null;
}

function summaryDerived(s) {
  const otherSum = Object.values(s.other).reduce((a, b) => a + b, 0);
  s.regular = round2(s.kanonika + s.kanonikaParap);
  s.specialized = round2(s.exeidikevmena + s.exeidParap);
  s.computedTotal = round2(s.kanonika + s.kanonikaParap + s.exeidikevmena
    + s.exeidParap + s.gennes + s.zCatalogue + otherSum);
  return s;
}

function extractInpatientSummary(bytes) {
  const sheets = loadSheets(bytes);
  for (const { rows } of sheets) {
    const anchor = findHeaderRow(rows, ['ΣΥΝΟΠΤΙΚΟΣ ΠΙΝΑΚΑΣ'], 60);
    if (anchor === null) continue;
    let amountCol = null;
    for (let i = anchor; i < Math.min(anchor + 6, rows.length); i++) {
      for (let j = 0; j < rows[i].length; j++) {
        if (rows[i][j] != null && stripAccents(cellText(rows[i][j])).includes('ΣΥΝΟΛΙΚΗ ΑΜΟΙΒΗ')) {
          amountCol = j; break;
        }
      }
      if (amountCol !== null) break;
    }
    const out = { kanonika: 0, kanonikaParap: 0, exeidikevmena: 0, exeidParap: 0,
                  gennes: 0, zCatalogue: 0, other: {}, synolo: 0, byClinic: [] };
    for (let i = anchor + 1; i < Math.min(anchor + 30, rows.length); i++) {
      const row = rows[i];
      let label = '', rawLabel = '';
      for (const v of row) {
        if (v != null && cellText(v) !== 'nan' && !isNumberLike(v)) {
          rawLabel = cellText(v).trim();
          // Greek capital zeta looks like Latin Z — accept either alphabet
          label = stripAccents(rawLabel).split('Ζ').join('Z');
          break;
        }
      }
      if (!label) continue;
      let val;
      if (amountCol !== null && isNumberLike(row[amountCol])) val = parseAmount(row[amountCol]);
      else {
        const nums = row.filter(isNumberLike).map(parseAmount);
        if (!nums.length) continue;   // header row of the block, no amounts
        val = nums[nums.length - 1];
      }
      const cls = classifyCategory(label);
      if (cls === 'synolo') { out.synolo = val; break; }
      if (cls) out[cls] = round2(out[cls] + val);
      else out.other[rawLabel] = round2((out.other[rawLabel] || 0) + val);
    }
    summaryDerived(out);
    if (Math.abs(out.synolo - out.computedTotal) > 0.005) {
      throw new ExtractionError('Ενδ. summary: το Σύνολο δεν ισούται με το άθροισμα των γραμμών '
        + `(Σύνολο ${formatEur(out.synolo)} vs άθροισμα ${formatEur(out.computedTotal)})`);
    }
    out.byClinic = perClinicRows(sheets);
    // the file ALSO carries the full per-claim listing below the summary —
    // sum its amount column too: the ΣΥΝΟΠΤΙΚΟΣ covers the month's DRG
    // universe while the listing includes old-period claims paid now
    const [detailTotal, detailRows, detailHeader] = detailColumnSum(rows, anchor + 6);
    out.detailTotal = detailTotal;
    out.detailRows = detailRows;
    out.detailHeader = detailHeader;
    if (out.detailTotal == null) {
      // no header matched — profile every numeric column of the listing;
      // the reconciliation resolves against the claims figure
      out.detailCandidates = detailColumnCandidates(rows, anchor + 6);
    }
    return out;
  }
  throw new ExtractionError('Δεν βρέθηκε ΣΥΝΟΠΤΙΚΟΣ ΠΙΝΑΚΑΣ στο αρχείο Ενδ. summary');
}

// amount-column headers of the per-claim listing (whitespace collapsed —
// real exports wrap header text with newlines inside the cell)
const DETAIL_NEEDLES = ['ΣΥΝΟΛΙΚΗ ΑΜΟΙΒΗ', 'HIO REIMB', 'ΑΜΟΙΒΗ ΑΠΟ ΟΑΥ'];
// headers that look like amounts but are the WRONG column
const DETAIL_EXCLUDE = ['ΙΑΤΡΩΝ', 'ΝΟΣΗΛΕΥΤΗΡΙΟΥ', 'TOTAL AMT', 'CO-PAY', 'COPAY',
                        'VAT', 'ΜΟΝΑΔ', 'BASE RATE', 'ΣΥΜΜΕΤΟΧ'];

function canonCell(v) {
  return stripAccents(cellText(v)).replace(/\s+/g, ' ').trim();
}

function sumDetailCol(rows, headerRow, j) {
  let total = 0, n = 0;
  for (let k = headerRow + 1; k < rows.length; k++) {
    const cell = rows[k][j];
    if (!isNumberLike(cell)) continue;
    const labels = rows[k].filter((x) => x != null && cellText(x) !== 'nan' && !isNumberLike(x))
      .map(cellText).join(' ');
    const up = stripAccents(labels);
    if (up.includes('ΣΥΝΟΛ') || up.includes('TOTAL')) continue; // printed total row
    total += parseAmount(cell);
    n += 1;
  }
  return [round2(total), n];
}

function detailColumnSum(rows, afterRow) {
  /* Locate the per-claim listing's amount column BELOW the ΣΥΝΟΠΤΙΚΟΣ block
   * and sum it row by row.  Returns [sum, rowCount, matchedHeader]. */
  // pass 1 — known header names (newline/space differences collapsed)
  for (let i = afterRow + 1; i < rows.length; i++) {
    for (let j = 0; j < rows[i].length; j++) {
      const v = rows[i][j];
      if (v == null || cellText(v) === 'nan') continue;
      const c = canonCell(v);
      if (DETAIL_NEEDLES.some((nd) => c.includes(nd))) {
        const [total, n] = sumDetailCol(rows, i, j);
        if (n) return [total, n, c];
      }
    }
  }
  // pass 2 — the FIRST wide header row below the block: take the rightmost
  // amount-like column that isn't a known wrong one
  for (let i = afterRow + 1; i < rows.length; i++) {
    const texts = [];
    for (let j = 0; j < rows[i].length; j++) {
      const v = rows[i][j];
      if (v != null && cellText(v) !== 'nan' && !isNumberLike(v)) texts.push([j, canonCell(v)]);
    }
    if (texts.length < 6) continue;
    const cands = texts.filter(([, c]) =>
      (c.includes('ΑΜΟΙΒΗ') || c.includes('REIMB') || c.includes('AMOUNT'))
      && !DETAIL_EXCLUDE.some((x) => c.includes(x)));
    if (cands.length) {
      const [j, c] = cands[cands.length - 1];
      const [total, n] = sumDetailCol(rows, i, j);
      if (n) return [total, n, c];
    }
    break;
  }
  return [null, 0, ''];
}

function detailColumnCandidates(rows, afterRow) {
  /* Pass 3 — no recognisable header at all: profile the listing table and
   * sum EVERY numeric-dense column.  The reconciliation resolves the right
   * one against the claims figure; the diagnostics list them all. */
  let headerRow = null;
  for (let i = afterRow + 1; i < rows.length; i++) {
    const populated = rows[i].filter((v) => v != null && cellText(v) !== 'nan').length;
    if (populated >= 6) { headerRow = i; break; }
  }
  if (headerRow == null) return [];
  const out = [];
  const width = Math.max(...rows.slice(headerRow, headerRow + 5).map((r) => r.length));
  for (let j = 0; j < width; j++) {
    let numeric = 0;
    for (let k = headerRow + 1; k < rows.length; k++) {
      if (isNumberLike(rows[k][j])) numeric += 1;
    }
    if (numeric < 10) continue;
    const [total, n] = sumDetailCol(rows, headerRow, j);
    if (!n || total === 0) continue;
    const hv = rows[headerRow][j];
    let label = hv != null && cellText(hv) !== 'nan' ? canonCell(hv) : '';
    label = `στήλη ${colLetterX(j + 1)}` + (label ? ` «${label}»` : '');
    out.push([label, total, n]);
  }
  return out;
}

function colLetterX(n) {
  let s = '';
  while (n > 0) { const r = (n - 1) % 26; s = String.fromCharCode(65 + r) + s; n = Math.floor((n - 1) / 26); }
  return s;
}

function endoBestTotal(inp) {
  /* the per-claim listing sum when present, else the ΣΥΝΟΠΤΙΚΟΣ Σύνολο */
  return inp.detailTotal != null ? inp.detailTotal : inp.synolo;
}

/* «Procedure Class Id» in the Ενδ. per-claim detail table.  ΟΑΥ's per-clinic
 * pivot lumps daily treatments and Z-catalogue items together under FIXED
 * FEE; this is what tells them apart. */
const CLASS_DRG = ['INPATIENT'];
// newer Ενδ. workbooks name the DRG group itself instead of «Inpatient»:
// «MDC-06», «MDC05», «PRE_MDC», and «Error-v2» for an ungroupable claim
const CLASS_DRG_PREFIX = ['MDC', 'PREMDC', 'ERROR'];
const CLASS_DAILY = ['FIXEDFEE'];
const CLASS_ZDRUG = ['ZDRUG', 'ZPROC', 'ZCONSU'];

function classifyProcedureClass(value) {
  const up = normLabel(cellText(value)).split(' ').join('');
  if (CLASS_ZDRUG.some((k) => up.includes(k))) return 'zDrugs';
  if (CLASS_DAILY.some((k) => up.includes(k))) return 'fixedFee';   // daily treatments
  if (CLASS_DRG.some((k) => up.includes(k))
      || CLASS_DRG_PREFIX.some((k) => up.startsWith(k))) return 'drg';
  return null;
}

function perClinicFromDetail(sheets) {
  /* Per-clinic inpatient split from the per-claim DETAIL table, which carries
   * «Procedure Class Id» — the only place daily treatments (FixedFee) and the
   * Z-catalogue items (ZDRUG / ZPROC / ZCONSU) can be told apart.  Grouped by
   * «Specialty», summing the per-claim hospital amount. */
  for (const { rows } of sheets) {
    const hr = findHeaderRow(rows, ['PROCEDURE CLASS ID'], 40);
    if (hr === null) continue;
    const { cols, body } = tableAt(rows, hr);
    const cls = colIndex(cols, 'PROCEDURE CLASS ID');
    const spec = colIndex(cols, 'SPECIALTY', 'SPECIALITY', 'ΕΙΔΙΚΟΤΗΤΑ', 'ΚΛΙΝΙΚΗ');
    const amt = colIndex(cols, 'HOSPITAL AMOUNT PER CLAIM ACTIVITY',
      'HOSPITAL AMOUNT', 'ΣΥΝΟΛΙΚΗ ΑΜΟΙΒΗ', 'ΑΜΟΙΒΗ ΑΠΟ ΟΑΥ');
    if (cls == null || amt == null) continue;
    const byClinic = new Map();
    for (const row of body) {
      if (!isNumberLike(row[amt])) continue;
      let clinic = spec != null && row[spec] != null ? cellText(row[spec]).trim() : '';
      if (!clinic || clinic.toLowerCase() === 'nan') clinic = '—';
      const nl = normLabel(clinic);
      if (nl.includes('ΣΥΝΟΛ') || nl.includes('TOTAL')) continue;
      const bucket = classifyProcedureClass(row[cls]);
      if (!bucket) continue;
      if (!byClinic.has(clinic)) {
        byClinic.set(clinic, { clinic, fixedFee: 0, drg: 0, zDrugs: 0, total: 0 });
      }
      const cr = byClinic.get(clinic);
      cr[bucket] = round2(cr[bucket] + parseAmount(row[amt]));
    }
    const out = [];
    for (const cr of byClinic.values()) {
      cr.total = round2(cr.drg + cr.fixedFee + cr.zDrugs);
      if (cr.total || cr.drg || cr.fixedFee || cr.zDrugs) out.push(cr);
    }
    if (out.length) {
      out.sort((a, b) => b.total - a.total);
      return out;
    }
  }
  return [];
}

function clinicKey(name) {
  /* «RENAL DISEASES», «Renal  Diseases» and «RENAL-DISEASES» are one clinic
   * written three ways. */
  return String(name).normalize('NFD').replace(/\p{M}/gu, '').toUpperCase()
    .replace(/[^Α-ΩA-Z0-9]/g, '');
}

function applyClassSplit(base, detail) {
  /* `base` holds the authoritative per-clinic totals; `detail` only knows how
   * to *classify* — which euros are daily treatments and which are
   * Z-catalogue drugs/procedures.  Carry that classification across clinic by
   * clinic and let the DRG column be what is left of the clinic's own total.
   * A clinic whose classified euros exceed its total is left unsplit: that is
   * a finding to look at, not something to force into the columns. */
  if (!detail.length) return base;
  const cls = new Map();
  for (const d of detail) {
    const k = clinicKey(d.clinic);
    const cur = cls.get(k) || [0, 0];
    cur[0] = round2(cur[0] + d.fixedFee);
    cur[1] = round2(cur[1] + d.zDrugs);
    cls.set(k, cur);
  }
  return base.map((r) => {
    const [daily, z] = cls.get(clinicKey(r.clinic)) || [0, 0];
    const rest = round2(r.total - daily - z);
    if ((daily || z) && rest >= -0.005) {
      return { clinic: r.clinic, drg: Math.max(rest, 0), fixedFee: daily,
               zDrugs: z, total: r.total };
    }
    return r;
  });
}

function mergeClinicRows(a, b) {
  /* Two per-clinic views of the same inpatient population (ΟΑΥ's pivot, the
   * per-claim detail table, the claims file's per-speciality grouping).  Keep
   * the totals from whichever accounts for more of the bucket — a partial
   * table must never shrink the split — and borrow the daily/Z classification
   * from the other one when only it carries a classification. */
  if (!a || !a.length) return b || [];
  if (!b || !b.length) return a;
  const sum = (rs) => round2(rs.reduce((t, r) => t + r.total, 0));
  const [base, other] = sum(a) >= sum(b) ? [a, b] : [b, a];
  if (base.some((r) => r.zDrugs)) return base;
  if (other.some((r) => r.zDrugs)) return applyClassSplit(base, other);
  return base;
}

function perClinicRows(sheets) {
  /* ΟΑΥ's per-clinic pivot carries every clinic's total but lumps daily
   * treatments and Z-catalogue items together under FIXED FEE; the per-claim
   * detail table carries «Procedure Class Id», which tells those two apart
   * but often lists only the fixed-fee side.  Combine them. */
  return mergeClinicRows(perClinicDetailSheet(sheets), perClinicFromDetail(sheets));
}

function perClinicDetailSheet(sheets) {
  /* Real Ενδ. workbooks carry a «per clinic» pivot: Row Labels | Sum of
   * FIXED FEE | Sum of INPATIENTS | Sum of Grand Total. */
  for (const { rows } of sheets) {
    const hr = findHeaderRow(rows, ['ROW LABELS', 'FIXED FEE', 'GRAND TOTAL']);
    if (hr === null) continue;
    const hdr = rows[hr].map((v) => (v == null ? '' : normLabel(cellText(v))));
    const first = (needle) => {
      for (let j = 0; j < hdr.length; j++) if (hdr[j].includes(needle)) return j;
      return null;
    };
    const lab = first('ROW LABELS');
    const ff = first('FIXED FEE'), ip = first('INPATIENTS'), gt = first('GRAND TOTAL');
    const out = [];
    for (let i = hr + 1; i < rows.length; i++) {
      const v = rows[i][lab];
      if (v == null || cellText(v) === 'nan') continue;
      const clinic = cellText(v).trim();
      const nl = normLabel(clinic);
      if (nl.includes('GRAND TOTAL') || nl.includes('ΣΥΝΟΛ')) continue;
      const ffv = ff != null ? parseAmount(rows[i][ff]) : 0;
      const ipv = ip != null ? parseAmount(rows[i][ip]) : 0;
      const gtv = gt != null ? parseAmount(rows[i][gt]) : 0;
      const total = gtv || round2(ffv + ipv);
      if (!total && !ffv && !ipv) continue;
      out.push({ clinic, fixedFee: round2(ffv), drg: round2(ipv), zDrugs: 0,
                 total: round2(total) });
    }
    out.sort((a, b) => b.total - a.total);
    return out;
  }
  return [];
}

/* ------------------------------------------------------- claims «all» */

const SEGMENT_ALIASES = {
  'INPATIENT': 'Inpatient',
  'IS': 'Inpatient',
  'IP': 'Inpatient',
  'INPATIENT SERVICES': 'Inpatient',
  'OUTPATIENT SPECIALISTS': 'Outpatient Specialists',
  'OUTPATIENT SPECIALIST': 'Outpatient Specialists',
  'OS': 'Outpatient Specialists',
  'A&E': 'A&E',
  'AE': 'A&E',
  'ACCIDENT & EMERGENCY': 'A&E',
  'ACCIDENT AND EMERGENCY': 'A&E',
  'NURSES-MIDWIVES': 'Nurses-Midwives',
  'NURSES MIDWIVES': 'Nurses-Midwives',
  'NURSES/MIDWIVES': 'Nurses-Midwives',
  'NM': 'Nurses-Midwives',
  'ALLIED HEALTH': 'Allied Health',
  'ALLIED HEALTH PROFESSIONALS': 'Allied Health',
  'AP': 'Allied Health',
  'AHP': 'Allied Health',
};

function canonSegment(raw) {
  const up = normLabel(cellText(raw));
  if (up in SEGMENT_ALIASES) return SEGMENT_ALIASES[up];
  // keyword fallback for longer / Greek variants
  if (up.includes('INPATIENT') || up.includes('ΕΝΔΟΝΟΣΟΚ')) return 'Inpatient';
  if (up.includes('SPECIALIST') || up.includes('ΕΙΔΙΚΟΙ')) return 'Outpatient Specialists';
  if (up.includes('EMERGENCY') || up.includes('ΕΠΕΙΓ') || up.includes('ΑΤΥΧΗΜ') || up.includes('ΤΑΕΠ')) return 'A&E';
  if (up.includes('NURSE') || up.includes('MIDWI') || up.includes('ΝΟΣΗΛΕΥΤ')) return 'Nurses-Midwives';
  if (up.includes('ALLIED') || up.includes('ΑΛΛΟΙ ΕΠΑΓΓΕΛΜ')) return 'Allied Health';
  return cellText(raw).trim();
}

function claimsTotal(c) {
  return round2(Object.values(c.bySegment).reduce((a, b) => a + b, 0));
}

function extractClaimsAll(bytes) {
  if (sniffFormat(bytes) === 'xml') return extractClaimsXml(bytes);
  for (const { rows } of loadSheets(bytes)) {
    const hr = findHeaderRow(rows, ['DR SEGMENT']);
    if (hr === null) continue;
    const { cols, body } = tableAt(rows, hr);
    const segCol = colIndex(cols, 'DR SEGMENT');
    const amtCol = colIndex(cols, 'HIO REIMB');
    if (segCol === null || amtCol === null) {
      throw new ExtractionError('Claims «all»: λείπει στήλη DR SEGMENT ή HIO REIMB');
    }
    const t = body.filter((r) => r[segCol] != null);
    const out = aggregateClaims(t, cols, segCol, amtCol);
    /* ΟΑΥ sometimes hands over the claims of SEVERAL cheques in one file — a
     * month's own cheque and an earlier one.  Keep each cheque apart so the
     * reconciliation can read the one it is settling. */
    const payCol = colIndex(cols, 'PAYMENT NO', 'PAYMENT NUMBER', 'ΑΡ ΠΛΗΡΩΜΗΣ');
    if (payCol != null) {
      const keyOf = (r) => chequeText(r[payCol]);
      const cheques = [...new Set(t.map(keyOf).filter(Boolean))].sort();
      if (cheques.length > 1) {
        for (const cheque of cheques) {
          out.byCheque[cheque] = aggregateClaims(
            t.filter((r) => keyOf(r) === cheque), cols, segCol, amtCol);
        }
      }
    }
    return out;
  }
  throw new ExtractionError('Claims «all»: δεν βρέθηκε στήλη DR SEGMENT');
}

function chequeText(v) {
  const text = cellText(v).trim().split('.')[0];
  return ['', 'nan', 'none'].includes(text.toLowerCase()) ? '' : text;
}

function aggregateClaims(t, cols, segCol, amtCol) {
  /* Every figure the reconciliation reads off the claims file, for whatever
   * slice of it is passed in. */
  const out = { bySegment: {}, inpatientByClinic: [], osBySpecialty: {},
                inpatientRows: [], byDoctor: [], outpatientByClaim: {},
                byCheque: {} };
  const idCol = colIndex(cols, 'CLAIM ID');
  const dateCol = colIndex(cols, 'INVOICE DATE');
  {
    for (const r of t) {
      const seg = canonSegment(r[segCol]);
      out.bySegment[seg] = (out.bySegment[seg] || 0) + parseAmount(r[amtCol]);
      if (seg !== 'Inpatient' && seg !== 'A&E' && idCol != null) {
        // CLAIM ID → amount for the outpatient streams (the XML universe)
        const cid = cellText(r[idCol]).trim();
        if (cid && cid !== 'nan') {
          out.outpatientByClaim[cid] = round2((out.outpatientByClaim[cid] || 0)
            + parseAmount(r[amtCol]));
        }
      }
      if (seg === 'Inpatient' && idCol != null) {
        // kept to name candidate old-period claims when claims ≠ Ενδ.
        out.inpatientRows.push([cellText(r[idCol]),
                                dateCol != null ? cellText(r[dateCol]) : '',
                                round2(parseAmount(r[amtCol]))]);
      }
    }
    for (const k of Object.keys(out.bySegment)) out.bySegment[k] = round2(out.bySegment[k]);
  }
  perClinicDetail(t, cols, segCol, amtCol, out);
  perDoctorDetail(t, cols, segCol, amtCol, out);
  return out;
}

function mergeClaims(a, b) {
  /* Two cheques' worth of claims added together, nothing dropped. */
  const out = { bySegment: {}, inpatientByClinic: [], osBySpecialty: {},
                inpatientRows: [], byDoctor: [], outpatientByClaim: {},
                byCheque: {} };
  const clinics = new Map();
  const doctors = new Map();
  for (const src of [a, b]) {
    for (const [seg, v] of Object.entries(src.bySegment)) {
      out.bySegment[seg] = round2((out.bySegment[seg] || 0) + v);
    }
    for (const [spec, v] of Object.entries(src.osBySpecialty)) {
      out.osBySpecialty[spec] = round2((out.osBySpecialty[spec] || 0) + v);
    }
    for (const [cid, v] of Object.entries(src.outpatientByClaim)) {
      out.outpatientByClaim[cid] = round2((out.outpatientByClaim[cid] || 0) + v);
    }
    out.inpatientRows = out.inpatientRows.concat(src.inpatientRows);
    for (const row of src.inpatientByClinic) {
      const got = clinics.get(row.clinic);
      if (!got) clinics.set(row.clinic, { ...row });
      else {
        got.fixedFee = round2(got.fixedFee + row.fixedFee);
        got.drg = round2(got.drg + row.drg);
        got.zDrugs = round2(got.zDrugs + row.zDrugs);
        got.total = round2(got.total + row.total);
      }
    }
    for (const [seg, spec, doctor, amount] of src.byDoctor) {
      const key = `${seg}\u0000${spec}\u0000${doctor}`;
      doctors.set(key, round2((doctors.get(key) || 0) + amount));
    }
  }
  out.inpatientByClinic = [...clinics.values()].sort((x, y) => y.total - x.total);
  out.byDoctor = [...doctors.entries()]
    .map(([k, v]) => [...k.split('\u0000'), v])
    .sort((x, y) => (x[0] < y[0] ? -1 : x[0] > y[0] ? 1
      : x[1] < y[1] ? -1 : x[1] > y[1] ? 1 : y[3] - x[3]));
  return out;
}

function perDoctorDetail(t, cols, segCol, amtCol, out) {
  /* (segment, speciality, doctor) sums off the ROW-LEVEL detail — drives
   * the By_Doctor tab; never taken from any ΟΑΥ-printed total. */
  const docCol = colIndex(cols, 'ASSOCIATED DOCTOR', 'DOCTOR NAME', 'ΙΑΤΡΟΣ');
  const specCol = colIndex(cols, 'DR SPECIALITY', 'SPECIALTY', 'SPECIALITY', 'ΕΙΔΙΚΟΤΗΤΑ');
  if (docCol == null) return;
  const sums = new Map();
  for (const r of t) {
    const seg = canonSegment(r[segCol]);
    const spec = specCol != null && r[specCol] != null ? cellText(r[specCol]) : '—';
    const doc = r[docCol] != null ? cellText(r[docCol]) : '—';
    const key = [seg, spec, doc].join('\u0001');
    sums.set(key, (sums.get(key) || 0) + parseAmount(r[amtCol]));
  }
  out.byDoctor = [...sums.entries()].map(([k, v]) => {
    const [seg, spec, doc] = k.split('\u0001');
    return [seg, spec, doc, round2(v)];
  }).sort((a, b) => a[0].localeCompare(b[0]) || a[1].localeCompare(b[1]) || b[3] - a[3]);
}

function perClinicDetail(t, cols, segCol, amtCol, out) {
  const clinicCol = colIndex(cols, 'CLINIC', 'DEPARTMENT', 'ΚΛΙΝΙΚΗ');
  const specCol = colIndex(cols, 'SPECIALTY', 'SPECIALITY', 'ΕΙΔΙΚΟΤΗΤΑ');
  const ffCol = colIndex(cols, 'FIXED FEE', 'FF AMOUNT');
  let drgCol = colIndex(cols, 'DRG AMOUNT', 'DRG REIMB');
  if (drgCol === ffCol) drgCol = null;

  const groupCol = clinicCol != null ? clinicCol : specCol;
  if (groupCol != null) {
    const groups = new Map();
    for (const r of t) {
      if (canonSegment(r[segCol]) !== 'Inpatient') continue;
      const clinic = r[groupCol] != null ? cellText(r[groupCol]) : '—';
      if (!groups.has(clinic)) groups.set(clinic, { clinic, fixedFee: 0, drg: 0, total: 0 });
      const g = groups.get(clinic);
      g.total += parseAmount(r[amtCol]);
      if (ffCol != null) g.fixedFee += parseAmount(r[ffCol]);
      if (drgCol != null) g.drg += parseAmount(r[drgCol]);
    }
    out.inpatientByClinic = [...groups.values()].map((g) => ({
      clinic: g.clinic, fixedFee: round2(g.fixedFee), drg: round2(g.drg), total: round2(g.total),
    })).sort((a, b) => b.total - a.total);
  }
  if (specCol != null) {
    for (const r of t) {
      if (canonSegment(r[segCol]) !== 'Outpatient Specialists') continue;
      const spec = r[specCol] != null ? cellText(r[specCol]) : '—';
      out.osBySpecialty[spec] = round2((out.osBySpecialty[spec] || 0) + parseAmount(r[amtCol]));
    }
  }
}

function extractClaimsXml(bytes) {
  const doc = parseXml(bytes);
  const sums = {};
  for (const el of doc.getElementsByTagName('*')) {
    const tag = el.localName.toLowerCase();
    if (!['claim', 'record', 'row'].includes(tag)) continue;
    let seg = null, amt = null;
    for (const child of el.getElementsByTagName('*')) {
      const ctag = child.localName.toLowerCase();
      if (ctag === 'drsegment' || ctag === 'segment') seg = canonSegment(child.textContent || '');
      else if (ctag.includes('reimb')) amt = parseAmount(child.textContent);
    }
    if (seg && amt != null) sums[seg] = (sums[seg] || 0) + amt;
  }
  if (!Object.keys(sums).length) {
    throw new ExtractionError('Claims XML: δεν βρέθηκαν εγγραφές με segment/amount');
  }
  const out = { bySegment: {}, inpatientByClinic: [], osBySpecialty: {} };
  for (const [k, v] of Object.entries(sums)) out.bySegment[k] = round2(v);
  return out;
}

/* ------------------------------------------------------ pharma claims */

function extractPharmaClaims(bytes) {
  for (const { rows } of loadSheets(bytes)) {
    const hr = findHeaderRow(rows, ['TYPE']);
    if (hr === null) continue;
    const { cols, body } = tableAt(rows, hr);
    const typeCol = colIndex(cols, 'TYPE');
    const amtCol = colIndex(cols, 'HIO REIMB');
    if (typeCol === null || amtCol === null) continue;
    const byType = {};
    for (const r of body) {
      if (r[typeCol] == null) continue;
      const typ = cellText(r[typeCol]).trim();
      byType[typ] = (byType[typ] || 0) + parseAmount(r[amtCol]);
    }
    for (const k of Object.keys(byType)) byType[k] = round2(byType[k]);
    const ups = new Set(Object.keys(byType).map((k) => k.toUpperCase()));
    if (!ups.has('DRUGS') && !ups.has('CONSUMABLES')) continue;
    return { byType, total: round2(Object.values(byType).reduce((a, b) => a + b, 0)) };
  }
  throw new ExtractionError('Pharma claims: δεν βρέθηκε στήλη TYPE με Drugs/Consumables');
}

/* ----------------------------------------------- pharmacist fee (PDF) */

function statedUnitPrices(text) {
  /* Every plausible per-package fee stated on a «Τιμή Μονάδας» line, most
   * frequent first — the price changes month to month, so it is read. */
  const seen = new Map();
  for (const line of String(text).split('\n')) {
    const up = stripAccents(line);
    if (!up.includes('ΤΙΜΗ ΜΟΝΑΔΑΣ') && !up.includes('UNIT PRICE')) continue;
    for (const amt of findAmounts(line)) {
      if (amt >= 0.05 && amt <= 20) seen.set(amt, (seen.get(amt) || 0) + 1);
    }
  }
  return [...seen.entries()].sort((a, b) => b[1] - a[1]).map((kv) => kv[0]);
}

function parsePharmacistFeeText(text) {
  /* The unit price is READ from the document (1.60 € historically, 1.62 € in
   * newer months): find (unit, packages, amount) where packages × unit = amount. */
  let best = null;
  for (const line of String(text).split('\n')) {
    const amounts = findAmounts(line);
    if (amounts.length < 2) continue;
    const ints = [];
    for (const m of line.matchAll(/\b\d{1,3}(?:[.,]\d{3})+\b|\b\d+\b/g)) {
      const p = parseAmount(m[0]);
      if (p === Math.trunc(p)) ints.push(Math.trunc(p));
    }
    let invoice = '';
    const im = line.match(/\b(?=\w*\d)([A-Z]{0,4}\d[\w\-/]{3,})\b/);
    if (im && !/^[\d.,]+$/.test(im[1])) invoice = im[1];
    for (const pkg of [...new Set(ints)].sort((a, b) => b - a)) {
      if (pkg <= 1) continue;
      for (const unit of amounts) {
        if (unit < 0.05 || unit > 20) continue;    // plausible per-package fee
        const expected = round2(pkg * unit);
        for (const amt of amounts) {
          if (amt === unit) continue;
          if (Math.abs(amt - expected) < 0.005) {
            const cand = { packages: pkg, unitPrice: unit, amount: amt,
                           invoiceId: invoice, computed: expected };
            if (!best || cand.packages > best.packages) best = cand;
          }
        }
      }
    }
  }
  if (best) return best;
  let total = null;
  for (const line of String(text).split('\n')) {
    if (stripAccents(line).includes('ΣΥΝΟΛ')) {
      const amts = findAmounts(line);
      if (amts.length) total = amts[amts.length - 1];
    }
  }
  /* The price is per-month (1,60 € historically, 1,62 € later): use a stated
   * «Τιμή Μονάδας» when the document carries one and only then the constant,
   * so a month priced differently is never silently converted at 1,60 €. */
  if (total != null) {
    for (const unit of statedUnitPrices(text).concat([PHARMACIST_FEE_UNIT_PRICE])) {
      const pkg = Math.round(total / unit);
      if (pkg > 0 && Math.abs(pkg * unit - total) < 0.005) {
        return { packages: pkg, unitPrice: unit, amount: total,
                 invoiceId: '', computed: round2(pkg * unit) };
      }
    }
  }
  throw new ExtractionError('Αμοιβή Φαρμακοποιού: δεν βρέθηκε γραμμή συσκευασίες × τιμή μονάδας = ποσό');
}

/* --------------------------------------------------------- SRA (text) */

/* SRA code -> [bucket, channel, supporting HIO report].  Keyword fallback
 * below covers SRAs without explicit codes.  Same table as the Python app. */
const SRA_CODE_MAP = {
  IS: ['Inpatient', 'Claims', 'Ενδ. Πληρωμένες Απαιτήσεις'],
  AE: ['A&E', 'Claims', 'Πληρωμένες Απαιτήσεις «all»'],
  'A&E': ['A&E', 'Claims', 'Πληρωμένες Απαιτήσεις «all»'],
  OS: ['Outpatient', 'Claims', 'Πληρωμένες Απαιτήσεις «all»'],
  NM: ['Outpatient', 'Claims', 'Πληρωμένες Απαιτήσεις «all»'],
  AP: ['Outpatient', 'Claims', 'Πληρωμένες Απαιτήσεις «all»'],
  PD: ['Outpatient', 'Claims', 'Πληρωμένες Απαιτήσεις «all»'],
  'PD-CAP': ['Outpatient', 'Capitation', 'Capitation Report'],
  // PD fixed-price items (out-of-office hours, vaccinations) — apart from
  // the daily PD lines so «SRA PD = capitation + claims PD» ties exactly
  'PD-FP': ['Outpatient', 'Fixed price', '—'],
  'PD-KPI': ['Outpatient', 'KPI', 'Ποιοτικά Κριτήρια'],
  KPI: ['Outpatient', 'KPI', 'Ποιοτικά Κριτήρια'],
  MRI: ['Outpatient', 'KPI', 'Ποιοτικά Κριτήρια'],
  CT: ['Outpatient', 'KPI', 'Ποιοτικά Κριτήρια'],
  'MRI/CT': ['Outpatient', 'KPI', 'Ποιοτικά Κριτήρια'],
  HEMO: ['Inpatient', 'Adjustment', 'Hemodialysis report'],
  PHD: ['Pharma', 'Claims', 'Πληρωμένες Απαιτήσεις ΦΑΡΜΑΚΑ'],
  PHC: ['Pharma', 'Claims', 'Πληρωμένες Απαιτήσεις ΦΑΡΜΑΚΑ'],
  PHF: ['Pharma', 'Fee', 'Pharmacist Fee Report'],
  // real SRAs pay pharmacy claims as daily «PH - HCP SERVICES» invoices
  PH: ['Pharma', 'Claims', 'Πληρωμένες Απαιτήσεις ΦΑΡΜΑΚΑ'],
  // pharmacy credit notes / deductions / manual adjustments — kept apart
  // from the daily PH lines so «claims gross = PH − fee» ties exactly
  'PH-ADJ': ['Pharma', 'Adjustment', 'Πληρωμένες Απαιτήσεις ΦΑΡΜΑΚΑ'],
  // ISSUANCES / EOAF settlements: ΟΑΥ books these to the balance-sheet
  // account 11202192 «AR- Unearned Revenue- EOAF», not to the 255xx pharma
  // centres — so they must not pollute the pharma tie
  'PH-EOAF': ['Pharma', 'EOAF settlement', '—'],
  // A&E-referral and similar A&E adjustments, apart from the daily AE lines
  'AE-ADJ': ['A&E', 'Adjustment', 'Πληρωμένες Απαιτήσεις «all»'],
  // «ADJ-AE Referral IS» deductions: GL books them against inpatient
  // income (26xxx) — verified to the cent on Apr-2026
  'IS-ADJ': ['Inpatient', 'Adjustment', 'Πληρωμένες Απαιτήσεις «all»'],
  // «ADJ-New Reimb» / COR./REV corrections of the OS reimbursement method
  // — apart from the daily OS lines so claims-vs-SRA ties stay clean
  'OS-ADJ': ['Outpatient', 'Adjustment', 'Πληρωμένες Απαιτήσεις «all»'],
  // one-off prior-period settlement cheques (year-end DRG true-up,
  // innovative-antibiotics reimbursement): pass-throughs that belong to
  // earlier periods — kept out of every monthly cross-check
  'IS-PRIOR': ['Inpatient', 'Prior-period', '—'],
  // «ADJ-PET CT- IS-Adjustment for PET CT»: an inpatient adjustment of the
  // radiology day cases — not the MRI/CT quality criteria its «CT» suggests
  'IS-PETCT': ['Inpatient', 'Adjustment', '—'],
  'PH-PRIOR': ['Pharma', 'Prior-period', '—'],
};

// adjustment markers that split a stream's ADJ/CRN lines from its daily lines
const ADJ_MARKER_RE = /ADJ|CRN|CREDIT|CORR|DEDUCTION|ISSUANCE|STOCK|MANUAL|OTC/;

// PD fixed-price items paid outside the daily PD invoices
const PD_FP_RE = /OOH|OUT OF HOURS|INFLUENZA|HPV|VAXPRO|VACCIN|ΕΜΒΟΛΙ/;

const KEYWORD_CODES = [
  [['ΑΜΟΙΒΗ ΦΑΡΜΑΚΟΠΟΙΟΥ'], 'PHF'],
  [['PHARMACIST FEE'], 'PHF'],
  [['ANTIBIOTIC'], 'PH-PRIOR'],  // innovative-antibiotics settlement cheques
  [['NEW REIMB'], 'OS'],         // COR./REV corrections of the OS reimb method
  [['HPV'], 'PD-FP'],            // vaccination corrections (PD fixed price)
  [['VAXPRO'], 'PD-FP'],
  [['INFLUENZA'], 'PD-FP'],
  [['ΕΜΒΟΛΙ'], 'PD-FP'],
  [['ΑΝΑΛΩΣΙΜ'], 'PHC'],
  [['CONSUMABLE'], 'PHC'],
  [['ΦΑΡΜΑΚ'], 'PHD'],
  [['DRUG'], 'PHD'],
  [['ΣΥΝΤΑΓ'], 'PHD'],      // χειρόγραφες συνταγές (handwritten prescriptions)
  [['ISSUANCE'], 'PHD'],    // EOAF issuances deductions
  [['EOAF'], 'PHD'],
  [['OTC'], 'PHD'],         // over-the-counter reversals / VAT corrections
  [['PHARMACY'], 'PH'],     // PharmacyLine adjustments
  [['ΑΙΜΟΚΑΘΑΡΣ'], 'HEMO'],
  [['HEMODIALYSIS'], 'HEMO'],
  [['ΚΑΤΑ ΚΕΦΑΛΗΝ'], 'PD-CAP'],
  [['CAPITATION'], 'PD-CAP'],
  [['ΠΟΙΟΤΙΚΑ'], 'KPI'],
  [['MRI'], 'MRI'],
  [['ΕΝΔΟΝΟΣΟΚΟΜΕΙΑΚ'], 'IS'],
  [['INPATIENT'], 'IS'],
  [['ΑΤΥΧΗΜΑΤ'], 'AE'],
  [['ΕΠΕΙΓΟΝΤ'], 'AE'],
  [['EMERGENCY'], 'AE'],
  [['ΤΑΕΠ'], 'AE'],
  [['ΝΟΣΗΛΕΥΤ'], 'NM'],
  [['ΜΑΙΕΣ'], 'NM'],
  [['NURSE'], 'NM'],
  [['MIDWI'], 'NM'],
  [['ΑΛΛΟΙ ΕΠΑΓΓΕΛΜΑΤ'], 'AP'],
  [['ALLIED'], 'AP'],
  [['ΠΡΟΣΩΠΙΚΟΙ ΙΑΤΡΟΙ'], 'PD'],
  [['PERSONAL DOCTOR'], 'PD'],
  [['ΕΙΔΙΚΟΙ ΙΑΤΡΟΙ'], 'OS'],
  [['ΕΞΩΝΟΣΟΚΟΜΕΙΑΚ'], 'OS'],
  [['OUTPATIENT SPECIALIST'], 'OS'],
];

/* Invoice descriptions on real SRAs start with the stream code, e.g.
 * «AE - HCP SERVICES».  Longer alternatives first; IP is an alias of IS. */
const CODE_TOKEN_RE = /\b(A&E|PHD|PHC|PHF|PH|HEMO|MRI|CT|IP|IS|AE|OS|NM|AP|PD)\b/;
const CODE_ALIASES = { IP: 'IS' };

function classifySraLine(code, description) {
  const upDesc = stripAccents(description);
  code = (code || '').trim().toUpperCase();
  if (!(code in SRA_CODE_MAP)) {
    // semantic pre-pass BEFORE the code-token scan: «CRN-Packages PH - ...»
    // is a fee correction; «ADJ- IS - Adjustment for Hemodialysis» is the
    // hemo adjustment whose bucket depends on the patient
    if (upDesc.includes('PACKAG')) code = 'PHF';
    else if (upDesc.includes('HEMODIALY') || upDesc.includes('ΑΙΜΟΚΑΘΑΡΣ')) code = 'HEMO';
    else if (upDesc.includes('PET CT') || upDesc.includes('PETCT')) code = 'IS-PETCT';
  }
  if (!(code in SRA_CODE_MAP)) {
    const m = CODE_TOKEN_RE.exec(upDesc);
    if (m) code = CODE_ALIASES[m[1]] || m[1];
  }
  if (!(code in SRA_CODE_MAP)) {
    for (const [keywords, kcode] of KEYWORD_CODES) {
      if (keywords.every((k) => upDesc.includes(k))) { code = kcode; break; }
    }
  }
  if (code in SRA_CODE_MAP) {
    if (code === 'PD' && (upDesc.includes('ΚΑΤΑ ΚΕΦΑΛΗΝ') || upDesc.includes('CAPITATION'))) code = 'PD-CAP';
    else if (code === 'PD' && (upDesc.includes('KPI') || upDesc.includes('ΠΟΙΟΤΙΚ'))) code = 'PD-KPI';
    // fixed-price PD items (OOH, vaccinations) — apart from the daily
    // lines so «SRA PD = capitation + claims PD» ties exactly
    else if (code === 'PD' && PD_FP_RE.test(upDesc)) code = 'PD-FP';
    // credit notes / corrections split away from the daily claim lines,
    // so «SRA PH = claims gross + fee» and «SRA AE = GL 25801» tie exactly
    else if (code === 'IS' && ADJ_MARKER_RE.test(upDesc) && upDesc.includes('YEAR END')) {
      // «ADJ-DRG- IS - Year End Adj.»: prior-year settlement, not part of
      // the month's inpatient claims
      code = 'IS-PRIOR';
    }
    else if ((code === 'PH' || code === 'PHD' || code === 'PHC') && ADJ_MARKER_RE.test(upDesc)
             && (upDesc.includes('ISSUANCE') || upDesc.includes('EOAF'))) code = 'PH-EOAF';
    else if ((code === 'PH' || code === 'PHD' || code === 'PHC') && ADJ_MARKER_RE.test(upDesc)) code = 'PH-ADJ';
    else if ((code === 'AE' || code === 'A&E' || code === 'IS') && ADJ_MARKER_RE.test(upDesc)
             && upDesc.includes('REFERRAL') && /\bIS\b/.test(upDesc)) {
      // «ADJ-AE Referral IS»: an inpatient-income deduction (GL 26xxx)
      code = 'IS-ADJ';
    }
    else if ((code === 'AE' || code === 'A&E') && ADJ_MARKER_RE.test(upDesc)) code = 'AE-ADJ';
    else if (code === 'OS' && ADJ_MARKER_RE.test(upDesc)) code = 'OS-ADJ';
    const [b, ch, src] = SRA_CODE_MAP[code];
    return [code, b, ch, src];
  }
  return [code || '??', 'Outpatient', 'Unmapped', '—'];
}

const CHEQUE_RE = /(?:ΑΡ\.?\s*ΕΠΙΤΑΓΗΣ|ΕΠΙΤΑΓΗ|CHEQUE(?:\s*NO\.?)?|ΑΡ\.?\s*ΠΛΗΡΩΜΗΣ|PAYMENT\s*(?:NO|REF)\.?)\s*[:.]?\s*#?(\d{4,})/i;
/* amounts may carry a trailing '-' (credit notes: '12.25-') */
const SRA_LINE_RE = /^\s*([A-Z][A-Z&/\-]{0,7})?\s*(.*?)\s+(-?(?:\d{1,3}(?:[.,]\d{3})*|\d+)?[.,]\d{2}-?)\s*€?\s*$/;
/* real SRA line: «01/03/2026 5636247 AE - HCP SERVICES 22,101.00 EUR 22,101.00» */
const INVOICE_LINE_RE = /^\s*(\d{1,2}\/\d{1,2}\/\d{4})\s+(\d{4,})\s+(.+?)\s+(-?(?:\d{1,3}(?:[.,]\d{3})*|\d+)?[.,]\d{2}-?)\s+([A-Z]{3})\s+(-?(?:\d{1,3}(?:[.,]\d{3})*|\d+)?[.,]\d{2}-?)\s*$/;

const SRA_DOCTOR_CODE_RE = /\b([A-Z]\d{3,5})\b/;

function sraDoctorCode(desc, rawLines, n) {
  /* ΟΑΥ's doctor code for a line, «D2012».
   *
   * Some lines carry it inside the description («PD-KPIs-08-2026-ADULT-D1233»);
   * on the per-doctor OS adjustments the description column is too narrow and
   * the code wraps onto the next printed line («Met D2012»).  Only a WRAPPED
   * fragment is read — a line that parses as an invoice row of its own is the
   * next payment, not this one's tail. */
  const m = String(desc || '').match(SRA_DOCTOR_CODE_RE);
  if (m) return m[1];
  for (const nxt of rawLines.slice(n + 1, n + 3)) {
    if (!nxt.trim()) break;
    if (INVOICE_LINE_RE.test(nxt) || SRA_LINE_RE.test(nxt)) break;
    const c = nxt.match(SRA_DOCTOR_CODE_RE);
    if (c) return c[1];
  }
  return '';
}

function parseSraText(text) {
  let cheque = '';
  const cm = stripAccents(text).match(CHEQUE_RE);
  if (cm) cheque = cm[1];

  const lines = [];
  let statedTotal = null;
  const rawLines = String(text).split('\n');
  for (let n = 0; n < rawLines.length; n++) {
    const raw = rawLines[n];
    const line = raw.replace(/\s+$/, '');
    if (!line.trim()) continue;
    const up = stripAccents(line);
    // invoice-level line (the real SRA format) takes priority
    const inv = line.match(INVOICE_LINE_RE);
    if (inv) {
      const desc = inv[3].trim();
      const amount = parseAmount(inv[6]);   // Amount Paid column
      const [canon, bucket, channel, src] = classifySraLine('', desc);
      lines.push({ code: canon, description: `${desc} (${inv[1]} #${inv[2]})`,
                   amount, bucket, channel, sourceReport: src, date: inv[1],
                   doctor: sraDoctorCode(desc, rawLines, n) });
      continue;
    }
    const m = line.match(SRA_LINE_RE);
    if (!m) continue;
    const amount = parseAmount(m[3]);
    const desc = (m[2] || '').trim();
    const code = (m[1] || '').trim();
    if (/(ΓΕΝΙΚΟ\s+)?ΣΥΝΟΛΟ|(?:GRAND\s+)?TOTAL/.test(up) && !up.includes('ΥΠΟΣΥΝΟΛ') && !up.includes('SUBTOTAL')) {
      statedTotal = amount;  // keep the LAST total line (grand total)
      continue;
    }
    if (up.includes('ΥΠΟΣΥΝΟΛ') || up.includes('SUBTOTAL')) continue;
    // wrapped-row fragments: a continuation line like «se 12.25» carries a
    // spilled amount from the row above — counting it double-counts
    const letters = ((code || '') + desc).replace(/[^A-Za-zΑ-Ωα-ωΆ-Ώά-ώ]/g, '');
    if (letters.length < 3) continue;
    const [canon, bucket, channel, src] = classifySraLine(code, desc || code);
    const dm = `${code} ${desc}`.trim().match(LEAD_DATE_RE);
    lines.push({ code: canon, description: desc || canon, amount, bucket,
                 channel, sourceReport: src, date: dm ? dm[1] : '',
                 doctor: sraDoctorCode(desc || code, rawLines, n) });
  }
  if (!lines.length) throw new ExtractionError('SRA: δεν αναγνωρίστηκαν γραμμές πληρωμής στο PDF');
  if (statedTotal == null) throw new ExtractionError('SRA: δεν βρέθηκε γραμμή Σύνολο (stated cheque total)');
  const [year, month] = findServicePeriod(text);
  const linesTotal = round2(lines.reduce((a, l) => a + l.amount, 0));
  // supplier F-code from the header block («...INCOME-LARN-F1085») — the
  // first F1xxx before the invoice lines; satellite suppliers (health
  // centres) carry codes outside the 8 hospitals
  let supplierCode = null;
  for (const raw of String(text).split('\n').slice(0, 20)) {
    const sm = raw.match(/\bF1\d{3}\b/);
    if (sm) { supplierCode = sm[0]; break; }
  }
  // tag every line with its paying cheque, so a check can be restricted to
  // the same cheques a source file covers
  for (const l of lines) l.cheque = cheque || 'UNKNOWN';
  return {
    chequeNo: cheque || 'UNKNOWN', statedTotal, lines,
    hospitalCode: findHospital(text), year, month, linesTotal, supplierCode,
    parts: [[cheque || 'UNKNOWN', linesTotal, statedTotal]],
  };
}

// leading invoice date on wrapped/adjustment lines («30/04/2026 CRN-Packages …»)
const LEAD_DATE_RE = /^\s*(\d{1,2}\/\d{1,2}\/\d{4})/;
// CRN-Packages corrections vs the fee invoice itself (both carry code PHF)
const CORRECTION_RE = /CRN|COR\.|CORRECTION|ADJ/;

function parseSraSupplier(text) {
  /* [provider F-code, printed payee label, cheque number] from an SRA header,
   * WITHOUT parsing the payment lines.  ΟΑΥ pays OKYπY units that are not one
   * of the 8 hospitals (the mental health services), each on its own cheque;
   * identification needs the code and the cheque to group a multi-provider
   * batch.  The payee wraps across two header lines («...INCOME-MENTAL /
   * HEALTH-F1070 Payment Currency: EUR»), so the label is stitched back. */
  const head = String(text).split('\n').slice(0, 20);
  let code = null, label = null;
  for (let i = 0; i < head.length; i++) {
    const m = head[i].match(/\bF1\d{3}\b/);
    if (m) {
      code = m[0];
      const joined = `${i ? head[i - 1] : ''} ${head[i].slice(0, m.index)}`.trim();
      label = stripAccents(joined).replace(/\b(?:PAYMENT|CURRENCY|DATE|CHEQUE|NO)\b[\s\S]*/, '')
        .replace(/^[\s\-:]+|[\s\-:]+$/g, '').replace(/\s{2,}/g, ' ') || null;
      break;
    }
  }
  const cm = stripAccents(text).match(CHEQUE_RE);
  return [code, label, cm ? cm[1] : ''];
}

function sraSumInPeriod(sra, codes, year, month, current, correctionsOnly) {
  /* Sum SRA lines of the given codes whose invoice date falls IN (current)
   * or OUTSIDE the service month.  ΟΑΥ's ledger books corrections in the
   * month they belong to — that split is what makes the GL fee account
   * reconcile.  correctionsOnly skips the fee invoice itself. */
  let total = 0;
  for (const l of sra.lines) {
    if (!codes.includes(l.code)) continue;
    if (correctionsOnly && !CORRECTION_RE.test(stripAccents(l.description))) continue;
    const m = (l.date || '').match(LEAD_DATE_RE);
    let inPeriod = false;
    if (m && year && month) {
      const [d, mo, y] = m[1].split('/');
      inPeriod = (parseInt(y, 10) === year && parseInt(mo, 10) === month);
    }
    if (inPeriod === !!current) total += l.amount;
  }
  return round2(total);
}

function mergeSras(sras, hospitalCode) {
  /* A month can be settled by several cheques: merge multiple SRAs into one
   * logical SRA; .parts keeps the per-cheque tie-out for gate 4.  Cheques
   * whose SRA header carries a supplier F-code that is neither the batch
   * hospital nor any of the 8 OKYπY hospitals (satellite health centres,
   * e.g. F1085) get code SAT.  A cheque made out to ANOTHER OKYπY hospital
   * is a mixed batch, not a satellite — it must trip gate 2. */
  const isSat = (s) => hospitalCode != null && s.supplierCode != null
    && s.supplierCode !== hospitalCode
    && !Object.prototype.hasOwnProperty.call(HOSPITALS, s.supplierCode);
  if (sras.length === 1) {
    const s = sras[0];
    if (isSat(s)) for (const l of s.lines) { l.code = 'SAT'; l.channel = 'Satellite'; }
    return s;
  }
  const lines = [];
  const parts = [];
  for (const s of sras) {
    const sat = isSat(s);
    for (const l of s.lines) {
      lines.push({ ...l,
        cheque: s.chequeNo,
        code: sat ? 'SAT' : l.code,
        channel: sat ? 'Satellite' : l.channel,
        sourceReport: sat ? `SRA δορυφορικού παροχέα ${s.supplierCode}` : l.sourceReport,
        description: `${l.description} [επ. ${s.chequeNo}]` });
    }
    parts.push([s.chequeNo, s.linesTotal, s.statedTotal]);
  }
  const cheques = sras.map((s) => s.chequeNo);
  const label = cheques.length <= 2 ? cheques.join('+')
    : cheques.slice(0, 2).join('+') + `+${cheques.length - 2}`;
  const first = sras.find((s) => s.year) || sras[0];
  return {
    chequeNo: label,
    statedTotal: round2(sras.reduce((a, s) => a + s.statedTotal, 0)),
    lines, parts,
    hospitalCode: (sras.find((s) => s.hospitalCode) || {}).hospitalCode || null,
    year: first.year || null, month: first.month || null,
    linesTotal: round2(lines.reduce((a, l) => a + l.amount, 0)),
  };
}

/* ------------------------------------------------------------------ GL */

function extractGl(bytes, hospitalCode) {
  const candidates = [];
  for (const { name, rows } of loadSheets(bytes)) {
    const hr = findHeaderRow(rows, ['VENDOR_CODE', 'EURO_AMOUNT']);
    if (hr !== null) candidates.push({ name, rows, hr });
  }
  // prefer the org-wide «ALL OKYPY MM.YY» sheet: real workbooks put
  // per-stream detail sheets (A&E clinic pivot, per-hospital copies)
  // FIRST, and reading one of those instead zeroes every other bucket
  candidates.sort((a, b) => (normLabel(a.name).includes('ALL OKYPY') ? 0 : 1)
    - (normLabel(b.name).includes('ALL OKYPY') ? 0 : 1));
  for (const { rows, hr } of candidates.slice(0, 1)) {
    const { cols, body } = tableAt(rows, hr);
    const vc = colIndex(cols, 'VENDOR_CODE');
    const cc = colIndex(cols, 'COST_CENTER', 'COST_CENTRE');
    const acc = colIndex(cols, 'ACCOUNT');
    const amt = colIndex(cols, 'EURO_AMOUNT');
    const out = { regularDrg: 0, specialized: 0, zCatalogueOnly: 0, perDiem: 0, ae: 0,
                  pharmacistFee: 0, pharmaOther: 0, pharmaPhaseB: 0,
                  outpatient: 0, capitation: 0,
                  unearnedEoaf: 0, other: 0 };
    // cost centre (or account) -> amount for everything the map doesn't
    // cover: surfaced as its own cross-check row, never silently dropped
    const otherCentres = {};
    for (const r of body) {
      if (r[vc] == null || cellText(r[vc]).trim().toUpperCase() !== hospitalCode.toUpperCase()) continue;
      const amount = parseAmount(r[amt]);
      const account = acc != null && r[acc] != null ? cellText(r[acc]).trim().split('.')[0] : '';
      const centre = cc != null && r[cc] != null ? cellText(r[cc]).trim().split('.')[0] : '';
      if (account === '51001001') out.capitation += amount;
      else if (account === '11202192') out.unearnedEoaf += amount;
      else if (centre === '26001') out.regularDrg += amount;
      else if (centre === '26002') out.specialized += amount;
      else if (centre === '26003') out.zCatalogueOnly += amount;
      /* per diem / zero-cost-weight DRGs — the daily treatments, kept apart
       * from the Z-catalogue proper (zCatalogue below stays 26003+26007) */
      else if (centre === '26007') out.perDiem += amount;
      else if (centre === '25801') out.ae += amount;
      else if (centre === '25501') out.pharmacistFee += amount;
      else if (centre.startsWith('255')) {
        out.pharmaOther += amount;
        /* the Β' φάσης share: everything booked to the centre, co-payments
         * included — that is the figure finance reconciles */
        if (centre === '25511') out.pharmaPhaseB += amount;
      }
      else if (centre.startsWith('25')) out.outpatient += amount;
      else {
        out.other += amount;
        const key = centre || account || '—';
        otherCentres[key] = round2((otherCentres[key] || 0) + amount);
      }
    }
    for (const k of Object.keys(out)) out[k] = round2(out[k]);
    out.otherCentres = otherCentres;
    out.zCatalogue = round2(out.zCatalogueOnly + out.perDiem);
    out.inpatient = round2(out.regularDrg + out.specialized + out.zCatalogue);
    return out;
  }
  throw new ExtractionError('GL extract: δεν βρέθηκαν στήλες VENDOR_CODE / EURO_AMOUNT');
}

/* ------------------------------------------------------------ IS Auditor */

/* Provider-name matching for org-wide detail: real names are long forms like
 * «ΓΕΝΙΚΟ ΝΟΣΟΚΟΜΕΙΟ ΑΜΜΟΧΩΣΤΟΥ (ΟΚΥπΥ)» — match distinctive tokens;
 * Nicosia explicitly excludes Makarios. */
const HOSPITAL_NAME_TOKENS = {
  F1054: [['ΛΕΥΚΩΣΙΑΣ'], ['ΜΑΚΑΡΕΙΟ']],
  F1050: [['ΜΑΚΑΡΕΙΟ'], []],
  F1047: [['ΛΕΜΕΣ'], []],
  F1048: [['ΛΑΡΝΑΚ'], []],
  F1049: [['ΑΜΜΟΧΩΣΤ'], []],
  F1025: [['ΠΑΦΟ'], []],
  F1055: [['ΚΥΠΕΡΟΥΝΤ'], []],
  F1026: [['ΧΡΥΣΟΧΟΥΣ'], []],
};

function hospitalNameMatches(code, name) {
  const up = stripAccents(name);
  const [anyTokens, notTokens] = HOSPITAL_NAME_TOKENS[code];
  return anyTokens.some((t) => up.includes(t)) && !notTokens.some((t) => up.includes(t));
}

function extractIsAuditor(bytes, hospitalCode) {
  for (const { rows } of loadSheets(bytes)) {
    const hr = findHeaderRow(rows, ['BILLING PROVIDER NAME', 'DRG ID']);
    if (hr === null) continue;
    const { cols, body } = tableAt(rows, hr);
    const prov = colIndex(cols, 'BILLING PROVIDER NAME');
    const drgId = colIndex(cols, 'DRG ID');
    const drgFf = colIndex(cols, 'DRG/FF TOTAL AMOUNT');
    const proc = colIndex(cols, 'PROCEDURES TOTAL AMOUNT');
    const cat = colIndex(cols, 'INVOICE CATEGORY');
    const t = body.filter((r) => r[prov] != null
      && hospitalNameMatches(hospitalCode, cellText(r[prov])));
    // DRG flag: present FIRST, then trimmed != '' and lower != 'nan'
    const isDrg = (v) => {
      if (v == null) return false;
      const s = cellText(v).trim();
      return s !== '' && s.toLowerCase() !== 'nan';
    };
    const out = { drgFees: 0, zCatalogue: 0, normal: 0, specialised: 0, inpatientTotal: 0 };
    for (const r of t) {
      const drg = isDrg(r[drgId]);
      if (drgFf != null && drg) out.drgFees += parseAmount(r[drgFf]);
      // Z-catalogue = ALL Procedures Total Amount (DRG rows + standalone ZD/ZF/ZC)
      if (proc != null) out.zCatalogue += parseAmount(r[proc]);
      if (cat != null && drg && drgFf != null) {
        const c = stripAccents(cellText(r[cat]));
        if (/ΚΑΝΟΝΙΚ|NORMAL/.test(c)) out.normal += parseAmount(r[drgFf]);
        else if (/ΕΞΕΙΔΙΚ|SPECIAL/.test(c)) out.specialised += parseAmount(r[drgFf]);
      }
    }
    for (const k of Object.keys(out)) out[k] = round2(out[k]);
    out.inpatientTotal = round2(out.drgFees + out.zCatalogue);
    return out;
  }
  throw new ExtractionError('IS Auditor: δεν βρέθηκαν στήλες Billing Provider Name / DRG Id');
}

/* ----------------------------------------------------------- XML activity */

function extractXmlActivity(bytes) {
  const doc = parseXml(bytes);
  let total = 0, found = false;
  const claims = new Set();
  const byPayment = {};
  const byClaim = {};
  /* ProfessionalId → ProfessionalName: ΟΑΥ writes only the doctor's CODE on
   * the SRA's per-doctor adjustment lines and only the doctor's NAME on the
   * claims file that carries the speciality — this is the bridge. */
  const byProfessional = {};
  // group per <Claim>: each carries ClaimPaymentNumber (the SRA cheque that
  // paid it) — the join key for the payment-number gate
  for (const claim of doc.getElementsByTagName('*')) {
    if (claim.localName.toLowerCase() !== 'claim') continue;
    let pay = '', cid = '', amt = 0, hasAmount = false;
    let profId = '', profName = '';
    for (const el of claim.getElementsByTagName('*')) {
      const tag = el.localName.toLowerCase();
      if (tag === 'activityreimbursementamount') { amt += parseAmount(el.textContent); hasAmount = true; }
      else if (tag === 'claimid' && el.textContent) { cid = el.textContent.trim(); claims.add(cid); }
      else if (tag === 'claimpaymentnumber' && el.textContent) pay = el.textContent.trim();
      else if (tag === 'professionalid' && el.textContent) profId = el.textContent.trim();
      else if (tag === 'professionalname' && el.textContent) profName = el.textContent.trim();
    }
    if (profId && profName) byProfessional[profId] = profName;
    total += amt;
    if (hasAmount) {
      found = true;
      byPayment[pay] = round2((byPayment[pay] || 0) + amt);
      if (cid) byClaim[cid] = round2((byClaim[cid] || 0) + amt);
    }
  }
  if (!found) {
    // flat exports without a <Claim> wrapper: sum what's there
    for (const el of doc.getElementsByTagName('*')) {
      const tag = el.localName.toLowerCase();
      if (tag === 'activityreimbursementamount') { total += parseAmount(el.textContent); found = true; }
      else if (tag === 'claimid' && el.textContent) claims.add(el.textContent.trim());
    }
  }
  if (!found) throw new ExtractionError('XML activity: δεν βρέθηκαν πεδία ActivityReimbursementAmount');
  /* the export's own date window: activities paid by the cheque but dated
   * outside it are simply not in the file — shown, never guessed at */
  let dateFrom = '', dateTo = '';
  for (const el of doc.getElementsByTagName('*')) {
    const tag = el.localName.toLowerCase();
    if (tag === 'claimsdatefrom' && el.textContent) dateFrom = el.textContent.trim().slice(0, 10);
    else if (tag === 'claimsdateto' && el.textContent) dateTo = el.textContent.trim().slice(0, 10);
  }
  return { total: round2(total), nClaims: claims.size, byPayment, byClaim,
           dateFrom, dateTo, byProfessional };
}

function extractActivityTable(bytes) {
  /* The activity export flattened into a spreadsheet: one row per ACTIVITY,
   * the claim-level fields repeated on each row.  Produces exactly what the
   * XML path produces, so every downstream check is format-agnostic. */
  for (const { rows } of loadSheets(bytes)) {
    let hr = findHeaderRow(rows, ['CLAIMID', 'ACTIVITYREIMBURSEMENTAMOUNT']);
    if (hr === null) hr = findHeaderRow(rows, ['CLAIM ID', 'ACTIVITY REIMBURSEMENT AMOUNT']);
    if (hr === null) continue;
    const { cols, body } = tableAt(rows, hr);
    const amt = colIndex(cols, 'ACTIVITYREIMBURSEMENTAMOUNT', 'ACTIVITY REIMBURSEMENT AMOUNT');
    const cid = colIndex(cols, 'CLAIMID', 'CLAIM ID');
    const pay = colIndex(cols, 'CLAIMPAYMENTNUMBER', 'CLAIM PAYMENT NUMBER');
    const pid = colIndex(cols, 'PROFESSIONALID', 'PROFESSIONAL ID');
    const pname = colIndex(cols, 'PROFESSIONALNAME', 'PROFESSIONAL NAME');
    const out = { total: 0, nClaims: 0, byPayment: {}, byClaim: {},
                  dateFrom: '', dateTo: '', byProfessional: {} };
    const claims = new Set();
    for (const row of body) {
      if (amt == null || !isNumberLike(row[amt])) continue;
      const a = parseAmount(row[amt]);
      out.total = round2(out.total + a);
      const key = cid != null && row[cid] != null ? cellText(row[cid]).trim().split('.')[0] : '';
      if (key && key !== 'nan') {
        claims.add(key);
        out.byClaim[key] = round2((out.byClaim[key] || 0) + a);
      }
      let p = pay != null && row[pay] != null ? cellText(row[pay]).trim().split('.')[0] : '';
      if (p === 'nan') p = '';
      out.byPayment[p] = round2((out.byPayment[p] || 0) + a);
      if (pid != null && pname != null) {
        const code = cellText(row[pid]).trim();
        const name = cellText(row[pname]).trim();
        if (code && code !== 'nan' && name !== 'nan') out.byProfessional[code] = name;
      }
    }
    out.nClaims = claims.size;
    for (const [needle, attr] of [['CLAIMSDATEFROM', 'dateFrom'], ['CLAIMSDATETO', 'dateTo']]) {
      const j = colIndex(cols, needle);
      if (j == null) continue;
      const v = body.map((r) => cellText(r[j])).find((t) => t && t !== 'nan');
      if (v) out[attr] = v.slice(0, 10);
    }
    if (out.total || Object.keys(out.byClaim).length) return out;
  }
  throw new ExtractionError('Activity export: δεν βρέθηκαν στήλες ClaimId / ActivityReimbursementAmount');
}

/* ---------------------------------- capitation / quality / hemo (any fmt) */

function extractSimpleReport(bytes, rawText) {
  if (rawText != null) return simpleFromText(rawText);
  const fmt = sniffFormat(bytes);
  if (fmt === 'xml') {
    const doc = parseXml(bytes);
    return simpleFromText(doc.documentElement.textContent);
  }
  // prefer summing an AMOUNT column over any printed total — ΟΑΥ totals
  // are verified, never trusted
  const sheets = loadSheets(bytes);
  for (const { rows } of sheets) {
    const hr = findHeaderRow(rows, ['AMOUNT']);
    if (hr === null) continue;
    const { cols, body } = tableAt(rows, hr);
    const amtCol = colIndex(cols, 'AMOUNT');
    if (amtCol === null) continue;
    let stated = null, colSum = 0;
    const lines2 = [];
    for (const row of body) {
      const cells = row.filter((v) => v != null && cellText(v) !== 'nan');
      const labels = cells.filter((v) => !isNumberLike(v)).map(cellText);
      const up = stripAccents(labels.join(' '));
      if (up.includes('ΣΥΝΟΛ') || up.includes('TOTAL')) {
        const nums = cells.filter(isNumberLike).map(parseAmount);
        if (nums.length) stated = nums[nums.length - 1];
        continue;
      }
      if (isNumberLike(row[amtCol])) {
        const v = parseAmount(row[amtCol]);
        colSum += v;
        if (labels.length) lines2.push([labels[0], round2(v)]);
      }
    }
    // no detail rows at all -> the printed total is all there is
    const total2 = lines2.length ? round2(colSum) : (stated != null ? stated : 0);
    return { total: round2(total2), lines: lines2, statedTotal: stated };
  }
  const lines = [];
  let total = null;
  for (const { rows } of sheets) {
    for (const row of rows) {
      const cells = row.filter((v) => v != null && cellText(v) !== 'nan');
      const nums = cells.filter(isNumberLike).map(parseAmount);
      const labels = cells.filter((v) => !isNumberLike(v)).map(cellText);
      if (!nums.length) continue;
      const label = labels.length ? labels[0] : '';
      const upLabel = stripAccents(label);
      if (upLabel.includes('ΣΥΝΟΛ') || upLabel.includes('TOTAL')) total = nums[nums.length - 1];
      else if (label) lines.push([label, nums[nums.length - 1]]);
    }
  }
  const stated = total;
  const computed = round2(lines.reduce((a, [, v]) => a + v, 0));
  total = lines.length ? computed : (total != null ? total : 0);
  return { total: round2(total), lines, statedTotal: stated };
}

const DOCTOR_LINE_RE = /^\s*(D\d{3,5})\s+([^/]+?)\s*\//;

function doctorRows(text) {
  /* «Dxxxx ΟΝΟΜΑ / ...  Συνολικός 11,141.40 €» rows, summed per doctor
   * across invoices — capitation per-doctor detail for the By_Doctor tab. */
  const sums = new Map();
  for (const raw of String(text).split('\n')) {
    const m = raw.match(DOCTOR_LINE_RE);
    if (!m) continue;
    const amts = findAmounts(raw);
    if (!amts.length) continue;
    const key = `${m[1]} ${m[2].trim()}`;
    sums.set(key, round2((sums.get(key) || 0) + amts[amts.length - 1]));
  }
  return [...sums.entries()];
}

const AGE_BAND_RE = /^\s*(\d{1,3})\s*-\s*(\d{1,3})\s+years/i;

function doctorCohorts(text) {
  /* How much capitation each cohort earned — «child» and «adult».
   *
   * ΟΑΥ prints each Personal Doctor's age bands right under the doctor's own
   * total: a children's doctor carries the 0-3 / 4-7 / 8-14 bands, an adults'
   * doctor the 18-50 / 51-70 / 71-999 ones.  The 15-17 band appears on both
   * registers, so it decides nothing on its own and is ignored here. */
  const out = {};
  let code = '';
  let bands = [];
  const flush = () => {
    if (!code || !bands.length) return;
    const kind = bands.some(([lo]) => lo < 15) ? 'child'
      : bands.some(([lo]) => lo >= 18) ? 'adult' : '';
    if (kind) out[code] = kind;
  };
  for (const raw of String(text).split('\n')) {
    const m = raw.match(DOCTOR_LINE_RE);
    if (m) { flush(); code = m[1]; bands = []; continue; }
    const b = raw.match(AGE_BAND_RE);
    if (b) bands.push([Number(b[1]), Number(b[2])]);
  }
  flush();
  return out;
}

function cohortTotals(rows, text) {
  /* The per-doctor sums added up per cohort.  A doctor whose age bands do not
   * say which register they keep is left out — the split is then reported as
   * incomplete rather than guessed. */
  const kinds = doctorCohorts(text);
  const out = {};
  for (const [key, amount] of rows) {
    const kind = kinds[String(key || '').split(' ')[0]];
    if (kind) out[kind] = round2((out[kind] || 0) + amount);
  }
  return out;
}

function simpleFromText(text) {
  // invoice-level rows first (real capitation reports: «5729128 F1049 ...
  // STANDARD 31/03/2026 5,174.80 €» followed by per-doctor / per-age detail
  // that must NOT be double-counted)
  const invoiceRows = [];
  for (const raw of String(text).split('\n')) {
    if (/\b\d{6,}\b/.test(raw) && stripAccents(raw).includes('STANDARD')) {
      const amts = findAmounts(raw);
      if (amts.length) invoiceRows.push([raw.trim().slice(0, 60), amts[amts.length - 1]]);
    }
  }
  if (invoiceRows.length) {
    const rows = doctorRows(text);
    return { total: round2(invoiceRows.reduce((a, [, v]) => a + v, 0)),
             lines: invoiceRows, byDoctor: rows,
             byCohort: cohortTotals(rows, text) };
  }
  const lines = [];
  let total = null;
  for (const raw of String(text).split('\n')) {
    const amts = findAmounts(raw);
    if (!amts.length) continue;
    const up = stripAccents(raw);
    if (up.includes('ΣΥΝΟΛ') || up.includes('TOTAL')) total = amts[amts.length - 1];
    else {
      const label = raw.replace(new RegExp(AMOUNT_RE_SRC, 'g'), '').trim().replace(/[ .:€]+$/, '');
      if (label) lines.push([label, amts[amts.length - 1]]);
    }
  }
  const stated = total;
  const computed = round2(lines.reduce((a, [, v]) => a + v, 0));
  total = lines.length ? computed : (total != null ? total : 0);
  const rows = doctorRows(text);
  return { total: round2(total), lines, statedTotal: stated, byDoctor: rows,
           byCohort: cohortTotals(rows, text) };
}

/* ------------------------------------------------------------ dispatcher */

async function extractReport(reportType, f, hospitalCode, sraTextOverride) {
  const rawText = sraTextOverride != null ? sraTextOverride : f.rawText;
  switch (reportType) {
    case RT.SRA: return parseSraText(rawText != null ? rawText : await extractPdfText(f.data));
    case RT.INPATIENT_SUMMARY: return extractInpatientSummary(f.data);
    case RT.CLAIMS_ALL: return extractClaimsAll(f.data);
    case RT.PHARMA_CLAIMS: return extractPharmaClaims(f.data);
    case RT.PHARMACIST_FEE:
      return parsePharmacistFeeText(rawText != null ? rawText : await extractPdfText(f.data));
    case RT.GL_EXTRACT: return extractGl(f.data, hospitalCode);
    case RT.IS_AUDITOR: return extractIsAuditor(f.data, hospitalCode);
    case RT.XML_ACTIVITY:
      /* ΟΑΥ ships the activity export as XML for the hospitals and as a
       * flattened SPREADSHEET for the mental-health units — same fields */
      return (sniffFormat(f.data) === 'xml'
        ? extractXmlActivity(f.data) : extractActivityTable(f.data));
    default: return extractSimpleReport(f.data, rawText);
  }
}
