/* Validation gates, reconciliation and cross-checks — JS port of
 * recon/checks.py.  Never plug a difference: unexplained diffs are red
 * findings; known variances are noted, never absorbed. */
'use strict';

/* --------------------------------------- non-hospital provider batches */

function isProviderBatch(files) {
  /* True when the upload is a NON-hospital provider month: at least one SRA
   * made out to a provider outside the 8 hospitals, and no hospital anywhere.
   * (A satellite SRA alongside a hospital's files is not this — that stays
   * the hospital's own batch.) */
  if (files.some((f) => f.hospitalCode)) return false;
  return files.some((f) => f.reportType === RT.SRA && f.providerCode
    && !isHospital(f.providerCode));
}

function batchCheques(batch) {
  const out = [];
  for (const f of batch.files) {
    if (f.reportType === RT.SRA) {
      for (const c of (f.cheques || [])) if (!out.includes(c)) out.push(c);
    }
  }
  return out;
}

function groupByProvider(files) {
  /* Split a multi-provider upload into one batch per provider.  Attribution
   * is ALWAYS content-based — folder and file names are never consulted (ΟΑΥ
   * ships every unit's file under the same three folder names):
   *   · SRA             → the supplier F-code in its header
   *   · claims «all»    → its PAYMENT NO. = one provider's cheque
   *   · activity export → its ProviderId column                          */
  const batches = new Map();
  const chequeOwner = new Map();
  for (const f of files) {
    if (f.reportType === RT.SRA && f.providerCode) {
      if (!batches.has(f.providerCode)) {
        batches.set(f.providerCode, { code: f.providerCode,
          label: providerName(f.providerCode, f.providerLabel), files: [] });
      }
      batches.get(f.providerCode).files.push(f);
      for (const c of (f.cheques || [])) chequeOwner.set(c, f.providerCode);
    }
  }
  const leftovers = [];
  for (const f of files) {
    if (f.reportType === RT.SRA && f.providerCode) continue;
    /* the roster and the SAP lookup belong to the whole batch, not to one
     * provider — they are loaded once and shared */
    if (ORG_WIDE_TYPES.has(f.reportType)) continue;
    let code = batches.has(f.providerCode) ? f.providerCode : null;
    if (code == null) {
      const owners = [...new Set((f.cheques || []).map((c) => chequeOwner.get(c))
        .filter(Boolean))];
      code = owners.length === 1 ? owners[0] : null;
    }
    if (code == null) { leftovers.push(f); continue; }
    batches.get(code).files.push(f);
    // the activity export prints the provider's real name — prefer it
    if (f.providerLabel && f.providerCode === code) {
      batches.get(code).label = providerName(code, f.providerLabel);
    }
  }
  const ordered = [...batches.values()]
    .sort((a, b) => String(batchCheques(a)[0] || '').localeCompare(String(batchCheques(b)[0] || '')));
  for (const b of ordered) b.cheques = batchCheques(b);
  return { batches: ordered, leftovers };
}

function validateProviderBatches(batches, leftovers) {
  /* Gates 1-3 for a multi-provider month: one file of each type per
   * provider, one month across the upload, SRA + paid claims per provider. */
  const gates = [];
  const notes = [];
  if (leftovers.length) {
    notes.push('Προσοχή (warning): τα εξής αρχεία δεν αποδόθηκαν σε πάροχο και ΑΓΝΟΟΥΝΤΑΙ '
      + '(could not be attributed to a provider — no F-code and no matching cheque): '
      + leftovers.map((f) => f.filename).join(' · '));
  }
  const dupes = [];
  for (const b of batches) {
    const seen = new Map();
    for (const f of b.files) {
      if (f.reportType && !MULTI_FILE_TYPES.has(f.reportType)) {
        if (!seen.has(f.reportType)) seen.set(f.reportType, []);
        seen.get(f.reportType).push(f.filename);
      }
    }
    for (const [t, names] of seen) {
      if (names.length > 1) {
        dupes.push(`${b.label} (${b.code}) — ${REPORT_LABELS[t]}: ${names.join(', ')}`);
      }
    }
  }
  const name1 = 'Αναγνώριση αρχείων ανά πάροχο (files per provider)';
  if (dupes.length) {
    gates.push({ number: 1, name: name1, passed: false,
      message: 'Διπλά αρχεία για τον ίδιο τύπο αναφοράς στον ίδιο πάροχο '
        + '(duplicate files for one report type):\n• ' + dupes.join('\n• ') });
    return { gates, period: null, notes };
  }
  gates.push({ number: 1, name: name1, passed: true, message: '' });

  const periods = new Set();
  for (const b of batches) {
    for (const f of b.files) {
      if (f.reportType === RT.SRA && f.year && f.month) periods.add(`${f.year}-${f.month}`);
    }
  }
  const name2 = 'Ένας μήνας για όλους τους παρόχους (single month)';
  if (periods.size > 1) {
    const ps = [...periods].sort().map((p) => {
      const [y, m] = p.split('-').map(Number);
      return `${String(m).padStart(2, '0')}/${y}`;
    }).join(', ');
    gates.push({ number: 2, name: name2, passed: false,
      message: `Η παρτίδα περιέχει δύο μήνες (mixed months): ${ps}. Ανεβάστε έναν μήνα τη φορά.` });
    return { gates, period: null, notes };
  }
  gates.push({ number: 2, name: name2, passed: true, message: '' });
  const period = periods.size ? [...periods][0].split('-').map(Number) : [null, null];

  const missing = [];
  for (const b of batches) {
    const have = new Set(b.files.map((f) => f.reportType));
    for (const t of REQUIRED_TYPES_PROVIDER) {
      if (!have.has(t)) missing.push(`${b.label} (${b.code}): ${REPORT_LABELS[t]}`);
    }
  }
  const name3 = 'Πλήρες σετ ανά πάροχο (required set per provider)';
  if (missing.length) {
    gates.push({ number: 3, name: name3, passed: false,
      message: 'Λείπουν αναφορές (missing reports):\n• ' + missing.join('\n• ') });
    return { gates, period, notes };
  }
  gates.push({ number: 3, name: name3, passed: true, message: '' });
  return { gates, period, notes };
}

async function loadSharedFiles(files, year, month) {
  /* the roster(s) and the SAP lookup are shared by every provider */
  let staff = null;
  let cost = null;
  let master = null;
  for (const f of files) {
    if (f.reportType === RT.STAFF_MAPPING) {
      staff = mergeStaffMappings(staff, extractStaffMapping(f.data, year, month));
    } else if (f.reportType === RT.COST_CENTRE_MAP) {
      const got = extractCostCentres(f.data);
      if (!cost) cost = got;
      else cost.rows = cost.rows.concat(got.rows);
    } else if (f.reportType === RT.SAP_MASTER) {
      master = extractSapMaster(f.data);
    }
  }
  return { staff, cost, master };
}

async function runProviderBatches(batches, period, files) {
  /* Reconcile every provider in a multi-provider month.
   * -> [{code, label, result}] in the batches' order. */
  const [year, month] = period || [null, null];
  const out = [];
  const all = files || batches.reduce((a, b) => a.concat(b.files), []);
  const { staff, cost, master } = await loadSharedFiles(all, year, month);
  for (const b of batches) {
    const bundle = { hospitalCode: b.code, year, month, staff,
                     costCentres: cost, sap: master };
    const sras = [];
    for (const f of b.files) {
      if (f.reportType === RT.SRA) {
        sras.push(await extractReport(RT.SRA, f, b.code));
      } else if (f.reportType === RT.CLAIMS_ALL) {
        bundle.claims = await extractReport(RT.CLAIMS_ALL, f, b.code);
      } else if (f.reportType === RT.XML_ACTIVITY) {
        bundle.xmlActivity = await extractReport(RT.XML_ACTIVITY, f, b.code);
      }
    }
    if (sras.length) bundle.sra = mergeSras(sras, b.code);
    out.push({ code: b.code, label: b.label, result: runReconciliation(bundle, false) });
  }
  return out;
}

/* ------------------------------------------------------------------ gates */

function nextMonth([y, m]) {
  return m === 12 ? [y + 1, 1] : [y, m + 1];
}

function validateBatch(files, crosscheckMode) {
  const gates = [];
  const notes = [];

  /* UNRECOGNISED files are excluded with a warning, never a hard stop: a
   * full-month dump may contain report types the app doesn't know yet —
   * they are captured in the diagnostics so support can add them. */
  const bad = files.filter((f) => f.error || !f.reportType);
  if (bad.length) {
    notes.push('Προσοχή (warning): τα εξής αρχεία δεν αναγνωρίστηκαν και ΑΓΝΟΟΥΝΤΑΙ '
      + 'στη συμφωνία (unrecognised files, ignored): '
      + bad.map((f) => f.filename).join(' · ')
      + '. Δείτε τα Διαγνωστικά και κατεβάστε την αναφορά για να προστεθούν '
      + '(download the diagnostics report so they can be supported).');
    files = files.filter((f) => !bad.includes(f));
  }
  const byType = new Map();
  for (const f of files) {
    if (f.reportType) {
      if (!byType.has(f.reportType)) byType.set(f.reportType, []);
      byType.get(f.reportType).push(f.filename);
    }
  }
  /* several files of the same type are EXPECTED for: SRA (a month can be
   * settled by several cheques) and the staff roster (one per profession) */
  const dupeMsgs = [...byType.entries()]
    .filter(([t, names]) => names.length > 1 && !MULTI_FILE_TYPES.has(t))
    .map(([t, names]) => `${REPORT_LABELS[t]}: ${names.join(', ')}`);
  if (dupeMsgs.length) {
    gates.push({ number: 1, name: 'Αναγνώριση αρχείων (file identification)', passed: false,
                 message: 'Διπλά αρχεία για τον ίδιο τύπο αναφοράς (duplicate files for one '
                   + 'report type):\n• ' + dupeMsgs.join('\n• ') });
    return { gates, hospital: null, period: null, notes };
  }
  gates.push({ number: 1, name: 'Αναγνώριση αρχείων (file identification)', passed: true, message: '' });

  /* Gate 2 — single hospital, single month.  The SRA votes separately:
   * ΟΑΥ pays in arrears, so an SRA dated one month after the claim reports
   * is the SAME settlement, not a mixed batch. */
  const hospitals = new Set(files.filter((f) => f.hospitalCode && !ORG_WIDE_TYPES.has(f.reportType))
    .map((f) => f.hospitalCode));
  const sraPeriods = new Set(files.filter((f) => f.reportType === RT.SRA && f.year && f.month)
    .map((f) => `${f.year}-${f.month}`));
  // org-wide files (GL, IS Auditor) span providers/months — they don't vote
  const otherPeriods = new Set(files.filter((f) => f.reportType !== RT.SRA && f.year && f.month
      && !ORG_WIDE_TYPES.has(f.reportType))
    .map((f) => `${f.year}-${f.month}`));
  const fmtP = ([y, m]) => `${String(m).padStart(2, '0')}/${y}`;
  const gate2 = { number: 2, name: 'Ένα νοσοκομείο, ένας μήνας (single hospital/month)' };
  if (hospitals.size > 1) {
    const names = [...hospitals].sort().map((h) => `${h} (${HOSPITALS[h][1]})`).join(', ');
    gates.push({ ...gate2, passed: false,
                 message: `Η παρτίδα περιέχει δύο νοσοκομεία (mixed batch): ${names}. Ανεβάστε έναν φορέα τη φορά.` });
    return { gates, hospital: null, period: null, notes };
  }
  if (otherPeriods.size > 1) {
    const ps = [...otherPeriods].sort().map((p) => fmtP(p.split('-').map(Number))).join(', ');
    gates.push({ ...gate2, passed: false,
                 message: `Η παρτίδα περιέχει δύο μήνες (mixed months): ${ps}. Ανεβάστε έναν μήνα τη φορά.` });
    return { gates, hospital: null, period: null, notes };
  }
  if (!hospitals.size) {
    gates.push({ ...gate2, passed: false,
                 message: 'Δεν εντοπίστηκε νοσοκομείο σε κανένα αρχείο (no hospital code detected in any file).' });
    return { gates, hospital: null, period: null, notes };
  }
  const hospital = [...hospitals][0];
  const service = otherPeriods.size ? [...otherPeriods][0].split('-').map(Number) : null;
  let period = service;
  /* The SRA's period is already the derived SERVICE month (document date −1,
   * ΟΑΥ pays in arrears).  A month mismatch is a warning, never a hard stop:
   * a wrong month's SRA will not tie out and the reconciliation shows it. */
  if (sraPeriods.size) {
    const sps = [...sraPeriods].map((p) => p.split('-').map(Number));
    if (!service) {
      period = sps[0];
      notes.push(`Μήνας υπηρεσιών από το SRA: ${fmtP(period)} (ημερομηνία εγγράφου `
        + `${fmtP(nextMonth(period))} — η ΟΑΥ πληρώνει με καθυστέρηση / paid in arrears).`);
    } else {
      if (sps.some((sp) => sp[0] === service[0] && sp[1] === service[1])) {
        notes.push(`Το SRA φέρει ημερομηνία ${fmtP(nextMonth(service))} — αντιστοιχίστηκε `
          + `στον μήνα υπηρεσιών ${fmtP(service)} (η ΟΑΥ πληρώνει με καθυστέρηση / SRA is `
          + 'dated one month after the service month).');
      }
      for (const sp of sps.filter((p) => p[0] !== service[0] || p[1] !== service[1])) {
        notes.push(`Προσοχή (warning): SRA φαίνεται να αφορά τον ${fmtP(sp)} (ημερομηνία `
          + `εγγράφου ${fmtP(nextMonth(sp))}), ενώ οι υπόλοιπες αναφορές τον ${fmtP(service)}. `
          + 'Αν ανέβηκε λάθος SRA, οι έλεγχοι δεν θα δέσουν — η συμφωνία θα δείξει τη διαφορά '
          + '(a wrong month\'s SRA will not tie out).');
      }
    }
  }
  if (!period) period = [null, null];
  gates.push({ ...gate2, passed: true, message: '' });

  const have = new Set(files.map((f) => f.reportType));
  const required = REQUIRED_TYPES.filter((t) => !(crosscheckMode && t === RT.SRA));
  const missing = required.filter((t) => !have.has(t));
  const gate3 = { number: 3, name: 'Πλήρες σετ αναφορών (required set complete)' };
  if (missing.length) {
    gates.push({ ...gate3, passed: false,
                 message: 'Λείπουν αναφορές (missing reports):\n• ' + missing.map((t) => REPORT_LABELS[t]).join('\n• ') });
    return { gates, hospital, period, notes };
  }
  gates.push({ ...gate3, passed: true, message: '' });
  return { gates, hospital, period, notes };
}

