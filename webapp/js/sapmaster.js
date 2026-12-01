/* OKYπY's own SAP master data — JS port of recon/sapmaster.py.
 *
 * ΟΑΥ pays a hospital and names its clinics in English («RENAL DISEASES»);
 * SAP posts to a Greek cost centre inside one company code
 * («1064003402 ΝΕΦΡΟΛΟΓΙΚΗ-ΘΑΛΑΜΟΣ»), and each revenue stream has its own HIO
 * account.  Nothing here invents a code: a line that cannot be matched
 * uniquely comes out blank and is listed for a human. */
'use strict';

/* ΟΑΥ's F-code -> the SAP company code that posts it, off the master's own
 * «Company Codes» sheet — kept visible rather than name-matched at run time */
const COMPANY_CODES = {
  F1054: '1020',   // ΓΕΝΙΚΟ ΝΟΣΟΚΟΜΕΙΟ ΛΕΥΚΩΣΙΑΣ -> ΓΝ Λευκωσίας
  F1050: '1021',   // ΜΑΚΑΡΕΙΟ                     -> ΝΑΜΙΙΙ
  F1047: '1030',   // ΓΝ ΛΕΜΕΣΟΥ                   -> ΓΝ Λεμεσού
  F1025: '1031',   // ΓΝ ΠΑΦΟΥ                     -> ΓΝ Πάφου
  F1055: '1032',   // ΝΟΣΟΚΟΜΕΙΟ ΚΥΠΕΡΟΥΝΤΑΣ       -> Ν Τροόδους
  F1026: '1033',   // ΝΟΣΟΚΟΜΕΙΟ ΠΟΛΗΣ ΧΡΥΣΟΧΟΥΣ   -> Ν Πόλης Χρυσοχούς
  F1048: '1040',   // ΓΝ ΛΑΡΝΑΚΑΣ                  -> ΓΝ Λάρνακας
  F1049: '1041',   // ΓΝ ΑΜΜΟΧΩΣΤΟΥ               -> ΓΝ Αμμοχώστου
};
const MENTAL_HEALTH_COMPANY = '1003';        // ΔΥΨΥ — every mental-health unit

/* the HIO revenue accounts, by what the line actually is — each checked
 * against the uploaded chart of accounts before it is written */
const REVENUE_ACCOUNTS = {
  inpatient_drg: '412001',      // HIO In-Patient Fees
  inpatient_daily: '412005',    // HIO Day Care Fees
  inpatient_z: '412007',        // HIO Catalogue Z Items
  ae: '412003',                 // HIO TAEP Fees
  outpatient: '412002',         // HIO Out-Patient Fees
  capitation: '412000',         // HIO - Capitation Fees
  quality: '412008',            // HIO Quality Criteria
  oncall: '412009',             // HIO On-call clinics
  vaccines: '412010',           // HIO Vaccines
  pharma: '412006',
  /* NOT one of our revenue accounts: the adults' Personal Doctors belong to
   * ΔΠΦΥ, so a hospital books their money against the intercompany account */
  intercompany: '122112',
  /* also not revenue: the EOAF settlements are ΟΑΥ's own stock moving through
   * us, and they clear against the drugs liability */
  drugs_hio: '216102',             // HIO Drugs Phase B
};

/* ΟΑΥ's English speciality -> the stem SAP uses in the cost-centre name.
 * Only unambiguous pairs; anything else stays unmatched on purpose. */
