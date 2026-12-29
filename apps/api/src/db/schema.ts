// eCapital M0 schema, as Drizzle sees it.
//
// NO PATIENT DATA — CAPEX-01 §12 says no patient data enters this system and
// the schema must make that impossible by design. Every column below is
// either a building fact, an organisational fact, a staff name and work
// email, or an audit fact. There is no place to put a patient name, an
// identifier, a diagnosis, an episode or an appointment, and a pull request
// that adds one is rejected on that ground alone. `area.beds` counts beds in
// a room; `area.patientRiskGroup` is the ICRA Table 2 band of the room.
//
// All timestamps are `timestamptz` and stored UTC (CAPEX-01 §12); the web app
// displays them in Europe/Nicosia.
//
// ADR-0008: the migrations in ./migrations are the source of truth. This file
// is the typed view the query builder uses. Row-level security, grants and
// the audit trigger live only in the SQL, because Drizzle cannot express them.

import { sql } from "drizzle-orm";
import {
  bigint,
  boolean,
  date,
  index,
  inet,
  integer,
  jsonb,
  numeric,
  pgSchema,
  primaryKey,
  text,
  timestamp,
  uniqueIndex,
  uuid,
} from "drizzle-orm/pg-core";

export const ecapital = pgSchema("ecapital");

// CENTRAL and KENTRIKI_DIOIKISI (0009_hq_unit.sql, owner decision 19/09/2026):
// Central Administration's own unit and directorate, added by `alter type …
// add value` — Drizzle only needs the TS-side list to match what is now in
// Postgres, in the order it was added.
export const orgUnitType = ecapital.enum("org_unit_type", ["HOSPITAL", "SERVICE", "CENTRAL"]);
export const directorate = ecapital.enum("directorate", [
  "LEMESOU_PAFOU",
  "LEFKOSIAS",
  "LARNAKAS_AMMOCHOSTOU",
  "DYPSY",
  "PFY",
  "AMBULANCE",
  "KENTRIKI_DIOIKISI",
]);
export const areaType = ecapital.enum("area_type", [
  "THEATRE",
  "ICU",
  "WARD",
  "OPD",
  "LAB",
  "PLANT",
  "OFFICE",
  "OTHER",
]);
export const patientRiskGroup = ecapital.enum("patient_risk_group", [
  "LOW",
  "MEDIUM",
  "HIGH",
  "HIGHEST",
]);
export const appRole = ecapital.enum("app_role", [
  "admin",
  "estates_head",
  "project_engineer",
  "technician",
  "finance",
  "clinical_approver",
  "technical_approver",
  "executive_readonly",
  "auditor_readonly",
  "it_support",
]);
export const auditAction = ecapital.enum("audit_action", ["INSERT", "UPDATE", "DELETE"]);

const createdAt = timestamp("created_at", { withTimezone: true }).notNull().defaultNow();
const updatedAt = timestamp("updated_at", { withTimezone: true }).notNull().defaultNow();

export const orgUnit = ecapital.table("org_unit", {
  id: text("id").primaryKey(),
  code: text("code").notNull().unique(),
  nameEl: text("name_el").notNull(),
  nameEn: text("name_en").notNull(),
  type: orgUnitType("type").notNull(),
  directorate: directorate("directorate").notNull(),
  costCentre: text("cost_centre"),
  // ADR-0019, superseded by ADR-0024: eArchive's site abbreviation, the key
  // eFinance, eArchive and SAP Funds Management now all join on. Unique and
  // nullable — a unit opened here before finance gives it a code has none.
  entityCode: text("entity_code").unique(),
  // ADR-0022's addendum (owner decision, 20/09/2026): eFinance will not
  // rename its own entity keys, so it translates at the boundary instead —
  // this is that other code, kept alongside entityCode rather than in place
  // of it. Migration 0018 backfills it for every pre-existing unit.
  efinanceCode: text("efinance_code").unique(),
  timezone: text("timezone").notNull().default("Europe/Nicosia"),
  createdAt,
  updatedAt,
});

export const orgUnitAlias = ecapital.table(
  "org_unit_alias",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id, { onDelete: "cascade" }),
    alias: text("alias").notNull().unique(),
    createdAt,
  },
  (t) => [index("org_unit_alias_unit_idx").on(t.orgUnitId)],
);

export const building = ecapital.table(
  "building",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    code: text("code").notNull(),
    nameEl: text("name_el").notNull(),
    grossAreaM2: numeric("gross_area_m2", { precision: 12, scale: 2 }),
    yearBuilt: integer("year_built"),
    storeys: integer("storeys"),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("building_unit_code_key").on(t.orgUnitId, t.code),
    index("building_unit_idx").on(t.orgUnitId),
  ],
);

// floor and area keep a copy of org_unit_id so the RLS policy is a column
// comparison instead of a join up the tree. A database trigger fills it from
// the parent on insert and on any re-parenting, so the copy cannot drift.
export const floor = ecapital.table(
  "floor",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    buildingId: uuid("building_id")
      .notNull()
      .references(() => building.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    code: text("code").notNull(),
    nameEl: text("name_el").notNull(),
    level: integer("level"),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("floor_building_code_key").on(t.buildingId, t.code),
    index("floor_building_idx").on(t.buildingId),
    index("floor_unit_idx").on(t.orgUnitId),
  ],
);

export const area = ecapital.table(
  "area",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    floorId: uuid("floor_id")
      .notNull()
      .references(() => floor.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    code: text("code").notNull(),
    nameEl: text("name_el").notNull(),
    areaType: areaType("area_type").notNull(),
    patientRiskGroup: patientRiskGroup("patient_risk_group").notNull(),
    costCentre: text("cost_centre"),
    beds: integer("beds"),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("area_floor_code_key").on(t.floorId, t.code),
    index("area_floor_idx").on(t.floorId),
    index("area_unit_idx").on(t.orgUnitId),
  ],
);

// Staff only: a name and a work email, nothing else.
export const appUser = ecapital.table("app_user", {
  id: uuid("id").primaryKey().defaultRandom(),
  subject: text("subject").notNull().unique(),
  name: text("name").notNull(),
  email: text("email").notNull().unique(),
  // ADR-0020: the sAMAccountName the person signs in with — what a
  // pre-registered account is matched on until its first bind hands over an
  // objectGUID. Null on the rows the M0 seed wrote, which sign in by address.
  username: text("username"),
  // ADR-0018: dev | ldap | oidc — which directory this row came from.
  authSource: text("auth_source").notNull().default("oidc"),
  isActive: boolean("is_active").notNull().default(true),
  // ADR-0020: set on every successful sign-in, by all three ways in.
  lastSignInAt: timestamp("last_sign_in_at", { withTimezone: true }),
  createdAt,
  updatedAt,
});

// ADR-0030: the scrypt hash of an account's eCapital password, `local` mode
// only. Its own table so app_user's audit rows never carry it.
export const appUserPassword = ecapital.table("app_user_password", {
  appUserId: uuid("app_user_id")
    .primaryKey()
    .references(() => appUser.id, { onDelete: "cascade" }),
  passwordHash: text("password_hash").notNull(),
  updatedAt,
});

export const appUserOrgUnit = ecapital.table(
  "app_user_org_unit",
  {
    appUserId: uuid("app_user_id")
      .notNull()
      .references(() => appUser.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id, { onDelete: "cascade" }),
  },
  (t) => [primaryKey({ columns: [t.appUserId, t.orgUnitId] })],
);

export const appUserRole = ecapital.table(
  "app_user_role",
  {
    appUserId: uuid("app_user_id")
      .notNull()
      .references(() => appUser.id, { onDelete: "cascade" }),
    role: appRole("role").notNull(),
  },
  (t) => [primaryKey({ columns: [t.appUserId, t.role] })],
);

// ADR-0033, migration 0023: the role matrix as the rule. One row per role and
// area; the CHECKs, the guardrail trigger and the generated `id` live in the
// SQL. Text columns, not enums: the area list grows with the screens, and a
// CHECK can be replaced in a migration where an enum label cannot be removed.
export const rolePermission = ecapital.table(
  "role_permission",
  {
    role: text("role").notNull(),
    areaKey: text("area_key").notNull(),
    level: text("level").notNull(),
    updatedAt: timestamp("updated_at", { withTimezone: true }),
    updatedBy: uuid("updated_by"),
  },
  (t) => [primaryKey({ columns: [t.role, t.areaKey] })],
);

// Directory group → role, with an optional unit. Configuration, not code
// (ADR-0009): adding a hospital's clinical approver group is a row.
//
// ADR-0018 renamed the column from `entra_group_id`: it holds an Entra object
// id in oidc mode and an Active Directory group DN in ldap mode, which is the
// same fact either way — the group the directory hands back.
export const roleMapping = ecapital.table("role_mapping", {
  id: uuid("id").primaryKey().defaultRandom(),
  groupId: text("group_id").notNull(),
  role: appRole("role").notNull(),
  orgUnitId: text("org_unit_id").references(() => orgUnit.id, { onDelete: "cascade" }),
  note: text("note"),
  createdAt,
  updatedAt,
});

// R42. Append-only by grant and by trigger; see the migration.
export const auditLog = ecapital.table(
  "audit_log",
  {
    id: bigint("id", { mode: "number" }).generatedAlwaysAsIdentity().primaryKey(),
    actorId: text("actor_id"),
    entityType: text("entity_type").notNull(),
    entityId: text("entity_id"),
    action: auditAction("action").notNull(),
    before: jsonb("before"),
    after: jsonb("after"),
    at: timestamp("at", { withTimezone: true }).notNull().defaultNow(),
    ip: inet("ip"),
    orgUnitId: text("org_unit_id"),
  },
  (t) => [
    index("audit_log_entity_idx").on(t.entityType, t.entityId),
    index("audit_log_actor_idx").on(t.actorId),
  ],
);

export const schemaMigration = ecapital.table("schema_migration", {
  id: text("id").primaryKey(),
  checksum: text("checksum").notNull(),
  appliedAt: timestamp("applied_at", { withTimezone: true }).notNull().defaultNow(),
});

// ------------------------------------------------------------------- M1 --
// The project register (R04–R07). Same rule as above: the SQL in
// ./migrations/0002_m1_projects.sql is the source of truth; policies, the
// code-allocation function and the audit triggers live only there.

export const projectCategory = ecapital.enum("project_category", [
  "NEW_BUILD",
  "RENOVATION",
  "SMALL_WORKS",
  "EQUIPMENT",
  "MAINTENANCE_CAPITAL",
  "IT",
  // CAPEX-03 §2 col A, added by 0005_m1_import.
  "CAPITAL_WORKS",
]);

// The order is the rule (R04): a phase may move exactly one step along this
// list. PROJECT_PHASES below is the same list as plain data for the service.
export const projectPhase = ecapital.enum("project_phase", [
  "IDEA",
  "PREPARATION",
  "APPROVED",
  "TENDERED",
  "AWARDED",
  "IN_PROGRESS",
  "PRACTICAL_COMPLETION",
  "DEFECTS_LIABILITY",
  "CLOSED",
]);

export const fundingSource = ecapital.enum("funding_source", [
  "STATE_BUDGET",
  "EU",
  "DONATION",
  "OWN",
  // CAPEX-03 §2 col L: «ΣΑΑ», the Σχέδιο Ανάκαμψης και Ανθεκτικότητας.
  // Added by 0005_m1_import.
  "RRF",
]);
export const rag = ecapital.enum("rag", ["GREEN", "AMBER", "RED"]);
export const riskStatus = ecapital.enum("risk_status", ["OPEN", "MITIGATED", "CLOSED"]);
export const issueStatus = ecapital.enum("issue_status", ["OPEN", "RESOLVED"]);