function conditionalRequirements(sra) {
  const needed = [];
  const codes = new Set(sra.lines.map((l) => l.code));
  if (codes.has('PD-CAP')) needed.push(RT.CAPITATION);
  if (['KPI', 'PD-KPI', 'MRI', 'CT', 'MRI/CT'].some((c) => codes.has(c))) needed.push(RT.QUALITY_CRITERIA);
  if (codes.has('HEMO')) needed.push(RT.HEMODIALYSIS);
  return needed;
}

function claimCandidates(bundle, diff) {
  /* claims whose single amount equals the diff — usually old-period claims
   * paid in this cheque but absent from the Ενδ. summary */
  if (!bundle.claims || !bundle.claims.inpatientRows) return '';
  const hits = bundle.claims.inpatientRows
    .filter(([, , amt]) => Math.abs(amt - Math.abs(diff)) <= 0.01);
  if (!hits.length) return '';
  const shown = hits.slice(0, 3)
    .map(([cid, date, amt]) => `claim ${cid} (${date}) ${formatEur(amt)}`).join(' · ');
  return '\nΠιθανή αιτία — απαίτηση παλαιότερης περιόδου που πληρώθηκε τώρα '
    + `(old-period claim paid in this cheque): ${shown}`;
}

function resolveEndoDetail(bundle) {
  /* When no known header matched in the Ενδ. listing, pick the profiled
   * candidate column whose sum equals the claims Inpatient figure (they are
   * the same universe); else the rightmost candidate.  Idempotent. */
  const ip = bundle.inpatient;
  if (ip == null || ip.detailTotal != null || !ip.detailCandidates || !ip.detailCandidates.length) return;
  const claimsIp = bundle.claims ? bundle.claims.bySegment['Inpatient'] : null;
  let pick = null;
  if (claimsIp != null) {
    pick = ip.detailCandidates.find((c) => Math.abs(c[1] - claimsIp) <= 0.01) || null;
  }
  if (pick == null) pick = ip.detailCandidates[ip.detailCandidates.length - 1];
  [ip.detailHeader, ip.detailTotal, ip.detailRows] = pick;
}

function gate4InternalAsserts(bundle) {
  let ok = true;
  const msgs = [];
  resolveEndoDetail(bundle);
  if (bundle.inpatient && bundle.claims) {
    const claimsIp = bundle.claims.bySegment['Inpatient'] || 0;
    // compare against the per-claim listing sum when the file carries it —
    // the ΣΥΝΟΠΤΙΚΟΣ leaves out old-period claims paid in this cheque
    const endoSide = endoBestTotal(bundle.inpatient);
    const d = round2(claimsIp - endoSide);
    if (Math.abs(d) > CENT) {
      ok = false;
      const segs = Object.entries(bundle.claims.bySegment).sort((a, b) => b[1] - a[1])
        .map(([k, v]) => `«${k}»: ${formatEur(v)}`).join(' · ');
      msgs.push('Claims «all» Inpatient ≠ Ενδ.: '
        + `${formatEur(claimsIp)} vs ${formatEur(endoSide)} (διαφορά ${formatEur(d)})`
        + claimCandidates(bundle, d)
        + `\nΤιμές DR SEGMENT στο αρχείο claims: ${segs}`);
    }
  }
  if (bundle.sra) {
    const parts = bundle.sra.parts && bundle.sra.parts.length
      ? bundle.sra.parts
      : [[bundle.sra.chequeNo, bundle.sra.linesTotal, bundle.sra.statedTotal]];
    for (const [cheque, linesTotal, stated] of parts) {
      const d = round2(linesTotal - stated);
      if (Math.abs(d) > CENT) {
        ok = false;
        msgs.push(`Άθροισμα γραμμών SRA #${cheque} ≠ δηλωμένο σύνολο επιταγής: `
          + `${formatEur(linesTotal)} vs ${formatEur(stated)} (διαφορά ${formatEur(d)})`);
      }
    }
  }
  // ΟΑΥ-printed totals are never trusted: every report whose row-level
  // detail is available gets its printed total re-checked against the SUM
  if (bundle.inpatient && bundle.inpatient.byClinic && bundle.inpatient.byClinic.length) {
    const clinicSum = round2(bundle.inpatient.byClinic.reduce((a, r) => a + r.total, 0));
    const dt = bundle.inpatient.detailTotal;
    const d = round2(clinicSum - bundle.inpatient.synolo);
    if (Math.abs(d) > CENT && (dt == null || Math.abs(clinicSum - dt) > CENT)) {
      ok = false;
      msgs.push('Ενδ.: το άθροισμα του πίνακα «per clinic» ≠ Σύνολο ΣΥΝΟΠΤΙΚΟΥ: '
        + `${formatEur(clinicSum)} vs ${formatEur(bundle.inpatient.synolo)} (διαφορά ${formatEur(d)})`);
    }
  }
  for (const [label, rep] of [['Capitation report', bundle.capitation],
                              ['Ποιοτικά Κριτήρια', bundle.quality],
                              ['Αιμοκάθαρση', bundle.hemo]]) {
    if (rep != null && rep.statedTotal != null) {
      const d = round2(rep.total - rep.statedTotal);
      if (Math.abs(d) > CENT) {
        ok = false;
        msgs.push(`${label}: το δηλωμένο σύνολο της ΟΑΥ ≠ άθροισμα αναλυτικών γραμμών: `
          + `${formatEur(rep.statedTotal)} vs ${formatEur(rep.total)} (διαφορά ${formatEur(d)}) `
          + '— χρησιμοποιείται το άθροισμα (the summation is used).');
      }
    }
  }
  return [{ number: 4, name: 'Εσωτερικοί έλεγχοι (internal asserts)', passed: ok, message: msgs.join('\n') }];
}

/* -------------------------------------------------------- reconciliation */

const SERVICE_CODES = ['IS', 'AE', 'A&E', 'OS', 'NM', 'AP', 'PD'];

function sraSum(sra, codes) {
  return round2(sra.lines.filter((l) => codes.includes(l.code)).reduce((a, l) => a + l.amount, 0));
}

function annotate(name, source, sraSide, flagHint) {
  if (sraSide == null) return ['', 'ok'];
  const diff = round2(source - sraSide);
  if (Math.abs(diff) <= CENT) return ['OK — ταυτίζεται (ties out)', 'ok'];
  const up = name.toUpperCase();
  if ((up.includes('ΠΟΙΟΤΙΚ') || up.includes('QUALITY')) && source === 0) {
    return ['Η εξαγωγή Ποιοτικών Κριτηρίων δεν περιέχει ποσά (κενό αρχείο) ενώ το SRA '
      + 'πληρώνει γραμμές KPI/MRI-CT — κατεβάστε ξανά την αναφορά από την πύλη ΟΑΥ '
      + '(the quality-criteria export is empty; re-download it from the HIO portal).', 'red'];
  }
  if (up.includes('Z-CATALOGUE') && up.includes('GL') && diff < 0) {
    return ['Z-procedures/tail χρεωμένα σε κλινικούς λογαριασμούς στο καθολικό της ΟΑΥ '
      + '(HIO-ledger classification, not cash).', 'amber'];
  }
  if ((up.includes('PHARMACIST') || up.includes('25501')) && up.includes('GL')) {
    return ['GL ΟΑΥ ≈ flat booking vs report packages × τιμή μονάδας — γνωστό θέμα '
      + 'ταξινόμησης στο καθολικό της ΟΑΥ (known HIO-ledger booking issue), flag amber.',
      'amber'];
  }
  if ((up.includes('PHARMA') || up.includes('ΦΑΡΜΑΚΑ')) && up.includes('GL') && diff > 0) {
    return ['Pharma claims gross above GL: generics/discounts/co-pay reclass στο καθολικό '
      + 'της ΟΑΥ (HIO ledger).', 'amber'];
  }
  if (flagHint) return [flagHint, 'amber'];
  return ['Ανεξήγητη διαφορά (unexplained difference) — δείτε τα δύο ποσά και το άνοιγμα.', 'red'];
}

