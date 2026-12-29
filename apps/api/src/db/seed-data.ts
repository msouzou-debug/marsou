import type {
  AppRole,
  ApprovalRole,
  Directorate,
  IcraActivityType,
  IcraClass,
  IcraControl,
  IcraMatrixCell,
  IlsmTrigger,
  OrgUnit,
  OrgUnitType,
  PatientRiskGroup,
  PermitSystem,
} from "@ecapital/shared";

// CAPEX-03 §3 — the org units the Capex Plan sheet counts, and the spellings
// column D of it uses for them, plus HQ (owner decision, 19/09/2026). They
// are copied from apps/web/src/mocks/org-units.ts so the seeded API answers
// GET /org-units with exactly what the frontend mock answered (ADR-0005): the
// frontend swaps by base URL and sees no difference.
//
// Errata (docs/briefs/README.md): Troodos and Kyperounta are one hospital, so
// ΝΟΣΟΚΟΜΕΙΟ ΚΥΠΕΡΟΥΝΤΑΣ is an alias of Troodos, not a separate unit.
//
// HQ (owner decision, 19/09/2026): Central Administration is a unit — type
// CENTRAL, directorate KENTRIKI_DIOIKISI (migration 0009_hq_unit.sql). It
// carries no aliases: the Capex Plan sheet has no HQ rows for the Excel
// importer to match against, unlike the others, so there is no source
// spelling to record. `apps/api/src/cli/run.ts`'s orgUnitIndex builds its
// alias map from whatever is in `ecapital.org_unit` and `org_unit_alias` at
// import time, with no assumption about how many rows either table has, so a
// unit with zero aliases does not change what the importer does with a
// workbook that never mentions it.
//
// ELEVEN, not twelve (owner decision, 19/09/2026 — ADR-0024): the Ambulance
// Service is no longer part of ΟΚΥπΥ. The `ambulance` unit and everything
// seeded under it are gone — its two projects, the contract on one of them,
// its budget lines and cost rows — and migration 0012 removes them from a
// database that already has them. Nothing here re-homes that work: it is not
// ΟΚΥπΥ's to carry, and the Excel importer now rejects the «ΥΠΗΡΕΣΙΑ
// ΑΣΘΕΝΟΦΟΡΩΝ» spelling with V15 rather than resolving it to a unit.
//
// TWELVE again (owner decision, 20/09/2026 — ADR-0024's addendum): «Κοινοτική
// Νοσηλευτική Υπηρεσία» (Community Nursing) is a unit of its own,
// correcting yesterday's errata, which had it filing under HQ with none. See
// `community-nursing` below and migration 0018, which inserts the row
// directly — unlike HQ, whose row has only ever come from this seed.
export interface SeedOrgUnit extends OrgUnit {
  aliases: string[];
}

// ADR-0024 (owner decision, 19/09/2026) — all three systems key a place by
// eArchive's site abbreviation, so `code` and `entityCode` are the same
// string for every unit and ADR-0019's split between the two is closed.
//
// ADR-0022's addendum (owner decision, 20/09/2026) — eFinance will not rename
// its own entity keys after all, so the codes that string replaced (PAP, LGH,
// ARC, CHR, MH, HC, TRD) are back, permanently this time, as `efinanceCode`:
// a second column alongside `entityCode`, not a lookup document. Migration
// 0018 backfills it for the eleven pre-existing units and carries it for CNS
// from the day the unit opens.
//
// The cost centres below are unchanged and deliberately so: a cost centre is
// SAP's identifier for a place, owned by the Οικονομική Διεύθυνση, and
// ADR-0024 moved eCapital's own codes, not finance's.
const unit = (
  id: string,
  code: string,
  nameEl: string,
  nameEn: string,
  type: OrgUnitType,
  directorate: Directorate,
  costCentre: string | null,
  entityCode: string | null,
  efinanceCode: string | null,
  aliases: string[],
): SeedOrgUnit => ({
  id,
  code,
  nameEl,
  nameEn,
  type,
  directorate,
  costCentre,
  entityCode,
  efinanceCode,
  timezone: "Europe/Nicosia",
  aliases,
});

export const seedOrgUnits: SeedOrgUnit[] = [
  unit("nicosia-general", "NGH", "Γενικό Νοσοκομείο Λευκωσίας", "Nicosia General Hospital",
    "HOSPITAL", "LEFKOSIAS", "CC-NGH-01", "NGH", "NGH", ["Γ.Ν. ΛΕΥΚΩΣΙΑΣ"]),
  unit("larnaca-general", "LAR", "Γενικό Νοσοκομείο Λάρνακας", "Larnaca General Hospital",
    "HOSPITAL", "LARNAKAS_AMMOCHOSTOU", "CC-LAR-01", "LAR", "LAR", ["Γ.Ν. ΛΑΡΝΑΚΑΣ"]),
  unit("paphos-general", "PAP", "Γενικό Νοσοκομείο Πάφου", "Paphos General Hospital",
    "HOSPITAL", "LEMESOU_PAFOU", "CC-PAF-01", "PAP", "PAP", ["Γ.Ν. ΠΑΦΟΥ"]),
  unit("limassol-general", "LGH", "Γενικό Νοσοκομείο Λεμεσού", "Limassol General Hospital",
    "HOSPITAL", "LEMESOU_PAFOU", "CC-LMS-01", "LGH", "LGH", ["Γ.Ν. ΛΕΜΕΣΟΥ"]),
  // Τροόδους keeps both its names and both its spellings. Kyperounta and
  // Troodos are one hospital (owner decision, 18/09/2026). The code was
  // eArchive's KYP under ADR-0024 and is eFinance's TRD since ADR-0034
  // (19/10/2026); eArchive migrates to the same string.
  unit("troodos", "TRD", "Νοσοκομείο Τροόδους", "Troodos Hospital",
    "HOSPITAL", "LEMESOU_PAFOU", "CC-TRD-01",
    "TRD", "TRD", ["ΝΟΣΟΚΟΜΕΙΟ ΤΡΟΟΔΟΥΣ", "ΝΟΣΟΚΟΜΕΙΟ ΚΥΠΕΡΟΥΝΤΑΣ", "Ν. ΚΥΠΕΡΟΥΝΤΑΣ"]),
  // ADR-0034 (owner decision, 19/10/2026): the name is spelled eFinance's way.
  unit("namiii", "ARC", "Νοσοκομείο Αρχιεπίσκοπος Μακάριος ΙΙΙ", "Archbishop Makarios III Hospital",
    "HOSPITAL", "LEFKOSIAS", "CC-NAM3-01", "ARC", "ARC", ["ΝΑΜΙΙΙ", "ΝΟΣΟΚΟΜΕΙΟ ΑΡΧΙΕΠΙΣΚΟΠΟΣ ΜΑΚΑΡΙΟΣ Γ΄"]),
  unit("polis-chrysochous", "CHR", "Νοσοκομείο Πόλεως Χρυσοχούς", "Polis Chrysochous Hospital",
    "HOSPITAL", "LEMESOU_PAFOU", "CC-PCH-01", "CHR", "CHR", ["ΝΟΣΟΚΟΜΕΙΟ ΠΟΛΕΩΣ ΧΡΥΣΟΧΟΥΣ"]),
  unit("famagusta-general", "FAM", "Γενικό Νοσοκομείο Αμμοχώστου", "Famagusta General Hospital",
    "HOSPITAL", "LARNAKAS_AMMOCHOSTOU", "CC-FAM-01", "FAM", "FAM", ["Γ.Ν. ΑΜΜΟΧΩΣΤΟΥ"]),
  unit("dypsy", "MH", "Διεύθυνση Υπηρεσιών Ψυχικής Υγείας", "Mental Health Services",
    "SERVICE", "DYPSY", "CC-DYP-01", "MH", "MH", ["ΔΥΨΥ"]),
  // ADR-0034: the unit is «Κέντρα Υγείας», eFinance's name; the directorate
  // it sits under is still Πρωτοβάθμια Φροντίδα Υγείας (PFY).
  unit("pfy", "HC", "Κέντρα Υγείας", "Health Centres",
    "SERVICE", "PFY", "CC-PFY-01", "HC", "HC", ["ΠΡΩΤΟΒΑΘΜΙΑ ΦΡΟΝΤΙΔΑ ΥΓΕΙΑΣ", "ΚΕΝΤΡΑ ΥΓΕΙΑΣ"]),
  // Owner decision, 19/09/2026. No cost centre — Central Administration has
  // never had one in this register, and nothing assigns it one now — and no
  // aliases, for the reason in the header comment above.
  unit("hq", "HQ", "Κεντρικά Γραφεία", "Central Offices",
    "CENTRAL", "KENTRIKI_DIOIKISI", null, "HQ", "HQ", []),
  // Owner decision, 20/09/2026 (ADR-0024's addendum), correcting yesterday's
  // errata: Community Nursing is a unit of its own, not a gap that files
  // under HQ. Migration 0018 inserts this same row directly, so a server
  // that never runs this seed still has it; this entry keeps a re-seed in
  // step with it and gives the Excel importer the alias to match against if
  // a future Capex Plan revision ever carries a row for it. No cost centre
  // and no projects yet — the same starting point HQ had.
  unit("community-nursing", "CNS", "Κοινοτική Νοσηλευτική", "Community Nursing",
    "SERVICE", "PFY", null, "CNS", "CNS", ["ΚΟΙΝΟΤΙΚΗ ΝΟΣΗΛΕΥΤΙΚΗ"]),
];

// One building at Nicosia General with two floors and six areas, enough for
// the M0 area tree to have something in it on first run (§15). The risk
// groups follow ICRA 2.0 Table 2: theatre and ICU are the highest band, an
// inpatient ward is high, outpatients is medium, plant and office are low.
export const seedBuilding = {
  orgUnitId: "nicosia-general",
  code: "NGH-A",
  nameEl: "Κτίριο Α — Κεντρική Πτέρυγα",
  grossAreaM2: "18400.00",
  yearBuilt: 2006,
  storeys: 2,
  floors: [
    {
      code: "00",
      nameEl: "Ισόγειο",
      level: 0,
      areas: [
        {
          code: "OPD-01",
          nameEl: "Εξωτερικά Ιατρεία",
          areaType: "OPD" as const,
          patientRiskGroup: "MEDIUM" as const,
          costCentre: "CC-NGH-OPD",
          beds: null,
        },
        {
          code: "PLT-01",
          nameEl: "Μηχανοστάσιο",
          areaType: "PLANT" as const,
          patientRiskGroup: "LOW" as const,
          costCentre: "CC-NGH-TEC",
          beds: null,
        },
        {
          code: "OFF-01",
          nameEl: "Γραφεία Τεχνικών Υπηρεσιών",
          areaType: "OFFICE" as const,
          patientRiskGroup: "LOW" as const,
          costCentre: "CC-NGH-TEC",
          beds: null,
        },
      ],
    },
    {
      code: "01",
      nameEl: "Πρώτος όροφος",
      level: 1,
      areas: [
        {
          code: "THE-01",
          nameEl: "Χειρουργείο 1",
          areaType: "THEATRE" as const,
          patientRiskGroup: "HIGHEST" as const,
          costCentre: "CC-NGH-THE",
          beds: null,
        },
        {
          code: "ICU-01",
          nameEl: "Μονάδα Εντατικής Θεραπείας",
          areaType: "ICU" as const,
          patientRiskGroup: "HIGHEST" as const,
          costCentre: "CC-NGH-ICU",
          beds: 8,
        },
        {
          code: "WRD-01",
          nameEl: "Θάλαμος Α1",
          areaType: "WARD" as const,
          patientRiskGroup: "HIGH" as const,
          costCentre: "CC-NGH-WRD",
          beds: 24,
        },
      ],
    },
  ],
};

// The seeded users, so every access path the API has has somebody to walk it —
// including the finance account that ADR-0014 gives the approved budget to.
// They exist only where DEV_AUTH is on; on the real server the users come
// from Entra ID.
export interface SeedUser {
  subject: string;
  name: string;
  email: string;
  roles: AppRole[];
  orgUnitIds: string[];
}