export const project = ecapital.table(
  "project",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    code: text("code").notNull().unique(),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    titleEl: text("title_el").notNull(),
    titleEn: text("title_en"),
    noteEl: text("note_el"),
    category: projectCategory("category").notNull(),
    phase: projectPhase("phase").notNull().default("IDEA"),
    phaseReasonEl: text("phase_reason_el"),
    phaseChangedAt: timestamp("phase_changed_at", { withTimezone: true }),
    approvedBudget: numeric("approved_budget", { precision: 14, scale: 2 }).notNull(),
    fundingSource: fundingSource("funding_source").notNull(),
    plannedStart: date("planned_start"),
    plannedFinish: date("planned_finish"),
    forecastStart: date("forecast_start"),
    forecastFinish: date("forecast_finish"),
    actualStart: date("actual_start"),
    actualFinish: date("actual_finish"),
    budgetYearFrom: integer("budget_year_from"),
    budgetYearTo: integer("budget_year_to"),
    rag: rag("rag").notNull().default("GREEN"),
    ragReason: text("rag_reason").notNull().default(""),
    sapWbs: text("sap_wbs"),
    // M2 (R14): the third matching step of a SAP import, and the column a
    // KSB1 posting with no WBS and no PO is matched on.
    costCentre: text("cost_centre"),
    tenderReference: text("tender_reference"),
    budgetArticle: text("budget_article"),
    commitmentFlag: boolean("commitment_flag").notNull().default(false),
    commitmentNote: text("commitment_note"),
    actionPlanRef: text("action_plan_ref"),
    inBudget2026: boolean("in_budget_2026").notNull().default(false),
    contractualCommitment: boolean("contractual_commitment").notNull().default(false),
    internalAuditFile: boolean("internal_audit_file").notNull().default(false),
    sourceRowRef: text("source_row_ref"),
    sponsorId: uuid("sponsor_id").references(() => appUser.id, { onDelete: "set null" }),
    projectManagerId: uuid("project_manager_id").references(() => appUser.id, {
      onDelete: "set null",
    }),
    // Provenance, added by 0005_m1_import (CAPEX-01 §9). Null on a project
    // somebody opened in the system rather than imported.
    importBatchId: uuid("import_batch_id").references(() => importBatch.id, {
      onDelete: "set null",
    }),
    sourceFileSha256: text("source_file_sha256"),
    sourceRowNo: integer("source_row_no"),
    categorySource: text("category_source"),
    createdAt,
    updatedAt,
    // Generated in the database from code and title_el; never written from here.
    searchNorm: text("search_norm"),
  },
  (t) => [
    index("project_unit_idx").on(t.orgUnitId),
    index("project_phase_idx").on(t.phase),
    index("project_rag_idx").on(t.rag),
    index("project_updated_idx").on(t.updatedAt),
  ],
);

export const milestone = ecapital.table(
  "milestone",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    projectId: uuid("project_id")
      .notNull()
      .references(() => project.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    titleEl: text("title_el").notNull(),
    baselineDate: date("baseline_date").notNull(),
    forecastDate: date("forecast_date"),
    actualDate: date("actual_date"),
    isGate: boolean("is_gate").notNull().default(false),
    sortOrder: integer("sort_order").notNull().default(0),
    createdAt,
    updatedAt,
  },
  (t) => [
    index("milestone_project_idx").on(t.projectId, t.sortOrder),
    index("milestone_unit_idx").on(t.orgUnitId),
  ],
);

export const risk = ecapital.table(
  "risk",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    projectId: uuid("project_id")
      .notNull()
      .references(() => project.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    descriptionEl: text("description_el").notNull(),
    likelihood: integer("likelihood").notNull(),
    impact: integer("impact").notNull(),
    ownerId: uuid("owner_id").references(() => appUser.id, { onDelete: "set null" }),
    mitigationEl: text("mitigation_el"),
    status: riskStatus("status").notNull().default("OPEN"),
    createdAt,
    updatedAt,
  },
  (t) => [index("risk_project_idx").on(t.projectId), index("risk_unit_idx").on(t.orgUnitId)],
);

export const issue = ecapital.table(
  "issue",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    projectId: uuid("project_id")
      .notNull()
      .references(() => project.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    descriptionEl: text("description_el").notNull(),
    raisedBy: uuid("raised_by")
      .notNull()
      .references(() => appUser.id),
    dueDate: date("due_date"),
    status: issueStatus("status").notNull().default("OPEN"),
    createdAt,
    updatedAt,
  },
  (t) => [index("issue_project_idx").on(t.projectId), index("issue_unit_idx").on(t.orgUnitId)],
);

// Machinery behind ADR-0014. Row-level security is on and there is no policy,
// so nothing reaches it except ecapital.allocate_project_code.
export const projectCodeSeq = ecapital.table(
  "project_code_seq",
  {
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id, { onDelete: "cascade" }),
    year: integer("year").notNull(),
    nextSeq: integer("next_seq").notNull().default(1),
    updatedAt,
  },
  (t) => [primaryKey({ columns: [t.orgUnitId, t.year] })],
);

// ------------------------------------------------------------------- M1 --
// The contract register (R08, R10, R13). Same rule as above: the SQL in
// ./migrations/0003_m1_contracts.sql is the source of truth; the policies,
// the commitment trigger, the variation-number function and the segregation
// CHECK live only there.

export const contractorCategory = ecapital.enum("contractor_category", [
  "BUILDING",
  "MECHANICAL",
  "ELECTRICAL",
  "BIOMEDICAL",
  "IT",
  "CONSULTANT",
  "OTHER",
]);

export const contractType = ecapital.enum("contract_type", [
  "LUMP_SUM",
  "BOQ",
  "FRAMEWORK",
  "MEASURE_TERM",
  "SUPPLY",
  "SERVICE",
]);

export const variationReason = ecapital.enum("variation_reason", [
  "CLIENT_CHANGE",
  "SITE_CONDITION",
  "DESIGN_ERROR",
  "STATUTORY",
  "OTHER",
]);

// Only APPROVED counts towards a contract's current value.
export const variationStatus = ecapital.enum("variation_status", [
  "DRAFT",
  "SUBMITTED",
  "APPROVED",
  "RETURNED",
  "REJECTED",
]);

// No org_unit_id: a contractor works for the whole organisation and the same
// company holds contracts at more than one hospital.
// ADR-0038 (0031_vat.sql): the VAT rate a commitment is signed at.
export const vatRate = ecapital.enum("vat_rate", ["STANDARD_19", "REDUCED_9", "REDUCED_5", "ZERO", "EXEMPT"]);

export const contractor = ecapital.table(
  "contractor",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    name: text("name").notNull().unique(),
    vatNumber: text("vat_number"),
    registrationNo: text("registration_no"),
    category: contractorCategory("category").notNull().default("OTHER"),
    sapVendorId: text("sap_vendor_id"),
    blacklisted: boolean("blacklisted").notNull().default(false),
    // 0032, owner UAT 25/11/2026: who to write to. 'MANUAL' (a user typed
    // it) is never overwritten by the eFinance sync; 'EFINANCE' is kept up
    // to date by it. No bank details, ever.
    contactName: text("contact_name"),
    contactEmail: text("contact_email"),
    contactPhone: text("contact_phone"),
    contactSource: text("contact_source").$type<"MANUAL" | "EFINANCE">().notNull().default("MANUAL"),
    contactSyncedAt: timestamp("contact_synced_at", { withTimezone: true }),
    createdAt,
    updatedAt,
  },
  (t) => [index("contractor_category_idx").on(t.category)],
);

// ADR-0025, owner decision 19/09/2026: eFinance's CAPEX budget codes, the
// reference table `contract.budgetCode` points at (migration 0013). No
// org_unit_id — the same twenty rows apply across every unit, like the
// enums above rather than like org_unit itself.
export const budgetCode = ecapital.table("budget_code", {
  code: text("code").primaryKey(),
  descriptionEl: text("description_el").notNull(),
  descriptionEn: text("description_en").notNull(),
  category: text("category"),
  isCapex: boolean("is_capex").notNull().default(true),
  active: boolean("active").notNull().default(true),
  // 'SEED' | 'EFINANCE' — a plain text CHECK (migration 0013), not a
  // Postgres enum: the API's `BudgetCodeSyncService` is the only writer of
  // 'EFINANCE' and a CHECK is enough to keep the column honest.
  source: text("source").notNull().default("SEED"),
  syncedAt: timestamp("synced_at", { withTimezone: true }),
  createdAt,
  updatedAt,
});

export const contract = ecapital.table(
  "contract",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    projectId: uuid("project_id")
      .notNull()
      .references(() => project.id),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    contractorId: uuid("contractor_id")
      .notNull()
      .references(() => contractor.id),
    // ADR-0019: CAP-<YEAR>-<NNNN>, allocated by the API inside the create
    // transaction and immutable afterwards (a trigger refuses a change).
    ref: text("ref").notNull().unique(),
    contractNo: text("contract_no").notNull(),
    type: contractType("type").notNull(),
    awardDate: date("award_date").notNull(),
    awardDecisionDocId: text("award_decision_doc_id"),
    // ADR-0038: NET, excl. VAT, as signed.
    originalValue: numeric("original_value", { precision: 14, scale: 2 }).notNull(),
    // Derived in the database from the original value and the approved
    // variations (CAPEX-01 §7). Never written from here. NET.
    currentValue: numeric("current_value", { precision: 14, scale: 2 }).notNull(),
    // ADR-0038 (0031): the rate, and the VAT and gross the database derives.
    // `currentGross` is kept by the same trigger as `currentValue`.
    vatRate: vatRate("vat_rate").notNull().default("STANDARD_19"),
    originalVat: numeric("original_vat", { precision: 14, scale: 2 }).generatedAlwaysAs(
      sql`ecapital.vat_of(original_value, vat_rate)`,
    ),
    originalGross: numeric("original_gross", { precision: 14, scale: 2 }).generatedAlwaysAs(
      sql`original_value + ecapital.vat_of(original_value, vat_rate)`,
    ),
    currentGross: numeric("current_gross", { precision: 14, scale: 2 }).notNull().default("0"),
    currency: text("currency").notNull().default("EUR"),
    startDate: date("start_date"),
    completionDate: date("completion_date"),
    extensionDays: integer("extension_days").notNull().default(0),
    retentionPct: numeric("retention_pct", { precision: 5, scale: 2 }).notNull().default("0"),
    performanceBondValue: numeric("performance_bond_value", { precision: 14, scale: 2 }),
    bondExpiry: date("bond_expiry"),
    liquidatedDamagesPerDay: numeric("liquidated_damages_per_day", { precision: 14, scale: 2 }),
    defectsLiabilityMonths: integer("defects_liability_months").notNull().default(0),
    sapPoNumber: text("sap_po_number"),
    // ADR-0019: the eMAP contract, CON-<YEAR>-<NNNN>, when there is one.
    emapRef: text("emap_ref"),
    // ADR-0025, owner decision 19/09/2026: the one CAPEX budget code this
    // contract is charged to. Null on a contract recorded before this
    // column existed; the service refuses to leave it null on create.
    budgetCode: text("budget_code").references(() => budgetCode.code),
    // ADR-0029 (migration 0020): the eFinance push. When eFinance last
    // accepted this contract, what went wrong the last time it did not, and
    // eFinance's own spend figures. Written only by
    // ecapital.efinance_record_push / efinance_record_spend.
    efinancePushedAt: timestamp("efinance_pushed_at", { withTimezone: true }),
    efinanceLastError: text("efinance_last_error"),
    efinanceSpend: jsonb("efinance_spend"),
    // ADR-0035 (migration 0025): the activation of the delay penalty on the
    // contract's own clock, for a contract without sections.
    ldActivatedAt: date("ld_activated_at"),
    ldActivationNoteEl: text("ld_activation_note_el"),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("contract_unit_no_key").on(t.orgUnitId, t.contractNo),
    index("contract_project_idx").on(t.projectId),
    index("contract_unit_idx").on(t.orgUnitId),
    index("contract_contractor_idx").on(t.contractorId),
    index("contract_budget_code_idx").on(t.budgetCode),
  ],
);