function buildCrosschecks(bundle) {
  const sra = bundle.sra;
  const checks = [];
  // alt = report-vs-report comparison side used in cross-check mode (no SRA),
  // so known variances still get flagged without a cheque
  const add = (name, source, codes, flagHint, alt) => {
    const side = sra ? sraSum(sra, codes) : (alt != null ? alt : null);
    const [note, flag] = annotate(name, source, side, flagHint);
    checks.push({ name, sourceTotal: round2(source), sraCodes: sra ? codes : [], sraSide: side,
                  note, flag, partsA: [], partsB: [], labelA: '', labelB: '',
                  get diff() { return this.sraSide == null ? null : round2(this.sourceTotal - this.sraSide); } });
  };
  /* One component of a side, for the audit-trail tab.  code: an SRA line
   * code — the workbook writes a LIVE SUMIFS on it instead of a typed
   * number; cheques restricts that SUMIFS to those cheques. */
  const P = (label, amount, code = '', cheques = []) =>
    ({ label, amount: round2(amount), code, cheques: cheques.slice() });

  const claimsIp = bundle.claims ? (bundle.claims.bySegment['Inpatient'] || 0) : null;
  const claimsOut = bundle.claims
    ? round2((bundle.claims.bySegment['Outpatient Specialists'] || 0)
      + (bundle.claims.bySegment['Nurses-Midwives'] || 0)
      + (bundle.claims.bySegment['Allied Health'] || 0))
    : null;

  const sraCodeSet = new Set(sra ? sra.lines.map((l) => l.code) : []);
  const mk = (o) => ({ ...o,
    get diff() { return this.sraSide == null ? null : round2(this.sourceTotal - this.sraSide); } });

  // documented finding: SRA line sum vs stated cheque (only when broken)
  if (sra) {
    const residual = round2(sra.linesTotal - sra.statedTotal);
    if (Math.abs(residual) > CENT) {
      checks.push(mk({
        name: 'SRA: άθροισμα γραμμών = δηλωμένο σύνολο επιταγής (lines vs stated)',
        sourceTotal: sra.statedTotal, sraCodes: [], sraSide: sra.linesTotal,
        note: 'Διαφορά ανάλυσης γραμμών (αναδιπλωμένες γραμμές PDF;) — δείτε τα '
          + 'Διαγνωστικά. Τεκμηριωμένη διαφορά, εμφανίζεται και στα zero-checks '
          + '(documented parsing residual).',
        flag: 'red' }));
    }
  }
  // claims-file vs Ενδ. (report-vs-report).  The Ενδ. side is the SUM of the
  // file's per-claim listing («στήλη Συνολική αμοιβή») when present — NOT
  // the printed ΣΥΝΟΠΤΙΚΟΣ Σύνολο, which leaves out old-period claims.
  const endo = bundle.inpatient;
  let synoptikosNote = '';
  if (endo != null && endo.detailTotal != null) {
    const gap = round2(endo.detailTotal - endo.synolo);
    if (Math.abs(gap) > CENT) {
      synoptikosNote = ` Το ΣΥΝΟΠΤΙΚΟΣ Σύνολο (${formatEur(endo.synolo)}) διαφέρει κατά `
        + `${formatEur(gap)} — απαιτήσεις εκτός του μηνιαίου πίνακα DRG (the printed `
        + 'summary excludes old-period claims).' + claimCandidates(bundle, gap);
    }
  }
  if (bundle.inpatient && bundle.claims) {
    const endoSide = endoBestTotal(endo);
    const d = round2((claimsIp || 0) - endoSide);
    checks.push(mk({
      name: endo.detailTotal != null
        ? 'Claims «all» Inpatient = Ενδ. (άθροιση στήλης «Συνολική αμοιβή»)'
        : 'Claims «all» Inpatient = Ενδ. Σύνολο (report vs report)',
      sourceTotal: claimsIp || 0, sraCodes: [], sraSide: endoSide,
      note: Math.abs(d) <= CENT ? ('OK — ταυτίζεται (ties out).' + synoptikosNote)
        : 'Ανεξήγητη διαφορά claims vs Ενδ.' + claimCandidates(bundle, d),
      flag: Math.abs(d) <= CENT ? 'ok' : 'red' }));
  }

  if (bundle.inpatient) {
    add('Ενδ. Πληρωμένες Απαιτήσεις (inpatient claims file) = SRA IS',
        endoBestTotal(endo), ['IS'], null, claimsIp);
    if (checks[checks.length - 1].flag === 'ok' && synoptikosNote) {
      checks[checks.length - 1].note += synoptikosNote;
    }
    {
      const ce = checks[checks.length - 1];
      ce.labelA = 'Ενδ. Πληρωμένες Απαιτήσεις'; ce.labelB = 'SRA';
      if (endo.detailTotal != null) {
        const layer = round2(endo.detailTotal - endo.synolo);
        ce.partsA = [P('ΣΥΝΟΠΤΙΚΟΣ ΠΙΝΑΚΑΣ — Σύνολο μήνα', endo.synolo)];
        if (Math.abs(layer) > CENT) {
          ce.partsA.push(P('Απαιτήσεις παλαιών περιόδων στο αναλυτικό (εκτός ΣΥΝΟΠΤΙΚΟΥ)', layer));
        }
      }
    }
    const c = checks[checks.length - 1];
    // when SRA IS ties the claims file to the cent, the gap vs the Ενδ.
    // summary is the old-period claims — name them instead of «unexplained»
    if (sra && claimsIp != null && c.sraSide != null
        && Math.abs(c.sraSide - claimsIp) <= CENT && Math.abs(c.diff || 0) > CENT) {
      c.flag = 'amber';
      c.note = 'Το SRA IS ταυτίζεται με το αρχείο Claims «all» — η διαφορά προς την '
        + 'Ενδ. είναι απαιτήσεις παλαιότερων περιόδων που πληρώθηκαν τώρα (SRA IS ties '
        + 'the claims file; the gap vs the Ενδ. summary is old-period claims paid in '
        + 'this cheque).' + claimCandidates(bundle, c.diff || 0);
    }
  }
  if (sraCodeSet.has('PH') && (bundle.pharma || bundle.phfee)) {
    /* Newer SRAs pay ALL pharmacy invoices as daily «PH - HCP SERVICES»
     * lines — including the pharmacist-fee invoice.  Credit notes and
     * manual adjustments are classified apart (PH-ADJ / PHF), so the
     * daily lines obey the clean identity, verified Feb+Apr 2026:
     *   SRA PH = pharma claims gross + fee(packages × unit) */
    const phSum = sraSum(sra, ['PH']);
    const phfSum = sraSum(sra, ['PHF']);
    const fee = bundle.phfee ? bundle.phfee.computed : 0;
    if (bundle.phfee) {
      const unitStr = bundle.phfee.unitPrice.toFixed(2).replace('.', ',');
      const sideNet2 = round2(phSum - (bundle.pharma ? bundle.pharma.total : 0));
      let [note, flag] = annotate('fee net', fee, sideNet2);
      if (Math.abs(fee - sideNet2) <= CENT) {
        note = 'OK — το τιμολόγιο αμοιβής πληρώνεται μέσα στις ημερήσιες γραμμές PH '
          + '(fee invoice paid inside the daily PH lines).';
        if (Math.abs(phfSum) > CENT) {
          note += ' Οι διορθώσεις CRN-Packages εμφανίζονται χωριστά ως PHF '
            + '(package-correction credit notes shown separately as PHF).';
        }
      }
      checks.push({ name: `Αμοιβή Φαρμακοποιού (packages × ${unitStr} €) = SRA PH − claims`,
                    sourceTotal: round2(fee), sraCodes: ['PH'], sraSide: sideNet2,
                    note, flag, sideKind: 'fee_net',
                    labelA: 'Αναφορά Αμοιβής Φαρμακοποιού', labelB: 'SRA',
                    partsA: [P('Συσκευασίες × τιμή μονάδας', fee)],
                    partsB: [P('SRA γραμμές PH (φαρμακείο)', phSum, 'PH'),
                             P('μείον Πληρωμένες ΦΑΡΜΑΚΑ (μικτά)',
                               -(bundle.pharma ? bundle.pharma.total : 0))],
                    get diff() { return this.sraSide == null ? null : round2(this.sourceTotal - this.sraSide); } });
    }
    if (bundle.pharma) {
      const sideA = round2(phSum - fee);
      let [note, flag] = annotate('pharma vs PH', bundle.pharma.total, sideA);
      if (Math.abs(bundle.pharma.total - sideA) <= CENT) {
        note = 'OK — SRA PH μείον το τιμολόγιο αμοιβής φαρμακοποιού (PH lines net '
          + 'of the pharmacist-fee invoice).';
      }
      checks.push({ name: 'Φάρμακα & Αναλώσιμα (pharma claims gross) = SRA PH − αμοιβή φαρμακοποιού',
                    sourceTotal: bundle.pharma.total, sraCodes: ['PH'], sraSide: sideA,
                    note, flag, sideKind: 'ph_minus_fee',
                    labelA: 'Πληρωμένες Απαιτήσεις ΦΑΡΜΑΚΑ', labelB: 'SRA',
                    partsA: [P('Φάρμακα (Drugs)', bundle.pharma.byType['Drugs'] || 0),
                             P('Αναλώσιμα (Consumables)', bundle.pharma.byType['Consumables'] || 0)],
                    partsB: [P('SRA γραμμές PH (φαρμακείο)', phSum, 'PH'),
                             P('μείον τιμολόγιο αμοιβής φαρμακοποιού', -fee)],
                    get diff() { return this.sraSide == null ? null : round2(this.sourceTotal - this.sraSide); } });
    }
  } else {
    if (bundle.pharma) {
      add('Φάρμακα (pharma drugs) = SRA PHD', bundle.pharma.byType['Drugs'] || 0, ['PHD']);
      const cons = bundle.pharma.byType['Consumables'] || 0;
      if (cons) add('Αναλώσιμα (pharma consumables) = SRA PHC', cons, ['PHC']);
    }
    if (bundle.phfee) {
      const unitStr = bundle.phfee.unitPrice.toFixed(2).replace('.', ',');
      add(`Αμοιβή Φαρμακοποιού (packages × ${unitStr} €) = SRA PHF`, bundle.phfee.computed, ['PHF']);
    }
  }
  const capBundled = bundle.capitation != null && sra != null && !sraCodeSet.has('PD-CAP');
  if (bundle.claims) {
    const capExtra = capBundled ? bundle.capitation.total : 0;
    const name = capExtra
      ? 'Πληρωμένες Απαιτήσεις «all» + capitation ≈ SRA service lines'
      : 'Πληρωμένες Απαιτήσεις «all» (HCP claims ex-capitation) ≈ SRA service lines';
    add(name, round2(claimsTotal(bundle.claims) + capExtra), SERVICE_CODES,
        'Κατά προσέγγιση: οι γραμμές SRA περιέχουν προσαρμογές (ADJ/COR) και επιταγές '
        + 'δορυφορικών παροχέων που δεν υπάρχουν στο αρχείο claims (approximate: SRA '
        + 'includes adjustments and satellite-supplier cheques absent from the claims export).');
    const cc = checks[checks.length - 1];
    cc.labelA = 'Πληρωμένες Απαιτήσεις «all»'; cc.labelB = 'SRA';
    cc.partsA = Object.keys(bundle.claims.bySegment).sort()
      .map((seg) => P(`DR SEGMENT: ${seg}`, bundle.claims.bySegment[seg]));
    if (capExtra) cc.partsA.push(P('Αναφορά κατά κεφαλήν (capitation)', capExtra));
  }
  const claimsPd = bundle.claims ? bundle.claims.bySegment['Personal Doctors'] : null;
  if (bundle.capitation) {
    if (capBundled && claimsPd != null) {
      // exact identity, verified Apr+May 2026: the daily PD lines pay
      // capitation + the PD fee-for-service claims; fixed-price items
      // (OOH, vaccinations) are classified apart as PD-FP
      add('Capitation + Claims «Personal Doctors» = SRA PD (ημερήσιες γραμμές)',
          round2(bundle.capitation.total + claimsPd), ['PD']);
      const cp = checks[checks.length - 1];
      cp.labelA = 'Αναφορές ΟΑΥ'; cp.labelB = 'SRA';
      cp.partsA = [P('Αναφορά κατά κεφαλήν (capitation)', bundle.capitation.total),
                   P('Claims «all» — DR SEGMENT Personal Doctors', claimsPd)];
    } else if (capBundled) {
      // newer SRAs bundle capitation inside the PD service lines
      add('Capitation report ≈ SRA PD (bundled with FFS)', bundle.capitation.total,
          ['PD', 'PD-CAP'],
          'Κατά προσέγγιση: η κατά κεφαλήν αμοιβή πληρώνεται μέσα στις γραμμές PD '
          + '(capitation bundled in PD lines).');
    } else {
      add('Capitation report = SRA PD capitation', bundle.capitation.total, ['PD-CAP']);
    }
  }
  if (bundle.quality) {
    add('Ποιοτικά Κριτήρια (quality criteria) = SRA KPI/MRI-CT', bundle.quality.total,
        ['KPI', 'PD-KPI', 'MRI', 'CT', 'MRI/CT']);
  }
  if (bundle.hemo) add('Αιμοκάθαρση (hemodialysis report) = SRA HEMO', bundle.hemo.total, ['HEMO']);

  if (bundle.gl) {
    const gl = bundle.gl;
    const hemoAmt = sra ? sraSum(sra, ['HEMO']) : 0;
    // GL inpatient income (26xxx) includes hemodialysis (per diem) and the
    // A&E-referral adjustment — verified to the cent on Apr-2026:
    // 26xxx = SRA IS + HEMO + IS-ADJ
    add('GL: Ενδονοσοκομειακή (26001+26002+26003+26007) = SRA IS + αιμοκάθαρση + προσαρμογές',
        gl.inpatient, ['IS', 'IS-ADJ', 'HEMO'],
        null, bundle.inpatient ? endoBestTotal(bundle.inpatient) : claimsIp);
    const glIpCheck = checks[checks.length - 1];
    add('GL: Z-catalogue & per diem (26003+26007) vs ΟΑΥ Z + αιμοκάθαρση + παλαιές περίοδοι',
        gl.zCatalogue, []);
    if (bundle.inpatient) {
      const c = checks[checks.length - 1];
      // 26007 «ZERO COST WEIGHT DRGs / Fee per diem» also holds the
      // old-period claims the monthly ΣΥΝΟΠΤΙΚΟΣ leaves out — that layer is
      // exactly (detail listing − ΣΥΝΟΠΤΙΚΟΣ).  Verified on Apr-2026.
      const oldLayer = bundle.inpatient.detailTotal != null
        ? round2(bundle.inpatient.detailTotal - bundle.inpatient.synolo) : 0;
      c.sraSide = round2(bundle.inpatient.zCatalogue + hemoAmt + oldLayer);
      c.labelA = 'Καθολικό ΟΑΥ (GL)'; c.labelB = 'Αναφορές ΟΑΥ';
      c.partsA = [P('Κέντρα κόστους 26003 + 26007', gl.zCatalogue)];
      c.partsB = [P('Ενδ. — Κατάλογος Ζ', bundle.inpatient.zCatalogue)];
      if (Math.abs(hemoAmt) > CENT) c.partsB.push(P('Αιμοκάθαρση (SRA HEMO)', hemoAmt, 'HEMO'));
      if (Math.abs(oldLayer) > CENT) {
        c.partsB.push(P('Απαιτήσεις παλαιών περιόδων (26007, εκτός ΣΥΝΟΠΤΙΚΟΥ)', oldLayer));
      }
      [c.note, c.flag] = annotate('Z-CATALOGUE GL', c.sourceTotal, c.sraSide);
      if (Math.abs(c.diff || 0) <= CENT && Math.abs(oldLayer) > CENT) {
        c.note = 'OK — το 26007 (Fee per diem / zero cost weight) περιλαμβάνει και τις '
          + `απαιτήσεις παλαιών περιόδων εκτός ΣΥΝΟΠΤΙΚΟΥ (${formatEur(oldLayer)}).`
          + claimCandidates(bundle, oldLayer);
      }
      const cand = claimCandidates(bundle, c.diff || 0);
      if (Math.abs(c.diff || 0) > CENT && cand) { c.note += cand; c.flag = 'amber'; }
      // the SAME gap on both rows = the known Z-tail classification issue,
      // not a cash break — say so on the inpatient row too
      if (Math.abs(glIpCheck.diff || 0) > CENT && c.diff != null
          && Math.abs((glIpCheck.diff || 0) - c.diff) <= CENT) {
        glIpCheck.flag = 'amber';
        glIpCheck.note = 'Ίδια διαφορά με τη γραμμή Z — Z-procedures/tail χρεωμένα σε '
          + 'κλινικούς λογαριασμούς στο καθολικό της ΟΑΥ (same gap as the Z row: '
          + 'HIO-ledger classification, not cash).';
      }
    }
    add('GL: ΤΑΕΠ / A&E (25801) = SRA AE', gl.ae, ['AE', 'A&E'],
        null, bundle.claims ? (bundle.claims.bySegment['A&E'] || 0) : null);
    // PD fixed-price items (vaccinations, out-of-office, KPIs) sit in the
    // clinical 25xxx centres; capitation (51001001) is booked apart but
    // paid inside the SRA PD lines — compare the two wholes
    add('GL: Εξωνοσοκομειακή & ΠΙ (25xxx clinical + capitation) = SRA OS+NM+AP+PD+KPI',
        round2(gl.outpatient + gl.capitation),
        ['OS', 'OS-ADJ', 'NM', 'AP', 'PD', 'PD-CAP', 'PD-KPI', 'PD-FP', 'KPI', 'MRI', 'CT', 'MRI/CT'],
        'Επιταγές δορυφορικών παροχέων (άλλος κωδικός F στην κεφαλίδα SRA, π.χ. κέντρα '
        + 'υγείας) μένουν εκτός του GL αυτού του νοσοκομείου (satellite-supplier cheques '
        + 'sit outside this hospital GL vendor).',
        claimsOut);
    // the SRA pays the fee invoice inside the daily PH lines, so compare
    // GL 25501 to the fee REPORT (packages × unit) — known flat-booking gap
    // ΟΑΥ books the fee account NET of the CURRENT month's CRN-Packages
    // corrections, while the fee report shows it gross — verified to the
    // cent on Apr-2026 F1048: 27.584,00 − 13.141,60 = 14.442,40.
    const crnNow = sra ? sraSumInPeriod(sra, ['PHF'], sra.year, sra.month, true, true) : 0;
    const crnPrior = sra ? sraSumInPeriod(sra, ['PHF'], sra.year, sra.month, false, true) : 0;
    add('GL ΟΑΥ λογ. 25501 (καθολικό) vs Αναφορά Αμοιβής Φαρμακοποιού + διορθώσεις CRN-Packages τρέχοντος μήνα',
        gl.pharmacistFee, []);
    if (bundle.phfee) {
      const c = checks[checks.length - 1];
      c.sraSide = round2(bundle.phfee.computed + crnNow);
      c.labelA = 'Καθολικό ΟΑΥ (GL)'; c.labelB = 'Αναφορά + SRA';
      c.partsA = [P('Κέντρο κόστους 25501', gl.pharmacistFee)];
      c.partsB = [P(`Συσκευασίες ${bundle.phfee.packages} × `
        + `${bundle.phfee.unitPrice.toFixed(2).replace('.', ',')} €`, bundle.phfee.computed)];
      if (Math.abs(crnNow) > CENT) {
        c.partsB.push(P('Διορθώσεις CRN-Packages τρέχοντος μήνα (SRA)', crnNow));
      }
      [c.note, c.flag] = annotate(c.name, c.sourceTotal, c.sraSide);
      if (Math.abs(c.diff || 0) <= CENT && Math.abs(crnNow) > CENT) {
        c.note = 'OK — το καθολικό ΟΑΥ κρατά την αμοιβή ΚΑΘΑΡΗ από τις διορθώσεις '
          + `CRN-Packages του ίδιου μήνα: ${formatEur(bundle.phfee.computed)} `
          + `(packages × τιμή) ${formatEur(crnNow)} = ${formatEur(c.sraSide)}.`;
        if (Math.abs(crnPrior) > CENT) {
          c.note += ` Οι διορθώσεις προηγούμενων μηνών (${formatEur(crnPrior)}) βαρύνουν `
            + 'τα καθολικά εκείνων των μηνών (prior-month corrections belong to prior-month ledgers).';
        }
      }
    }
    // same netting rule as the fee: the 255xx pharma centres are booked NET
    // of the CURRENT month's CRN-Drugs/OTC deductions.  ISSUANCES / EOAF
    // settlements are NOT there — they go to 11202192 (below).
    const phAdjNow = sra ? sraSumInPeriod(sra, ['PH-ADJ'], sra.year, sra.month, true) : 0;
    const phAdjPrior = sra ? sraSumInPeriod(sra, ['PH-ADJ'], sra.year, sra.month, false) : 0;
    add('GL ΟΑΥ Φάρμακα 255xx (καθολικό) vs Πληρωμένες ΦΑΡΜΑΚΑ + διορθώσεις τρέχοντος μήνα',
        gl.pharmaOther, []);
    if (bundle.pharma) {
      const c = checks[checks.length - 1];
      c.sraSide = round2(bundle.pharma.total + phAdjNow);
      c.labelA = 'Καθολικό ΟΑΥ (GL)'; c.labelB = 'Αναφορά + SRA';
      c.partsA = [P('Κέντρα κόστους 255xx (εκτός 25501)', gl.pharmaOther)];
      c.partsB = [P('Πληρωμένες Απαιτήσεις ΦΑΡΜΑΚΑ (μικτά)', bundle.pharma.total)];
      if (Math.abs(phAdjNow) > CENT) {
        c.partsB.push(P('Διορθώσεις φαρμάκων τρέχοντος μήνα (CRN/OTC, SRA)', phAdjNow));
      }
      [c.note, c.flag] = annotate('PHARMA GL', c.sraSide, c.sourceTotal);
      if (Math.abs(c.diff || 0) <= CENT) {
        c.note = 'OK — ταυτίζεται (ties out).';
        if (Math.abs(phAdjNow) > CENT) {
          c.note = 'OK — το καθολικό ΟΑΥ κρατά τα φάρμακα ΚΑΘΑΡΑ από τις διορθώσεις '
            + `(CRN-Drugs/OTC) του ίδιου μήνα: ${formatEur(bundle.pharma.total)} `
            + `${formatEur(phAdjNow)} = ${formatEur(c.sraSide)}.`;
          if (Math.abs(phAdjPrior) > CENT) {
            c.note += ` Διορθώσεις προηγούμενων μηνών: ${formatEur(phAdjPrior)} (σε εκείνα τα καθολικά).`;
          }
        }
      }
    }
    /* Β' φάση and the rest exactly as the journal books them (412006 /
     * 412002), against ΟΑΥ's own ledger: the rest — drugs, consumables and the
     * pharmacist's fee, net of the month's credit notes — is every pharma
     * centre except «PHARMA NO DISCOUNT» */
    const pp = sra ? pharmaParts(bundle, sra) : null;
    if (pp && pp.splitB) {
      const feeCrn = sraSum(sra, ['PHF']);
      add("GL ΟΑΥ φάρμακα εκτός Β' φάσης (255xx + 25501, χωρίς PHARMA NO DISCOUNT) = SRA φάρμακα εκτός Β' φάσης καθαρά (412002)",
          round2(gl.pharmaOther + gl.pharmacistFee - gl.pharmaPhaseB), []);
      const c = checks[checks.length - 1];
      c.sraSide = round2(pp.rest + pp.crn + feeCrn);
      c.labelA = 'Καθολικό ΟΑΥ (GL)'; c.labelB = 'SRA';
      c.partsA = [P('Κέντρα κόστους 255xx και 25501', round2(gl.pharmaOther + gl.pharmacistFee)),
                  P("Μείον PHARMA NO DISCOUNT (Β' φάση)", -gl.pharmaPhaseB)];
      c.partsB = [P("PH εκτός Β' φάσης", pp.rest), P('Πιστωτικά CRN-Drugs/OTC', pp.crn)];
      if (Math.abs(feeCrn) > CENT) {
        c.partsB.push(P('Διορθώσεις CRN-Packages (αμοιβή φαρμακοποιού)', feeCrn));
      }
      [c.note, c.flag] = annotate(c.name, c.sourceTotal, c.sraSide);
      if (Math.abs(c.diff || 0) <= CENT) {
        c.note = 'OK — ο ΟΑΥ συμψηφίζει όλα τα πιστωτικά φαρμάκων και της αμοιβής στα '
          + "φάρμακα εκτός Β' φάσης· η Β' φάση (PHARMA NO DISCOUNT) μένει ακέραιη "
          + '(credit notes net into the non-phase-B drugs).';
      }
    }
    // EOAF / ISSUANCES settlements land on the balance-sheet account
    if (sra && sra.lines.some((l) => l.code === 'PH-EOAF')) {
      const eoafNow = sraSumInPeriod(sra, ['PH-EOAF'], sra.year, sra.month, true);
      add('GL ΟΑΥ λογ. 11202192 (AR- Unearned Revenue- EOAF) = SRA ISSUANCES/EOAF τρέχοντος μήνα',
          gl.unearnedEoaf, []);
      const c = checks[checks.length - 1];
      c.sraSide = eoafNow;
      [c.note, c.flag] = annotate(c.name, c.sourceTotal, c.sraSide);
      if (Math.abs(c.diff || 0) <= CENT) {
        c.note = 'OK — οι τακτοποιήσεις EOAF/ISSUANCES δεν περνούν από τα κέντρα κόστους '
          + 'φαρμάκων· βιβλιώνονται στον λογαριασμό ισολογισμού 11202192 (balance-sheet '
          + 'account, not the 255xx pharma centres).';
      }
    }
    if (Math.abs(gl.other) > CENT) {
      /* a cost centre outside the map: never absorbed silently — show it,
       * name the centres, and let the reviewer classify it */
      const centres = Object.entries(gl.otherCentres || {})
        .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 8)
        .map(([k, v]) => `${k}: ${formatEur(v)}`).join(', ');
      add('GL ΟΑΥ: κέντρα κόστους εκτός χάρτη (unmapped cost centres)', gl.other, []);
      const c = checks[checks.length - 1];
      c.sraSide = 0;
      c.flag = 'amber';
      c.note = 'Ποσά του καθολικού ΟΑΥ σε κέντρα κόστους/λογαριασμούς που δεν καλύπτει '
        + 'ο χάρτης — δεν εντάχθηκαν σε κανένα καλάθι (not mapped to any bucket): '
        + centres + '. Στείλτε τα διαγνωστικά ώστε να προστεθούν στον χάρτη.';
    }
    if (gl.capitation) {
      if (sra && sraCodeSet.has('PD-CAP')) {
        add('GL: Capitation (51001001) = SRA PD capitation', gl.capitation, ['PD-CAP'],
            null, bundle.capitation ? bundle.capitation.total : null);
      } else {
        // capitation is bundled inside the SRA PD lines — tie the GL
        // account to the capitation REPORT instead (exact on Apr-2026)
        add('GL: Capitation (51001001) = Capitation report', gl.capitation, [],
            null, bundle.capitation ? bundle.capitation.total : null);
        if (bundle.capitation) {
          const c = checks[checks.length - 1];
          c.sraSide = bundle.capitation.total;
          [c.note, c.flag] = annotate(c.name, c.sourceTotal, c.sraSide);
        }
      }
    }
  }

  if (bundle.isaud) {
    add('IS Auditor: inpatient (DRG fees + Z-catalogue) = SRA IS', bundle.isaud.inpatientTotal, ['IS'],
        'IS Auditor org-wide detail; μικρές διαφορές στρογγυλοποίησης.',
        bundle.inpatient ? endoBestTotal(bundle.inpatient) : claimsIp);
    const c = checks[checks.length - 1];
    c.labelA = 'IS Auditor Report'; c.labelB = 'SRA';
    c.partsA = [P('DRG / Fixed-fee αμοιβές', bundle.isaud.drgFees),
                P('Κατάλογος Ζ (Procedures Total)', bundle.isaud.zCatalogue)];
    // per-row rounding across ~10k detail rows — the brief accepts small
    // tolerances (F1054: €0.45); the Diff cell still shows the live gap
    if (c.flag !== 'ok' && c.diff != null && Math.abs(c.diff) <= 5.00) {
      c.flag = 'ok';
      c.note = 'OK — εντός ανοχής στρογγυλοποίησης του αναλυτικού αρχείου '
        + `(rounding tolerance, διαφορά ${formatEur(c.diff)}).`;
    }
  }
  if (bundle.xmlActivity) {
    const x = bundle.xmlActivity;
    /* Compare LIKE WITH LIKE.  The export prices ACTIVITIES and carries a
     * ClaimPaymentNumber per claim, so both sides are restricted to the
     * cheques the export actually covers, and the SRA side keeps only the
     * activity-priced streams: OS + NM + AP + the FFS part of PD (personal
     * doctors bill visits per activity; only their capitation is not
     * activity-priced).  Everything else in the outpatient bucket is
     * itemised in the note instead of being dumped into the diff. */
    let src = x.total;
    const name = 'XML activity export (OS+NM+AP+ΠΙ FFS) = SRA ίδιες επιταγές';
    let cheques = [];
    let allCheques = [];
    let dropped = 0;
    if (sra) {
      allCheques = (sra.parts || []).map((p) => p[0]);
      if (!allCheques.length) allCheques = [sra.chequeNo];
      const hasPay = x.byPayment && Object.keys(x.byPayment).length;
      cheques = hasPay ? allCheques.filter((q) => q in x.byPayment) : allCheques.slice();
      if (hasPay && cheques.length) {
        src = round2(Object.entries(x.byPayment)
          .filter(([k]) => cheques.includes(k)).reduce((a, [, v]) => a + v, 0));
        dropped = round2(x.total - src);
      }
    }
    /* capitation is NOT activity-priced, so it comes off the PD side — but
     * only when it is bundled INSIDE the daily PD lines.  When the SRA pays
     * it as its own PD-CAP line it is already outside the PD code. */
    const capOwnLine = !!sra && Math.abs(sraSum(sra, ['PD-CAP'])) > CENT;
    const cap = capOwnLine ? 0
      : (bundle.capitation ? bundle.capitation.total : 0);
    const actCodes = ['OS', 'NM', 'AP', 'PD'];
    add(name, src, actCodes,
        'Κατά προσέγγιση: activity-level έναντι γραμμών SRA (προσαρμογές/χρονισμός εκτός export).',
        claimsOut);
    const cx = checks[checks.length - 1];
    if (sra) {
      const inCh = sra.lines.filter((l) => !cheques.length || cheques.includes(l.cheque));
      const ssum = (codes) => round2(inCh.filter((l) => codes.includes(l.code))
        .reduce((a, l) => a + l.amount, 0));
      cx.sraSide = round2(ssum(['OS']) + ssum(['NM']) + ssum(['AP']) + ssum(['PD']) - cap);
      cx.sraCodes = actCodes;
      cx.sideKind = 'codes_minus';
      cx.cheques = cheques.length === allCheques.length ? [] : cheques.slice().sort();
      cx.minus = cap;
      cx.minusLabel = 'Κατά κεφαλήν ΠΙ (capitation) €';
      cx.labelA = 'XML activity export'; cx.labelB = 'SRA (ίδιες επιταγές)';
      cx.partsA = [P('Σύνολο export (όλες οι επιταγές)', x.total)];
      if (Math.abs(dropped) > CENT) cx.partsA.push(P('μείον πράξεις άλλων επιταγών', -dropped));
      cx.partsB = [P('SRA OS — εξωτερικά ιατρεία', ssum(['OS']), 'OS', cx.cheques),
                   P('SRA NM — νοσηλευτές/μαίες', ssum(['NM']), 'NM', cx.cheques),
                   P('SRA AP — επαγγελματίες υγείας', ssum(['AP']), 'AP', cx.cheques),
                   P('SRA PD — ημερήσιες γραμμές ΠΙ', ssum(['PD']), 'PD', cx.cheques)];
      if (Math.abs(cap) > CENT) cx.partsB.push(P('μείον κατά κεφαλήν ΠΙ (capitation)', -cap));
      const excluded = [];
      if (Math.abs(cap) > CENT) {
        excluded.push(['Κατά κεφαλήν ΠΙ μέσα στις γραμμές PD (capitation, δεν τιμολογείται ανά πράξη)', cap]);
      } else if (capOwnLine) {
        excluded.push(['Κατά κεφαλήν ΠΙ σε δική της γραμμή PD-CAP (capitation, εκτός των activity streams)',
                       ssum(['PD-CAP'])]);
      }
      for (const [label, codes] of [
        ['Δορυφορικός παροχέας (satellite cheque)', ['SAT']],
        ['Αναδρομική προσαρμογή μεθόδου αποζημίωσης (OS-ADJ)', ['OS-ADJ']],
        ['Σταθερές χρεώσεις ΠΙ: OOH/εμβολιασμοί (PD-FP)', ['PD-FP']],
        ['Ποιοτικά κριτήρια ΠΙ (PD-KPI)', ['PD-KPI', 'KPI']],
        ['Ποιοτικά κριτήρια MRI/CT', ['MRI', 'CT', 'MRI/CT']]]) {
        const v = ssum(codes);
        if (Math.abs(v) > CENT) excluded.push([label, v]);
      }
      const bucket = round2(sra.lines.filter((l) => l.bucket === 'Outpatient')
        .reduce((a, l) => a + l.amount, 0));
      const bridge = excluded.map(([lbl, v]) => `− ${lbl} ${formatEur(v)}.`).join(' ');
      cx.note = `Γέφυρα: σύνολο εξωνοσοκομειακών SRA ${formatEur(bucket)}. ${bridge}`
        + ` = τιμολογημένα ανά πράξη ${formatEur(cx.sraSide)} έναντι XML ${formatEur(src)}`
        + (cheques.length ? ` (επιταγές ${cheques.slice().sort().join(', ')})` : '')
        + `, υπόλοιπο ${formatEur(round2(src - (cx.sraSide || 0)))}. ` + cx.note;
    }
    if (x.dateFrom || x.dateTo) {
      cx.note += ` Παράθυρο export: ${x.dateFrom} — ${x.dateTo}· πράξεις που πλήρωσε η ίδια `
        + 'επιταγή αλλά με ημερομηνία εκτός παραθύρου δεν περιλαμβάνονται στο αρχείο '
        + '(the export is date-windowed).';
    }
    if (Math.abs(dropped) > CENT) {
      cx.note += ` Εκτός επιταγών: ${formatEur(dropped)} — απαιτήσεις του export που `
        + 'πλήρωσαν άλλες επιταγές, εκτός και από τις δύο πλευρές (activities paid by '
        + 'other cheques, excluded from BOTH sides).';
    }
    // claim-level join with the claims file: name what is in one file and
    // not the other, so the residual explains itself
    if (x.byClaim && bundle.claims && bundle.claims.outpatientByClaim
        && Object.keys(bundle.claims.outpatientByClaim).length) {
      const cl = bundle.claims.outpatientByClaim;
      const onlyXml = Object.entries(x.byClaim).filter(([k]) => !(k in cl));
      const onlyCl = Object.entries(cl).filter(([k]) => !(k in x.byClaim));
      const bothDiff = Object.entries(x.byClaim)
        .filter(([k, v]) => k in cl && Math.abs(cl[k] - v) > CENT)
        .map(([k, v]) => [k, round2(cl[k] - v)]);
      const fmtTop = (rows) => rows.slice()
        .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 3)
        .map(([k, v]) => `${k} ${formatEur(v)}`).join(', ');
      const bits = [];
      if (onlyXml.length) {
        bits.push(`μόνο στο XML: ${onlyXml.length} απαιτήσεις / `
          + `${formatEur(round2(onlyXml.reduce((a, [, v]) => a + v, 0)))} (π.χ. ${fmtTop(onlyXml)})`);
      }
      if (onlyCl.length) {
        bits.push(`μόνο στο claims: ${onlyCl.length} απαιτήσεις / `
          + `${formatEur(round2(onlyCl.reduce((a, [, v]) => a + v, 0)))} (π.χ. ${fmtTop(onlyCl)})`);
      }
      if (bothDiff.length) {
        bits.push(`διαφορετικό ποσό στις ίδιες απαιτήσεις: ${bothDiff.length} / `
          + `${formatEur(round2(bothDiff.reduce((a, [, v]) => a + v, 0)))} (π.χ. ${fmtTop(bothDiff)})`);
      }
      cx.note += bits.length
        ? ' Σύγκριση ανά ClaimId με το αρχείο claims — ' + bits.join(' · ') + '.'
        : ' Σύγκριση ανά ClaimId με το αρχείο claims: κάθε απαίτηση ταυτίζεται (every claim matches).';
    }
  }
  return checks;
}