const SPECIALTY_GREEK = {
  CARDIOLOGY: 'ΚΑΡΔΙΟΛΟΓΙΚ',
  'GENERAL SURGERY': 'ΧΕΙΡΟΥΡΓΙΚΗ',
  GASTROENTEROLOGY: 'ΓΑΣΤΡΕΝΤΕΡΟΛΟΓΙΚ',
  HAEMATOLOGY: 'ΑΙΜΑΤΟΛΟΓΙΚ',
  HEMATOLOGY: 'ΑΙΜΑΤΟΛΟΓΙΚ',
  'RENAL DISEASES': 'ΝΕΦΡΟΛΟΓΙΚ',
  NEPHROLOGY: 'ΝΕΦΡΟΛΟΓΙΚ',
  'DERMATO-VENEREOLOGY': 'ΔΕΡΜΑΤΟΛΟΓΙΚ',
  DERMATOLOGY: 'ΔΕΡΜΑΤΟΛΟΓΙΚ',
  NEUROLOGY: 'ΝΕΥΡΟΛΟΓΙΚ',
  'NEUROLOGICAL SURGERY': 'ΝΕΥΡΟΧΕΙΡΟΥΡΓΙΚ',
  'OBSTETRICS - GYNAECOLOGY': 'ΓΥΝΑΙΚΟΛΟΓΙΚ',
  'OBSTETRICS-GYNAECOLOGY': 'ΓΥΝΑΙΚΟΛΟΓΙΚ',
  GYNAECOLOGY: 'ΓΥΝΑΙΚΟΛΟΓΙΚ',
  PAEDIATRICS: 'ΠΑΙΔΙΑΤΡΙΚ',
  PEDIATRICS: 'ΠΑΙΔΙΑΤΡΙΚ',
  OPHTHALMOLOGY: 'ΟΦΘΑΛΜΟΛΟΓΙΚ',
  'INTERNAL MEDICINE': 'ΠΑΘΟΛΟΓΙΚ',
  /* Paphos abbreviates the orthopaedic centres to «ΟΡΘ.», the rest spell
   * «ΟΡΘΟΠΑΙΔΙΚΗ» — the short stem matches both */
  ORTHOPAEDICS: 'ΟΡΘ',
  ORTHOPEDICS: 'ΟΡΘ',
  ANAESTHESIOLOGY: 'ΑΝΑΙΣΘΗΣΙΟΛΟΓΙΚ',
  ANESTHESIOLOGY: 'ΑΝΑΙΣΘΗΣΙΟΛΟΓΙΚ',
  'MEDICAL ONCOLOGY': 'ΟΓΚΟΛΟΓΙΚ',
  ONCOLOGY: 'ΟΓΚΟΛΟΓΙΚ',
  UROLOGY: 'ΟΥΡΟΛΟΓΙΚ',
  'RESPIRATORY MEDICINE': 'ΠΝΕΥΜΟΝΟΛΟΓΙΚ',
  RHEUMATOLOGY: 'ΡΕΥΜΑΤΟΛΟΓΙΚ',
  OTORHINOLARYNGOLOGY: 'ΩΡΛ',
  'PLASTIC SURGERY': 'ΠΛΑΣΤΙΚΗ',
  'VASCULAR SURGERY': 'ΑΓΓΕΙΟΧΕΙΡΟΥΡΓΙΚ',
  // Nicosia's specialist units (ΟΑΥ: «THORACIC SURGERY / CARDIO SURGERY»,
  // «ORAL AND MAXILLO-FACIAL SURGERY»); a hospital without the unit simply has
  // no such centre and the line stays blank
  'THORACIC SURGERY': 'ΚΑΡΔΙΟΘΩΡΑΚΟΧΕΙ',
  'CARDIO SURGERY': 'ΚΑΡΔΙΟΘΩΡΑΚΟΧΕΙ',
  'MAXILLO-FACIAL SURGERY': 'ΓΝΑΘΟΠΡΟΣΩΠΟΧΕΙΡ',
  'MAXILLOFACIAL SURGERY': 'ΓΝΑΘΟΠΡΟΣΩΠΟΧΕΙΡ',
  'NUCLEAR MEDICINE': 'ΠΥΡΗΝΙΚΗ',
  'INTENSIVE CARE': 'ΜΕΘ',
  /* Limassol types its radiology centres with a LATIN AKT, everyone else
   * with the Greek ΑΚΤ — and Kyperounta mixes the two */
  'DIAGNOSTIC RADIOLOGY': ['ΑΚΤ', 'AKT'],
  PHYSIOTHERAPY: 'ΦΥΣΙΟΘΕΡΑΠΕΥΤΗΡΙΟ',
  /* the nurses, midwives and allied professionals ΟΑΥ pays by speciality —
   * each has a unit of its own, so none of them is «outpatient generally».
   * A list is tried in order: Paphos calls its midwifery «ΚΟΙΝ ΜΑΙΕΥΤΙΚΗ»,
   * every other hospital «ΚΟΙΝΟΤΙΚΗ ΜΑΙΕΥΤΙΚΗ». */
  PHYSIOTHERAPIST: 'ΦΥΣΙΟΘΕΡΑΠΕΥΤΗΡΙΟ',
  'CLINICAL DIETITIAN': 'ΔΙΑΙΤΟΛΟΓΙΚΟ-ΕΙ',
  'GENERAL NURSE': "ΚΑΤ'ΟΙΚΟΝ ΝΟΣΗΛΕΙΑ",
  MIDWIFE: ['ΚΟΙΝ ΜΑΙΕΥΤΙΚΗ', 'ΚΟΙΝΟΤΙΚΗ ΜΑΙΕΥΤΙΚΗ'],
  /* the quality criteria ΟΑΥ pays for scans are the radiology department's,
   * not the outpatient clinics' */
  'MRI CT': ['ΑΚΤ', 'AKT'],
  /* whole-stream lines, which are not a clinical speciality at all */
  'A&E': 'ΤΑΕΠ',
  'ACCIDENT & EMERGENCY': 'ΤΑΕΠ',
  'ΤΑΕΠ': 'ΤΑΕΠ',
  PHARMA: 'ΦΑΡΜΑΚΕΙΟ',
  'ΦΑΡΜΑΚΑ': 'ΦΑΡΜΑΚΕΙΟ',
  HEMODIALYSIS: 'ΝΕΦ-ΑΙΜΟΚΑΘΑΡΣΗ',
  'ΑΙΜΟΚΑΘΑΡΣΗ': 'ΝΕΦ-ΑΙΜΟΚΑΘΑΡΣΗ',
  /* ΟΑΥ pays these two as one number with no speciality of their own —
   * they post to the outpatient clinics generally */
  'NURSES MIDWIVES': 'ΕΞ.ΙΑΤΡΕΙΑ-ΓΕΝΙΚΑ',
  'ΝΟΣΗΛΕΥΤΕΣ': 'ΕΞ.ΙΑΤΡΕΙΑ-ΓΕΝΙΚΑ',
  'ALLIED HEALTH': 'ΕΞ.ΙΑΤΡΕΙΑ-ΓΕΝΙΚΑ',
  'ΑΛΛΟΙ ΕΠΑΓΓΕΛΜΑΤΙΕΣ': 'ΕΞ.ΙΑΤΡΕΙΑ-ΓΕΝΙΚΑ',
  'INFECTIOUS DISEASES': 'ΤΜΗΜΑ ΛΟΙΜΩΞΕΩΝ',
  'ΛΟΙΜΩΞΕΩΝ': 'ΤΜΗΜΑ ΛΟΙΜΩΞΕΩΝ',
  /* the outpatient bucket's own leftovers — quality criteria, reimbursement
   * adjustments, satellite-supplier cheques, the OS reconciling difference:
   * none is a clinical speciality, all are outpatient */
  OUTPATIENT: 'ΕΞ.ΙΑΤΡΕΙΑ-ΓΕΝΙΚΑ',
  'PERSONAL DOCTORS': 'ΠΙ ΕΝΗΛΙΚΩΝ',
  'ΠΡΟΣΩΠΙΚΟΙ ΙΑΤΡΟΙ': 'ΠΙ ΕΝΗΛΙΚΩΝ',
  /* the children's Personal Doctors keep no centre of their own — all three
   * of their streams book to the paediatric OUTPATIENT clinic, whatever the
   * revenue account (longest key wins, so this is read before the plain
   * «Προσωπικοί Ιατροί» above) */
  'ΠΡΟΣΩΠΙΚΟΙ ΙΑΤΡΟΙ ΠΑΙΔΙΩΝ': 'ΠΑΙΔΙΑΤΡΙΚΗ-ΕΙ',
  /* ΟΑΥ bills the hyperbaric chamber's day care under the bare speciality
   * «DOCTOR»; hospitals without such a unit simply have no such centre and the
   * line stays blank, as any unmatched line does */
  DOCTOR: 'ΥΠΕΡΒΑΡΙΚΟΣ ΘΑΛΑΜΟΣ',
};