export const boqItem = ecapital.table(
  "boq_item",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    contractId: uuid("contract_id")
      .notNull()
      .references(() => contract.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    itemNo: text("item_no").notNull(),
    descriptionEl: text("description_el").notNull(),
    unit: text("unit").notNull(),
    qty: numeric("qty", { precision: 14, scale: 3 }).notNull(),
    rate: numeric("rate", { precision: 14, scale: 2 }).notNull(),
    // Generated in the database as qty × rate; never written from here.
    amount: numeric("amount", { precision: 14, scale: 2 }).generatedAlwaysAs(
      sql`round(qty * rate, 2)`,
    ),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("boq_item_contract_no_key").on(t.contractId, t.itemNo),
    index("boq_item_contract_idx").on(t.contractId),
    index("boq_item_unit_idx").on(t.orgUnitId),
  ],
);

export const variation = ecapital.table(
  "variation",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    contractId: uuid("contract_id")
      .notNull()
      .references(() => contract.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    // Allocated by ecapital.allocate_variation_number, never typed.
    number: integer("number").notNull(),
    descriptionEl: text("description_el").notNull(),
    reason: variationReason("reason").notNull(),
    // ADR-0038: NET; negative for an omission.
    value: numeric("value", { precision: 14, scale: 2 }).notNull(),
    // ADR-0038 (0031): no default — a trigger takes the contract's rate when
    // none is written. VAT and gross are generated.
    vatRate: vatRate("vat_rate"),
    vatAmount: numeric("vat_amount", { precision: 14, scale: 2 }).generatedAlwaysAs(
      sql`ecapital.vat_of(value, vat_rate)`,
    ),
    grossValue: numeric("gross_value", { precision: 14, scale: 2 }).generatedAlwaysAs(
      sql`value + ecapital.vat_of(value, vat_rate)`,
    ),
    timeImpactDays: integer("time_impact_days").notNull().default(0),
    status: variationStatus("status").notNull().default("DRAFT"),
    raisedBy: uuid("raised_by")
      .notNull()
      .references(() => appUser.id),
    raisedAt: timestamp("raised_at", { withTimezone: true }).notNull().defaultNow(),
    // R10: the CHECK in the migration refuses a row where this equals
    // raised_by, whoever is asking and whichever code path asks.
    decidedBy: uuid("decided_by").references(() => appUser.id),
    decidedAt: timestamp("decided_at", { withTimezone: true }),
    decisionCommentEl: text("decision_comment_el"),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("variation_contract_number_key").on(t.contractId, t.number),
    index("variation_contract_idx").on(t.contractId),
    index("variation_unit_idx").on(t.orgUnitId),
    index("variation_status_idx").on(t.status),
  ],
);

// ------------------------------------------------------------- ADR-0035 --
// Sections, extensions of time and claims under a contract (migration 0025).
// The delay penalty is computed on read (src/contracts/delay.ts), never
// stored. `contract.extension_days` is the sum of the extension rows, kept by
// two triggers in the migration.

export const contractSection = ecapital.table(
  "contract_section",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    contractId: uuid("contract_id")
      .notNull()
      .references(() => contract.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    code: text("code").notNull(),
    titleEl: text("title_el").notNull(),
    completionDate: date("completion_date").notNull(),
    handoverDate: date("handover_date"),
    liquidatedDamagesPerDay: numeric("liquidated_damages_per_day", { precision: 14, scale: 2 }),
    ldActivatedAt: date("ld_activated_at"),
    ldActivationNoteEl: text("ld_activation_note_el"),
    sortOrder: integer("sort_order").notNull().default(0),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("contract_section_code_key").on(t.contractId, t.code),
    index("contract_section_contract_idx").on(t.contractId),
    index("contract_section_unit_idx").on(t.orgUnitId),
  ],
);

export const contractExtension = ecapital.table(
  "contract_extension",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    contractId: uuid("contract_id")
      .notNull()
      .references(() => contract.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    sectionId: uuid("section_id").references(() => contractSection.id, { onDelete: "set null" }),
    days: integer("days").notNull(),
    approvedAt: date("approved_at").notNull(),
    approver: text("approver").$type<"TEAA" | "KEAA" | "ENGINEER" | "OTHER">().notNull(),
    approverNameEl: text("approver_name_el").notNull(),
    reasonEl: text("reason_el").notNull(),
    contractorCulpable: boolean("contractor_culpable").notNull().default(false),
    documentId: uuid("document_id").references(() => document.id),
    createdBy: uuid("created_by").references(() => appUser.id, { onDelete: "set null" }),
    createdAt,
  },
  (t) => [
    index("contract_extension_contract_idx").on(t.contractId),
    index("contract_extension_section_idx").on(t.sectionId),
    index("contract_extension_unit_idx").on(t.orgUnitId),
  ],
);

export const contractClaim = ecapital.table(
  "contract_claim",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    contractId: uuid("contract_id")
      .notNull()
      .references(() => contract.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    direction: text("direction").$type<"BY_CONTRACTOR" | "BY_ORGANISATION">().notNull(),
    titleEl: text("title_el").notNull(),
    amount: numeric("amount", { precision: 14, scale: 2 }).notNull(),
    stage: text("stage")
      .$type<
        "NOTIFIED" | "UNDER_REVIEW" | "NEGOTIATION" | "ARBITRATION" | "COURT" | "SETTLED" | "WITHDRAWN"
      >()
      .notNull(),
    notifiedAt: date("notified_at"),
    legalAdvisorEl: text("legal_advisor_el"),
    contingentLiability: boolean("contingent_liability").notNull().default(false),
    notesEl: text("notes_el").notNull().default(""),
    documentId: uuid("document_id").references(() => document.id),
    createdAt,
    updatedAt,
  },
  (t) => [
    index("contract_claim_contract_idx").on(t.contractId),
    index("contract_claim_unit_idx").on(t.orgUnitId),
  ],
);

// ------------------------------------------------------------------- M1 --
// The site log: RFIs with their SLA clock, site instructions and the defects
// found at handover and on inspection (R09, R12, R35). Migration
// 0006_m1_site_logs.sql is the source of truth; ADR-0017 says why the rules
// are where they are.

export const rfiStatus = ecapital.enum("rfi_status", ["OPEN", "ANSWERED", "CLOSED"]);
export const defectSource = ecapital.enum("defect_source", [
  "HANDOVER",
  "INSPECTION",
  "WORK_ORDER",
  "CONDITION_SURVEY",
]);
// NHS ERIC backlog bands (CAPEX-01 §2).
export const riskBand = ecapital.enum("risk_band", ["HIGH", "SIGNIFICANT", "MODERATE", "LOW"]);
export const defectStatus = ecapital.enum("defect_status", ["OPEN", "IN_PROGRESS", "CLOSED"]);

export const rfi = ecapital.table(
  "rfi",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    contractId: uuid("contract_id")
      .notNull()
      .references(() => contract.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    // Allocated by ecapital.allocate_rfi_number, never typed.
    number: integer("number").notNull(),
    questionEl: text("question_el").notNull(),
    answerEl: text("answer_el"),
    raisedBy: uuid("raised_by")
      .notNull()
      .references(() => appUser.id),
    raisedAt: timestamp("raised_at", { withTimezone: true }).notNull().defaultNow(),
    // RULE (CAPEX-01 §1, ADR-0017): the answerer may be the raiser. An RFI is
    // a question to the ΟΚΥπΥ side and staff attach the contractor's reply.
    answeredBy: uuid("answered_by").references(() => appUser.id),
    answeredAt: timestamp("answered_at", { withTimezone: true }),
    // R09: raisedAt + slaDays × 24h, and the length of that promise in hours.
    // The band is computed on the way out and is not a column (ADR-0017).
    slaDueAt: timestamp("sla_due_at", { withTimezone: true }).notNull(),
    slaHours: integer("sla_hours").notNull(),
    status: rfiStatus("status").notNull().default("OPEN"),
    // 0030, owner decision 25/11/2026: eCapital sends no e-mail. Who the RFI
    // went to, the address the engineer used in Outlook and the day it left.
    // Nullable: every RFI before 0030 has none; the API requires the name on
    // a new one.
    recipientName: text("recipient_name"),
    recipientEmail: text("recipient_email"),
    sentOn: date("sent_on"),
    // 0032, owner UAT 25/11/2026: the day the answer arrived, and who closed
    // the RFI, when and why. An RFI may close without an answer, and then
    // the note is required (CHECK rfi_closed_answer_or_note).
    answeredOn: date("answered_on"),
    closedBy: uuid("closed_by").references(() => appUser.id),
    closedAt: timestamp("closed_at", { withTimezone: true }),
    closingNote: text("closing_note"),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("rfi_contract_number_key").on(t.contractId, t.number),
    index("rfi_contract_idx").on(t.contractId),
    index("rfi_unit_idx").on(t.orgUnitId),
    index("rfi_status_idx").on(t.status),
  ],
);

export const siteInstruction = ecapital.table(
  "site_instruction",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    contractId: uuid("contract_id")
      .notNull()
      .references(() => contract.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    // Allocated by ecapital.allocate_site_instruction_number, never typed.
    number: integer("number").notNull(),
    textEl: text("text_el").notNull(),
    issuedBy: uuid("issued_by")
      .notNull()
      .references(() => appUser.id),
    issuedAt: timestamp("issued_at", { withTimezone: true }).notNull().defaultNow(),
    costImpactFlag: boolean("cost_impact_flag").notNull().default(false),
    // RULE (R09): set once, only on an instruction that carries cost impact,
    // and only once. Both halves are CHECK constraints in migration 0006.
    variationId: uuid("variation_id").references(() => variation.id),
    // 0034, owner request 26/11/2026: the same e-mail facility as an RFI.
    // Who the instruction went to, the address used in Outlook and the day
    // it left. All optional; null on every instruction before 0034.
    recipientName: text("recipient_name"),
    recipientEmail: text("recipient_email"),
    sentOn: date("sent_on"),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("site_instruction_contract_number_key").on(t.contractId, t.number),
    uniqueIndex("site_instruction_variation_key").on(t.variationId),
    index("site_instruction_contract_idx").on(t.contractId),
    index("site_instruction_unit_idx").on(t.orgUnitId),
  ],
);