/* ------------------------------------------------ cross-check mode matrix */

const STREAMS = ['Ενδονοσοκομειακή (Inpatient)', 'DRG fees', 'Z-catalogue',
  'ΤΑΕΠ (A&E)', 'Εξωνοσοκομειακή (Outpatient OS+NM+AP)',
  'Φάρμακα (Pharma drugs)', 'Αναλώσιμα (Consumables)',
  'Αμοιβή Φαρμακοποιού (Pharmacist fee)', 'Capitation'];

function buildMatrix(bundle) {
  const cols = {};
  const put = (col, stream, value) => {
    if (!cols[col]) cols[col] = {};
    cols[col][stream] = round2(value);
  };

  if (bundle.inpatient) {
    const ip = bundle.inpatient;
    put('Ενδ. summary', STREAMS[0], endoBestTotal(ip));
    put('Ενδ. summary', STREAMS[1], ip.regular + ip.specialized);
    put('Ενδ. summary', STREAMS[2], ip.zCatalogue);
  }
  if (bundle.claims) {
    const c = bundle.claims;
    put('Claims «all»', STREAMS[0], c.bySegment['Inpatient'] || 0);
    put('Claims «all»', STREAMS[3], c.bySegment['A&E'] || 0);
    put('Claims «all»', STREAMS[4], (c.bySegment['Outpatient Specialists'] || 0)
      + (c.bySegment['Nurses-Midwives'] || 0) + (c.bySegment['Allied Health'] || 0));
  }
  if (bundle.pharma) {
    put('Pharma claims', STREAMS[5], bundle.pharma.byType['Drugs'] || 0);
    if (bundle.pharma.byType['Consumables']) put('Pharma claims', STREAMS[6], bundle.pharma.byType['Consumables']);
  }
  if (bundle.phfee) put('Pharmacist fee', STREAMS[7], bundle.phfee.computed);
  if (bundle.capitation) put('Capitation report', STREAMS[8], bundle.capitation.total);
  if (bundle.gl) {
    const gl = bundle.gl;
    put('GL', STREAMS[0], gl.inpatient);
    put('GL', STREAMS[2], gl.zCatalogue);
    put('GL', STREAMS[3], gl.ae);
    put('GL', STREAMS[4], gl.outpatient);
    put('GL', STREAMS[5], gl.pharmaOther);
    put('GL', STREAMS[7], gl.pharmacistFee);
    if (gl.capitation) put('GL', STREAMS[8], gl.capitation);
  }
  if (bundle.isaud) {
    put('IS Auditor', STREAMS[0], bundle.isaud.inpatientTotal);
    put('IS Auditor', STREAMS[1], bundle.isaud.drgFees);
    put('IS Auditor', STREAMS[2], bundle.isaud.zCatalogue);
  }
  if (bundle.xmlActivity) put('XML activity', STREAMS[4], bundle.xmlActivity.total);

  const columns = Object.keys(cols);
  const rows = [];
  for (const stream of STREAMS) {
    const values = {};
    for (const col of columns) values[col] = cols[col][stream] != null ? cols[col][stream] : null;
    const present = Object.values(values).filter((v) => v != null);
    if (!present.length) continue;
    const range = present.length > 1 ? round2(Math.max(...present) - Math.min(...present)) : null;
    rows.push({ stream, values, range });
  }
  return { rows, columns };
}