export const seedUsers: SeedUser[] = [
  {
    subject: "dev-admin",
    name: "Μαρία Κωνσταντίνου",
    email: "admin@ecapital.test",
    roles: ["admin"],
    // Central Administration carries every unit id, as the real token will.
    orgUnitIds: seedOrgUnits.map((u) => u.id),
  },
  {
    subject: "dev-estates-nicosia",
    name: "Ανδρέας Παπαδόπουλος",
    email: "estates.nicosia@ecapital.test",
    roles: ["estates_head"],
    orgUnitIds: ["nicosia-general"],
  },
  {
    subject: "dev-engineer-larnaca",
    name: "Ελένη Χριστοδούλου",
    email: "engineer.larnaca@ecapital.test",
    roles: ["project_engineer"],
    orgUnitIds: ["larnaca-general"],
  },
  // ADR-0026 + ADR-0015's principle: the requester of a permit is never one of
  // its approvers, so each pilot unit needs an engineer who requests and an
  // estates head who signs the TECHNICAL line.
  {
    subject: "dev-engineer-nicosia",
    name: "Νικόλας Γεωργίου",
    email: "engineer.nicosia@ecapital.test",
    roles: ["project_engineer"],
    orgUnitIds: ["nicosia-general"],
  },
  {
    subject: "dev-estates-larnaca",
    name: "Χριστίνα Λοΐζου",
    email: "estates.larnaca@ecapital.test",
    roles: ["estates_head"],
    orgUnitIds: ["larnaca-general"],
  },
  {
    // ADR-0039 (owner decision 26/11/2026): the technical and safety
    // approver decides the TECHNICAL and SAFETY lines without clinical
    // approval rights. Appointed for both at Λάρνακα in `seedUnitApprovers`.
    subject: "dev-technical-larnaca",
    name: "Παναγιώτης Ευαγγέλου",
    email: "technical.larnaca@ecapital.test",
    roles: ["technical_approver"],
    orgUnitIds: ["larnaca-general"],
  },
  {
    subject: "dev-clinical-nicosia",
    name: "Γιώργος Σάββα",
    email: "clinical.nicosia@ecapital.test",
    roles: ["clinical_approver"],
    orgUnitIds: ["nicosia-general"],
  },
  {
    // M3 (§6.4): Nursing answers for the hospital's inpatient areas, so a
    // permit touching a ward or the ICU waits on this account.
    subject: "dev-nursing-nicosia",
    name: "Μαρίνα Αντωνίου",
    email: "nursing.nicosia@ecapital.test",
    roles: ["clinical_approver"],
    orgUnitIds: ["nicosia-general"],
  },
  {
    // M3 (§6.4): the Hospital Director, on Class V and on anything longer
    // than PERMIT_DIRECTOR_THRESHOLD_HOURS (ASSUMPTION, ADR-0026).
    subject: "dev-director-nicosia",
    name: "Στέλιος Χατζηγεωργίου",
    email: "director.nicosia@ecapital.test",
    roles: ["clinical_approver"],
    orgUnitIds: ["nicosia-general"],
  },
  {
    // The field persona (CAPEX-01 §2, §8): a technician raises and works the
    // defects they find on an inspection round or on a work order, and
    // nothing else. ADR-0017 says why that is a row policy and not a role
    // check on the route.
    subject: "dev-technician-nicosia",
    name: "Κυριάκος Στυλιανού",
    email: "technician.nicosia@ecapital.test",
    roles: ["technician"],
    orgUnitIds: ["nicosia-general"],
  },
  {
    subject: "dev-finance",
    name: "Δέσποινα Ιωάννου",
    email: "finance@ecapital.test",
    roles: ["finance"],
    // ADR-0014 (owner decision, 19/09/2026): once a project is APPROVED the
    // approved budget is finance's to change, and the Οικονομική Διεύθυνση
    // works across the organisation, so this account carries every unit.
    orgUnitIds: seedOrgUnits.map((u) => u.id),
  },
  {
    subject: "dev-auditor",
    name: "Χριστίνα Λοΐζου",
    email: "auditor@ecapital.test",
    roles: ["auditor_readonly"],
    // The auditor sees every unit through the role, not through a list.
    orgUnitIds: [],
  },
  {
    subject: "dev-executive",
    name: "Ανδρέας Παπαδόπουλος",
    email: "executive@ecapital.test",
    roles: ["executive_readonly"],
    // Board and CEO office: every unit, read-only, like the auditor but
    // without access to the audit log.
    orgUnitIds: [],
  },
  {
    // ADR-0041 (owner decision 29/12/2026): the IT person who enters the
    // Microsoft 365 connection and reaches nothing else. No units.
    subject: "dev-it",
    name: "Σωτήρης Ιακώβου",
    email: "it@ecapital.test",
    roles: ["it_support"],
    orgUnitIds: [],
  },
];

// Groups→roles is a config table, not code (ADR-0009). These are placeholder
// object ids; they match no real directory group and are here so the mapping
// path has something to exercise in development.
//
// ADR-0020 (owner decision, 19/09/2026) answered ADR-0018's flag: roles are
// assigned per user by an administrator in Διαχείριση › Χρήστες, and this
// table is an optional layer on top of that, empty on a real ΟΚΥπΥ database.
// A sign-in takes the union of the two and never deletes an assignment, so
// nothing below is needed for anybody to have a role.
export const seedRoleMappings: {
  groupId: string;
  role: AppRole;
  orgUnitId: string | null;
  note: string;
}[] = [
  {
    groupId: "00000000-0000-0000-0000-0000000000a1",
    role: "admin",
    orgUnitId: null,
    note: "eCapital Administrators",
  },
  {
    groupId: "00000000-0000-0000-0000-0000000000a2",
    role: "executive_readonly",
    orgUnitId: null,
    note: "eCapital Executive",
  },
  {
    groupId: "00000000-0000-0000-0000-0000000000a3",
    role: "auditor_readonly",
    orgUnitId: null,
    note: "eCapital Auditors",
  },
  {
    groupId: "00000000-0000-0000-0000-0000000000a4",
    role: "finance",
    orgUnitId: null,
    note: "eCapital Finance",
  },
  {
    groupId: "00000000-0000-0000-0000-0000000000b1",
    role: "estates_head",
    orgUnitId: "nicosia-general",
    note: "eCapital Estates — Nicosia General",
  },
  {
    groupId: "00000000-0000-0000-0000-0000000000b2",
    role: "project_engineer",
    orgUnitId: "larnaca-general",
    note: "eCapital Engineers — Larnaca General",
  },
  {
    groupId: "00000000-0000-0000-0000-0000000000b3",
    role: "clinical_approver",
    orgUnitId: "nicosia-general",
    note: "eCapital Clinical Approvers — Nicosia General",
  },
  {
    groupId: "00000000-0000-0000-0000-0000000000b4",
    role: "technician",
    orgUnitId: "nicosia-general",
    note: "eCapital Technicians — Nicosia General",
  },
];


// ------------------------------------------------------------------- M1 --
// The 40 fixture projects from the Capex Plan units, copied from
// apps/web/src/mocks/projects.ts so the seeded API answers GET /projects with
// what the frontend mock answered (ADR-0005). Copied and not imported:
// apps/api does not depend on apps/web, and a shared fixture would make the
// API's seed hostage to a frontend edit. PRJ-043 below is a 41st, API-only
// fixture (owner decision, 19/09/2026): HQ has no rows in the Capex Plan
// sheet and so no equivalent in the frontend mock, but it needs one project
// of its own so S01's unit table does not show it with an empty row and a
// flat sparkline.
//
// PRJ-007 and PRJ-037 were the Ambulance Service's two, and they are gone
// with the unit (ADR-0024). The refs of the rows around them do not move:
// PRJ-nnn is the fixture's own readable name for a row, never a count, and
// renumbering it would make every screenshot and every note that cites one
// point at a different project. The gaps are the record that two projects
// left.
//
// Figures are obviously fake and round. `ref` is the fixture's own id, kept
// only so the two files can be compared by eye; the code each project ends up
// with is allocated by ecapital.allocate_project_code at seed time (ADR-0014),
// so it is NGH-2026-003 here and not the fixture's NGH-003.
//
// The natural key for a re-run is org unit + title (CAPEX-03 §2 col E), which
// is what makes `pnpm seed` safe to run twice.

export interface SeedProject {
  ref: string;
  orgUnitId: string;
  titleEl: string;
  category: "NEW_BUILD" | "RENOVATION" | "SMALL_WORKS" | "EQUIPMENT" | "MAINTENANCE_CAPITAL" | "IT";
  phase:
    | "IDEA"
    | "PREPARATION"
    | "APPROVED"
    | "TENDERED"
    | "AWARDED"
    | "IN_PROGRESS"
    | "PRACTICAL_COMPLETION"
    | "DEFECTS_LIABILITY"
    | "CLOSED";
  approvedBudget: number;
  fundingSource: "STATE_BUDGET" | "EU" | "DONATION" | "OWN";
  plannedStart: string | null;
  plannedFinish: string | null;
  rag: "GREEN" | "AMBER" | "RED";
  ragReason: string;
  sapWbs: string | null;
  tenderReference: string | null;
}