export const defect = ecapital.table(
  "defect",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    // RULE (R12, ADR-0017): a defect always belongs to a unit, whether or not
    // it belongs to a contract or a project. The trigger in 0006 takes it
    // from the parent where there is one.
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    source: defectSource("source").notNull(),
    contractId: uuid("contract_id").references(() => contract.id),
    projectId: uuid("project_id").references(() => project.id),
    areaId: uuid("area_id").references(() => area.id),
    // M4 (migration 0017) typed this uuid and pointed it at the asset
    // register; 0006 created it as text «until the table exists».
    assetId: uuid("asset_id"),
    descriptionEl: text("description_el").notNull(),
    // M8 document register; empty until then.
    photoIds: text("photo_ids").array().notNull().default(sql`'{}'`),
    estimatedCost: numeric("estimated_cost", { precision: 14, scale: 2 }),
    riskBand: riskBand("risk_band").notNull(),
    // RULE (R35): funded means a capital project is paying for it, so a
    // funded defect carries the project it is funded from (CHECK in 0006).
    funded: boolean("funded").notNull().default(false),
    targetProjectId: uuid("target_project_id").references(() => project.id),
    status: defectStatus("status").notNull().default("OPEN"),
    raisedBy: uuid("raised_by")
      .notNull()
      .references(() => appUser.id),
    raisedAt: timestamp("raised_at", { withTimezone: true }).notNull().defaultNow(),
    // R12: contract completion + extensions + defectsLiabilityMonths, for a
    // HANDOVER defect; null for every other source.
    dueDate: date("due_date"),
    closedAt: timestamp("closed_at", { withTimezone: true }),
    closedBy: uuid("closed_by").references(() => appUser.id),
    createdAt,
    updatedAt,
  },
  (t) => [
    index("defect_unit_idx").on(t.orgUnitId),
    index("defect_contract_idx").on(t.contractId),
    index("defect_project_idx").on(t.projectId),
    index("defect_target_project_idx").on(t.targetProjectId),
    index("defect_status_idx").on(t.status),
  ],
);

// ------------------------------------------------------------------- M1 --
// The Excel migration (R41). The SQL in ./migrations/0005_m1_import.sql is
// the source of truth; policies and audit triggers live only there.

export const budgetLineType = ecapital.enum("budget_line_type", ["FORECAST", "BUDGET"]);
export const costTxnType = ecapital.enum("cost_txn_type", ["COMMITMENT", "ACTUAL", "ACCRUAL"]);
export const costSource = ecapital.enum("cost_source", [
  "SAP_EXTRACT",
  "SAP_MCP",
  "MANUAL",
  "EXCEL_MIGRATION",
  // ADR-0029 (migration 0020): a booked eFinance invoice line.
  "EFINANCE",
]);
export const importSeverity = ecapital.enum("import_severity", ["ERROR", "WARN", "INFO"]);
export const projectNoteKind = ecapital.enum("project_note_kind", ["TECHNICAL"]);

// ------------------------------------------------------------------- M2 --
// The cost module: SAP ingestion, the four ledgers, the warn-and-flag rules,
// payment certificates, cash flow and accruals (R11, R13–R18, R31).
// Migration 0011_m2_cost.sql is the source of truth; ADR-0021 says why the
// rules are where they are.

// ADR-0036 (0026): CAPEX_LINES. ME2N and KSB1 stay for the batches already
// imported and are refused for new uploads.
export const sapReport = ecapital.enum("sap_report", ["ME2N", "KSB1", "FBL1N", "CAPEX_LINES"]);
export const importBatchStatus = ecapital.enum("import_batch_status", [
  "DRY_RUN",
  "PENDING_ALLOCATION",
  "COMMITTED",
  "FAILED",
]);
export const costMatchedBy = ecapital.enum("cost_matched_by", [
  "WBS",
  "PO",
  "COST_CENTRE",
  "MANUAL",
  "RULE",
  "NONE",
  // ADR-0036 (0026).
  "CONTRACT_REF",
  "EFINANCE_INVOICE",
]);
export const paymentCertStatus = ecapital.enum("payment_cert_status", [
  "DRAFT",
  "ENGINEER_APPROVED",
  "FINANCE_RECEIVED",
  "PAID",
]);
export const costWarningKey = ecapital.enum("cost_warning_key", [
  "commitmentOverYearBudget",
  "forecastOverApproved",
  "variationsOverTenPct",
  "certifiedOverContract",
  "retentionBeforeDlpEnd",
]);

export const importBatch = ecapital.table(
  "import_batch",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    source: text("source").notNull(),
    fileName: text("file_name").notNull(),
    fileSha256: text("file_sha256").notNull(),
    profileId: text("profile_id").notNull(),
    period: text("period"),
    rowsIn: integer("rows_in").notNull().default(0),
    rowsProject: integer("rows_project").notNull().default(0),
    rowsFooter: integer("rows_footer").notNull().default(0),
    rowsSkipped: integer("rows_skipped").notNull().default(0),
    rowsCreated: integer("rows_created").notNull().default(0),
    rowsUpdated: integer("rows_updated").notNull().default(0),
    rowsRejected: integer("rows_rejected").notNull().default(0),
    importedBy: text("imported_by"),
    // M2: the app_user behind the subject in `imported_by`, so the batch can
    // name whoever ran it without a second lookup.
    importedById: uuid("imported_by_id").references(() => appUser.id),
    importedAt: timestamp("imported_at", { withTimezone: true }).notNull().defaultNow(),
    // The capex CLI's reconciliation report (R41). 0011 renamed it so that
    // `report` could carry the SAP report a cost extract came from.
    reportJson: jsonb("report_json"),
    committed: boolean("committed").notNull().default(false),
    // M2 (R14): what the extract was, how the run ended, and the four counts
    // and two totals the shared ImportBatch publishes.
    report: sapReport("report"),
    status: importBatchStatus("status").notNull().default("PENDING_ALLOCATION"),
    rowsMatched: integer("rows_matched").notNull().default(0),
    rowsUnmatched: integer("rows_unmatched").notNull().default(0),
    amountIn: numeric("amount_in", { precision: 16, scale: 2 }).notNull().default("0"),
    amountMatched: numeric("amount_matched", { precision: 16, scale: 2 }).notNull().default("0"),
    errorEl: text("error_el"),
    errorEn: text("error_en"),
    createdAt,
    updatedAt,
  },
  (t) => [
    index("import_batch_file_idx").on(t.fileSha256),
    index("import_batch_profile_idx").on(t.profileId, t.importedAt),
  ],
);

export const importException = ecapital.table(
  "import_exception",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    batchId: uuid("batch_id")
      .notNull()
      .references(() => importBatch.id, { onDelete: "cascade" }),
    rule: text("rule").notNull(),
    severity: importSeverity("severity").notNull(),
    rowNo: integer("row_no"),
    projectTitle: text("project_title"),
    value: text("value"),
    messageEl: text("message_el").notNull(),
    messageEn: text("message_en").notNull(),
    // M2 (R14): the skipped row this exception is about, where there is one.
    costTxnId: uuid("cost_txn_id"),
    createdAt,
  },
  (t) => [index("import_exception_batch_idx").on(t.batchId, t.rule, t.rowNo)],
);

export const budgetLine = ecapital.table(
  "budget_line",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    projectId: uuid("project_id").references(() => project.id, { onDelete: "cascade" }),
    vintageId: text("vintage_id").notNull(),
    lineType: budgetLineType("line_type").notNull(),
    // 9999 is the sentinel for "beyond the horizon" (CAPEX-03 §2 cols X, AI).
    budgetYear: integer("budget_year").notNull(),
    amount: numeric("amount", { precision: 14, scale: 2 }).notNull(),
    // M2: a cost category — works, equipment, fees, contingency, other — and
    // not one of the six kinds of project. 0011 retyped it; the value is the
    // i18n key suffix S04 groups the four ledgers by.
    category: text("category"),
    sapGl: text("sap_gl"),
    approvedAmount: numeric("approved_amount", { precision: 14, scale: 2 }),
    revisedAmount: numeric("revised_amount", { precision: 14, scale: 2 }),
    importBatchId: uuid("import_batch_id").references(() => importBatch.id, {
      onDelete: "set null",
    }),
    sourceRowNo: integer("source_row_no"),
    createdAt,
    updatedAt,
  },
  (t) => [
    index("budget_line_unit_year_idx").on(t.orgUnitId, t.budgetYear),
    index("budget_line_batch_idx").on(t.importBatchId),
  ],
);

export const costTxn = ecapital.table(
  "cost_txn",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    // M2 (R14): null until the row finds its project. A row in the unmatched
    // queue belongs to no unit, because nobody knows yet which unit it
    // belongs to — 0011 made the column nullable and wrote the two policies
    // that say who may see and allocate one.
    orgUnitId: text("org_unit_id").references(() => orgUnit.id),
    projectId: uuid("project_id").references(() => project.id, { onDelete: "cascade" }),
    contractId: uuid("contract_id").references(() => contract.id, { onDelete: "set null" }),
    budgetLineId: uuid("budget_line_id").references(() => budgetLine.id, { onDelete: "set null" }),
    txnType: costTxnType("txn_type").notNull(),
    source: costSource("source").notNull(),
    sourceRef: text("source_ref"),
    docDate: date("doc_date"),
    postingDate: date("posting_date"),
    // ADR-0038: GROSS, incl. VAT. `netAmount` and `vatAmount` where the feed
    // gave the two halves apart (eFinance); null for a SAP line.
    amount: numeric("amount", { precision: 14, scale: 2 }).notNull(),
    netAmount: numeric("net_amount", { precision: 14, scale: 2 }),
    vatAmount: numeric("vat_amount", { precision: 14, scale: 2 }),
    currency: text("currency").notNull().default("EUR"),
    description: text("description"),
    importBatchId: uuid("import_batch_id").references(() => importBatch.id, {
      onDelete: "set null",
    }),
    // M2 (R14): what the SAP row carried, and how it found its project.
    vendorName: text("vendor_name"),
    sapWbs: text("sap_wbs"),
    sapPo: text("sap_po"),
    costCentre: text("cost_centre"),
    glAccount: text("gl_account"),
    matchedBy: costMatchedBy("matched_by").notNull().default("NONE"),
    // ADR-0036 (0026): what a SAP capital line carries. Null on every other source.
    vendorNo: text("vendor_no"),
    contractRef: text("contract_ref"),
    invoiceRef: text("invoice_ref"),
    efinanceInvoiceId: text("efinance_invoice_id"),
    // A row the allocator passed over: still unmatched, still in the batch,
    // no longer offered by the queue.
    skipped: boolean("skipped").notNull().default(false),
    // Generated in the database; what a remembered allocation rule matches on.
    descriptionNorm: text("description_norm").generatedAlwaysAs(
      sql`ecapital.normalise(coalesce(description, ''))`,
    ),
    createdAt,
    updatedAt,
  },
  (t) => [
    index("cost_txn_project_idx").on(t.projectId),
    index("cost_txn_unit_date_idx").on(t.orgUnitId, t.docDate),
    index("cost_txn_batch_idx").on(t.importBatchId),
  ],
);

export const projectNote = ecapital.table(
  "project_note",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    projectId: uuid("project_id")
      .notNull()
      .references(() => project.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    kind: projectNoteKind("kind").notNull().default("TECHNICAL"),
    textEl: text("text_el").notNull(),
    importBatchId: uuid("import_batch_id").references(() => importBatch.id, {
      onDelete: "set null",
    }),
    sourceRowNo: integer("source_row_no"),
    createdAt,
    updatedAt,
  },
  (t) => [index("project_note_project_idx").on(t.projectId)],
);