/* --------------------------------------------------- By_Clinic_Split data */

function osAdjustmentsBySpecialty(bundle, sra) {
  /* The outpatient reimbursement-method adjustments, split by clinic.
   *
   * ΟΑΥ pays them doctor by doctor and names only the doctor's CODE
   * («...-OS-Aug26-D2012»); the speciality lives in the claims file, keyed by
   * the doctor's NAME.  The activity export carries both, so it is the bridge:
   * code → name → speciality → cost centre.  Without it — the export is
   * optional — nothing is guessed and the whole amount stays in one row.
   *
   * Returns [amount per speciality, what could not be traced]. */
  const lines = sra ? sra.lines.filter((l) => l.code === 'OS-ADJ') : [];
  if (!lines.length) return [{}, 0];
  const names = (bundle.xmlActivity && bundle.xmlActivity.byProfessional) || {};
  const specOf = {};
  if (bundle.claims) {
    for (const [, spec, doctor] of bundle.claims.byDoctor) {
      const name = String(doctor).trim();
      if (name && spec && spec !== '—' && spec !== 'nan' && !(name in specOf)) {
        specOf[name] = spec;
      }
    }
  }
  const bySpec = {};
  let left = 0;
  for (const l of lines) {
    const spec = l.doctor ? specOf[String(names[l.doctor] || '').trim()] : null;
    if (spec) bySpec[spec] = round2((bySpec[spec] || 0) + l.amount);
    else left = round2(left + l.amount);
  }
  return [bySpec, left];
}