/* A speciality whose DAY treatments live in a unit of their own: renal day
 * care is dialysis, and it books to the ΑΙΜΟΚΑΘΑΡΣΗ centre rather than to the
 * nephrology outpatient clinic the ΗΦ→ΕΙ fallback would otherwise pick. */
const VARIANT_STEM = { 'ΝΕΦΡΟΛΟΓΙΚ|daycare': 'ΝΕΦ-ΑΙΜΟΚΑΘΑΡΣΗ' };

/* Where a stream looks for its centre, in order.  Day treatments prefer the
 * ημερήσια φροντίδα centre but fall back to the ΕΙ clinic, not to nothing:
 * several hospitals run their day cases out of the outpatient clinic and keep
 * no ΗΦ centre at all (Famagusta nephrology, for one). */
const VARIANT_CHAIN = {
  ward: ['ward', 'general'],
  daycare: ['daycare', 'clinic', 'general'],
  clinic: ['clinic', 'general'],
  general: ['general'],
};

/* which flavour of a clinic's cost centre a stream posts to */
const CENTRE_VARIANTS = {
  ward: ['ΘΑΛ'],               // ΘΑΛΑΜΟΣ / ΘΑΛ Α / Θαλ. Α — inpatient
  daycare: ['ΗΦ', 'Η.Φ.'],     // ημερήσια φροντίδα — daily treatments
  clinic: ['ΕΙ'],              // εξωτερικά ιατρεία — outpatient specialists
  general: ['ΓΕΝΙΚΑ', 'ΓΕΝ'],
};