// --------------------------------------------------------------- M2 tables --

/** R16: what the engineer sets on top of the commitments, per project. */
export const forecastInputs = ecapital.table("forecast_inputs", {
  projectId: uuid("project_id")
    .primaryKey()
    .references(() => project.id, { onDelete: "cascade" }),
  orgUnitId: text("org_unit_id")
    .notNull()
    .references(() => orgUnit.id),
  contingency: numeric("contingency", { precision: 14, scale: 2 }).notNull().default("0"),
  pendingVariationWeight: numeric("pending_variation_weight", { precision: 4, scale: 3 })
    .notNull()
    .default("0.5"),
  contingencyNoteEl: text("contingency_note_el"),
  createdAt,
  updatedAt,
});

/**
 * ADR-0037: a project's cash-flow plan, one row per month (YYYY-MM). When a
 * project has rows here, S04's «Προγραμματισμένο» reads them instead of the
 * budget line spread over twelve months. Written by whoever writes the
 * budget lines (0028's policy).
 */
export const projectCashflowPlan = ecapital.table(
  "project_cashflow_plan",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    projectId: uuid("project_id")
      .notNull()
      .references(() => project.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    period: text("period").notNull(),
    amount: numeric("amount", { precision: 14, scale: 2 }).notNull(),
    note: text("note"),
    updatedBy: uuid("updated_by").references(() => appUser.id, { onDelete: "set null" }),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("project_cashflow_plan_period_key").on(t.projectId, t.period),
    index("project_cashflow_plan_unit_idx").on(t.orgUnitId),
  ],
);

/**
 * R14: the allocation somebody made once, remembered. Vendor plus the
 * normalised narrative points at a project and, where there is one, a
 * contract; the next import applies it as matchedBy RULE.
 */
export const allocationRule = ecapital.table(
  "allocation_rule",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    projectId: uuid("project_id")
      .notNull()
      .references(() => project.id, { onDelete: "cascade" }),
    contractId: uuid("contract_id").references(() => contract.id, { onDelete: "set null" }),
    vendorName: text("vendor_name").notNull(),
    vendorNorm: text("vendor_norm").notNull(),
    // ADR-0036 (0026): a capital-line rule is keyed on SAP's vendor number.
    vendorNo: text("vendor_no"),
    textNorm: text("text_norm").notNull().default(""),
    hits: integer("hits").notNull().default(0),
    createdBy: uuid("created_by").references(() => appUser.id),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("allocation_rule_key").on(t.vendorNorm, t.textNorm).where(sql`vendor_no is null`),
    uniqueIndex("allocation_rule_vendor_no_key")
      .on(t.vendorNo, t.textNorm)
      .where(sql`vendor_no is not null`),
    index("allocation_rule_project_idx").on(t.projectId),
  ],
);

/**
 * R11: the payment certificate. The derived figures — retention held,
 * previously certified, net payable — are columns because they are what was
 * certified on the day; the API computes them and never takes them from a
 * body (ADR-0021).
 */
export const paymentCert = ecapital.table(
  "payment_cert",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    contractId: uuid("contract_id")
      .notNull()
      .references(() => contract.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    number: integer("number").notNull(),
    periodFrom: date("period_from").notNull(),
    periodTo: date("period_to").notNull(),
    workDoneValue: numeric("work_done_value", { precision: 14, scale: 2 }).notNull(),
    materialsOnSite: numeric("materials_on_site", { precision: 14, scale: 2 })
      .notNull()
      .default("0"),
    retentionHeld: numeric("retention_held", { precision: 14, scale: 2 }).notNull().default("0"),
    previousCertified: numeric("previous_certified", { precision: 14, scale: 2 })
      .notNull()
      .default("0"),
    netPayable: numeric("net_payable", { precision: 14, scale: 2 }).notNull().default("0"),
    // ADR-0038 (0031): the rate (the contract's when none is written), the
    // VAT on the net payable and the gross finance pays. Generated.
    vatRate: vatRate("vat_rate"),
    vatAmount: numeric("vat_amount", { precision: 14, scale: 2 }).generatedAlwaysAs(
      sql`ecapital.vat_of(net_payable, vat_rate)`,
    ),
    grossPayable: numeric("gross_payable", { precision: 14, scale: 2 }).generatedAlwaysAs(
      sql`net_payable + ecapital.vat_of(net_payable, vat_rate)`,
    ),
    status: paymentCertStatus("status").notNull().default("DRAFT"),
    createdBy: uuid("created_by")
      .notNull()
      .references(() => appUser.id),
    // R11: the CHECK in 0011 refuses a row where this equals created_by,
    // whoever is asking and whichever code path asks (ADR-0015's precedent).
    approvedBy: uuid("approved_by").references(() => appUser.id),
    approvedAt: timestamp("approved_at", { withTimezone: true }),
    sapInvoiceRef: text("sap_invoice_ref"),
    paidDate: date("paid_date"),
    retentionReleased: boolean("retention_released").notNull().default(false),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("payment_cert_contract_number_key").on(t.contractId, t.number),
    index("payment_cert_contract_idx").on(t.contractId),
    index("payment_cert_unit_status_idx").on(t.orgUnitId, t.status),
  ],
);

/** R31: a warn-and-flag rule that fired, and whether anybody dismissed it. */
export const costWarning = ecapital.table(
  "cost_warning",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    projectId: uuid("project_id")
      .notNull()
      .references(() => project.id, { onDelete: "cascade" }),
    contractId: uuid("contract_id").references(() => contract.id, { onDelete: "cascade" }),
    key: costWarningKey("key").notNull(),
    sentenceEl: text("sentence_el").notNull(),
    sentenceEn: text("sentence_en").notNull(),
    amount: numeric("amount", { precision: 16, scale: 2 }),
    firedAt: timestamp("fired_at", { withTimezone: true }).notNull().defaultNow(),
    dismissedBy: uuid("dismissed_by").references(() => appUser.id),
    dismissedAt: timestamp("dismissed_at", { withTimezone: true }),
    createdAt,
    updatedAt,
  },
  (t) => [index("cost_warning_project_idx").on(t.projectId, t.firedAt)],
);

/**
 * CAPEX-01 §7 asks each warning to send an email to the head of estates.
 * There is no SMTP server yet, so the row is written and a sender picks it up
 * when there is one (ADR-0021). Written only by ecapital.queue_email.
 */
export const emailOutbox = ecapital.table(
  "email_outbox",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    orgUnitId: text("org_unit_id").references(() => orgUnit.id),
    toEmail: text("to_email").notNull(),
    toName: text("to_name"),
    subjectEl: text("subject_el").notNull(),
    subjectEn: text("subject_en").notNull(),
    bodyEl: text("body_el").notNull(),
    bodyEn: text("body_en").notNull(),
    entityType: text("entity_type").notNull(),
    entityId: text("entity_id"),
    createdAt,
    sentAt: timestamp("sent_at", { withTimezone: true }),
    // 0037 (ADR-0040): the last send error's sentence, redacted.
    error: text("error"),
    attempts: integer("attempts").notNull().default(0),
    nextAttemptAt: timestamp("next_attempt_at", { withTimezone: true }).notNull().defaultNow(),
    lastErrorCode: text("last_error_code"),
    failedAt: timestamp("failed_at", { withTimezone: true }),
    // 0038: passed over for its age, and when an administrator last requeued it.
    skippedAt: timestamp("skipped_at", { withTimezone: true }),
    requeuedAt: timestamp("requeued_at", { withTimezone: true }),
  },
  (t) => [index("email_outbox_unsent_idx").on(t.createdAt)],
);

// ------------------------------------------------------------------- M8 --
// eArchive — the documents eCapital files with ΟΚΥπΥ's protocol and records
// system, the queue that files them and the events eArchive sends back.
// Migration 0014_earchive_outbox.sql is the source of truth; ADR-0023 says
// why the queue row and the document row share one transaction.

export const documentKind = ecapital.enum("document_kind", [
  "AWARD_DECISION",
  "BUSINESS_CASE",
  "VARIATION",
  "PERMIT",
  "PAYMENT_CERT",
  "OTHER",
  // M4 (0017): an asset's O&M manual, certificate, commissioning pack,
  // warranty, drawing or photo. R28.
  "ASSET_DOCUMENT",
  // M5 (0022): a photograph or the contractor's report on a work order.
  // ADR-0031 §11.
  "WORK_ORDER_DOCUMENT",
  // 0029 (ADR-0035 §4): a claim's letter, the reply to it, a lawyer's letter.
  "CLAIM_LETTER",
  "CLAIM_REPLY",
  "CLAIM_LEGAL_LETTER",
  // 0030: an RFI's sent e-mail or the reply to it (owner decision 25/11/2026).
  "RFI_EVIDENCE",
  // 0034: a site instruction's sent e-mail or letter (owner request 26/11/2026).
  "SITE_INSTRUCTION_EVIDENCE",
]);
export const dmsOutboxStatus = ecapital.enum("dms_outbox_status", [
  "QUEUED",
  "SENDING",
  "SENT",
  "FAILED",
  "HELD",
]);
export const dmsEventKind = ecapital.enum("dms_event_kind", [
  "protocol.deleted",
  "legal_hold.set",
  "legal_hold.cleared",
]);

/**
 * CAPEX-01 §4's `document`, with the eArchive contract on the end of it. The
 * bytes under `object_key` are the operational copy eCapital needs in order
 * to send the file; eArchive is the archive (INTEGRATION §6, ADR-0023).
 */
export const document = ecapital.table(
  "document",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    entityType: text("entity_type").notNull(),
    entityId: uuid("entity_id").notNull(),
    kind: documentKind("kind").notNull(),
    titleEl: text("title_el").notNull(),
    filename: text("filename").notNull(),
    mime: text("mime").notNull(),
    size: bigint("size", { mode: "number" }).notNull(),
    sha256: text("sha256").notNull(),
    version: integer("version").notNull().default(1),
    objectKey: text("object_key").notNull().unique(),
    sourceRef: text("source_ref").unique(),
    protocolId: text("protocol_id"),
    protocolNumber: text("protocol_number"),
    legalHold: boolean("legal_hold").notNull().default(false),
    legalHoldAt: timestamp("legal_hold_at", { withTimezone: true }),
    deletedAt: timestamp("deleted_at", { withTimezone: true }),
    uploadedBy: uuid("uploaded_by").references(() => appUser.id, { onDelete: "set null" }),
    createdAt,
    updatedAt,
  },
  (t) => [
    index("document_unit_idx").on(t.orgUnitId),
    index("document_entity_idx").on(t.entityType, t.entityId),
  ],
);

/** Written only by ecapital.dms_queue, in the upload's own transaction. */
export const dmsOutbox = ecapital.table(
  "dms_outbox",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    sourceRef: text("source_ref").notNull().unique(),
    sourceModule: text("source_module").notNull(),
    documentId: uuid("document_id").references(() => document.id, { onDelete: "set null" }),
    orgUnitId: text("org_unit_id").references(() => orgUnit.id),
    meta: jsonb("meta").notNull(),
    files: jsonb("files").notNull(),
    status: dmsOutboxStatus("status").notNull().default("QUEUED"),
    attempts: integer("attempts").notNull().default(0),
    nextAttemptAt: timestamp("next_attempt_at", { withTimezone: true }).notNull().defaultNow(),
    lastErrorCode: text("last_error_code"),
    lastErrorMessage: text("last_error_message"),
    protocolId: text("protocol_id"),
    protocolNumber: text("protocol_number"),
    createdAt,
    sentAt: timestamp("sent_at", { withTimezone: true }),
  },
  (t) => [index("dms_outbox_status_idx").on(t.status, t.createdAt)],
);