function pdSplitRows(section, amount, cohorts, what) {
  /* One Personal-Doctors amount written as the two registers it is.
   *
   * Split only when the two halves are stated by a report AND add back to the
   * ΟΑΥ line to the cent; otherwise the line stays whole and un-split, so
   * nothing is ever apportioned to make a number appear. */
  const child = cohorts.child || 0;
  const adult = cohorts.adult || 0;
  if (!Object.keys(cohorts).length || round2(child + adult) !== round2(amount)) {
    section.rows.push({ label: `Προσωπικοί Ιατροί — ${what}`, amount });
    return;
  }
  if (child) section.rows.push({ label: `Προσωπικοί Ιατροί Παιδιών — ${what}`, amount: child });
  if (adult) {
    section.rows.push({ label: `Προσωπικοί Ιατροί Ενηλίκων — ${what} — ΔΠΦΥ (intercompany)`,
                        amount: adult });
  }
}

function pharmaParts(bundle, sra) {
  /* How the month's pharmacy money divides, read from ΟΑΥ's wording.
   *
   * The EOAF settlements and the Z-catalogue deductions are told apart by their
   * description.  Once the GL says how much was Β' φάσης («PHARMA NO
   * DISCOUNT»), ΟΑΥ's credit notes on drugs (CRN-Drugs, PHASE1 and PHASE2
   * alike) and its OTC corrections belong to the REST: «no discount» drugs
   * take no deductions, and ΟΑΥ's own ledger nets every one of them into the
   * other pharma centres — to the cent, Larnaca and Paphos Aug-2026. */
  const [eoaf, eoafCodes] = sraByText(sra, ['EOAF'], null, ['PH-EOAF']);
  const [zDed, zCodes] = sraByText(sra, ['DEDUCTIONS DRUGS Z'], ['EOAF']);
  const phaseB = bundle.gl ? (bundle.gl.pharmaPhaseB || 0) : 0;
  const ph = sra ? sraSum(sra, ['PH']) : 0;
  const phNet = round2(ph - (eoafCodes['PH'] || 0) - (zCodes['PH'] || 0));
  const splitB = !!(ph && phaseB && phaseB > 0 && phaseB <= phNet);
  const [crn, crnCodes] = splitB
    ? sraByText(onlyCode(sra, 'PH-ADJ'), ['CRN DRUGS', 'OTC CORR'], ['EOAF', 'DRUGS Z'])
    : [0, {}];
  return { eoaf, eoafCodes, zDed, zCodes, splitB, phaseB,
           rest: splitB ? round2(phNet - phaseB) : 0, crn, crnCodes };
}

function onlyCode(sra, code) {
  /* the SRA seen through one ΟΑΥ code — enough for sraByText */
  return sra ? { lines: sra.lines.filter((l) => l.code === code) } : null;
}

function drgOnlyClinics(rows, inpatient) {
  /* A clinic the daily/Z classification never mentions had neither: all of
   * its money is DRG.  Said only when the classification is known to be
   * complete — every clinic's daily and Z euros adding up, to the cent, to
   * the Ενδ. summary's own «Z-catalogue» figure, which ΟΑΥ states with the
   * daily treatments inside it.  Otherwise the clinic stays unclassified. */
  if (!rows.length || !inpatient || !rows.some((r) => r.fixedFee || r.zDrugs)) return rows;
  const classified = round2(rows.reduce((a, r) => a + (r.fixedFee || 0) + (r.zDrugs || 0), 0));
  if (classified !== round2(inpatient.zCatalogue || 0)) return rows;
  return rows.map((r) => ((r.fixedFee || r.zDrugs || r.drg) ? r
    : { clinic: r.clinic, fixedFee: 0, drg: r.total, zDrugs: 0, total: r.total }));
}