function sapFold(s) {
  return normLabel(String(s)).replace(/\./g, '').replace(/\s/g, '');
}

/* the dictionary keyed the way a label actually normalises: normLabel turns
 * «DERMATO-VENEREOLOGY» into «DERMATO VENEREOLOGY», so a hyphenated key would
 * otherwise never match the speciality it was written for */
const SPEC_NORM = Object.fromEntries(
  Object.entries(SPECIALTY_GREEK).map(([k, v]) => [normLabel(k), v]));

/* longest name first, so «OBSTETRICS GYNAECOLOGY» is not read as
 * «GYNAECOLOGY» and the answer does not depend on dictionary order */
const SPEC_ORDER = Object.keys(SPEC_NORM).sort((a, b) => b.length - a.length);

function sapStemsFor(specialty) {
  /* The whole label is searched, not a slice of it: ΟΑΥ writes clinics both
   * bare («DERMATO-VENEREOLOGY») and inside a sentence («Ειδικοί Ιατροί —
   * OPHTHALMOLOGY (OS)»), and any attempt to cut the speciality out first
   * mangles the hyphenated ones.  A speciality may name more than one
   * candidate centre, tried in order. */
  const up = normLabel(specialty);
  let found = SPEC_NORM[up];
  if (found === undefined) {
    for (const name of SPEC_ORDER) {
      if (up.includes(name)) { found = SPEC_NORM[name]; break; }
    }
  }
  if (found === undefined) return [];
  return (Array.isArray(found) ? found : [found]).map(sapFold);
}

function sapTail(name, stem) {
  /* What follows the speciality's own stem in the centre's name.  The flavour
   * must be read from THERE, not from the whole name: «ΟΦΘΑΛ» contains «ΘΑΛ»
   * and «ΧΕΙΡΟΥΡΓΙΚΗ» contains «ΕΙ», so testing the whole name makes every
   * ophthalmology centre look like a ward and every surgery centre like an
   * outpatient clinic — and the match is then thrown out as ambiguous. */
  const folded = sapFold(name);
  const i = folded.indexOf(stem);
  return i >= 0 ? folded.slice(i + stem.length) : folded;
}

function hasVariant(name, marks) {
  const folded = sapFold(name);
  return marks.some((m) => folded.includes(sapFold(m)));
}