/** eArchive's callbacks. Unique on (event, protocol_id, at) — the idempotency. */
export const dmsEvent = ecapital.table(
  "dms_event",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    event: dmsEventKind("event").notNull(),
    protocolId: text("protocol_id").notNull(),
    protocolNumber: text("protocol_number"),
    sourceRef: text("source_ref"),
    at: timestamp("at", { withTimezone: true }).notNull(),
    receivedAt: timestamp("received_at", { withTimezone: true }).notNull().defaultNow(),
  },
  (t) => [uniqueIndex("dms_event_once").on(t.event, t.protocolId, t.at)],
);

// ------------------------------------------------------------------- M3 --
// Διακοπές συστήματος και άδειες εργασίας — the shutdown and permit-to-work
// module (R19–R25). Migration 0015_m3_permits.sql is the source of truth;
// ADR-0026 says why the matrix is versioned, why a system feed exists until
// M4 brings the asset register, and which rules are ASSUMPTIONS.
//
// NO PATIENT DATA: a permit records rooms, systems, times and staff
// decisions. Nothing below can hold anything about a person in a bed.

export const permitSystem = ecapital.enum("permit_system", [
  "ELECTRICAL",
  "HVAC",
  "MEDICAL_GAS",
  "WATER",
  "FIRE",
  "IT",
  "STEAM",
  "DRAINAGE",
]);
export const permitWorkKind = ecapital.enum("permit_work_kind", [
  "CONSTRUCTION",
  "RENOVATION",
  "MAINTENANCE",
  "INSPECTION",
  "OTHER",
]);
export const icraActivityType = ecapital.enum("icra_activity_type", ["A", "B", "C", "D"]);
export const icraClass = ecapital.enum("icra_class", ["I", "II", "III", "IV", "V"]);
export const icraMatrixStatus = ecapital.enum("icra_matrix_status", [
  "DRAFT",
  "ACTIVE",
  "RETIRED",
]);
export const permitImpact = ecapital.enum("permit_impact", ["DIRECT", "INDIRECT"]);
export const approvalRole = ecapital.enum("approval_role", [
  "INFECTION_CONTROL",
  "WARD_MANAGER",
  "NURSING",
  "TECHNICAL",
  "SAFETY",
  "HOSPITAL_DIRECTOR",
]);
export const routingReason = ecapital.enum("routing_reason", [
  "classThreeOrAbove",
  "clinicalAreaTouched",
  "inpatientAreaTouched",
  "always",
  "ilsmRequired",
  "durationAboveThreshold",
  "classFive",
]);
export const approvalDecision = ecapital.enum("approval_decision", [
  "PENDING",
  "APPROVED",
  "RETURNED",
  "REJECTED",
]);
export const permitStatus = ecapital.enum("permit_status", [
  "DRAFT",
  "SUBMITTED",
  "CLINICAL_REVIEW",
  "APPROVED",
  "ACTIVE",
  "BREACH",
  "CLOSED",
  "REJECTED",
]);
export const permitClashKind = ecapital.enum("permit_clash_kind", [
  "REDUNDANT_HALVES",
  "TWO_THEATRES",
  "SAME_AREA_OVERLAP",
]);

/** R20: the local edition of the ASHE ICRA 2.0 matrix, versioned, never edited. */
export const icraMatrixVersion = ecapital.table("icra_matrix_version", {
  id: text("id").primaryKey(),
  basedOn: text("based_on").notNull(),
  effectiveFrom: date("effective_from").notNull(),
  approvedByName: text("approved_by_name"),
  approvedAt: timestamp("approved_at", { withTimezone: true }),
  status: icraMatrixStatus("status").notNull().default("DRAFT"),
  notesEl: text("notes_el"),
  createdAt,
  updatedAt,
});

export const icraMatrixCell = ecapital.table(
  "icra_matrix_cell",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    versionId: text("version_id")
      .notNull()
      .references(() => icraMatrixVersion.id, { onDelete: "cascade" }),
    activityType: icraActivityType("activity_type").notNull(),
    riskGroup: patientRiskGroup("risk_group").notNull(),
    icraClass: icraClass("icra_class").notNull(),
    controls: jsonb("controls").notNull().default(sql`'[]'::jsonb`),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("icra_matrix_cell_version_id_activity_type_risk_group_key").on(
      t.versionId,
      t.activityType,
      t.riskGroup,
    ),
    index("icra_matrix_cell_version_idx").on(t.versionId),
  ],
);

/** R19 (§6.1): which areas a system serves, until M4's asset register says so. */
export const systemFeed = ecapital.table(
  "system_feed",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    system: permitSystem("system").notNull(),
    sourceAreaId: uuid("source_area_id").references(() => area.id, { onDelete: "set null" }),
    servesAreaIds: uuid("serves_area_ids").array().notNull().default(sql`'{}'`),
    labelEl: text("label_el").notNull(),
    createdAt,
    updatedAt,
  },
  (t) => [index("system_feed_unit_idx").on(t.orgUnitId, t.system)],
);

export const shutdownPermit = ecapital.table(
  "shutdown_permit",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    ref: text("ref"),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    projectId: uuid("project_id").references(() => project.id, { onDelete: "set null" }),
    contractId: uuid("contract_id").references(() => contract.id, { onDelete: "set null" }),
    titleEl: text("title_el").notNull(),
    descriptionEl: text("description_el").notNull().default(""),
    workKind: permitWorkKind("work_kind").notNull(),
    systems: permitSystem("systems").array().notNull(),
    plannedStart: timestamp("planned_start", { withTimezone: true }).notNull(),
    plannedEnd: timestamp("planned_end", { withTimezone: true }).notNull(),
    actualStart: timestamp("actual_start", { withTimezone: true }),
    actualEnd: timestamp("actual_end", { withTimezone: true }),
    icra: jsonb("icra"),
    icraClass: icraClass("icra_class"),
    surrounding: jsonb("surrounding").notNull().default(sql`'[]'::jsonb`),
    ilsm: jsonb("ilsm"),
    contingencyPlanEl: text("contingency_plan_el"),
    status: permitStatus("status").notNull().default("DRAFT"),
    /** True while the window is the placeholder the API invented (0016). */
    windowProvisional: boolean("window_provisional").notNull().default(false),
    closeout: jsonb("closeout"),
    clashes: jsonb("clashes").notNull().default(sql`'[]'::jsonb`),
    requestedBy: uuid("requested_by")
      .notNull()
      .references(() => appUser.id),
    requestedAt: timestamp("requested_at", { withTimezone: true }).notNull().defaultNow(),
    submittedAt: timestamp("submitted_at", { withTimezone: true }),
    approvedAt: timestamp("approved_at", { withTimezone: true }),
    closedBy: uuid("closed_by").references(() => appUser.id),
    closedAt: timestamp("closed_at", { withTimezone: true }),
    breachedAt: timestamp("breached_at", { withTimezone: true }),
    /** 0035: the handback in two steps — set while it waits for acceptance. */
    closeoutSubmittedAt: timestamp("closeout_submitted_at", { withTimezone: true }),
    closeoutSubmittedBy: uuid("closeout_submitted_by").references(() => appUser.id),
    /** 0035: the last return of a handback, with its comment. */
    closeoutReturnedAt: timestamp("closeout_returned_at", { withTimezone: true }),
    closeoutReturnedBy: uuid("closeout_returned_by").references(() => appUser.id),
    closeoutReturnCommentEl: text("closeout_return_comment_el"),
    createdAt,
    updatedAt,
  },
  (t) => [
    index("shutdown_permit_unit_idx").on(t.orgUnitId, t.status),
    index("shutdown_permit_window_idx").on(t.plannedStart, t.plannedEnd),
  ],
);

export const shutdownPermitArea = ecapital.table(
  "shutdown_permit_area",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    permitId: uuid("permit_id")
      .notNull()
      .references(() => shutdownPermit.id, { onDelete: "cascade" }),
    areaId: uuid("area_id")
      .notNull()
      .references(() => area.id),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    impact: permitImpact("impact").notNull(),
    viaSystem: permitSystem("via_system"),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("shutdown_permit_area_permit_id_area_id_key").on(t.permitId, t.areaId),
    index("shutdown_permit_area_permit_idx").on(t.permitId),
  ],
);

export const permitApproval = ecapital.table(
  "permit_approval",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    permitId: uuid("permit_id")
      .notNull()
      .references(() => shutdownPermit.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    role: approvalRole("role").notNull(),
    reason: routingReason("reason").notNull(),
    areaId: uuid("area_id").references(() => area.id),
    approverId: uuid("approver_id").references(() => appUser.id),
    decision: approvalDecision("decision").notNull().default("PENDING"),
    commentEl: text("comment_el"),
    decidedAt: timestamp("decided_at", { withTimezone: true }),
    dueAt: timestamp("due_at", { withTimezone: true }).notNull(),
    slaHours: integer("sla_hours").notNull(),
    createdAt,
    updatedAt,
  },
  (t) => [
    index("permit_approval_permit_idx").on(t.permitId),
    index("permit_approval_approver_idx").on(t.approverId, t.decision),
  ],
);

/** §6.4 and §9: who answers for a room, and in which capacity (ADR-0020's shape). */
export const areaClinicalOwner = ecapital.table(
  "area_clinical_owner",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    areaId: uuid("area_id")
      .notNull()
      .references(() => area.id, { onDelete: "cascade" }),
    userId: uuid("user_id")
      .notNull()
      .references(() => appUser.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    approvalRole: approvalRole("approval_role").notNull(),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("area_clinical_owner_area_id_user_id_approval_role_key").on(
      t.areaId,
      t.userId,
      t.approvalRole,
    ),
  ],
);

/** The capacities that answer for a whole unit rather than for one room. */
export const unitApprover = ecapital.table(
  "unit_approver",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id, { onDelete: "cascade" }),
    userId: uuid("user_id")
      .notNull()
      .references(() => appUser.id, { onDelete: "cascade" }),
    approvalRole: approvalRole("approval_role").notNull(),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("unit_approver_org_unit_id_user_id_approval_role_key").on(
      t.orgUnitId,
      t.userId,
      t.approvalRole,
    ),
    index("unit_approver_unit_idx").on(t.orgUnitId, t.approvalRole),
  ],
);

/** S14: unread, per person, per item. Never a gate on anything. */
export const inboxRead = ecapital.table(
  "inbox_read",
  {
    userId: uuid("user_id")
      .notNull()
      .references(() => appUser.id, { onDelete: "cascade" }),
    itemId: text("item_id").notNull(),
    readAt: timestamp("read_at", { withTimezone: true }).notNull().defaultNow(),
  },
  (t) => [primaryKey({ columns: [t.userId, t.itemId] })],
);

// ------------------------------------------------------------------- M4 --
// Πάγια — the asset register (R26–R30, R45). Migration 0017_m4_assets.sql is
// the source of truth; ADR-0028 records the lean scope the owner steered to
// on 20/09/2026, the tag scheme and what was deliberately left out.
//
// NO PATIENT DATA: an asset is a machine in a room. `servesAreaIds` names
// rooms, never people, and the two biomedical items in the seed carry nothing
// about anybody who was ever connected to one.