function pdRegisterOf(bundle, sra) {
  /* Doctor code → «child» / «adult», for the Personal Doctors only.
   *
   * The claims file names the register in the doctor's speciality («PD -
   * Child Pediatrics»), keyed by NAME; the activity export turns the SRA's
   * doctor CODE into that name.  Without the export, the SRA's own KPI lines
   * («PD-KPIs-08-2026-CHILD-D1737») say it — but only for a doctor paid on
   * one register; a doctor seen on both is left out, never guessed. */
  const out = {};
  const names = (bundle.xmlActivity && bundle.xmlActivity.byProfessional) || {};
  const regsByName = {};
  const kindOf = (up) => (up.includes('CHILD') ? 'child' : up.includes('ADULT') ? 'adult' : '');
  if (bundle.claims) {
    for (const [, spec, doctor] of bundle.claims.byDoctor) {
      const up = normLabel(String(spec));
      if (!up.startsWith('PD ')) continue;
      const kind = kindOf(up);
      if (kind) (regsByName[String(doctor).trim()] ||= new Set()).add(kind);
    }
  }
  for (const [code, name] of Object.entries(names)) {
    const regs = regsByName[String(name).trim()];
    if (regs && regs.size === 1) out[code] = [...regs][0];
  }
  const seen = {};
  for (const l of (sra ? sra.lines : [])) {
    const up = normLabel(l.description);
    if (!up.includes('KPI') || !l.doctor) continue;
    const kind = kindOf(up);
    if (kind) (seen[l.doctor] ||= new Set()).add(kind);
  }
  for (const [code, regs] of Object.entries(seen)) {
    if (!(code in out) && regs.size === 1) out[code] = [...regs][0];
  }
  return out;
}

function sraByText(sra, needles, skip, orCodes) {
  /* What ΟΑΥ paid on the lines whose DESCRIPTION says so.
   *
   * Some pharmacy money is told apart only by wording: the EOAF settlements
   * are the service's own stock and never revenue, and the Z-catalogue
   * deductions belong to the Z account rather than to drugs.
   *
   * Returns the total AND what each ΟΑΥ code contributed, so the code-based
   * rows can drop exactly what the wording took from them — nothing is counted
   * twice and nothing quietly disappears. */
  let total = 0;
  const byCode = {};
  for (const l of (sra ? sra.lines : [])) {
    const up = normLabel(l.description);
    let hit = needles.some((n) => up.includes(n))
      && !(skip || []).some((x) => up.includes(x));
    if (!hit && orCodes && orCodes.includes(l.code)) hit = true;
    if (hit) {
      total += l.amount;
      byCode[l.code] = round2((byCode[l.code] || 0) + l.amount);
    }
  }
  return [round2(total), byCode];
}

function streamRows(section, bundle, segment, amount, tag, wholeLabel) {
  /* One ΟΑΥ stream written out by speciality, the way the claims file reports
   * it.  The specialities tie to ΟΑΥ's own line: whatever they do not account
   * for stays as a named difference, never spread across them. */
  let total = amount;
  if (total == null && bundle.claims) total = bundle.claims.bySegment[segment] || 0;
  if (!total) return;
  const bySpec = {};
  for (const [seg, spec, , value] of (bundle.claims ? bundle.claims.byDoctor : [])) {
    if (seg === segment && spec && spec !== '—' && spec !== 'nan') {
      bySpec[spec] = round2((bySpec[spec] || 0) + value);
    }
  }
  if (!Object.keys(bySpec).length) {
    section.rows.push({ label: wholeLabel, amount: total });
    return;
  }
  for (const [spec, value] of Object.entries(bySpec).sort((a, b) => b[1] - a[1])) {
    section.rows.push({ label: `${spec} (${tag})`, amount: value });
  }
  /* tie THESE rows to ΟΑΥ's line — the section already carries other streams,
   * so the section subtotal is not the comparison */
  const gap = round2(total - Object.values(bySpec).reduce((a, v) => a + v, 0));
  if (Math.abs(gap) > 0.005) {
    section.rows.push({ label: `${wholeLabel} — διαφορά προς SRA (${tag} diff)`,
                        amount: gap });
  }
}

function cohortsOf(report) {
  return report && report.byCohort ? { ...report.byCohort } : {};
}

function pdClaimsCohorts(bundle) {
  /* The Personal-Doctors fees of the claims file, per register: ΟΑΥ names the
   * speciality «PD - Child Pediatrics» / «PD - Adult General Medicine». */
  const out = {};
  if (!bundle.claims) return out;
  for (const [seg, spec, , amount] of bundle.claims.byDoctor) {
    if (!normLabel(seg).includes('PERSONAL DOCTOR')) continue;
    const up = normLabel(spec);
    const kind = up.includes('CHILD') ? 'child' : up.includes('ADULT') ? 'adult' : '';
    if (kind) out[kind] = round2((out[kind] || 0) + amount);
  }
  return out;
}

function kpiCohorts(sra) {
  /* The quality-criteria lines ΟΑΥ pays per Personal Doctor: the register is
   * written on the line itself («PD-KPIs-08-2026-CHILD-D1737»). */
  const out = {};
  for (const l of (sra ? sra.lines : [])) {
    const up = normLabel(l.description);
    if (!up.includes('KPI')) continue;
    const kind = up.includes('CHILD') ? 'child' : up.includes('ADULT') ? 'adult' : '';
    if (kind) out[kind] = round2((out[kind] || 0) + l.amount);
  }
  return out;
}