export const seedProjects: SeedProject[] = [
  {
    ref: "PRJ-001",
    orgUnitId: "polis-chrysochous",
    titleEl: "Ανακαίνιση χειρουργείων",
    category: "RENOVATION",
    phase: "IDEA",
    approvedBudget: 3115000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2027-03-13",
    plannedFinish: "2028-02-22",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-002",
    orgUnitId: "troodos",
    titleEl: "Αντικατάσταση ψυκτικών μονάδων",
    category: "MAINTENANCE_CAPITAL",
    phase: "IDEA",
    approvedBudget: 8915000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2027-02-11",
    plannedFinish: "2029-07-15",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-003",
    orgUnitId: "nicosia-general",
    titleEl: "Επέκταση ΤΑΕΠ",
    category: "NEW_BUILD",
    phase: "IDEA",
    approvedBudget: 10075000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2026-10-15",
    plannedFinish: "2027-12-08",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-004",
    orgUnitId: "namiii",
    titleEl: "Νέος μαγνητικός τομογράφος",
    category: "EQUIPMENT",
    phase: "IDEA",
    approvedBudget: 7310000,
    fundingSource: "EU",
    plannedStart: "2027-06-06",
    plannedFinish: "2028-03-20",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-005",
    orgUnitId: "nicosia-general",
    titleEl: "Αναβάθμιση συστήματος πυρανίχνευσης",
    category: "MAINTENANCE_CAPITAL",
    phase: "PREPARATION",
    approvedBudget: 1765000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2027-06-14",
    plannedFinish: "2028-10-06",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-006",
    orgUnitId: "pfy",
    titleEl: "Αντικατάσταση ανελκυστήρων",
    category: "MAINTENANCE_CAPITAL",
    phase: "PREPARATION",
    approvedBudget: 9245000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2027-06-30",
    plannedFinish: "2029-04-17",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-008",
    orgUnitId: "dypsy",
    titleEl: "Αναβάθμιση ηλεκτρομηχανολογικών εγκαταστάσεων",
    category: "MAINTENANCE_CAPITAL",
    phase: "PREPARATION",
    approvedBudget: 9315000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2027-05-02",
    plannedFinish: "2029-06-25",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-009",
    orgUnitId: "nicosia-general",
    titleEl: "Αντικατάσταση στέγης κτηρίου Γ",
    category: "MAINTENANCE_CAPITAL",
    phase: "PREPARATION",
    approvedBudget: 4750000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2027-02-25",
    plannedFinish: "2028-04-02",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-010",
    orgUnitId: "nicosia-general",
    titleEl: "Ενεργειακή αναβάθμιση κτηριακού συγκροτήματος",
    category: "RENOVATION",
    phase: "PREPARATION",
    approvedBudget: 4765000,
    fundingSource: "EU",
    plannedStart: "2026-11-18",
    plannedFinish: "2028-05-21",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-011",
    orgUnitId: "polis-chrysochous",
    titleEl: "Νέο ακτινολογικό μηχάνημα",
    category: "EQUIPMENT",
    phase: "PREPARATION",
    approvedBudget: 2400000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2027-07-14",
    plannedFinish: "2028-07-11",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-012",
    orgUnitId: "limassol-general",
    titleEl: "Αναβάθμιση δικτύου ιατρικών αερίων",
    category: "MAINTENANCE_CAPITAL",
    phase: "PREPARATION",
    approvedBudget: 7325000,
    fundingSource: "OWN",
    plannedStart: "2026-11-02",
    plannedFinish: "2028-05-01",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-013",
    orgUnitId: "pfy",
    titleEl: "Επέκταση χώρων στάθμευσης",
    category: "NEW_BUILD",
    phase: "PREPARATION",
    approvedBudget: 9595000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2027-06-24",
    plannedFinish: "2028-08-29",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-014",
    orgUnitId: "paphos-general",
    titleEl: "Ανακαίνιση εξωτερικών ιατρείων",
    category: "RENOVATION",
    phase: "PREPARATION",
    approvedBudget: 11745000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2027-02-20",
    plannedFinish: "2028-01-03",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-015",
    orgUnitId: "famagusta-general",
    titleEl: "Αντικατάσταση συστήματος κλιματισμού",
    category: "MAINTENANCE_CAPITAL",
    phase: "APPROVED",
    approvedBudget: 1290000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2026-12-01",
    plannedFinish: "2027-08-10",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-016",
    orgUnitId: "larnaca-general",
    titleEl: "Αναβάθμιση δικτύου πυρόσβεσης",
    category: "MAINTENANCE_CAPITAL",
    phase: "APPROVED",
    approvedBudget: 3345000,
    fundingSource: "EU",
    plannedStart: "2027-02-17",
    plannedFinish: "2028-02-04",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-017",
    orgUnitId: "troodos",
    titleEl: "Κατασκευή νέας πτέρυγας νοσηλείας",
    category: "NEW_BUILD",
    phase: "APPROVED",
    approvedBudget: 10125000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2026-10-09",
    plannedFinish: "2028-04-22",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-018",
    orgUnitId: "paphos-general",
    titleEl: "Αντικατάσταση ιατρικού εξοπλισμού εργαστηρίων",
    category: "EQUIPMENT",
    phase: "APPROVED",
    approvedBudget: 3025000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2027-05-26",
    plannedFinish: "2028-07-15",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-019",
    orgUnitId: "larnaca-general",
    titleEl: "Αναβάθμιση πληροφοριακού συστήματος νοσοκομείου",
    category: "IT",
    phase: "APPROVED",
    approvedBudget: 6565000,
    fundingSource: "DONATION",
    plannedStart: "2026-09-18",
    plannedFinish: "2027-10-18",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-020",
    orgUnitId: "nicosia-general",
    titleEl: "Επισκευή στέγης χειρουργικού τομέα",
    category: "MAINTENANCE_CAPITAL",
    phase: "APPROVED",
    approvedBudget: 11915000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2027-03-03",
    plannedFinish: "2028-05-14",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
  {
    ref: "PRJ-021",
    orgUnitId: "paphos-general",
    titleEl: "Αντικατάσταση λεβητοστασίου",
    category: "MAINTENANCE_CAPITAL",
    phase: "TENDERED",
    approvedBudget: 1225000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2026-11-23",
    plannedFinish: "2028-06-05",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: "TND-2026-021",
  },
  {
    ref: "PRJ-022",
    orgUnitId: "nicosia-general",
    titleEl: "Ανακαίνιση τμήματος αιμοκάθαρσης",
    category: "RENOVATION",
    phase: "TENDERED",
    approvedBudget: 2655000,
    fundingSource: "EU",
    plannedStart: "2026-10-29",
    plannedFinish: "2027-07-27",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: "TND-2026-022",
  },
  {
    ref: "PRJ-023",
    orgUnitId: "namiii",
    titleEl: "Αναβάθμιση συστήματος ελέγχου πρόσβασης",
    category: "MAINTENANCE_CAPITAL",
    phase: "TENDERED",
    approvedBudget: 1370000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2027-03-01",
    plannedFinish: "2028-09-02",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: "TND-2026-023",
  },
  {
    ref: "PRJ-024",
    orgUnitId: "limassol-general",
    titleEl: "Κατασκευή νέου ακτινοθεραπευτικού τμήματος",
    category: "NEW_BUILD",
    phase: "TENDERED",
    approvedBudget: 4515000,
    fundingSource: "OWN",
    plannedStart: "2027-01-15",
    plannedFinish: "2027-11-28",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: "TND-2026-024",
  },
  {
    ref: "PRJ-025",
    orgUnitId: "troodos",
    titleEl: "Αντικατάσταση δικτύου ύδρευσης",
    category: "MAINTENANCE_CAPITAL",
    phase: "AWARDED",
    approvedBudget: 1595000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2026-09-04",
    plannedFinish: "2027-06-05",
    rag: "RED",
    ragReason: "Η πρόβλεψη τελικού κόστους υπερβαίνει τον εγκεκριμένο προϋπολογισμό κατά €134.000",
    sapWbs: "WBS-KYP-025",
    tenderReference: "TND-2026-025",
  },
  {
    ref: "PRJ-026",
    orgUnitId: "limassol-general",
    titleEl: "Ανακαίνιση μαιευτηρίου",
    category: "RENOVATION",
    phase: "AWARDED",
    approvedBudget: 5560000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2026-08-19",
    plannedFinish: "2027-07-27",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: "WBS-LGH-026",
    tenderReference: "TND-2026-026",
  },
  {
    ref: "PRJ-027",
    orgUnitId: "paphos-general",
    titleEl: "Αναβάθμιση φαρμακείου νοσοκομείου",
    category: "SMALL_WORKS",
    phase: "AWARDED",
    approvedBudget: 1520000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2026-06-10",
    plannedFinish: "2027-05-29",
    rag: "AMBER",
    ragReason: "Οι δαπάνες υστερούν σημαντικά έναντι του χρονοδιαγράμματος του έργου",
    sapWbs: "WBS-PAF-027",
    tenderReference: "TND-2026-027",
  },
  {
    ref: "PRJ-028",
    orgUnitId: "dypsy",
    titleEl: "Επέκταση αποθηκευτικών χώρων",
    category: "NEW_BUILD",
    phase: "AWARDED",
    approvedBudget: 1470000,
    fundingSource: "EU",
    plannedStart: "2026-08-23",
    plannedFinish: "2027-11-23",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: "WBS-MHS-028",
    tenderReference: "TND-2026-028",
  },
  {
    ref: "PRJ-029",
    orgUnitId: "namiii",
    titleEl: "Νέο σύστημα αδιάλειπτης παροχής ενέργειας",
    category: "EQUIPMENT",
    phase: "IN_PROGRESS",
    approvedBudget: 11675000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2025-12-18",
    plannedFinish: "2026-10-16",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: "WBS-NAM-029",
    tenderReference: "TND-2026-029",
  },
  {
    ref: "PRJ-030",
    orgUnitId: "dypsy",
    titleEl: "Αναβάθμιση κέντρου υγείας",
    category: "RENOVATION",
    phase: "IN_PROGRESS",
    approvedBudget: 10690000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2026-02-06",
    plannedFinish: "2027-10-13",
    rag: "RED",
    ragReason: "Οι δεσμεύσεις υπερβαίνουν τον εγκεκριμένο προϋπολογισμό κατά €1.702.000",
    sapWbs: "WBS-MHS-030",
    tenderReference: "TND-2026-030",
  },
  {
    ref: "PRJ-031",
    orgUnitId: "larnaca-general",
    titleEl: "Αντικατάσταση ακτινολογικού εξοπλισμού",
    category: "EQUIPMENT",
    phase: "IN_PROGRESS",
    approvedBudget: 3320000,
    fundingSource: "DONATION",
    plannedStart: "2025-10-16",
    plannedFinish: "2026-10-01",
    rag: "RED",
    ragReason: "Η πρόβλεψη τελικού κόστους υπερβαίνει τον εγκεκριμένο προϋπολογισμό κατά €295.000",
    sapWbs: "WBS-LAR-031",
    tenderReference: "TND-2026-031",
  },
  {
    ref: "PRJ-032",
    orgUnitId: "polis-chrysochous",
    titleEl: "Ανακαίνιση τμήματος πρώτων βοηθειών",
    category: "RENOVATION",
    phase: "IN_PROGRESS",
    approvedBudget: 3460000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2025-12-03",
    plannedFinish: "2027-07-20",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: "WBS-POL-032",
    tenderReference: "TND-2026-032",
  },
  {
    ref: "PRJ-033",
    orgUnitId: "paphos-general",
    titleEl: "Αναβάθμιση τηλεπικοινωνιακού εξοπλισμού",
    category: "IT",
    phase: "IN_PROGRESS",
    approvedBudget: 430000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2026-01-19",
    plannedFinish: "2026-12-07",
    rag: "RED",
    ragReason: "Η πρόβλεψη τελικού κόστους υπερβαίνει τον εγκεκριμένο προϋπολογισμό κατά €30.000",
    sapWbs: "WBS-PAF-033",
    tenderReference: "TND-2026-033",
  },
  {
    ref: "PRJ-034",
    orgUnitId: "limassol-general",
    titleEl: "Κατασκευή νέου κέντρου ψυχικής υγείας",
    category: "NEW_BUILD",
    phase: "IN_PROGRESS",
    approvedBudget: 6000000,
    fundingSource: "EU",
    plannedStart: "2025-03-22",
    plannedFinish: "2026-10-17",
    rag: "AMBER",
    ragReason: "Οι δαπάνες υστερούν σημαντικά έναντι του χρονοδιαγράμματος του έργου",
    sapWbs: "WBS-LGH-034",
    tenderReference: "TND-2026-034",
  },
  {
    ref: "PRJ-035",
    orgUnitId: "dypsy",
    titleEl: "Αναβάθμιση μονάδας ημερήσιας νοσηλείας",
    category: "SMALL_WORKS",
    phase: "IN_PROGRESS",
    approvedBudget: 7340000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2025-04-06",
    plannedFinish: "2026-09-03",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: "WBS-MHS-035",
    tenderReference: "TND-2026-035",
  },
  {
    ref: "PRJ-036",
    orgUnitId: "larnaca-general",
    titleEl: "Ανακαίνιση χειρουργείων",
    category: "RENOVATION",
    phase: "IN_PROGRESS",
    approvedBudget: 1535000,
    fundingSource: "OWN",
    plannedStart: "2025-10-19",
    plannedFinish: "2026-08-18",
    rag: "RED",
    ragReason: "Η πρόβλεψη τελικού κόστους υπερβαίνει τον εγκεκριμένο προϋπολογισμό κατά €110.000",
    sapWbs: "WBS-LAR-036",
    tenderReference: "TND-2026-036",
  },
  {
    ref: "PRJ-038",
    orgUnitId: "troodos",
    titleEl: "Επέκταση ΤΑΕΠ",
    category: "NEW_BUILD",
    phase: "PRACTICAL_COMPLETION",
    approvedBudget: 1350000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2025-03-25",
    plannedFinish: "2026-01-09",
    rag: "RED",
    ragReason: "Οι δεσμεύσεις υπερβαίνουν τον εγκεκριμένο προϋπολογισμό κατά €52.000",
    sapWbs: "WBS-KYP-038",
    tenderReference: "TND-2026-038",
  },
  {
    ref: "PRJ-039",
    orgUnitId: "limassol-general",
    titleEl: "Νέος μαγνητικός τομογράφος",
    category: "EQUIPMENT",
    phase: "DEFECTS_LIABILITY",
    approvedBudget: 4970000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2024-11-09",
    plannedFinish: "2025-11-18",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: "WBS-LGH-039",
    tenderReference: "TND-2026-039",
  },
  {
    ref: "PRJ-040",
    orgUnitId: "famagusta-general",
    titleEl: "Αναβάθμιση συστήματος πυρανίχνευσης",
    category: "MAINTENANCE_CAPITAL",
    phase: "DEFECTS_LIABILITY",
    approvedBudget: 4370000,
    fundingSource: "EU",
    plannedStart: "2025-03-08",
    plannedFinish: "2026-04-14",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: "WBS-FAM-040",
    tenderReference: "TND-2026-040",
  },
  {
    ref: "PRJ-041",
    orgUnitId: "nicosia-general",
    titleEl: "Αντικατάσταση ανελκυστήρων",
    category: "MAINTENANCE_CAPITAL",
    phase: "CLOSED",
    approvedBudget: 9160000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2023-11-21",
    plannedFinish: "2024-08-22",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: "WBS-NGH-041",
    tenderReference: "TND-2026-041",
  },
  {
    ref: "PRJ-042",
    orgUnitId: "larnaca-general",
    titleEl: "Ανακαίνιση Μονάδας Εντατικής Θεραπείας",
    category: "RENOVATION",
    phase: "CLOSED",
    approvedBudget: 3125000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2024-01-15",
    plannedFinish: "2024-11-25",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: "WBS-LAR-042",
    tenderReference: "TND-2026-042",
  },
  {
    // Owner decision, 19/09/2026: HQ's one project, so the S01 unit table
    // shows a real row and sparkline for it and not an empty one. Small and
    // APPROVED — not one of seedContractPhases, so it does not also need a
    // contract, a contractor and a bill of quantities the way the awarded
    // fixtures below do.
    ref: "PRJ-043",
    orgUnitId: "hq",
    titleEl: "Αναβάθμιση δικτύου δεδομένων Κεντρικών Γραφείων",
    category: "IT",
    phase: "APPROVED",
    approvedBudget: 185000,
    fundingSource: "STATE_BUDGET",
    plannedStart: "2027-01-18",
    plannedFinish: "2027-07-30",
    rag: "GREEN",
    ragReason: "Το έργο βρίσκεται εντός εγκεκριμένου προϋπολογισμού και χρονοδιαγράμματος",
    sapWbs: null,
    tenderReference: null,
  },
];

// CAPEX-01 §15 wants every screen to have something in it on first run, and
// the S01 exceptions list is a screen. These three indices into seedProjects
// get a gate milestone whose forecast has slipped past its baseline — 45 days
// is amber, 120 and 200 are red — and these two lose their planned dates the
// way an imported row with an empty or text date cell does (CAPEX-03 V06).
// Two more projects are already overdue in the fixture itself (PRJ-035 and
// PRJ-036 are IN_PROGRESS with a planned finish behind us), so all three
// kinds of exception have something to say.
//
// The indices moved when the two ambulance projects left the array
// (ADR-0024): they still point at PRJ-005, PRJ-017, PRJ-031, PRJ-010 and
// PRJ-024, which are the projects these exceptions were written for. `ref` is
// the readable name of the row; the index is how the seed reaches it.
export const seedSlippedProjects: { index: number; slipDays: number }[] = [
  { index: 4, slipDays: 45 }, // PRJ-005
  { index: 15, slipDays: 120 }, // PRJ-017
  { index: 29, slipDays: 200 }, // PRJ-031
];
export const seedUndatedProjects = [8, 22]; // PRJ-010, PRJ-024

/**
 * The gate that closes each phase, in phase order: entry `b` closes the
 * phase at index `b` of the nine (R04). A project that has moved past
 * boundary `b` has the gate ticked; the gate closing the phase it is in now
 * is still open, which is exactly what stops it moving on.
 */
export const seedGateTitles: string[] = [
  "Έγκριση ιδέας",
  "Έγκριση προϋπολογισμού",
  "Δημοσίευση διαγωνισμού",
  "Κατακύρωση διαγωνισμού",
  "Υπογραφή σύμβασης",
  "Ουσιαστική ολοκλήρωση",
  "Παράδοση χώρου στη μονάδα",
  "Λήξη περιόδου ευθύνης ελαττωμάτων",
];

/** Every project opens with this one, ungated, so even an idea has two lines. */
export const seedOpeningMilestone = "Προκαταρκτική εκτίμηση αναγκών";

/** Risks are dealt out of this pack, 0–3 per project (R07). */
export const seedRiskTexts: string[] = [
  "Καθυστέρηση στην έκδοση πολεοδομικής άδειας",
  "Αύξηση τιμών υλικών πάνω από την πρόβλεψη του προϋπολογισμού",
  "Περιορισμένη διαθεσιμότητα χώρου για εργασίες με τη μονάδα σε λειτουργία",
  "Ασυμβατότητα του εξοπλισμού με τις υπάρχουσες ηλεκτρομηχανολογικές εγκαταστάσεις",
  "Έλλειψη εξειδικευμένου προσωπικού για την επίβλεψη των εργασιών",
];

/** Issues likewise, 0–2 per project (R07). */
export const seedIssueTexts: string[] = [
  "Εκκρεμεί η απάντηση της Τεχνικής Υπηρεσίας στο αίτημα διευκρίνισης",
  "Το χρονοδιάγραμμα διακοπών ρεύματος δεν έχει συμφωνηθεί με τη μονάδα",
  "Δεν έχει οριστεί υπεύθυνος παραλαβής για τον νέο εξοπλισμό",
];

// ------------------------------------------------------------------- M1 --
// The contract register fixtures (R08, R10, R13, R31).
//
// The twelve companies below are invented. They are shaped like the firms a
// Cypriot hospital actually contracts with — building, mechanical and
// electrical, biomedical, IT, a consultant — and every one of them carries a
// registration number and a VAT number in the local format, but none of them
// exists and none of the figures is anybody's real turnover. Sample data,
// obviously sample, as CAPEX-01 §15 asks for: enough in it that every screen
// has something to show on first run.
//
// One of them is blacklisted, so the rule that a blacklisted contractor takes
// no new contract has something to refuse.

export interface SeedContractor {
  name: string;
  vatNumber: string;
  registrationNo: string;
  category:
    | "BUILDING"
    | "MECHANICAL"
    | "ELECTRICAL"
    | "BIOMEDICAL"
    | "IT"
    | "CONSULTANT"
    | "OTHER";
  sapVendorId: string;
  blacklisted: boolean;
}

export const seedContractors: SeedContractor[] = [
  { name: "Κυριάκου Τεχνικές Κατασκευές Λτδ", vatNumber: "CY10231455X", registrationNo: "HE 118422", category: "BUILDING", sapVendorId: "V-100101", blacklisted: false },
  { name: "Α. Χαραλάμπους & Υιοί Οικοδομικά Έργα Λτδ", vatNumber: "CY10244870P", registrationNo: "HE 124067", category: "BUILDING", sapVendorId: "V-100102", blacklisted: false },
  { name: "Medcon Constructions (Cyprus) Ltd", vatNumber: "CY10259013D", registrationNo: "HE 131905", category: "BUILDING", sapVendorId: "V-100103", blacklisted: false },
  { name: "Ιωνάς Ηλεκτρομηχανολογικά Έργα Λτδ", vatNumber: "CY10262288M", registrationNo: "HE 135210", category: "MECHANICAL", sapVendorId: "V-100104", blacklisted: false },
  { name: "Thermotec Μηχανολογικές Εγκαταστάσεις Λτδ", vatNumber: "CY10270941K", registrationNo: "HE 140338", category: "MECHANICAL", sapVendorId: "V-100105", blacklisted: false },
  { name: "Παπαέλληνας Ηλεκτρολογικά Δίκτυα Λτδ", vatNumber: "CY10283706T", registrationNo: "HE 147712", category: "ELECTRICAL", sapVendorId: "V-100106", blacklisted: false },
  { name: "Elektra Power Systems Ltd", vatNumber: "CY10291554B", registrationNo: "HE 152489", category: "ELECTRICAL", sapVendorId: "V-100107", blacklisted: false },
  { name: "Biomed Cyprus Ιατρικός Εξοπλισμός Λτδ", vatNumber: "CY10304127N", registrationNo: "HE 159044", category: "BIOMEDICAL", sapVendorId: "V-100108", blacklisted: false },
  { name: "Medisys Ιατροτεχνολογικά Λτδ", vatNumber: "CY10318662R", registrationNo: "HE 163901", category: "BIOMEDICAL", sapVendorId: "V-100109", blacklisted: false },
  { name: "Netcom Δίκτυα και Πληροφορική Λτδ", vatNumber: "CY10327390G", registrationNo: "HE 168255", category: "IT", sapVendorId: "V-100110", blacklisted: false },
  { name: "Αρχιτεκτονικό Γραφείο Σ. Νικολάου Λτδ", vatNumber: "CY10335018L", registrationNo: "HE 171630", category: "CONSULTANT", sapVendorId: "V-100111", blacklisted: false },
  // The blacklisted one. In real life this is a decision with a file behind
  // it; here it exists so errors.contractorBlacklisted has something to fire on.
  { name: "Λευκαρίτης Γενικές Εργολαβίες Λτδ", vatNumber: "CY10348275W", registrationNo: "HE 176184", category: "OTHER", sapVendorId: "V-100112", blacklisted: true },
];

/** A project at one of these phases has been awarded, so it has a contract. */
export const seedContractPhases = [
  "AWARDED",
  "IN_PROGRESS",
  "PRACTICAL_COMPLETION",
  "DEFECTS_LIABILITY",
  "CLOSED",
] as const;

/**
 * A short bill of quantities on three of the contracts — enough for the
 * contract screen to show a real table without pretending the whole register
 * has been priced out line by line.
 */
export const seedBoqProjects = ["PRJ-031", "PRJ-034", "PRJ-041"];

export const seedBoqItems: {
  itemNo: string;
  descriptionEl: string;
  unit: string;
  qty: number;
  rate: number;
}[] = [
  { itemNo: "A.01", descriptionEl: "Καθαιρέσεις και αποκομιδή υλικών", unit: "m3", qty: 240, rate: 38.5 },
  { itemNo: "A.02", descriptionEl: "Οπλισμένο σκυρόδεμα C25/30", unit: "m3", qty: 185, rate: 145 },
  { itemNo: "B.01", descriptionEl: "Γυψοσανίδες με μεταλλικό σκελετό", unit: "m2", qty: 1240, rate: 42 },
  { itemNo: "B.02", descriptionEl: "Χρωματισμοί εσωτερικών επιφανειών", unit: "m2", qty: 2650, rate: 11.5 },
  { itemNo: "C.01", descriptionEl: "Αεραγωγοί γαλβανισμένης λαμαρίνας", unit: "kg", qty: 4100, rate: 9.8 },
  { itemNo: "C.02", descriptionEl: "Κλιματιστικές μονάδες ανάκτησης θερμότητας", unit: "τεμ", qty: 6, rate: 18500 },
];

/**
 * The variations the seed carries, by the project their contract belongs to.
 * `valuePct` is a share of the contract's original value, so the figures stay
 * sensible whatever the project's budget happens to be.
 *
 * ΤΥ/2026 on PRJ-031 is deliberately past the 10% mark (6 + 5 + 3 = 14%), so
 * the R31 warning has a real contract to fire on. Two variations sit
 * SUBMITTED waiting for somebody to decide them, one has come back RETURNED
 * with comments and one was REJECTED outright.
 */
export interface SeedVariation {
  projectRef: string;
  number: number;
  descriptionEl: string;
  reason: "CLIENT_CHANGE" | "SITE_CONDITION" | "DESIGN_ERROR" | "STATUTORY" | "OTHER";
  valuePct: number;
  timeImpactDays: number;
  status: "DRAFT" | "SUBMITTED" | "APPROVED" | "RETURNED" | "REJECTED";
  commentEl: string | null;
}

export const seedVariations: SeedVariation[] = [
  {
    projectRef: "PRJ-031",
    number: 1,
    descriptionEl: "Αντικατάσταση δικτύου αποχέτευσης που βρέθηκε διαβρωμένο κατά τις καθαιρέσεις",
    reason: "SITE_CONDITION",
    valuePct: 6,
    timeImpactDays: 21,
    status: "APPROVED",
    commentEl: null,
  },
  {
    projectRef: "PRJ-031",
    number: 2,
    descriptionEl: "Προσθήκη πυράντοχων θυρών μετά από υπόδειξη της Πυροσβεστικής Υπηρεσίας",
    reason: "STATUTORY",
    valuePct: 5,
    timeImpactDays: 14,
    status: "APPROVED",
    commentEl: null,
  },
  {
    projectRef: "PRJ-031",
    number: 3,
    descriptionEl: "Ενίσχυση ηλεκτρικής παροχής για τον νέο εξοπλισμό του θαλάμου",
    reason: "CLIENT_CHANGE",
    valuePct: 3,
    timeImpactDays: 7,
    status: "APPROVED",
    commentEl: null,
  },
  {
    projectRef: "PRJ-031",
    number: 4,
    descriptionEl: "Αναβάθμιση δαπέδων σε αντιστατικό υλικό στους χώρους επεμβάσεων",
    reason: "CLIENT_CHANGE",
    valuePct: 2,
    timeImpactDays: 10,
    status: "SUBMITTED",
    commentEl: null,
  },
  {
    projectRef: "PRJ-031",
    number: 5,
    descriptionEl: "Πρόσθετες εργασίες στεγανοποίησης δώματος",
    reason: "DESIGN_ERROR",
    valuePct: 1.5,
    timeImpactDays: 5,
    status: "RETURNED",
    commentEl: "Στείλτε αναλυτική προμέτρηση και φωτογραφίες πριν προχωρήσουμε στην έγκριση.",
  },
  {
    projectRef: "PRJ-036",
    number: 1,
    descriptionEl: "Αντικατάσταση σωληνώσεων ιατρικών αερίων σε τμήμα του ορόφου",
    reason: "SITE_CONDITION",
    valuePct: 4,
    timeImpactDays: 18,
    status: "SUBMITTED",
    commentEl: null,
  },
  {
    projectRef: "PRJ-036",
    number: 2,
    descriptionEl: "Προμήθεια εφεδρικής μονάδας αδιάλειπτης παροχής πέραν της σύμβασης",
    reason: "CLIENT_CHANGE",
    valuePct: 9,
    timeImpactDays: 30,
    status: "REJECTED",
    commentEl: "Ο εξοπλισμός καλύπτεται από χωριστή σύμβαση προμήθειας και δεν εντάσσεται εδώ.",
  },
  {
    projectRef: "PRJ-041",
    number: 1,
    descriptionEl: "Τακτοποίηση ποσοτήτων μόνωσης σύμφωνα με την τελική επιμέτρηση",
    reason: "OTHER",
    valuePct: 4,
    timeImpactDays: 0,
    status: "APPROVED",
    commentEl: null,
  },
];

/**
 * The one contract whose performance bond has been allowed to lapse while the
 * works are still running, so the R31 bond warning has something to fire on.
 * A fixed date, not "a while ago": the seed has to look the same on every
 * machine and on every run.
 */
export const seedExpiredBond = { projectRef: "PRJ-036", bondExpiry: "2026-06-30" };


// ------------------------------------------------------------------- M1 --
// The site log fixtures (R09, R12, R35). Every one of them exists so a screen
// or a rule has something real to work on: an RFI in each state with one
// breached and one red, a site instruction with cost impact that nobody has
// priced, twelve handover defects across three finished contracts covering
// all four NHS ERIC bands with two of them past their liability date, and
// three inspection defects that belong to a unit and to nothing else.
//
// Figures are obviously fake. Nothing here is patient data: a defect
// describes a room or a piece of plant, never a person.

/**
 * An RFI as the fixture says it is. The dates are relative to the moment the
 * seed runs, because the SLA band is a fact about the clock: an RFI pinned to
 * a fixed date would be GREEN in October and BREACHED by Christmas. `slaDays`
 * is the promise, `raisedHoursAgo` is how long ago the question was asked,
 * and `answeredHoursAgo` is null while it is still open.
 */
export interface SeedRfi {
  /** 1..n within the contract, the number the API would have allocated. */
  number: number;
  questionEl: string;
  answerEl: string | null;
  slaDays: number;
  raisedHoursAgo: number;
  answeredHoursAgo: number | null;
  status: "OPEN" | "ANSWERED" | "CLOSED";
}

/** Every seeded contract gets these two: one settled, one running green. */
export const seedRfisEveryContract: SeedRfi[] = [
  {
    number: 1,
    questionEl: "Ποια στάθμη τελειωμένου δαπέδου ισχύει στον διάδρομο του ισογείου;",
    answerEl: "Ισχύει η στάθμη του αρχιτεκτονικού σχεδίου, αναθεώρηση Γ.",
    slaDays: 7,
    raisedHoursAgo: 30 * 24,
    answeredHoursAgo: 26 * 24,
    status: "CLOSED",
  },
  {
    number: 2,
    questionEl: "Επιβεβαιώνετε τον τύπο των πυράντοχων θυρών στον θάλαμο Α1;",
    answerEl: null,
    slaDays: 7,
    // Four days of seven still to run: comfortably above half, so GREEN.
    raisedHoursAgo: 3 * 24,
    answeredHoursAgo: null,
    status: "OPEN",
  },
];

/**
 * The third RFI, on two nominated contracts only. One has run out of time and
 * one is nearly out of it, so `slaState` has a BREACHED and a RED to show
 * without every contract in the register shouting at once.
 */
export const seedRfiBreached = {
  projectRef: "PRJ-036",
  rfi: {
    number: 3,
    questionEl: "Πώς αντιμετωπίζεται η διαφορά υψομέτρου που βρέθηκε στη θεμελίωση;",
    answerEl: null,
    slaDays: 7,
    // Ten days on a seven-day promise: the clock ran out three days ago.
    raisedHoursAgo: 10 * 24,
    answeredHoursAgo: null,
    status: "OPEN",
  } as SeedRfi,
};

export const seedRfiRed = {
  projectRef: "PRJ-034",
  rfi: {
    number: 3,
    questionEl: "Ποιος είναι ο τελικός χρωματολόγιος κατάλογος για τους θαλάμους;",
    answerEl: null,
    slaDays: 7,
    // Eight hours left of a hundred and sixty-eight: under a tenth, so RED.
    raisedHoursAgo: 160,
    answeredHoursAgo: null,
    status: "OPEN",
  } as SeedRfi,
};

export interface SeedSiteInstruction {
  number: number;
  textEl: string;
  costImpactFlag: boolean;
}

/** Every seeded contract gets one instruction that costs nothing. */
export const seedInstructionEveryContract: SeedSiteInstruction = {
  number: 1,
  textEl: "Μεταφέρετε τον χώρο φύλαξης υλικών στον βόρειο περιβάλλοντα χώρο.",
  costImpactFlag: false,
};

/**
 * Three contracts also carry an instruction with cost impact that nobody has
 * turned into a variation yet, which is what the fourth contract warning
 * fires on (R09, R31). Three and not fourteen: the warning has to be worth
 * reading when it appears.
 */
export const seedInstructionCostImpact = {
  projectRefs: ["PRJ-031", "PRJ-034", "PRJ-039"],
  instruction: {
    number: 2,
    textEl: "Προσθέστε δεύτερη σειρά ηχομονωτικών πάνελ στον θάλαμο μηχανημάτων.",
    costImpactFlag: true,
  } as SeedSiteInstruction,
};

export interface SeedDefect {
  /** Unique across the fixture: it is what makes the re-run idempotent. */
  descriptionEl: string;
  riskBand: "HIGH" | "SIGNIFICANT" | "MODERATE" | "LOW";
  estimatedCost: number | null;
  status: "OPEN" | "IN_PROGRESS" | "CLOSED";
  funded: boolean;
}

/**
 * Twelve handover defects over three finished contracts, four each, one per
 * risk band (R12, R35). The two contracts whose liability period has already
 * ended keep one defect open apiece — those are the two the portfolio calls
 * out in red, and the rest on them are closed, which is what a finished
 * handover normally looks like.
 */
export const seedHandoverDefects: { projectRef: string; defects: SeedDefect[] }[] = [
  {
    // Liability runs to 2026-11-18: still inside it, so nothing is overdue.
    projectRef: "PRJ-039",
    defects: [
      {
        descriptionEl: "Διαρροή στη μόνωση οροφής του χώρου του τομογράφου",
        riskBand: "HIGH",
        estimatedCost: 18500,
        status: "OPEN",
        // The one defect in the fixture that a capital project is paying for.
        funded: true,
      },
      {
        descriptionEl: "Αστοχία στεγάνωσης στο δάπεδο του προθαλάμου τομογραφίας",
        riskBand: "SIGNIFICANT",
        estimatedCost: 7400,
        status: "IN_PROGRESS",
        funded: false,
      },
      {
        descriptionEl: "Ελλιπής σήμανση εξόδου κινδύνου στον διάδρομο τομογραφίας",
        riskBand: "MODERATE",
        estimatedCost: 1200,
        status: "OPEN",
        funded: false,
      },
      {
        descriptionEl: "Φθορές βαφής στον προθάλαμο αναμονής τομογραφίας",
        riskBand: "LOW",
        estimatedCost: 450,
        status: "CLOSED",
        funded: false,
      },
    ],
  },
  {
    // Liability ended on 2025-08-22, so the one still open is overdue.
    projectRef: "PRJ-041",
    defects: [
      {
        descriptionEl: "Θόρυβος και δόνηση στον μηχανισμό του ανελκυστήρα 2",
        riskBand: "HIGH",
        estimatedCost: 22000,
        status: "OPEN",
        funded: false,
      },
      {
        descriptionEl: "Απόκλιση στάθμης στάσης του ανελκυστήρα 1",
        riskBand: "SIGNIFICANT",
        estimatedCost: 5600,
        status: "CLOSED",
        funded: false,
      },
      {
        descriptionEl: "Ελαττωματικό μπουτόν κλήσης ανελκυστήρα στον δεύτερο όροφο",
        riskBand: "MODERATE",
        estimatedCost: 900,
        status: "CLOSED",
        funded: false,
      },
      {
        descriptionEl: "Χαραγές στην επένδυση του θαλάμου του ανελκυστήρα 3",
        riskBand: "LOW",
        estimatedCost: null,
        status: "CLOSED",
        funded: false,
      },
    ],
  },
  {
    // Liability ended on 2025-11-25, so the one still in hand is overdue.
    projectRef: "PRJ-042",
    defects: [
      {
        descriptionEl: "Ανεπαρκής παροχή ιατρικών αερίων στην κλίνη 4 της ΜΕΘ",
        riskBand: "HIGH",
        estimatedCost: 31000,
        status: "IN_PROGRESS",
        funded: false,
      },
      {
        descriptionEl: "Αστάθεια θερμοκρασίας στο κλιματιστικό συγκρότημα της ΜΕΘ",
        riskBand: "SIGNIFICANT",
        estimatedCost: 12800,
        status: "CLOSED",
        funded: false,
      },
      {
        descriptionEl: "Ελλιπής στεγανοποίηση διελεύσεων καλωδίων στη ΜΕΘ",
        riskBand: "MODERATE",
        estimatedCost: 2100,
        status: "CLOSED",
        funded: false,
      },
      {
        descriptionEl: "Φθαρμένα αρμοκάλυπτρα δαπέδου στον διάδρομο της ΜΕΘ",
        riskBand: "LOW",
        estimatedCost: 700,
        status: "CLOSED",
        funded: false,
      },
    ],
  },
];

/**
 * Three defects found on inspection rounds that belong to a unit and to
 * nothing else — no contract, no project, no due date. This is the shape the
 * technician's offline capture produces (CAPEX-01 §2, §8) and the reason the
 * defect table carries its own org unit.
 */
export const seedInspectionDefects: { orgUnitId: string; defect: SeedDefect }[] = [
  {
    orgUnitId: "nicosia-general",
    defect: {
      descriptionEl: "Σκουριά στη βάση του εφεδρικού ηλεκτροπαραγωγού ζεύγους",
      riskBand: "SIGNIFICANT",
      estimatedCost: 4300,
      status: "OPEN",
      funded: false,
    },
  },
  {
    orgUnitId: "troodos",
    defect: {
      descriptionEl: "Ρωγμές στο δάπεδο του μηχανοστασίου ψύξης",
      riskBand: "MODERATE",
      estimatedCost: 2600,
      status: "OPEN",
      funded: false,
    },
  },
  {
    orgUnitId: "pfy",
    defect: {
      descriptionEl: "Διάβρωση σωληνώσεων ζεστού νερού στο κέντρο υγείας",
      riskBand: "HIGH",
      estimatedCost: 9800,
      status: "IN_PROGRESS",
      funded: false,
    },
  },
];

/** Which project the one funded handover defect is funded from. */
export const seedFundedDefect = {
  descriptionEl: "Διαρροή στη μόνωση οροφής του χώρου του τομογράφου",
  targetProjectRef: "PRJ-035",
};

// ------------------------------------------------------------------- M3 --
// Διακοπές συστήματος και άδειες εργασίας (R19–R25). ADR-0026.
//
// NO PATIENT DATA: every figure below is a room, a system, a time or a staff
// name. Nothing here says anything about anybody in a bed.

/**
 * The controls each class **adds** to the class below it (ASHE ICRA 2.0,
 * 2022, Table 4). They are cumulative in the standard and cumulative here:
 * Class IV is everything Class III asks for plus an anteroom and the rest,
 * which is why `icraControls` concatenates rather than replaces.
 *
 * FLAG — these are a faithful local rendering of ICRA 2.0's precautions and
 * they are **not yet the ΟΚΥπΥ edition**. CAPEX-01 §6.2: «ΟΚΥπΥ Infection
 * Control approves the local edition and can amend it without a release.»
 * Until the Επιτροπή Ελέγχου Λοιμώξεων has been through them the seeded
 * version carries that in `notesEl`, and the way to change them is a new
 * version through POST /icra/matrix/versions, never an edit here.
 */
const CONTROLS_BY_LEVEL: Record<IcraClass, IcraControl[]> = {
  I: [
    {
      id: "I-01",
      textEl: "Εκτελέστε την εργασία με μεθόδους που περιορίζουν τη σκόνη.",
      textEn: "Use work methods that keep dust to a minimum.",
      phase: "DURING",
    },
    {
      id: "I-02",
      textEl: "Επανατοποθετήστε αμέσως κάθε πλακίδιο ψευδοροφής που ανοίξατε.",
      textEn: "Put back every ceiling tile you open as soon as you finish with it.",
      phase: "DURING",
    },
    {
      id: "I-03",
      textEl: "Καθαρίστε τον χώρο και απομακρύνετε υλικά και εργαλεία.",
      textEn: "Clean the area and take the materials and tools away.",
      phase: "ON_COMPLETION",
    },
  ],
  II: [
    {
      id: "II-01",
      textEl: "Διαβρέχετε τις επιφάνειες που κόβετε, ώστε να μη σηκώνεται σκόνη.",
      textEn: "Wet the surfaces you cut so that dust does not lift.",
      phase: "DURING",
    },
    {
      id: "II-02",
      textEl: "Σφραγίστε με ταινία τις πόρτες και τα ανοίγματα προς τους διπλανούς χώρους.",
      textEn: "Tape the doors and any openings into the neighbouring areas shut.",
      phase: "DURING",
    },
    {
      id: "II-03",
      textEl: "Κλείστε και καλύψτε τα στόμια αερισμού μέσα στον χώρο εργασίας.",
      textEn: "Close and cover the ventilation grilles inside the work area.",
      phase: "DURING",
    },
    {
      id: "II-04",
      textEl: "Μεταφέρετε τα μπάζα σε κλειστά δοχεία ή σε σφραγισμένες σακούλες.",
      textEn: "Move debris in closed containers or sealed bags.",
      phase: "DURING",
    },
    {
      id: "II-05",
      textEl:
        "Σκουπίστε τις επιφάνειες με υγρό πανί και καθαρίστε το δάπεδο με σκούπα φίλτρου HEPA.",
      textEn: "Wipe the surfaces down and vacuum the floor with a HEPA-filtered vacuum.",
      phase: "ON_COMPLETION",
    },
    {
      id: "II-06",
      textEl: "Ανοίξτε ξανά τα στόμια αερισμού και βεβαιωθείτε ότι λειτουργούν.",
      textEn: "Reopen the ventilation grilles and check that they are working.",
      phase: "ON_COMPLETION",
    },
  ],
  III: [
    {
      id: "III-01",
      textEl: "Στήστε στεγανό φράγμα σκόνης από άκαμπτο υλικό πριν ξεκινήσει η εργασία.",
      textEn: "Put up a sealed rigid dust barrier before the work starts.",
      phase: "DURING",
    },
    {
      id: "III-02",
      textEl:
        "Διατηρήστε αρνητική πίεση στον χώρο εργασίας με μονάδα HEPA σε συνεχή λειτουργία.",
      textEn: "Hold the work area under negative pressure with a HEPA unit running continuously.",
      phase: "DURING",
    },
    {
      id: "III-03",
      textEl: "Σφραγίστε τα παράθυρα, τις πόρτες και τα περάσματα σωληνώσεων του χώρου.",
      textEn: "Seal the windows, the doors and the pipe penetrations of the area.",
      phase: "DURING",
    },
    {
      id: "III-04",
      textEl: "Απομονώστε το σύστημα κλιματισμού που εξυπηρετεί τον χώρο εργασίας.",
      textEn: "Isolate the air-handling system that serves the work area.",
      phase: "DURING",
    },
    {
      id: "III-05",
      textEl: "Φοράτε τα μέσα ατομικής προστασίας και βγάλτε τα πριν βγείτε από τον χώρο.",
      textEn: "Wear the protective equipment and take it off before you leave the area.",
      phase: "DURING",
    },
    {
      id: "III-06",
      textEl:
        "Μεταφέρετε τα απορρίμματα από διαδρομή που δεν περνά από κλινικούς χώρους.",
      textEn: "Route the waste out along a way that does not pass through clinical areas.",
      phase: "DURING",
    },
    {
      id: "III-07",
      textEl: "Αφαιρέστε το φράγμα με προσοχή, ώστε να μη διασπαρεί σκόνη.",
      textEn: "Take the barrier down carefully so that no dust is spread.",
      phase: "ON_COMPLETION",
    },
    {
      id: "III-08",
      textEl: "Καθαρίστε και απολυμάνετε όλες τις επιφάνειες του χώρου.",
      textEn: "Clean and disinfect every surface in the area.",
      phase: "ON_COMPLETION",
    },
    {
      id: "III-09",
      textEl: "Ελέγξτε τη ζύγιση του αέρα και επαναφέρετε το σύστημα κλιματισμού.",
      textEn: "Check the air balance and put the air-handling system back into service.",
      phase: "ON_COMPLETION",
    },
    {
      id: "III-10",
      textEl:
        "Ζητήστε επιθεώρηση από την Επιτροπή Ελέγχου Λοιμώξεων πριν παραδώσετε τον χώρο.",
      textEn: "Ask Infection Control to inspect the area before you hand it back.",
      phase: "ON_COMPLETION",
    },
  ],
  IV: [
    {
      id: "IV-01",
      textEl: "Κατασκευάστε προθάλαμο στην είσοδο του χώρου εργασίας.",
      textEn: "Build an anteroom at the entrance to the work area.",
      phase: "DURING",
    },
    {
      id: "IV-02",
      textEl: "Το προσωπικό αλλάζει ρούχα στον προθάλαμο, μπαίνοντας και βγαίνοντας.",
      textEn: "Staff change clothing in the anteroom, both on the way in and on the way out.",
      phase: "DURING",
    },
    {
      id: "IV-03",
      textEl:
        "Καλύψτε με υγρά πατάκια τη διαδρομή εξόδου και αλλάξτε τα όταν γεμίσουν σκόνη.",
      textEn: "Lay tacky mats along the way out and change them when they fill with dust.",
      phase: "DURING",
    },
    {
      id: "IV-04",
      textEl:
        "Ενημερώστε τον υπεύθυνο του κλινικού χώρου πριν από κάθε εργασία που κάνει θόρυβο ή σκόνη.",
      textEn: "Tell the clinical area's manager before any work that makes noise or dust.",
      phase: "DURING",
    },
    {
      id: "IV-05",
      textEl: "Καθαρίστε τον χώρο κάθε ημέρα, με υγρό καθαρισμό και σκούπα HEPA.",
      textEn: "Clean the area every day, with wet cleaning and a HEPA vacuum.",
      phase: "DURING",
    },
    {
      id: "IV-06",
      textEl:
        "Πριν παραδώσετε τον χώρο, λάβετε γραπτή αποδοχή από την Επιτροπή Ελέγχου Λοιμώξεων.",
      textEn: "Get Infection Control's written acceptance before you hand the area back.",
      phase: "ON_COMPLETION",
    },
  ],
  V: [
    {
      id: "V-01",
      textEl: "Μεταφέρετε τους διπλανούς κλινικούς χώρους σε άλλη πτέρυγα πριν ξεκινήσετε.",
      textEn: "Move the neighbouring clinical areas to another wing before you start.",
      phase: "DURING",
    },
    {
      id: "V-02",
      textEl: "Κρατήστε τη μονάδα HEPA σε λειτουργία όλο το εικοσιτετράωρο.",
      textEn: "Keep the HEPA unit running round the clock.",
      phase: "DURING",
    },
    {
      id: "V-03",
      textEl:
        "Ελέγχετε καθημερινά την αρνητική πίεση και καταγράφετε τη μέτρηση στο ημερολόγιο.",
      textEn: "Check the negative pressure daily and write the reading in the log.",
      phase: "DURING",
    },
    {
      id: "V-04",
      textEl:
        "Κάντε δειγματοληψία αέρα και παραδώστε τον χώρο μόνο όταν το αποτέλεσμα είναι αποδεκτό.",
      textEn: "Take air samples and hand the area back only when the result is acceptable.",
      phase: "ON_COMPLETION",
    },
  ],
};

const CLASS_LADDER: IcraClass[] = ["I", "II", "III", "IV", "V"];

/** Every control of this class: its own, and everything the classes below ask for. */
export function icraControls(icraClass: IcraClass): IcraControl[] {
  const upTo = CLASS_LADDER.slice(0, CLASS_LADDER.indexOf(icraClass) + 1);
  const all = upTo.flatMap((level) => CONTROLS_BY_LEVEL[level]);
  // DURING first, then what has to happen before the area goes back.
  return [
    ...all.filter((control) => control.phase === "DURING"),
    ...all.filter((control) => control.phase === "ON_COMPLETION"),
  ];
}

/**
 * The sixteen cells, activity type × patient risk group → class of
 * precautions. ASHE ICRA 2.0 (2022) Table 3, as CAPEX-01 §2 has it, and the
 * two rules that section calls out by name are in here as data:
 *
 *   «Type C in a high-risk area is Class IV, not III»  → HIGH × C = IV.
 *   «Class II is never valid for construction or renovation» — which is not
 *   a cell at all. It is a refusal the engine applies on top of whichever
 *   cell is found, because it depends on the kind of work and the matrix
 *   does not know that.
 */
export const seedIcraGrid: Record<PatientRiskGroup, Record<IcraActivityType, IcraClass>> = {
  LOW: { A: "I", B: "II", C: "II", D: "III" },
  MEDIUM: { A: "I", B: "II", C: "III", D: "IV" },
  HIGH: { A: "I", B: "II", C: "IV", D: "IV" },
  HIGHEST: { A: "II", B: "III", C: "IV", D: "V" },
};

export const seedIcraMatrixVersion = {
  id: "OKYPY-ICRA-2.0-2026.1",
  basedOn: "ASHE ICRA 2.0 (2022)",
  effectiveFrom: "2026-01-01",
  approvedByName: null as string | null,
  // CAPEX-01 §6.2: the local edition is Infection Control's to approve. The
  // seeded one is the standard, rendered into Greek, waiting for them.
  notesEl: "Προς επικύρωση από την Επιτροπή Ελέγχου Λοιμώξεων",
};

export const seedIcraCells: IcraMatrixCell[] = (
  ["LOW", "MEDIUM", "HIGH", "HIGHEST"] as PatientRiskGroup[]
).flatMap((riskGroup) =>
  (["A", "B", "C", "D"] as IcraActivityType[]).map((activityType) => ({
    activityType,
    riskGroup,
    icraClass: seedIcraGrid[riskGroup][activityType],
    controls: icraControls(seedIcraGrid[riskGroup][activityType]),
  })),
);

// ------------------------------------------------- a second unit's estate --

// Λάρνακα gets a building of its own so M3 has two hospitals to clash
// between (§6.7) and so the disruption calendar has more than one column.
export const seedLarnacaBuilding = {
  orgUnitId: "larnaca-general",
  code: "LAR-A",
  nameEl: "Κτίριο Α — Νέα Πτέρυγα",
  grossAreaM2: "12600.00",
  yearBuilt: 2011,
  storeys: 2,
  floors: [
    {
      code: "00",
      nameEl: "Ισόγειο",
      level: 0,
      areas: [
        {
          code: "PLT-01",
          nameEl: "Μηχανοστάσιο",
          areaType: "PLANT" as const,
          patientRiskGroup: "LOW" as const,
          costCentre: "CC-LAR-TEC",
          beds: null,
        },
        {
          code: "OPD-01",
          nameEl: "Εξωτερικά Ιατρεία",
          areaType: "OPD" as const,
          patientRiskGroup: "MEDIUM" as const,
          costCentre: "CC-LAR-OPD",
          beds: null,
        },
      ],
    },
    {
      code: "01",
      nameEl: "Πρώτος όροφος",
      level: 1,
      areas: [
        {
          code: "THE-01",
          nameEl: "Χειρουργείο 1",
          areaType: "THEATRE" as const,
          patientRiskGroup: "HIGHEST" as const,
          costCentre: "CC-LAR-THE",
          beds: null,
        },
        {
          code: "WRD-01",
          nameEl: "Θάλαμος Β1",
          areaType: "WARD" as const,
          patientRiskGroup: "HIGH" as const,
          costCentre: "CC-LAR-WRD",
          beds: 18,
        },
      ],
    },
  ],
};

// ------------------------------------------------------- the system feeds --

/**
 * R19, §6.1 — what each riser and board serves, until M4's asset register
 * carries it (ADR-0026). Areas are named by their code, because the seed does
 * not know the uuids until it has written them.
 */
export interface SeedSystemFeed {
  orgUnitId: string;
  system: PermitSystem;
  /** Area code, or null for a feed that serves the whole unit. */
  sourceAreaCode: string | null;
  servesAreaCodes: string[];
  labelEl: string;
}

export const seedSystemFeeds: SeedSystemFeed[] = [
  {
    orgUnitId: "nicosia-general",
    system: "MEDICAL_GAS",
    sourceAreaCode: "PLT-01",
    servesAreaCodes: ["ICU-01", "THE-01"],
    labelEl: "Στήλη ιατρικών αερίων Α — εξυπηρετεί ΜΕΘ και χειρουργεία",
  },
  {
    orgUnitId: "nicosia-general",
    system: "ELECTRICAL",
    sourceAreaCode: null,
    servesAreaCodes: ["OPD-01", "PLT-01", "OFF-01", "THE-01", "ICU-01", "WRD-01"],
    labelEl: "Κεντρικός πίνακας χαμηλής τάσης — εξυπηρετεί όλο το κτίριο",
  },
  {
    orgUnitId: "nicosia-general",
    system: "HVAC",
    sourceAreaCode: "PLT-01",
    servesAreaCodes: ["THE-01"],
    labelEl: "Κλιματιστική μονάδα ΚΚΜ-1 — εξυπηρετεί τα χειρουργεία",
  },
  {
    orgUnitId: "larnaca-general",
    system: "MEDICAL_GAS",
    sourceAreaCode: "PLT-01",
    servesAreaCodes: ["THE-01", "WRD-01"],
    labelEl: "Στήλη ιατρικών αερίων — εξυπηρετεί χειρουργείο και θάλαμο",
  },
  {
    orgUnitId: "larnaca-general",
    system: "ELECTRICAL",
    sourceAreaCode: null,
    servesAreaCodes: ["PLT-01", "OPD-01", "THE-01", "WRD-01"],
    labelEl: "Κεντρικός πίνακας χαμηλής τάσης — εξυπηρετεί όλο το κτίριο",
  },
];

// ------------------------------------------------------- who approves what --

/** §6.4: a capacity somebody holds for a whole unit. */
export interface SeedUnitApprover {
  email: string;
  orgUnitId: string;
  approvalRole: ApprovalRole;
}

/** §6.4 and §9: a capacity somebody holds over one room. */
export interface SeedAreaOwner {
  email: string;
  orgUnitId: string;
  areaCode: string;
  approvalRole: ApprovalRole;
}

export const seedUnitApprovers: SeedUnitApprover[] = [
  // The M3 definition of done is Infection Control approving a real Class IV
  // permit, so the Infection Control officer of Λευκωσία is the seeded
  // clinical approver.
  { email: "clinical.nicosia@ecapital.test", orgUnitId: "nicosia-general", approvalRole: "INFECTION_CONTROL" },
  { email: "nursing.nicosia@ecapital.test", orgUnitId: "nicosia-general", approvalRole: "NURSING" },
  { email: "director.nicosia@ecapital.test", orgUnitId: "nicosia-general", approvalRole: "HOSPITAL_DIRECTOR" },
  // The head of estates answers the TECHNICAL line always (§6.4) and the
  // SAFETY one when ILSM is required (ASSUMPTION, ADR-0026).
  { email: "estates.nicosia@ecapital.test", orgUnitId: "nicosia-general", approvalRole: "TECHNICAL" },
  { email: "estates.nicosia@ecapital.test", orgUnitId: "nicosia-general", approvalRole: "SAFETY" },
  { email: "estates.larnaca@ecapital.test", orgUnitId: "larnaca-general", approvalRole: "TECHNICAL" },
  // ADR-0039: the Larnaca technical and safety approver, after the estates
  // head so the TECHNICAL line still resolves to her first (the oldest
  // appointment wins), and to him when she is the requester.
  { email: "technical.larnaca@ecapital.test", orgUnitId: "larnaca-general", approvalRole: "TECHNICAL" },
  { email: "technical.larnaca@ecapital.test", orgUnitId: "larnaca-general", approvalRole: "SAFETY" },
];

export const seedAreaOwners: SeedAreaOwner[] = [
  {
    email: "clinical.nicosia@ecapital.test",
    orgUnitId: "nicosia-general",
    areaCode: "THE-01",
    approvalRole: "WARD_MANAGER",
  },
  {
    email: "clinical.nicosia@ecapital.test",
    orgUnitId: "nicosia-general",
    areaCode: "ICU-01",
    approvalRole: "WARD_MANAGER",
  },
];

// ---------------------------------------------------------- the permits --

/**
 * Six permits at Λευκωσία across the states a screen has to draw, plus one
 * at Λάρνακα that clashes with another on the same system (§6.7, §15's «5
 * permits at different states so every screen has something in it»).
 *
 * Windows are relative to the seed run, in days from now, so a seeded
 * database is always «one starting tomorrow, one running, one overdue»
 * whenever somebody loads it.
 */
export interface SeedPermit {
  key: string;
  orgUnitId: string;
  titleEl: string;
  descriptionEl: string;
  workKind: "CONSTRUCTION" | "RENOVATION" | "MAINTENANCE" | "INSPECTION" | "OTHER";
  systems: PermitSystem[];
  /** Area codes the engineer picked; the impact resolver adds the rest. */
  areaCodes: string[];
  activityType: IcraActivityType;
  ilsmTriggers: IlsmTrigger[];
  startInHours: number;
  endInHours: number;
  requestedByEmail: string;
  /** Where the seed leaves it. */
  target: "DRAFT" | "CLINICAL_REVIEW" | "APPROVED" | "ACTIVE" | "BREACH" | "CLOSED";
  contingencyPlanEl: string | null;
}

export const seedPermits: SeedPermit[] = [
  {
    key: "draft",
    orgUnitId: "nicosia-general",
    titleEl: "Αντικατάσταση φωτιστικών στα εξωτερικά ιατρεία",
    descriptionEl:
      "Αντικατάσταση των φωτιστικών σωμάτων του διαδρόμου, με διακοπή ρεύματος δύο ωρών.",
    workKind: "MAINTENANCE",
    systems: ["ELECTRICAL"],
    areaCodes: ["OPD-01"],
    activityType: "B",
    ilsmTriggers: [],
    startInHours: 24 * 10,
    endInHours: 24 * 10 + 4,
    requestedByEmail: "engineer.nicosia@ecapital.test",
    target: "DRAFT",
    contingencyPlanEl: "Εφεδρικός φωτισμός από τη γεννήτρια σε όλη τη διάρκεια.",
  },
  {
    // The M3 definition of done: «Infection Control approves a real Class IV
    // permit in the system». Medical gas at Λευκωσία takes the riser, so the
    // theatre and the ICU come in directly and indirectly.
    key: "class-four",
    orgUnitId: "nicosia-general",
    titleEl: "Διακοπή ιατρικών αερίων για αντικατάσταση βαλβίδων",
    descriptionEl:
      "Αντικατάσταση των βαλβίδων απομόνωσης της στήλης ιατρικών αερίων στο μηχανοστάσιο.",
    workKind: "RENOVATION",
    systems: ["MEDICAL_GAS"],
    areaCodes: ["PLT-01", "THE-01"],
    activityType: "C",
    ilsmTriggers: [],
    startInHours: 24 * 14,
    endInHours: 24 * 14 + 8,
    requestedByEmail: "engineer.nicosia@ecapital.test",
    target: "CLINICAL_REVIEW",
    contingencyPlanEl:
      "Φιάλες οξυγόνου στον θάλαμο και στη ΜΕΘ, με τεχνικό σε ετοιμότητα στο μηχανοστάσιο.",
  },
  {
    key: "approved",
    orgUnitId: "nicosia-general",
    titleEl: "Καθαρισμός αεραγωγών χειρουργείου",
    descriptionEl: "Καθαρισμός και απολύμανση των αεραγωγών της κλιματιστικής μονάδας ΚΚΜ-1.",
    workKind: "MAINTENANCE",
    systems: ["HVAC"],
    areaCodes: ["PLT-01"],
    activityType: "B",
    ilsmTriggers: [],
    startInHours: 24,
    endInHours: 24 + 6,
    requestedByEmail: "engineer.nicosia@ecapital.test",
    target: "APPROVED",
    contingencyPlanEl: "Το χειρουργείο μένει εκτός προγράμματος για τη διάρκεια της εργασίας.",
  },
  {
    key: "active",
    orgUnitId: "nicosia-general",
    titleEl: "Επισκευή δικτύου νερού στον θάλαμο Α1",
    descriptionEl: "Αντικατάσταση τμήματος του δικτύου κρύου νερού στον θάλαμο.",
    workKind: "MAINTENANCE",
    systems: ["WATER"],
    areaCodes: ["WRD-01"],
    activityType: "B",
    ilsmTriggers: [],
    startInHours: -2,
    endInHours: 6,
    requestedByEmail: "engineer.nicosia@ecapital.test",
    target: "ACTIVE",
    contingencyPlanEl: "Εμφιαλωμένο νερό στον θάλαμο και χρήση του διπλανού λουτρού.",
  },
  {
    key: "breach",
    orgUnitId: "nicosia-general",
    titleEl: "Έλεγχος πυρανίχνευσης στα γραφεία",
    descriptionEl:
      "Ετήσιος έλεγχος του βρόχου πυρανίχνευσης, με προσωρινή απενεργοποίηση της ζώνης.",
    workKind: "INSPECTION",
    systems: ["FIRE"],
    areaCodes: ["OFF-01"],
    activityType: "A",
    ilsmTriggers: ["FIRE_DETECTION"],
    startInHours: -48,
    endInHours: -24,
    requestedByEmail: "engineer.nicosia@ecapital.test",
    target: "BREACH",
    contingencyPlanEl: "Περιπολία πυρασφάλειας κάθε ώρα όσο η ζώνη είναι εκτός.",
  },
  {
    key: "closed",
    orgUnitId: "nicosia-general",
    titleEl: "Αντικατάσταση πίνακα στο μηχανοστάσιο",
    descriptionEl: "Αντικατάσταση του υποπίνακα του μηχανοστασίου.",
    workKind: "MAINTENANCE",
    systems: ["ELECTRICAL"],
    areaCodes: ["PLT-01"],
    activityType: "B",
    ilsmTriggers: [],
    startInHours: -24 * 20,
    endInHours: -24 * 20 + 8,
    requestedByEmail: "engineer.nicosia@ecapital.test",
    target: "CLOSED",
    contingencyPlanEl: "Τροφοδοσία από τον εφεδρικό πίνακα σε όλη τη διάρκεια.",
  },
  {
    // §6.7: two permits on the same system, in the same unit, at the same
    // time. The second one carries the warning.
    key: "larnaca-a",
    orgUnitId: "larnaca-general",
    titleEl: "Διακοπή ιατρικών αερίων για δοκιμή πίεσης",
    descriptionEl: "Δοκιμή πίεσης στη στήλη ιατρικών αερίων.",
    workKind: "INSPECTION",
    systems: ["MEDICAL_GAS"],
    areaCodes: ["PLT-01"],
    activityType: "A",
    ilsmTriggers: [],
    startInHours: 24 * 7,
    endInHours: 24 * 7 + 6,
    requestedByEmail: "engineer.larnaca@ecapital.test",
    target: "CLINICAL_REVIEW",
    contingencyPlanEl: "Φιάλες οξυγόνου στο χειρουργείο για τη διάρκεια της δοκιμής.",
  },
  {
    key: "larnaca-b",
    orgUnitId: "larnaca-general",
    titleEl: "Αντικατάσταση ρυθμιστή ιατρικών αερίων",
    descriptionEl: "Αντικατάσταση του ρυθμιστή πίεσης στη γραμμή των ιατρικών αερίων.",
    workKind: "MAINTENANCE",
    systems: ["MEDICAL_GAS"],
    areaCodes: ["PLT-01"],
    activityType: "A",
    ilsmTriggers: [],
    startInHours: 24 * 7 + 2,
    endInHours: 24 * 7 + 10,
    requestedByEmail: "engineer.larnaca@ecapital.test",
    target: "CLINICAL_REVIEW",
    contingencyPlanEl: "Φιάλες οξυγόνου στο χειρουργείο για τη διάρκεια της εργασίας.",
  },
];

// ------------------------------------------------------ M4, the assets --

/**
 * Πάγια — the asset register the M4 seed writes (R26–R30, R45, CAPEX-01 §15).
 *
 * Twenty-five assets across Nicosia General and Larnaca General: the
 * air-handling units with their fans under them, the chillers, the
 * medical-gas manifold that feeds the ICU and the theatres, the LV main board
 * that feeds the building, a lift, a fire panel, two biomedical items (R45)
 * and one chiller that has been disposed of and stays in the register because
 * its history is the argument for the one that replaced it.
 *
 * Two things in here are deliberate and are worth reading twice.
 *
 *  - **`system` and `servesAreaIds` are set on the medical gas, the
 *    electrical, the fire and the water assets, and not on the HVAC ones.**
 *    That is not an oversight: `GET /areas/impact` asks the register first
 *    and falls back to `system_feed` **per system** (ADR-0028), and a seeded
 *    register that exercised only one of the two paths would leave the other
 *    untested. It is also what a half-surveyed hospital actually looks like —
 *    the gas and the boards have been recorded, the HVAC risers have not.
 *  - **The replacement years are spread over 2027–2035** so the forecast has
 *    a shape rather than a spike, and the criticality and condition are
 *    spread so S21's priority rank has something to sort.
 *
 * NO PATIENT DATA. A ventilator and an anaesthesia machine are in here as
 * equipment: a make, a model, a serial number, a room and a date. Nothing
 * about anybody who was ever connected to one.
 */
export interface SeedAssetReading {
  readingType: string;
  value: number;
  unit: string | null;
  /** Relative to the moment the seed runs — a reading is a fact about a day. */
  daysAgo: number;
}

export interface SeedAssetDocument {
  kind: "OM_MANUAL" | "CERT" | "COMMISSIONING" | "WARRANTY" | "DRAWING" | "PHOTO";
  titleEl: string;
  /** eArchive's own number. Seeded as already filed. */
  protocolNumber: string;
  filename: string;
  mime: string;
  /** The operational copy's stand-in; the seed writes no bytes to disk. */
  body: string;
}

export interface SeedAsset {
  /** Unique within the seed; also how a child names its parent. */
  key: string;
  orgUnitId: string;
  /** Null = the whole building or external plant, e.g. a chiller on the roof. */
  areaCode: string | null;
  nameEl: string;
  assetClass: AssetClassValue;
  manufacturer: string | null;
  model: string | null;
  serialNo: string | null;
  installedDate: string | null;
  commissionedDate: string | null;
  /** The seeded project of the same unit this came out of, by its Greek title. */
  projectTitleEl: string | null;
  /** True where that project has a contract and the asset was delivered under it. */
  withContract: boolean;
  capitalCost: number | null;
  warrantyEnd: string | null;
  expectedLifeYears: number | null;
  replacementYear: number | null;
  replacementCostEst: number | null;
  criticality: number;
  condition: "A" | "B" | "C" | "D" | "E" | null;
  parentKey: string | null;
  servesAreaCodes: string[];
  system: PermitSystem | null;
  costCentre: string | null;
  sapAssetNo: string | null;
  status: "IN_SERVICE" | "OUT_OF_SERVICE" | "DISPOSED" | "PLANNED";
  readings: SeedAssetReading[];
  documents: SeedAssetDocument[];
}

type AssetClassValue =
  | "BUILDING_FABRIC"
  | "HVAC"
  | "ELECTRICAL"
  | "MEDICAL_GAS"
  | "WATER"
  | "FIRE"
  | "LIFT"
  | "BIOMEDICAL"
  | "IT"
  | "OTHER";

export const seedAssets: SeedAsset[] = [
  // ------------------------------------------------ Λευκωσία, κλιματισμός --
  {
    key: "ngh-ahu-1",
    orgUnitId: "nicosia-general",
    areaCode: "PLT-01",
    nameEl: "Κλιματιστική μονάδα ΚΚΜ-1",
    assetClass: "HVAC",
    manufacturer: "Systemair",
    model: "DV-100",
    serialNo: "SA-2018-11421",
    installedDate: "2018-03-12",
    commissionedDate: "2018-05-02",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 96000,
    warrantyEnd: "2021-05-02",
    expectedLifeYears: 20,
    replacementYear: 2033,
    replacementCostEst: 145000,
    criticality: 2,
    condition: "C",
    parentKey: null,
    servesAreaCodes: [],
    system: "HVAC",
    costCentre: "CC-NGH-TEC",
    sapAssetNo: "ANG-100001",
    status: "IN_SERVICE",
    readings: [
      { readingType: "RUN_HOURS", value: 61200, unit: "h", daysAgo: 120 },
      { readingType: "RUN_HOURS", value: 63840, unit: "h", daysAgo: 10 },
    ],
    documents: [],
  },
  {
    key: "ngh-ahu-1-fan",
    orgUnitId: "nicosia-general",
    areaCode: "PLT-01",
    nameEl: "Ανεμιστήρας προσαγωγής ΚΚΜ-1",
    assetClass: "HVAC",
    manufacturer: "Ziehl-Abegg",
    model: "RH50V",
    serialNo: "ZA-2018-0087",
    installedDate: "2018-03-12",
    commissionedDate: "2018-05-02",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 7400,
    warrantyEnd: "2021-05-02",
    expectedLifeYears: 12,
    replacementYear: 2028,
    replacementCostEst: 11000,
    criticality: 3,
    condition: "C",
    parentKey: "ngh-ahu-1",
    servesAreaCodes: [],
    system: "HVAC",
    costCentre: "CC-NGH-TEC",
    sapAssetNo: "ANG-100002",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "ngh-ahu-2",
    orgUnitId: "nicosia-general",
    areaCode: "PLT-01",
    nameEl: "Κλιματιστική μονάδα ΚΚΜ-2",
    assetClass: "HVAC",
    manufacturer: "Systemair",
    model: "DV-80",
    serialNo: "SA-2019-13007",
    installedDate: "2019-06-04",
    commissionedDate: "2019-07-18",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 74000,
    warrantyEnd: "2022-07-18",
    expectedLifeYears: 20,
    replacementYear: 2034,
    replacementCostEst: 118000,
    criticality: 2,
    condition: "B",
    parentKey: null,
    servesAreaCodes: [],
    system: "HVAC",
    costCentre: "CC-NGH-TEC",
    sapAssetNo: "ANG-100003",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "ngh-ahu-2-fan",
    orgUnitId: "nicosia-general",
    areaCode: "PLT-01",
    nameEl: "Ανεμιστήρας απαγωγής ΚΚΜ-2",
    assetClass: "HVAC",
    manufacturer: "Ziehl-Abegg",
    model: "RH45V",
    serialNo: "ZA-2019-0142",
    installedDate: "2019-06-04",
    commissionedDate: "2019-07-18",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 6100,
    warrantyEnd: "2022-07-18",
    expectedLifeYears: 12,
    replacementYear: 2029,
    replacementCostEst: 9500,
    criticality: 3,
    condition: "B",
    parentKey: "ngh-ahu-2",
    servesAreaCodes: [],
    system: "HVAC",
    costCentre: "CC-NGH-TEC",
    sapAssetNo: "ANG-100004",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "ngh-chiller-1",
    orgUnitId: "nicosia-general",
    areaCode: null,
    nameEl: "Ψύκτης Ψ-1, δώμα κτιρίου Α",
    assetClass: "HVAC",
    manufacturer: "Carrier",
    model: "30XA-802",
    serialNo: "CR-2017-4410",
    installedDate: "2017-04-20",
    commissionedDate: "2017-06-01",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 218000,
    warrantyEnd: "2020-06-01",
    expectedLifeYears: 18,
    replacementYear: 2031,
    replacementCostEst: 305000,
    criticality: 1,
    condition: "D",
    parentKey: null,
    servesAreaCodes: [],
    system: "HVAC",
    costCentre: "CC-NGH-TEC",
    sapAssetNo: "ANG-100005",
    status: "IN_SERVICE",
    readings: [
      { readingType: "RUN_HOURS", value: 48100, unit: "h", daysAgo: 180 },
      { readingType: "CONDENSER_APPROACH", value: 3.4, unit: "K", daysAgo: 14 },
    ],
    documents: [],
  },
  {
    key: "ngh-chiller-2",
    orgUnitId: "nicosia-general",
    areaCode: null,
    nameEl: "Ψύκτης Ψ-2, δώμα κτιρίου Α (αποσυρμένος)",
    assetClass: "HVAC",
    manufacturer: "Trane",
    model: "RTAC-300",
    serialNo: "TR-2004-0912",
    installedDate: "2004-09-01",
    commissionedDate: "2004-11-15",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 132000,
    warrantyEnd: "2007-11-15",
    expectedLifeYears: 18,
    replacementYear: null,
    replacementCostEst: null,
    criticality: 3,
    condition: "E",
    parentKey: null,
    servesAreaCodes: [],
    system: "HVAC",
    costCentre: "CC-NGH-TEC",
    sapAssetNo: "ANG-100006",
    // R26: it has left the estate and stays in the register, because its
    // history is the argument for the one that replaced it.
    status: "DISPOSED",
    readings: [],
    documents: [],
  },
  // ------------------------------------- Λευκωσία, αέρια, ρεύμα, νερό, φωτιά --
  {
    key: "ngh-mgas-manifold",
    orgUnitId: "nicosia-general",
    areaCode: "PLT-01",
    nameEl: "Συστοιχία ιατρικών αερίων Α",
    assetClass: "MEDICAL_GAS",
    manufacturer: "BeaconMedaes",
    model: "MM-2x10",
    serialNo: "BM-2020-0331",
    installedDate: "2020-02-10",
    commissionedDate: "2020-04-06",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 64000,
    warrantyEnd: "2023-04-06",
    expectedLifeYears: 15,
    replacementYear: 2030,
    replacementCostEst: 92000,
    criticality: 1,
    condition: "B",
    parentKey: null,
    // §6.1: what a shutdown of it interrupts. This is the row that takes
    // over from `system_feed` for medical gas at Nicosia (ADR-0028).
    servesAreaCodes: ["ICU-01", "THE-01"],
    system: "MEDICAL_GAS",
    costCentre: "CC-NGH-TEC",
    sapAssetNo: "ANG-100007",
    status: "IN_SERVICE",
    readings: [
      { readingType: "LINE_PRESSURE", value: 4.2, unit: "bar", daysAgo: 60 },
      { readingType: "LINE_PRESSURE", value: 4.1, unit: "bar", daysAgo: 7 },
    ],
    documents: [
      {
        kind: "COMMISSIONING",
        titleEl: "Φάκελος παραλαβής συστοιχίας ιατρικών αερίων Α",
        protocolNumber: "ΤΥ/2020/00418",
        filename: "commissioning-medical-gas-a.pdf",
        mime: "application/pdf",
        body: "eCapital seed — commissioning pack for the Nicosia medical gas manifold A.",
      },
      {
        kind: "CERT",
        titleEl: "Πιστοποιητικό καθαρότητας ιατρικού αέρα",
        protocolNumber: "ΤΥ/2020/00419",
        filename: "cert-medical-air-purity.pdf",
        mime: "application/pdf",
        body: "eCapital seed — medical air purity certificate for manifold A.",
      },
    ],
  },
  {
    key: "ngh-lv-board",
    orgUnitId: "nicosia-general",
    areaCode: "PLT-01",
    nameEl: "Κεντρικός πίνακας χαμηλής τάσης κτιρίου Α",
    assetClass: "ELECTRICAL",
    manufacturer: "Schneider Electric",
    model: "Prisma P",
    serialNo: "SE-2006-0021",
    installedDate: "2006-01-15",
    commissionedDate: "2006-05-30",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 188000,
    warrantyEnd: null,
    expectedLifeYears: 30,
    replacementYear: 2032,
    replacementCostEst: 340000,
    criticality: 1,
    condition: "C",
    parentKey: null,
    servesAreaCodes: ["OPD-01", "PLT-01", "OFF-01", "THE-01", "ICU-01", "WRD-01"],
    system: "ELECTRICAL",
    costCentre: "CC-NGH-TEC",
    sapAssetNo: "ANG-100008",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "ngh-generator",
    orgUnitId: "nicosia-general",
    areaCode: null,
    nameEl: "Ηλεκτροπαραγωγό ζεύγος Η/Ζ-1",
    assetClass: "ELECTRICAL",
    manufacturer: "Caterpillar",
    model: "C32",
    serialNo: "CAT-2012-7781",
    installedDate: "2012-07-02",
    commissionedDate: "2012-09-14",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 265000,
    warrantyEnd: "2015-09-14",
    expectedLifeYears: 25,
    replacementYear: 2035,
    replacementCostEst: 410000,
    criticality: 1,
    condition: "B",
    parentKey: null,
    servesAreaCodes: [],
    system: "ELECTRICAL",
    costCentre: "CC-NGH-TEC",
    sapAssetNo: "ANG-100009",
    status: "IN_SERVICE",
    readings: [
      { readingType: "RUN_HOURS", value: 1840, unit: "h", daysAgo: 90 },
      { readingType: "RUN_HOURS", value: 1902, unit: "h", daysAgo: 3 },
    ],
    documents: [],
  },
  {
    key: "ngh-ups",
    orgUnitId: "nicosia-general",
    areaCode: "PLT-01",
    nameEl: "Σύστημα αδιάλειπτης παροχής UPS-1",
    assetClass: "ELECTRICAL",
    manufacturer: "Riello",
    model: "MPW 120",
    serialNo: "RI-2019-0455",
    installedDate: "2019-11-05",
    commissionedDate: "2019-12-20",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 48000,
    warrantyEnd: "2022-12-20",
    expectedLifeYears: 12,
    replacementYear: 2027,
    replacementCostEst: 62000,
    criticality: 2,
    condition: "C",
    parentKey: null,
    servesAreaCodes: [],
    system: "ELECTRICAL",
    costCentre: "CC-NGH-TEC",
    sapAssetNo: "ANG-100010",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "ngh-fire-panel",
    orgUnitId: "nicosia-general",
    areaCode: "OFF-01",
    nameEl: "Κεντρικός πίνακας πυρανίχνευσης",
    assetClass: "FIRE",
    manufacturer: "Siemens",
    model: "FC722",
    serialNo: "SI-2021-2210",
    installedDate: "2021-05-11",
    commissionedDate: "2021-07-01",
    // R27: it came out of the fire-detection upgrade that is in the register.
    projectTitleEl: "Αναβάθμιση συστήματος πυρανίχνευσης",
    withContract: true,
    capitalCost: 58000,
    warrantyEnd: "2026-07-01",
    expectedLifeYears: 15,
    replacementYear: 2033,
    replacementCostEst: 78000,
    criticality: 1,
    condition: "A",
    parentKey: null,
    servesAreaCodes: ["OPD-01", "PLT-01", "OFF-01", "THE-01", "ICU-01", "WRD-01"],
    system: "FIRE",
    costCentre: "CC-NGH-TEC",
    sapAssetNo: "ANG-100011",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "ngh-sprinkler-pump",
    orgUnitId: "nicosia-general",
    areaCode: "PLT-01",
    nameEl: "Αντλητικό συγκρότημα πυρόσβεσης",
    assetClass: "FIRE",
    manufacturer: "Grundfos",
    model: "NKF 80-250",
    serialNo: "GR-2015-3390",
    installedDate: "2015-08-19",
    commissionedDate: "2015-10-05",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 41000,
    warrantyEnd: "2018-10-05",
    expectedLifeYears: 20,
    replacementYear: 2032,
    replacementCostEst: 58000,
    criticality: 2,
    condition: "C",
    parentKey: null,
    servesAreaCodes: [],
    system: "FIRE",
    costCentre: "CC-NGH-TEC",
    sapAssetNo: "ANG-100012",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "ngh-booster",
    orgUnitId: "nicosia-general",
    areaCode: "PLT-01",
    nameEl: "Πιεστικό συγκρότημα ύδρευσης",
    assetClass: "WATER",
    manufacturer: "Wilo",
    model: "COR-3 Helix",
    serialNo: "WI-2016-1102",
    installedDate: "2016-02-22",
    commissionedDate: "2016-04-11",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 27000,
    warrantyEnd: "2019-04-11",
    expectedLifeYears: 15,
    replacementYear: 2028,
    replacementCostEst: 39000,
    criticality: 2,
    condition: "C",
    parentKey: null,
    // Deliberately blank: nobody has surveyed what the booster set feeds, and
    // a register in that state is what `GET /areas/impact` has to cope with.
    servesAreaCodes: [],
    system: "WATER",
    costCentre: "CC-NGH-TEC",
    sapAssetNo: "ANG-100013",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "ngh-lift-a",
    orgUnitId: "nicosia-general",
    areaCode: null,
    nameEl: "Ανελκυστήρας Α1, κτίριο Α",
    assetClass: "LIFT",
    manufacturer: "Kleemann",
    model: "Atlas MRL",
    serialNo: "KL-2013-0774",
    installedDate: "2013-03-08",
    commissionedDate: "2013-06-20",
    projectTitleEl: "Αντικατάσταση ανελκυστήρων",
    withContract: true,
    capitalCost: 92000,
    warrantyEnd: "2016-06-20",
    expectedLifeYears: 25,
    replacementYear: 2034,
    replacementCostEst: 128000,
    criticality: 2,
    condition: "B",
    parentKey: null,
    servesAreaCodes: [],
    system: null,
    costCentre: "CC-NGH-TEC",
    sapAssetNo: "ANG-100014",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "ngh-ventilator",
    orgUnitId: "nicosia-general",
    areaCode: "ICU-01",
    nameEl: "Αναπνευστήρας ΜΕΘ κλίνης 3",
    // R45: biomedical equipment is in the same register as the building assets.
    assetClass: "BIOMEDICAL",
    manufacturer: "Dräger",
    model: "Evita V600",
    serialNo: "DR-2022-5514",
    installedDate: "2022-01-24",
    commissionedDate: "2022-02-14",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 34000,
    warrantyEnd: "2027-02-14",
    expectedLifeYears: 10,
    replacementYear: 2032,
    replacementCostEst: 42000,
    criticality: 1,
    condition: "A",
    parentKey: null,
    servesAreaCodes: [],
    system: null,
    costCentre: "CC-NGH-ICU",
    sapAssetNo: "ANG-100015",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "ngh-anaesthesia",
    orgUnitId: "nicosia-general",
    areaCode: "THE-01",
    nameEl: "Μηχάνημα αναισθησίας χειρουργείου 1",
    assetClass: "BIOMEDICAL",
    manufacturer: "GE Healthcare",
    model: "Carestation 750",
    serialNo: "GE-2021-8830",
    installedDate: "2021-09-30",
    commissionedDate: "2021-11-08",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 46000,
    warrantyEnd: "2026-11-08",
    expectedLifeYears: 10,
    replacementYear: 2031,
    replacementCostEst: 55000,
    criticality: 1,
    condition: "B",
    parentKey: null,
    servesAreaCodes: [],
    system: null,
    costCentre: "CC-NGH-THE",
    sapAssetNo: "ANG-100016",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "ngh-server-rack",
    orgUnitId: "nicosia-general",
    areaCode: "OFF-01",
    nameEl: "Ικρίωμα δικτύου κτιρίου Α",
    assetClass: "IT",
    manufacturer: "APC",
    model: "NetShelter SX",
    serialNo: "AP-2020-1177",
    installedDate: "2020-10-12",
    commissionedDate: "2020-11-02",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 18000,
    warrantyEnd: "2023-11-02",
    expectedLifeYears: 12,
    replacementYear: 2029,
    replacementCostEst: 24000,
    criticality: 3,
    condition: "B",
    parentKey: null,
    servesAreaCodes: [],
    system: null,
    costCentre: "CC-NGH-TEC",
    sapAssetNo: "ANG-100017",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "ngh-roof",
    orgUnitId: "nicosia-general",
    areaCode: null,
    nameEl: "Στεγάνωση δώματος κτιρίου Α",
    assetClass: "BUILDING_FABRIC",
    manufacturer: null,
    model: null,
    serialNo: null,
    installedDate: "2006-05-30",
    commissionedDate: "2006-05-30",
    projectTitleEl: "Επισκευή στέγης χειρουργικού τομέα",
    withContract: false,
    capitalCost: null,
    warrantyEnd: null,
    expectedLifeYears: 25,
    replacementYear: 2027,
    replacementCostEst: 260000,
    criticality: 3,
    condition: "D",
    parentKey: null,
    servesAreaCodes: [],
    system: null,
    costCentre: "CC-NGH-TEC",
    sapAssetNo: null,
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  // ---------------------------------------------------------- Λάρνακα --
  {
    key: "lar-ahu-1",
    orgUnitId: "larnaca-general",
    areaCode: "PLT-01",
    nameEl: "Κλιματιστική μονάδα ΚΚΜ-Λ1",
    assetClass: "HVAC",
    manufacturer: "Systemair",
    model: "DV-60",
    serialNo: "SA-2012-09876",
    installedDate: "2012-04-02",
    commissionedDate: "2012-06-15",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 61000,
    warrantyEnd: "2015-06-15",
    expectedLifeYears: 20,
    replacementYear: 2029,
    replacementCostEst: 96000,
    criticality: 2,
    condition: "D",
    parentKey: null,
    servesAreaCodes: [],
    system: "HVAC",
    costCentre: "CC-LAR-TEC",
    sapAssetNo: "ALA-200001",
    status: "IN_SERVICE",
    readings: [
      { readingType: "RUN_HOURS", value: 92400, unit: "h", daysAgo: 150 },
      { readingType: "RUN_HOURS", value: 95760, unit: "h", daysAgo: 12 },
    ],
    documents: [],
  },
  {
    key: "lar-ahu-1-fan",
    orgUnitId: "larnaca-general",
    areaCode: "PLT-01",
    nameEl: "Ανεμιστήρας προσαγωγής ΚΚΜ-Λ1",
    assetClass: "HVAC",
    manufacturer: "Ziehl-Abegg",
    model: "RH40V",
    serialNo: "ZA-2012-0031",
    installedDate: "2012-04-02",
    commissionedDate: "2012-06-15",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 5200,
    warrantyEnd: "2015-06-15",
    expectedLifeYears: 12,
    replacementYear: 2027,
    replacementCostEst: 8800,
    criticality: 3,
    condition: "D",
    parentKey: "lar-ahu-1",
    servesAreaCodes: [],
    system: "HVAC",
    costCentre: "CC-LAR-TEC",
    sapAssetNo: "ALA-200002",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "lar-chiller-1",
    orgUnitId: "larnaca-general",
    areaCode: null,
    nameEl: "Ψύκτης Ψ-Λ1, δώμα νέας πτέρυγας",
    assetClass: "HVAC",
    manufacturer: "Daikin",
    model: "EWAD-TZ",
    serialNo: "DA-2015-6621",
    installedDate: "2015-05-18",
    commissionedDate: "2015-07-30",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 174000,
    warrantyEnd: "2018-07-30",
    expectedLifeYears: 18,
    replacementYear: 2030,
    replacementCostEst: 248000,
    criticality: 1,
    condition: "C",
    parentKey: null,
    servesAreaCodes: [],
    system: "HVAC",
    costCentre: "CC-LAR-TEC",
    sapAssetNo: "ALA-200003",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "lar-lv-board",
    orgUnitId: "larnaca-general",
    areaCode: "PLT-01",
    nameEl: "Κεντρικός πίνακας χαμηλής τάσης νέας πτέρυγας",
    assetClass: "ELECTRICAL",
    manufacturer: "ABB",
    model: "MNS",
    serialNo: "AB-2011-0044",
    installedDate: "2011-02-01",
    commissionedDate: "2011-09-12",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 142000,
    warrantyEnd: null,
    expectedLifeYears: 30,
    replacementYear: 2035,
    replacementCostEst: 295000,
    criticality: 1,
    condition: "C",
    parentKey: null,
    servesAreaCodes: ["PLT-01", "OPD-01", "THE-01", "WRD-01"],
    system: "ELECTRICAL",
    costCentre: "CC-LAR-TEC",
    sapAssetNo: "ALA-200004",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "lar-fire-panel",
    orgUnitId: "larnaca-general",
    areaCode: "PLT-01",
    nameEl: "Κεντρικός πίνακας πυρανίχνευσης νέας πτέρυγας",
    assetClass: "FIRE",
    manufacturer: "Honeywell",
    model: "NFS2-3030",
    serialNo: "HW-2017-4402",
    installedDate: "2017-03-15",
    commissionedDate: "2017-05-22",
    projectTitleEl: "Αναβάθμιση δικτύου πυρόσβεσης",
    withContract: true,
    capitalCost: 52000,
    warrantyEnd: "2022-05-22",
    expectedLifeYears: 15,
    replacementYear: 2031,
    replacementCostEst: 71000,
    criticality: 1,
    condition: "B",
    parentKey: null,
    servesAreaCodes: ["PLT-01", "OPD-01", "THE-01", "WRD-01"],
    system: "FIRE",
    costCentre: "CC-LAR-TEC",
    sapAssetNo: "ALA-200005",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "lar-lift-1",
    orgUnitId: "larnaca-general",
    areaCode: null,
    nameEl: "Ανελκυστήρας Λ1, νέα πτέρυγα",
    assetClass: "LIFT",
    manufacturer: "Kleemann",
    model: "Atlas Bed",
    serialNo: "KL-2011-0220",
    installedDate: "2011-06-10",
    commissionedDate: "2011-09-12",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 88000,
    warrantyEnd: "2014-09-12",
    expectedLifeYears: 25,
    replacementYear: 2033,
    replacementCostEst: 124000,
    criticality: 2,
    condition: "C",
    parentKey: null,
    servesAreaCodes: [],
    system: null,
    costCentre: "CC-LAR-TEC",
    sapAssetNo: "ALA-200006",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "lar-ventilator",
    orgUnitId: "larnaca-general",
    areaCode: "WRD-01",
    nameEl: "Αναπνευστήρας θαλάμου Β1",
    assetClass: "BIOMEDICAL",
    manufacturer: "Hamilton Medical",
    model: "C6",
    serialNo: "HM-2023-1190",
    installedDate: "2023-04-11",
    commissionedDate: "2023-05-03",
    projectTitleEl: null,
    withContract: false,
    capitalCost: 31000,
    warrantyEnd: "2028-05-03",
    expectedLifeYears: 10,
    replacementYear: 2033,
    replacementCostEst: 38000,
    criticality: 1,
    condition: "A",
    parentKey: null,
    servesAreaCodes: [],
    system: null,
    costCentre: "CC-LAR-WRD",
    sapAssetNo: "ALA-200007",
    status: "IN_SERVICE",
    readings: [],
    documents: [],
  },
  {
    key: "lar-xray",
    orgUnitId: "larnaca-general",
    areaCode: "OPD-01",
    nameEl: "Ακτινολογικό συγκρότημα εξωτερικών ιατρείων",
    assetClass: "BIOMEDICAL",
    manufacturer: "Siemens Healthineers",
    model: "Ysio Max",
    serialNo: "SH-2026-0012",
    installedDate: null,
    commissionedDate: null,
    projectTitleEl: "Αντικατάσταση ακτινολογικού εξοπλισμού",
    withContract: true,
    capitalCost: 210000,
    warrantyEnd: null,
    expectedLifeYears: 12,
    replacementYear: 2035,
    replacementCostEst: 265000,
    criticality: 2,
    condition: null,
    parentKey: null,
    servesAreaCodes: [],
    system: null,
    costCentre: "CC-LAR-OPD",
    sapAssetNo: null,
    // Bought and not yet commissioned: the project is IN_PROGRESS.
    status: "PLANNED",
    readings: [],
    documents: [],
  },
];