export const assetClass = ecapital.enum("asset_class", [
  "BUILDING_FABRIC",
  "HVAC",
  "ELECTRICAL",
  "MEDICAL_GAS",
  "WATER",
  "FIRE",
  "LIFT",
  "BIOMEDICAL",
  "IT",
  "OTHER",
]);
export const assetStatus = ecapital.enum("asset_status", [
  "IN_SERVICE",
  "OUT_OF_SERVICE",
  "DISPOSED",
  "PLANNED",
]);
export const assetDocumentKind = ecapital.enum("asset_document_kind", [
  "OM_MANUAL",
  "CERT",
  "COMMISSIONING",
  "WARRANTY",
  "DRAWING",
  "PHOTO",
]);

// 0030, owner decision 25/11/2026: SAP's sixteen fixed-asset classes, the
// reference table `asset.sapAssetClass` points at. No org_unit_id: the same
// rows apply in every unit, like `budgetCode`.
export const sapAssetClass = ecapital.table("sap_asset_class", {
  code: text("code").primaryKey(),
  nameEl: text("name_el").notNull(),
  nameEn: text("name_en").notNull(),
  active: boolean("active").notNull().default(true),
  createdAt,
  updatedAt,
});

export const asset = ecapital.table(
  "asset",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    areaId: uuid("area_id").references(() => area.id, { onDelete: "set null" }),
    /** `<UNITCODE>-<CLASS>-<NNNN>`, allocated by the database, immutable. */
    tag: text("tag").notNull().unique(),
    nameEl: text("name_el").notNull(),
    assetClass: assetClass("asset_class").notNull(),
    manufacturer: text("manufacturer"),
    model: text("model"),
    serialNo: text("serial_no"),
    installedDate: date("installed_date"),
    commissionedDate: date("commissioned_date"),
    sourceProjectId: uuid("source_project_id").references(() => project.id, {
      onDelete: "set null",
    }),
    sourceContractId: uuid("source_contract_id").references(() => contract.id, {
      onDelete: "set null",
    }),
    capitalCost: numeric("capital_cost", { precision: 14, scale: 2 }),
    warrantyEnd: date("warranty_end"),
    expectedLifeYears: integer("expected_life_years"),
    replacementYear: integer("replacement_year"),
    replacementCostEst: numeric("replacement_cost_est", { precision: 14, scale: 2 }),
    /** 1 = life-critical, 5 = cosmetic (CAPEX-01 §2, Maximo row). */
    criticality: integer("criticality").notNull(),
    /** NHS ERIC band A–E, «Φυσική κατάσταση». A CHECK, not an enum. */
    condition: text("condition"),
    conditionAssessedAt: timestamp("condition_assessed_at", { withTimezone: true }),
    parentAssetId: uuid("parent_asset_id"),
    /** CAPEX-01 §4 spells it `serves_area_ids[]`; text[], every element a uuid. */
    servesAreaIds: text("serves_area_ids").array().notNull().default(sql`'{}'`),
    system: permitSystem("system"),
    costCentre: text("cost_centre"),
    sapAssetNo: text("sap_asset_no"),
    // 0030: SAP's fixed-asset class, «111042». Prefilled from `assetClass`
    // by the default mapping and overridable; null where nobody has said.
    sapAssetClass: text("sap_asset_class").references(() => sapAssetClass.code),
    status: assetStatus("status").notNull().default("IN_SERVICE"),
    createdAt,
    updatedAt,
  },
  (t) => [
    index("asset_unit_idx").on(t.orgUnitId, t.status),
    index("asset_area_idx").on(t.areaId),
    index("asset_parent_idx").on(t.parentAssetId),
    index("asset_class_idx").on(t.orgUnitId, t.assetClass),
  ],
);

/** R28: the link to the `document` row eArchive files (ADR-0023). */
export const assetDocument = ecapital.table(
  "asset_document",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    assetId: uuid("asset_id")
      .notNull()
      .references(() => asset.id, { onDelete: "cascade" }),
    documentId: uuid("document_id")
      .notNull()
      .references(() => document.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    kind: assetDocumentKind("kind").notNull(),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("asset_document_asset_id_document_id_key").on(t.assetId, t.documentId),
    index("asset_document_asset_idx").on(t.assetId),
  ],
);

/** A plain reading. M5 builds the meter work on it; there is no analytics here. */
export const assetReading = ecapital.table(
  "asset_reading",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    assetId: uuid("asset_id")
      .notNull()
      .references(() => asset.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    takenAt: timestamp("taken_at", { withTimezone: true }).notNull().defaultNow(),
    readingType: text("reading_type").notNull(),
    value: numeric("value", { precision: 16, scale: 4 }).notNull(),
    unit: text("unit"),
    takenBy: uuid("taken_by")
      .notNull()
      .references(() => appUser.id),
    createdAt,
    updatedAt,
  },
  (t) => [index("asset_reading_asset_idx").on(t.assetId, t.takenAt)],
);

// ------------------------------------------------------------- eFinance --
// ADR-0029. eCapital's copies of what eFinance answered: the capital
// invoices and requisitions tagged with a CAP- reference, the vendor list,
// and where each feed's poll got to. Migration 0020_efinance_client.sql is
// the source of truth; policies and audit triggers live only there.

export const efinanceInvoice = ecapital.table(
  "efinance_invoice",
  {
    id: text("id").primaryKey(),
    orgUnitId: text("org_unit_id").references(() => orgUnit.id),
    contractId: uuid("contract_id").references(() => contract.id, { onDelete: "set null" }),
    invoiceNo: text("invoice_no"),
    invoiceDate: date("invoice_date"),
    sapBatchDate: date("sap_batch_date"),
    vendorCode: text("vendor_code"),
    vendorName: text("vendor_name"),
    entityCode: text("entity_code"),
    currency: text("currency").notNull(),
    net: numeric("net", { precision: 14, scale: 2 }),
    vat: numeric("vat", { precision: 14, scale: 2 }),
    gross: numeric("gross", { precision: 14, scale: 2 }),
    status: text("status"),
    ledger: text("ledger").notNull(),
    capRef: text("cap_ref"),
    reversedAt: timestamp("reversed_at", { withTimezone: true }),
    reversalSapDocNo: text("reversal_sap_doc_no"),
    reversalReason: text("reversal_reason"),
    // eFinance's own updated_at, not ours.
    updatedAt: timestamp("updated_at", { withTimezone: true }).notNull(),
    raw: jsonb("raw").notNull(),
    syncedAt: timestamp("synced_at", { withTimezone: true }).notNull().defaultNow(),
  },
  (t) => [
    index("efinance_invoice_contract_idx").on(t.contractId),
    index("efinance_invoice_cap_ref_idx").on(t.capRef),
    index("efinance_invoice_updated_idx").on(t.updatedAt),
  ],
);

export const efinanceInvoiceLine = ecapital.table(
  "efinance_invoice_line",
  {
    invoiceId: text("invoice_id")
      .notNull()
      .references(() => efinanceInvoice.id, { onDelete: "cascade" }),
    lineNo: integer("line_no").notNull(),
    orgUnitId: text("org_unit_id").references(() => orgUnit.id),
    descr: text("descr"),
    qty: numeric("qty", { precision: 14, scale: 3 }),
    unitPrice: numeric("unit_price", { precision: 14, scale: 2 }),
    lineTotal: numeric("line_total", { precision: 14, scale: 2 }),
    vatRate: numeric("vat_rate", { precision: 7, scale: 3 }),
    glAccount: text("gl_account"),
    costCentre: text("cost_centre"),
    budgetCode: text("budget_code"),
    wbsCode: text("wbs_code"),
  },
  (t) => [primaryKey({ columns: [t.invoiceId, t.lineNo] })],
);

export const efinanceRequisition = ecapital.table(
  "efinance_requisition",
  {
    id: text("id").primaryKey(),
    orgUnitId: text("org_unit_id").references(() => orgUnit.id),
    contractId: uuid("contract_id").references(() => contract.id, { onDelete: "set null" }),
    number: text("number").notNull(),
    description: text("description"),
    justification: text("justification"),
    entityCode: text("entity_code"),
    costCentre: text("cost_centre"),
    budgetCode: text("budget_code"),
    glAccount: text("gl_account"),
    amount: numeric("amount", { precision: 14, scale: 2 }),
    currency: text("currency").notNull(),
    status: text("status").notNull(),
    capRef: text("cap_ref"),
    poNumber: text("po_number"),
    // eFinance's own timestamps.
    createdAt: timestamp("created_at", { withTimezone: true }).notNull(),
    updatedAt: timestamp("updated_at", { withTimezone: true }).notNull(),
    raw: jsonb("raw").notNull(),
    syncedAt: timestamp("synced_at", { withTimezone: true }).notNull().defaultNow(),
  },
  (t) => [
    index("efinance_requisition_contract_idx").on(t.contractId),
    index("efinance_requisition_cap_ref_idx").on(t.capRef),
  ],
);

export const efinanceSyncState = ecapital.table("efinance_sync_state", {
  feed: text("feed").primaryKey(),
  cursor: text("cursor"),
  lastRunAt: timestamp("last_run_at", { withTimezone: true }),
  lastSuccessAt: timestamp("last_success_at", { withTimezone: true }),
  lastError: text("last_error"),
  rows: integer("rows").notNull().default(0),
});

export const efinanceVendor = ecapital.table("efinance_vendor", {
  vendorCode: text("vendor_code").primaryKey(),
  name: text("name").notNull(),
  // Generated in the database; what the vendor search matches on.
  nameNorm: text("name_norm").generatedAlwaysAs(sql`ecapital.normalise(name)`),
  vat: text("vat"),
  blocked: boolean("blocked").notNull().default(false),
  active: boolean("active").notNull().default(true),
  sapBatch: text("sap_batch"),
  // 0032: SAP's address e-mail and telephone, once eFinance sends them.
  email: text("email"),
  phone: text("phone"),
  syncedAt: timestamp("synced_at", { withTimezone: true }).notNull().defaultNow(),
});

// ------------------------------------------------------------------- M5 --
// Συντήρηση — the maintenance module (R32–R37). Migration
// 0022_m5_maintenance.sql is the source of truth; ADR-0031 records the
// decisions and packages/shared/src/maintenance.ts is the contract. Policies,
// the reference counter and the audit triggers live only in the SQL.
//
// NO PATIENT DATA: a work order is a machine, a room, a clock and the name of
// the member of staff who called it in.