function buildSplit(bundle) {
  const sra = bundle.sra;
  const sraAmount = (codes) => (sra ? sraSum(sra, codes) : null);
  const sections = [];
  const subtotal = (sec) => round2(sec.rows.reduce((a, r) => a + r.amount, 0));
  const tieRows = (sec, target, label) => {
    // never silently plugged: the reconciling row is visible and labelled
    if (target == null || !sec.rows.length) return;
    const gap = round2(target - subtotal(sec));
    if (Math.abs(gap) > 0.005) sec.rows.push({ label, amount: gap });
  };

  const ip = { title: 'Ενδονοσοκομειακή περίθαλψη (Inpatient)', bucket: 'Inpatient', rows: [] };
  /* the two files see the same clinics differently: the claims file groups by
   * speciality with one total per clinic, the Ενδ. workbook adds the
   * «Procedure Class Id» that tells daily treatments from Z-catalogue items —
   * but often only for the fixed-fee side.  Keep the fuller set of totals,
   * borrow the classification from the other. */
  const endoRows = (bundle.inpatient && bundle.inpatient.byClinic) || [];
  const claimsRows = (bundle.claims && bundle.claims.inpatientByClinic) || [];
  const clinicRows = drgOnlyClinics(mergeClinicRows(endoRows, claimsRows), bundle.inpatient);
  if (clinicRows.length) {
    for (const r of clinicRows) {
      ip.rows.push({ label: r.clinic, amount: r.total,
                     fixedFee: r.fixedFee || null, drg: r.drg || null,
                     zDrugs: r.zDrugs || null });
    }
  } else if (bundle.claims) {
    ip.rows.push({ label: 'Ενδονοσοκομειακή (inpatient claims)', amount: bundle.claims.bySegment['Inpatient'] || 0 });
  } else if (bundle.inpatient) {
    ip.rows.push({ label: 'Κανονικά (Regular)', amount: bundle.inpatient.regular });
    ip.rows.push({ label: 'Εξειδικευμένα (Specialized)', amount: bundle.inpatient.specialized });
    if (bundle.inpatient.gennes) ip.rows.push({ label: 'Γέννες (Births)', amount: bundle.inpatient.gennes });
    ip.rows.push({ label: 'Κατάλογος Z — φάρμακα/πράξεις (Z-drugs)',
                   amount: bundle.inpatient.zCatalogue,
                   zDrugs: bundle.inpatient.zCatalogue });
    for (const [label, amount] of Object.entries(bundle.inpatient.other || {})) {
      ip.rows.push({ label, amount });
    }
  } else if (sra) {
    const isAmt = sraAmount(['IS']);
    if (isAmt) ip.rows.push({ label: 'Ενδονοσοκομειακή (SRA IS)', amount: isAmt });
  }
  tieRows(ip, sraAmount(['IS']), 'Διαφορά προς SRA (reconciling diff to SRA)');
  if (bundle.hemo || (sra && sra.lines.some((l) => l.code === 'HEMO'))) {
    const hemoAmt = sra ? sraAmount(['HEMO']) : (bundle.hemo ? bundle.hemo.total : 0);
    // bucket depends on the patient — default Inpatient per ΟΑΥ's «ADJ-IS»
    // label; flip the blue Bucket cell on the SRA tab and SUMIFS re-tie
    if (hemoAmt) {
      ip.rows.push({ label: 'Αιμοκάθαρση (Hemodialysis — ημερήσια νοσηλεία)',
                     amount: hemoAmt, fixedFee: hemoAmt });
    }
  }
  const isAdj = sraAmount(['IS-ADJ']);
  if (isAdj) {
    ip.rows.push({ label: 'Ενδονοσοκομειακή — προσαρμογή παραπομπών ΤΑΕΠ (A&E-referral adjustment, GL 26xxx)',
                   amount: isAdj });
  }
  const petCt = sraAmount(['IS-PETCT']);
  if (petCt) {
    /* a day-case adjustment of the radiology unit: daily column, so it books
     * 412005 at the radiology centre like the unit's own day cases */
    ip.rows.push({ label: 'DIAGNOSTIC RADIOLOGY — προσαρμογή PET CT (PET CT adjustment, ημερήσια νοσηλεία)',
                   amount: petCt, fixedFee: petCt });
  }
  const isPrior = sraAmount(['IS-PRIOR']);
  if (isPrior) {
    ip.rows.push({ label: 'Τακτοποίηση προηγούμενων περιόδων — DRG (prior-period settlement, e.g. year-end DRG true-up)',
                   amount: isPrior });
  }
  sections.push(ip);

  const ae = { title: 'ΤΑΕΠ (A&E)', bucket: 'A&E', rows: [] };
  let aeAmt = sraAmount(['AE', 'A&E']);
  if (aeAmt == null && bundle.claims) aeAmt = bundle.claims.bySegment['A&E'] || 0;
  ae.rows.push({ label: 'Ατυχήματα & Επείγοντα (A&E)', amount: aeAmt || 0 });
  const aeAdj = sraAmount(['AE-ADJ']);
  if (aeAdj) ae.rows.push({ label: 'ΤΑΕΠ — προσαρμογές/παραπομπές (A&E adjustments/referrals)', amount: aeAdj });
  sections.push(ae);

  const out = { title: 'Εξωνοσοκομειακή περίθαλψη (Outpatient)', bucket: 'Outpatient', rows: [] };
  /* the per-doctor OS adjustments belong to the clinic that earned them, not
   * to one lump on ΕΞ.ΙΑΤΡΕΙΑ — whatever cannot be traced to a doctor stays
   * visible as its own row further down */
  const [adjBySpec, adjLeft] = osAdjustmentsBySpecialty(bundle, sra);
  const adjTotal = round2(Object.values(adjBySpec).reduce((a, v) => a + v, 0));
  if (bundle.claims && Object.keys(bundle.claims.osBySpecialty).length) {
    const merged = { ...bundle.claims.osBySpecialty };
    for (const [spec, amt] of Object.entries(adjBySpec)) {
      merged[spec] = round2((merged[spec] || 0) + amt);
    }
    for (const [spec, amt] of Object.entries(merged).sort((a, b) => b[1] - a[1])) {
      out.rows.push({ label: `Ειδικοί Ιατροί — ${spec} (OS)`, amount: amt });
    }
    let osTarget = sraAmount(['OS']);
    if (osTarget != null && adjTotal) osTarget = round2(osTarget + adjTotal);
    tieRows(out, osTarget, 'Ειδικοί Ιατροί — διαφορά προς SRA (OS diff)');
  } else {
    let osAmt = sraAmount(['OS']);
    if (osAmt == null && bundle.claims) osAmt = bundle.claims.bySegment['Outpatient Specialists'] || 0;
    if (osAmt) out.rows.push({ label: 'Ειδικοί Ιατροί (Outpatient Specialists)', amount: osAmt });
  }
  /* the nurses, midwives and allied professionals each have a unit of their
   * own — κατ' οίκον νοσηλεία, κοινοτική μαιευτική, φυσιοθεραπευτήριο,
   * διαιτολογικό — so the claims file's speciality decides where the money
   * goes instead of all of it landing on ΕΞ.ΙΑΤΡΕΙΑ */
  streamRows(out, bundle, 'Nurses-Midwives', sraAmount(['NM']), 'NM',
             'Νοσηλευτές/Μαίες (Nurses-Midwives)');
  streamRows(out, bundle, 'Allied Health', sraAmount(['AP']), 'AP',
             'Άλλοι Επαγγελματίες Υγείας (Allied Health)');
  /* «PD - HCP Services» is up to three things in one line.  Peel them off in
   * order: the capitation, which ALWAYS equals the capitation report; then any
   * fixed-fee element (σταθερές χρεώσεις — OOH, εμβολιασμοί); and only what is
   * left is outpatient.  Nothing is invented — the three add back to the SRA
   * line, so the bucket and the cheque are untouched. */
  let pdRest = sraAmount(['PD']);
  let pdCap = sraAmount(['PD-CAP']);
  const pdFp = sraAmount(['PD-FP']);
  const capReport = bundle.capitation ? bundle.capitation.total : 0;
  if (pdCap == null) {                    // cross-check mode: no SRA to read
    pdCap = capReport || null;
  } else if (!pdCap && pdRest && capReport) {
    /* ΟΑΥ usually pays the capitation INSIDE the daily PD lines rather than on
     * a PD-CAP line of its own; the capitation report is then the only place
     * it is stated apart */
    pdCap = capReport;
    pdRest = round2(pdRest - capReport);
  }
  /* ΟΑΥ pays the Personal Doctors of the children and of the adults on the
   * same lines, but in a hospital only the CHILDREN's half is the hospital's
   * own revenue: the adults' Personal Doctors belong to ΔΠΦΥ and their money
   * is settled between companies.  Each half is read from a report that states
   * it — the capitation report's age bands, the claims file's «PD - Child /
   * Adult» speciality, the SRA's own CHILD/ADULT KPI lines — never
   * apportioned. */
  if (pdCap) pdSplitRows(out, pdCap, cohortsOf(bundle.capitation), 'κατά κεφαλήν (capitation)');
  if (pdFp) out.rows.push({ label: 'Προσωπικοί Ιατροί — σταθερές χρεώσεις (PD fixed price: OOH, εμβολιασμοί)', amount: pdFp });
  if (pdRest) pdSplitRows(out, pdRest, pdClaimsCohorts(bundle), 'εξωνοσοκομειακές χρεώσεις (outpatient fees)');
  let kpi = sraAmount(['KPI', 'PD-KPI', 'MRI', 'CT', 'MRI/CT']);
  if (kpi == null && bundle.quality) kpi = bundle.quality.total;
  if (kpi) {
    const pdKpi = kpiCohorts(sra);
    const rest = round2(kpi - Object.values(pdKpi).reduce((a, v) => a + v, 0));
    if (round2(kpi - rest)) pdSplitRows(out, round2(kpi - rest), pdKpi, 'ποιοτικά κριτήρια (PD KPIs)');
    if (rest) out.rows.push({ label: 'Ποιοτικά Κριτήρια / MRI-CT (Quality criteria)', amount: rest });
  }
  const osAdj = Object.keys(adjBySpec).length ? adjLeft : sraAmount(['OS-ADJ']);
  if (osAdj) out.rows.push({ label: 'Εξωνοσοκομειακή — προσαρμογές μεθόδου αποζημίωσης (OS reimb-method adjustments)', amount: osAdj });
  const sat = sraAmount(['SAT']);
  if (sat) out.rows.push({ label: 'Επιταγές δορυφορικών παροχέων (satellite suppliers, π.χ. κέντρα υγείας)', amount: sat });
  if (sra) {
    /* an adjustment ΟΑΥ addresses to a Personal Doctor by code («BMIKPI3
     * D1705») belongs to that doctor's register, like the doctor's fees */
    const register = pdRegisterOf(bundle, sra);
    for (const l of sra.lines.filter((x) => x.channel === 'Unmapped')) {
      const reg = l.doctor ? register[l.doctor] : null;
      const label = reg === 'child'
        ? `Προσωπικοί Ιατροί Παιδιών — προσαρμογή (adjustment): ${l.description}`
        : reg === 'adult'
          ? `Προσωπικοί Ιατροί Ενηλίκων — προσαρμογή (adjustment): ${l.description} — ΔΠΦΥ (intercompany)`
          : `Προσαρμογή (adjustment): ${l.description}`;
      out.rows.push({ label, amount: l.amount });
    }
  }
  sections.push(out);

  const ph = { title: 'Φάρμακα (Pharma)', bucket: 'Pharma', rows: [] };
  /* ΟΑΥ routes three kinds of pharmacy money differently, and says which is
   * which in the line's own description, not in its code */
  const pp = pharmaParts(bundle, sra);
  const { eoaf, eoafCodes, zDed, zCodes, splitB, crnCodes } = pp;
  const routed = (code) => round2((eoafCodes[code] || 0) + (zCodes[code] || 0)
    + (crnCodes[code] || 0));
  let phClaims = sraAmount(['PH']);
  if (phClaims) {
    phClaims = round2(phClaims - routed('PH'));
    /* only the Β' φάσης drugs are 412006 revenue.  The GL extract is the one
     * place that says how much of the month was Β' φάσης — its own «PHARMA NO
     * DISCOUNT» cost centre — so without it nothing is split. */
    if (splitB) {
      ph.rows.push({ label: "Φάρμακα Β' φάσης — PHARMA NO DISCOUNT (phase-B drugs)",
                     amount: pp.phaseB });
      if (pp.rest) {
        ph.rows.push({ label: "Φάρμακα εκτός Β' φάσης — εξωνοσοκομειακά (non-phase-B drugs)",
                       amount: pp.rest });
      }
      if (pp.crn) {
        ph.rows.push({ label: "Φάρμακα εκτός Β' φάσης — πιστωτικά CRN-Drugs/OTC (non-phase-B credit notes)",
                       amount: pp.crn });
      }
    } else {
      ph.rows.push({ label: 'Φάρμακα & Αναλώσιμα — PH (pharmacy claims)', amount: phClaims });
    }
  }
  let drugs = sraAmount(['PHD']);
  if (drugs == null && bundle.pharma) drugs = bundle.pharma.byType['Drugs'] || 0;
  else if (drugs) drugs = round2(drugs - routed('PHD'));
  if (drugs) ph.rows.push({ label: 'Φάρμακα (Drugs)', amount: drugs });
  let cons = sraAmount(['PHC']);
  if (cons == null && bundle.pharma) cons = bundle.pharma.byType['Consumables'] || 0;
  if (cons && !(phClaims && sra)) ph.rows.push({ label: 'Αναλώσιμα (Consumables)', amount: cons });
  let fee = sraAmount(['PHF']);
  if (fee == null && bundle.phfee) fee = bundle.phfee.computed;
  if (fee) {
    /* the pharmacist's fee is paid inside the PH lines, with the rest of the
     * month's drugs — its corrections go where the fee went */
    ph.rows.push({ label: phClaims && splitB
      ? "Φάρμακα εκτός Β' φάσης — Αμοιβή Φαρμακοποιού, διορθώσεις CRN-Packages (fee corrections)"
      : phClaims
        ? 'Αμοιβή Φαρμακοποιού — διορθώσεις CRN-Packages (fee corrections)'
        : 'Αμοιβή Φαρμακοποιού (Pharmacist fee)', amount: fee });
  }
  const phAdj = round2((sraAmount(['PH-ADJ']) || 0) - routed('PH-ADJ'));
  if (phAdj) ph.rows.push({ label: 'Φάρμακα — προσαρμογές/πιστωτικά (pharmacy adjustments/CRN)', amount: phAdj });
  if (zDed) {
    ph.rows.push({ label: 'Φάρμακα — αποκοπές Ζ-καταλόγου (Deductions-Drugs-Z-Catalogue)',
                   amount: zDed });
  }
  if (eoaf) {
    ph.rows.push({ label: 'Φάρμακα ΟΑΥ — τακτοποιήσεις EOAF (Drugs/HIO)', amount: eoaf });
  }
  const phPrior = sraAmount(['PH-PRIOR']);
  if (phPrior) {
    ph.rows.push({ label: 'Τακτοποίηση προηγούμενων περιόδων — φάρμακα (prior-period settlement, e.g. innovative antibiotics)',
                   amount: phPrior });
  }
  sections.push(ph);

  for (const s of sections) s.subtotal = subtotal(s);
  return sections;
}

/* -------------------------------------------------------------- run */

function claimsForSra(claims, sra) {
  /* The claims of the cheque(s) this run is reconciling.
   *
   * ΟΑΥ's «all» export sometimes carries an earlier cheque's claims as well.
   * Reading the whole file then inflates every clinic and speciality row and
   * the excess comes back as one enormous reconciling difference — so the
   * rows are built from the cheques the remittance advice actually paid. */
  if (!claims || !sra || !claims.byCheque || !Object.keys(claims.byCheque).length) {
    return claims;
  }
  const wanted = new Set(sra.parts && sra.parts.length
    ? sra.parts.map(([c]) => c) : [sra.chequeNo]);
  const picked = Object.entries(claims.byCheque)
    .filter(([k]) => wanted.has(k)).map(([, v]) => v);
  if (!picked.length || picked.length === Object.keys(claims.byCheque).length) {
    return claims;                      // nothing to leave out
  }
  return picked.reduce((a, b) => mergeClaims(a, b));
}

function runReconciliation(bundle, crosscheckMode) {
  bundle.claims = claimsForSra(bundle.claims, bundle.sra);
  resolveEndoDetail(bundle);
  const result = { bundle, crosscheckMode: !!crosscheckMode, buckets: {}, crosschecks: [],
                   split: [], matrix: [], matrixColumns: [] };
  if (!crosscheckMode && bundle.sra) {
    for (const b of BUCKETS) {
      result.buckets[b] = round2(bundle.sra.lines.filter((l) => l.bucket === b)
        .reduce((a, l) => a + l.amount, 0));
    }
    result.crosschecks = buildCrosschecks(bundle);
    result.chequeTotal = bundle.sra.statedTotal;
  } else {
    const { rows, columns } = buildMatrix(bundle);
    result.matrix = rows;
    result.matrixColumns = columns;
    result.crosschecks = buildCrosschecks(bundle);
    result.chequeTotal = null;
  }
  result.split = buildSplit(bundle);
  result.openVariances = result.crosschecks.filter((c) => c.diff != null
    && Math.abs(c.diff) > CENT && c.flag !== 'ok');
  // documented parsing residual (SRA lines − stated): zero-checks may read
  // exactly this value; it stays visible as a red Source_crosscheck row
  result.sraResidual = bundle.sra
    ? round2(bundle.sra.linesTotal - bundle.sra.statedTotal) : 0;
  return result;
}