function companyFor(hospitalCode) {
  if (!hospitalCode) return '';
  return COMPANY_CODES[hospitalCode] || MENTAL_HEALTH_COMPANY;
}

function sapAccount(master, key) {
  /* the HIO revenue account for a kind of line, checked against the uploaded
   * chart of accounts — an account the chart does not carry is NOT written */
  const code = REVENUE_ACCOUNTS[key] || '';
  if (code && master && master.accounts[code]) return [code, master.accounts[code]];
  return ['', ''];
}

function findSapCentre(master, company, specialty, variant = 'general') {
  /* ΟΑΥ's English speciality + the stream's flavour -> one cost centre of this
   * company, or null.  Never a guess: the stem must match and, once the
   * flavour is applied, exactly one centre must remain. */
  const stems = sapStemsFor(specialty);
  if (!master || !stems.length || !company) return null;
  if (stems.length > 1) {
    /* the same speciality is named differently from hospital to hospital —
     * take the first spelling that resolves */
    for (const one of stems) {
      const hit = centreForStem(master, company, one, variant);
      if (hit) return hit;
    }
    return null;
  }
  const stem = stems[0];
  const swap = VARIANT_STEM[`${stem}|${variant}`];
  if (swap) {
    const special = findSapCentre(master, company, swap, 'general');
    if (special) return special;
  }
  return centreForStem(master, company, stem, variant);
}

function centreForStem(master, company, stem, variant) {
  /* the stem must START the centre's name: «ΝΕΥΡΟΧΕΙΡΟΥΡΓΙΚΗ» contains
   * «ΧΕΙΡΟΥΡΓΙΚΗ» but is not general surgery */
  const hits = master.costCentres.filter((c) => c.company === company
                                                && sapFold(c.name).startsWith(stem));
  if (!hits.length) return null;
  /* a centre NAMED exactly as the stem is that stream's own centre —
   * «ΤΑΕΠ» is not «ΚΩΔΙΚΟΠΟΙΗΣΗ ΤΑΕΠ» */
  const exact = hits.filter((c) => sapFold(c.name) === stem);
  if (exact.length === 1) return exact[0];
  for (const key of (VARIANT_CHAIN[variant] || [variant, 'general'])) {
    const marks = CENTRE_VARIANTS[key] || [];
    const picked = hits.filter((c) => hasVariant(sapTail(c.name, stem), marks));
    if (picked.length === 1) return picked[0];
    if (picked.length > 1) {
      /* a clinic split across «ΘΑΛ Α» and «ΘΑΛ Β» books to Α — and the master
       * types that Α in both alphabets (Nicosia's orthopaedics wards are
       * «ΘΑΛ A»/«ΘΑΛ B», in Latin) */
      const alpha = picked.filter((c) => {
        const t = sapTail(c.name, stem);
        return t.endsWith('Α') || t.endsWith('A');
      });
      if (alpha.length === 1) return alpha[0];
      return null;                        // still ambiguous — a human decides
    }
  }
  return hits.length === 1 ? hits[0] : null;
}

function whyNoSapCentre(master, company, specialty) {
  /* Why a line could not be coded — so the alert is a diagnosis rather than a
   * list to stare at. */
  if (!company) return 'χωρίς εταιρεία (no company code)';
  const stems = sapStemsFor(specialty);
  if (!stems.length) return 'άγνωστη ειδικότητα (speciality not in the dictionary)';
  const hits = master.costCentres.filter((c) => c.company === company
    && stems.some((one) => sapFold(c.name).startsWith(one)));
  if (!hits.length) return 'κανένα κέντρο με αυτό το όνομα (no such centre in SAP)';
  return `ασαφές — υποψήφια: ${hits.slice(0, 4).map((c) => c.name).join(', ')} (ambiguous)`;
}

const MASTER_SHEETS = ['COMPANY CODES', 'COST CENTERS', 'COST CENTRES',
                       'CHART OF ACCOUNTS'];

function looksLikeSapMaster(names) {
  const seen = names.map((n) => normLabel(String(n)));
  const hits = MASTER_SHEETS.filter((want) => seen.some((s) => s.includes(want)));
  return hits.length >= 2;
}