export const slaBand = ecapital.enum("sla_band", ["CRITICAL", "P1", "P2"]);
export const pmFrequency = ecapital.enum("pm_frequency", [
  "DAILY",
  "WEEKLY",
  "MONTHLY",
  "QUARTERLY",
  "SEMIANNUAL",
  "ANNUAL",
]);
export const maintenanceContractStatus = ecapital.enum("maintenance_contract_status", [
  "ACTIVE",
  "ENDED",
]);
export const workOrderKind = ecapital.enum("work_order_kind", ["CORRECTIVE", "PM", "STATUTORY"]);
export const workOrderStatus = ecapital.enum("work_order_status", [
  "OPEN",
  "ACKNOWLEDGED",
  "IN_PROGRESS",
  "PAUSED",
  "RESTORED",
  "COMPLETED",
  "CANCELLED",
]);
export const workOrderSource = ecapital.enum("work_order_source", [
  "VENDOR_ONSITE",
  "NURSING",
  "TECHNICAL_SERVICES",
  "PM_PROGRAMME",
  "OTHER",
]);
export const failureCode = ecapital.enum("failure_code", [
  "NO_OUTPUT",
  "DEGRADED",
  "LEAK",
  "NOISE_VIBRATION",
  "ELECTRICAL_FAULT",
  "CONTROL_FAULT",
  "ALARM",
  "DAMAGE",
  "OTHER",
]);
export const causeCode = ecapital.enum("cause_code", [
  "WEAR",
  "LACK_OF_PM",
  "MISUSE",
  "POWER_SUPPLY",
  "ENVIRONMENT",
  "DESIGN",
  "EXTERNAL",
  "UNKNOWN",
]);
export const remedyCode = ecapital.enum("remedy_code", [
  "REPAIR",
  "REPLACE_PART",
  "REPLACE_UNIT",
  "ADJUST",
  "CLEAN",
  "RESET",
  "TEMPORARY_FIX",
  "NO_FAULT_FOUND",
]);
export const workOrderEventKind = ecapital.enum("work_order_event_kind", [
  "CREATED",
  "ACKNOWLEDGED",
  "STARTED",
  "PAUSED",
  "RESUMED",
  "RESTORED",
  "COMPLETED",
  "CANCELLED",
  "NOTE",
  "ESCALATED",
  "EXTENSION",
  "CODED",
  "PHOTO",
  "TO_BACKLOG",
  "EDITED",
]);
export const backlogKind = ecapital.enum("backlog_kind", [
  "REPAIR",
  "REPLACEMENT",
  "UPGRADE",
  "STATUTORY",
]);
export const backlogStatus = ecapital.enum("backlog_status", ["OPEN", "FUNDED", "DONE", "DROPPED"]);
export const backlogAutoReason = ecapital.enum("backlog_auto_reason", [
  "THREE_CORRECTIVE_IN_12_MONTHS",
  "REPAIR_COST_OVER_THRESHOLD",
]);

/** ADR-0031 §1: the umbrella agreement. Not a capital `contract`. */
export const maintenanceContract = ecapital.table(
  "maintenance_contract",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    contractorId: uuid("contractor_id")
      .notNull()
      .references(() => contractor.id),
    contractId: uuid("contract_id").references(() => contract.id, { onDelete: "set null" }),
    ref: text("ref").notNull(),
    titleEl: text("title_el").notNull(),
    startDate: date("start_date").notNull(),
    endDate: date("end_date"),
    roundTheClock: boolean("round_the_clock").notNull().default(true),
    normalHoursFrom: text("normal_hours_from").notNull().default("07:30"),
    normalHoursTo: text("normal_hours_to").notNull().default("15:00"),
    availabilityHoursYear: integer("availability_hours_year").notNull().default(8600),
    availabilityPenaltyCriticalPerHour: numeric("availability_penalty_critical_per_hour", {
      precision: 14,
      scale: 2,
    })
      .notNull()
      .default("5"),
    availabilityPenaltyOtherPerHour: numeric("availability_penalty_other_per_hour", {
      precision: 14,
      scale: 2,
    })
      .notNull()
      .default("1"),
    penaltyCapPct: numeric("penalty_cap_pct", { precision: 5, scale: 2 }).notNull().default("10"),
    contractValue: numeric("contract_value", { precision: 14, scale: 2 }),
    status: maintenanceContractStatus("status").notNull().default("ACTIVE"),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("maintenance_contract_org_unit_id_ref_key").on(t.orgUnitId, t.ref),
    index("maintenance_contract_unit_idx").on(t.orgUnitId, t.status),
  ],
);

/** One line of the response-time table. The three rates are null on purpose (ADR-0031 §2). */
export const slaSystem = ecapital.table(
  "sla_system",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    maintenanceContractId: uuid("maintenance_contract_id")
      .notNull()
      .references(() => maintenanceContract.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    code: text("code").notNull(),
    nameEl: text("name_el").notNull(),
    band: slaBand("band").notNull(),
    responseHours: numeric("response_hours", { precision: 6, scale: 2 }).notNull(),
    restoreHours: numeric("restore_hours", { precision: 6, scale: 2 }).notNull(),
    reportHours: numeric("report_hours", { precision: 6, scale: 2 }).notNull(),
    pmFrequencies: pmFrequency("pm_frequencies").array().notNull().default(sql`'{}'`),
    penaltyPmPerDay: numeric("penalty_pm_per_day", { precision: 14, scale: 2 }),
    penaltyResponsePerHour: numeric("penalty_response_per_hour", { precision: 14, scale: 2 }),
    penaltyRestorePerHour: numeric("penalty_restore_per_hour", { precision: 14, scale: 2 }),
    assetClass: assetClass("asset_class"),
    permitSystem: permitSystem("permit_system"),
    active: boolean("active").notNull().default(true),
    createdAt,
    updatedAt,
  },
  (t) => [
    uniqueIndex("sla_system_maintenance_contract_id_code_key").on(t.maintenanceContractId, t.code),
    index("sla_system_unit_idx").on(t.orgUnitId),
  ],
);

/** One line of the preventive programme (R32). */
export const pmSchedule = ecapital.table(
  "pm_schedule",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    maintenanceContractId: uuid("maintenance_contract_id")
      .notNull()
      .references(() => maintenanceContract.id, { onDelete: "cascade" }),
    slaSystemId: uuid("sla_system_id")
      .notNull()
      .references(() => slaSystem.id, { onDelete: "cascade" }),
    assetId: uuid("asset_id").references(() => asset.id, { onDelete: "set null" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    titleEl: text("title_el").notNull(),
    frequency: pmFrequency("frequency").notNull(),
    checklistEl: text("checklist_el"),
    nextDue: date("next_due").notNull(),
    leadDays: integer("lead_days").notNull().default(14),
    active: boolean("active").notNull().default(true),
    lastGeneratedAt: timestamp("last_generated_at", { withTimezone: true }),
    createdAt,
    updatedAt,
  },
  (t) => [index("pm_schedule_unit_idx").on(t.orgUnitId)],
);

/** R33/R34: the order, its three deadlines and its coding. */
export const workOrder = ecapital.table(
  "work_order",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    /** `<UNITCODE>-WO-<YYYY>-<NNNN>`, allocated by the database, immutable. */
    ref: text("ref").notNull().unique(),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    kind: workOrderKind("kind").notNull(),
    status: workOrderStatus("status").notNull().default("OPEN"),
    source: workOrderSource("source").notNull(),
    maintenanceContractId: uuid("maintenance_contract_id").references(
      () => maintenanceContract.id,
      { onDelete: "set null" },
    ),
    slaSystemId: uuid("sla_system_id").references(() => slaSystem.id, { onDelete: "set null" }),
    band: slaBand("band"),
    assetId: uuid("asset_id").references(() => asset.id, { onDelete: "set null" }),
    areaId: uuid("area_id").references(() => area.id, { onDelete: "set null" }),
    pmScheduleId: uuid("pm_schedule_id").references(() => pmSchedule.id, {
      onDelete: "set null",
    }),
    titleEl: text("title_el").notNull(),
    descriptionEl: text("description_el"),
    calledAt: timestamp("called_at", { withTimezone: true }).notNull(),
    dueResponseAt: timestamp("due_response_at", { withTimezone: true }),
    /** The restore deadline before any extension; internal, not in the contract. */
    dueRestoreBaseAt: timestamp("due_restore_base_at", { withTimezone: true }),
    dueRestoreAt: timestamp("due_restore_at", { withTimezone: true }),
    dueReportAt: timestamp("due_report_at", { withTimezone: true }),
    dueDate: date("due_date"),
    respondedAt: timestamp("responded_at", { withTimezone: true }),
    startedAt: timestamp("started_at", { withTimezone: true }),
    restoredAt: timestamp("restored_at", { withTimezone: true }),
    completedAt: timestamp("completed_at", { withTimezone: true }),
    reportReceivedAt: timestamp("report_received_at", { withTimezone: true }),
    cancelledAt: timestamp("cancelled_at", { withTimezone: true }),
    extensionDays: integer("extension_days").notNull().default(0),
    extensionReasonEl: text("extension_reason_el"),
    failureCode: failureCode("failure_code"),
    causeCode: causeCode("cause_code"),
    remedyCode: remedyCode("remedy_code"),
    costEstimate: numeric("cost_estimate", { precision: 14, scale: 2 }),
    costActual: numeric("cost_actual", { precision: 14, scale: 2 }),
    partsNoteEl: text("parts_note_el"),
    closeoutNoteEl: text("closeout_note_el"),
    assignedToEl: text("assigned_to_el"),
    raisedBy: uuid("raised_by").references(() => appUser.id, { onDelete: "set null" }),
    escalatedAt: timestamp("escalated_at", { withTimezone: true }),
    backlogItemId: uuid("backlog_item_id"),
    createdAt,
    updatedAt,
  },
  (t) => [
    index("work_order_unit_idx").on(t.orgUnitId, t.status),
    index("work_order_contract_idx").on(t.maintenanceContractId, t.calledAt),
  ],
);

/** The story of an order. Append-only. */
export const workOrderEvent = ecapital.table(
  "work_order_event",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    workOrderId: uuid("work_order_id")
      .notNull()
      .references(() => workOrder.id, { onDelete: "cascade" }),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    at: timestamp("at", { withTimezone: true }).notNull().defaultNow(),
    byId: uuid("by_id").references(() => appUser.id, { onDelete: "set null" }),
    kind: workOrderEventKind("kind").notNull(),
    noteEl: text("note_el"),
    documentId: uuid("document_id").references(() => document.id, { onDelete: "set null" }),
    createdAt,
    updatedAt,
  },
  (t) => [index("work_order_event_order_idx").on(t.workOrderId, t.at)],
);

/** R35: what the agreement will not absorb, banded like a defect. */
export const backlogItem = ecapital.table(
  "backlog_item",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    orgUnitId: text("org_unit_id")
      .notNull()
      .references(() => orgUnit.id),
    kind: backlogKind("kind").notNull(),
    titleEl: text("title_el").notNull(),
    descriptionEl: text("description_el"),
    riskBand: riskBand("risk_band").notNull(),
    costEstimate: numeric("cost_estimate", { precision: 14, scale: 2 }),
    assetId: uuid("asset_id").references(() => asset.id, { onDelete: "set null" }),
    slaSystemId: uuid("sla_system_id").references(() => slaSystem.id, { onDelete: "set null" }),
    sourceWorkOrderId: uuid("source_work_order_id").references(() => workOrder.id, {
      onDelete: "set null",
    }),
    autoDrafted: boolean("auto_drafted").notNull().default(false),
    autoReason: backlogAutoReason("auto_reason"),
    historyEl: text("history_el"),
    status: backlogStatus("status").notNull().default("OPEN"),
    targetProjectId: uuid("target_project_id").references(() => project.id, {
      onDelete: "set null",
    }),
    raisedBy: uuid("raised_by").references(() => appUser.id, { onDelete: "set null" }),
    raisedAt: timestamp("raised_at", { withTimezone: true }).notNull().defaultNow(),
    closedAt: timestamp("closed_at", { withTimezone: true }),
    createdAt,
    updatedAt,
  },
  (t) => [index("backlog_item_unit_idx").on(t.orgUnitId, t.status, t.riskBand)],
);