function embeddedSapMaster() {
  /* The SAP master the tool carries — the export finance last handed over,
   * baked in by tools/embed_sap_master.py.  Used whenever a month's batch does
   * not bring a newer one, so the journal is coded even when nobody remembered
   * to attach the chart of accounts. */
  const out = { companies: {}, costCentres: [], accounts: {},
                source: SAP_EMBEDDED_SOURCE, stamp: SAP_EMBEDDED_STAMP,
                embedded: true };
  for (const line of SAP_EMBEDDED_COMPANIES.split('\n')) {
    const i = line.indexOf('|');
    if (i > 0) out.companies[line.slice(0, i)] = line.slice(i + 1);
  }
  for (const line of SAP_EMBEDDED_CENTRES.split('\n')) {
    const parts = line.split('|');
    if (parts.length === 3 && parts[0] && parts[1]) {
      out.costCentres.push({ company: parts[0], code: parts[1], name: parts[2] });
    }
  }
  for (const line of SAP_EMBEDDED_ACCOUNTS.split('\n')) {
    const i = line.indexOf('|');
    if (i > 0) out.accounts[line.slice(0, i)] = line.slice(i + 1);
  }
  return out;
}

function masterOrEmbedded(uploaded) {
  /* an uploaded master always wins; the built-in one is the fallback */
  return uploaded || embeddedSapMaster();
}

function extractSapMaster(bytes) {
  /* the export as it comes out of SAP: one sheet of company codes, one of cost
   * centres, one chart of accounts.  Sheets are found by their headers, so a
   * renamed tab still works. */
  const out = { companies: {}, costCentres: [], accounts: {},
                source: 'upload', stamp: '', embedded: false };
  for (const { rows } of loadSheets(bytes)) {
    if (!rows.length) continue;
    let headerRow = null;
    let cols = [];
    for (let i = 0; i < Math.min(6, rows.length); i++) {
      const c = rows[i].map((v) => (v != null && cellText(v) !== 'nan'
        ? normLabel(cellText(v)) : ''));
      const joined = c.join(' | ');
      if (['COMP CODE', 'COMPANY CODE', 'G L ACCOUNT', 'GL ACCOUNT']
        .some((k) => joined.includes(k))) { headerRow = i; cols = c; break; }
    }
    if (headerRow === null) continue;
    const col = (...needles) => {
      for (const needle of needles) {
        for (let j = 0; j < cols.length; j++) if (cols[j].includes(needle)) return j;
      }
      return null;
    };
    const jComp = col('COMP CODE', 'COMPANY CODE');
    const jCentre = col('COST CENTER', 'COST CENTRE');
    const jAcct = col('G L ACCOUNT', 'GL ACCOUNT');
    const jItem = col('COMMITMENT ITEM');
    const jName = col('NAME', 'ΠΕΡΙΓΡΑΦΗ', 'LONG TEXT');
    /* the G/L <-> commitment-item sheet: an account list per company, not the
     * chart of accounts and not the company list.  Its «Name» is the commitment
     * item's, so reading it as either would put budget text on the hospitals.
     * The journal leaves BSEG-FIPOS blank, so skip it. */
    if (jItem != null && jCentre == null) continue;
    const txt = (row, j) => {
      if (j == null || row[j] == null) return '';
      const v = cellText(row[j]).trim();
      if (v === 'nan') return '';
      return /^\d+(\.0+)?$/.test(v) ? v.split('.')[0] : v;
    };
    for (const row of rows.slice(headerRow + 1)) {
      if (jCentre != null && jComp != null) {
        const company = txt(row, jComp), code = txt(row, jCentre);
        if (company && code) {
          out.costCentres.push({ company, code, name: txt(row, jName) });
        }
      } else if (jAcct != null) {
        const acct = txt(row, jAcct);
        if (acct) out.accounts[acct] = txt(row, jName);
      } else if (jComp != null) {
        const company = txt(row, jComp);
        if (company) out.companies[company] = txt(row, jName);
      }
    }
  }
  return out;
}
