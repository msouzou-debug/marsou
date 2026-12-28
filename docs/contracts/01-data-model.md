# Contract 01: data model

Owner: orchestrator. Source: build brief v2, section 8. Models live in `ehire/models/`, one file per group below. SQLAlchemy 2 declarative style. Table names are singular, as listed.

Conventions: integer primary key `id` unless noted; timestamps are stored in UTC as `DateTime(timezone=True)` and shown to people in Cyprus time (`EHIRE_TIMEZONE`, default `Europe/Nicosia`, summer time included); a date-only column (`leave_date`, holiday dates) is never shifted; money as `Numeric(12, 2)`; enums stored as short strings and checked in Python against contract 02; no cascading deletes anywhere. Rows are never deleted by the app except drafts and their files before submission.

## People and access (`models/access.py`)

| Table | Columns |
|---|---|
| `user` | id, username (unique), full_name, email, password_hash (nullable when AD only), auth_source [`local`, `ad`], must_change_password, language [`el`, `en`], line_manager_user_id → user (nullable), is_active, out_of_office, out_of_office_from, out_of_office_to, created_at |
| `role_permission` | role, permission_key. Primary key on both |
| `role_assignment` | id, user_id → user, role, directorate_id → directorate (null for central roles, `viewer` and `admin`), substitute_user_id → user (nullable), active_from, active_to. One active holder per (role, directorate_id), except `requester`, `viewer` and `admin`, which many people hold. At least one active user must always hold `admin`: Settings and the import refuse a deactivation or removal that would leave none |
| `user_directorate` | user_id, directorate_id. Which Directorates' requests a user may see (the eFinance "ticked entities" pattern) |

Permission keys for this module: `request.create`, `request.view_own`, `request.view_directorate`, `request.view_all`, `request.act`, `audit.view`, `settings.manage`.

`request.create` is held by `requester`, the four Directorate roles and the five central roles (`fin_mgmt_head`, `central_hr_officer`, `medical_director`, `nursing_director`, `ceo`), decided 14/11/2026. Not by `viewer` or `admin`. A central user has no Directorate, so the form offers every active one. The role-to-permission rows come from one file, `ehire/seed_data.json`, for the demo seed and for `flask create-admin`; migration 0003 adds the missing rows to an existing database.

## Master lists (`models/master.py`)

| Table | Columns |
|---|---|
| `directorate` | id, code, name_el, name_en, has_sci_director, is_active |
| `facility` | id, directorate_id → directorate, code, name_el, name_en, is_active, archive_site_code (nullable; eArchive folder code, migration 0005) |
| `position` | id, category, title_el, title_en, code (optional, 2 to 6 Latin capitals or digits, stored upper-case, not unique), is_active |
| `cost_centre` | id, code (unique, up to 20 characters, kept exactly as eFinance writes it: a 10-digit SAP code such as `1000000200`, never padded, trimmed or reformatted), name_el, name_en, is_active, directorate_id (nullable → directorate, indexed; migration 0007) |
| `oay_specialty` | id, name (English, as ΟΑΥ writes it), aliases_json, is_active |
| `public_holiday` | date (primary key), name_el, name_en |
| `setting` | key (primary key), value, updated_by, updated_at. Keys: `reminder_days`=2, `escalation_days`=5, `returned_timeout_days`=30, `max_file_mb`=20, `retention_years`=10 (assumed, recorded only: nothing deletes data, see operations.md), `number_prefix` (default `EHIRE`), `mail_backend`, `archive_transport`, `efinance_link` (`none` default or `http`, contract 07), `efinance_budget` (`exists` default, `figures` or `off`: what the step 2 and step 4 cards show from eFinance's budget answer, contract 07), `efinance_sync_last` (JSON: time, outcome, reason, counts and unknown entity codes of the last cost-centre sync), `efinance_cc_etag` (eFinance's last ETag; cleared when a cost centre is changed by hand or imported) |

Inactive list rows stay selectable on old requests and are hidden on new ones.

**Cost centres and Directorates.** A cost centre follows eFinance: same SAP code and name, and the entity it belongs to, which eHire holds as a Directorate of the same code. `cost_centre.directorate_id` empty means the cost centre belongs to no particular Directorate and is offered for every Directorate. A request's cost centre must be active and belong to the request's Directorate or to none. A cost centre already saved on a draft stays visible and selectable on that draft while the draft's Directorate is unchanged, even if it has since been deactivated or moved; submitting needs one that fits. Existing rows get no Directorate from migration 0007; the Excel import sets it (`directorate_code`). With the eFinance link on, `flask sync-cost-centres` keeps the rows in line with eFinance (contract 07, section 1): it adds, updates and switches off, never deletes, and leaves codes starting `T-` alone.

## Requests (`models/request.py`)

| Table | Columns |
|---|---|
| `request` | id, number (unique, null while draft), status, current_step, step3_phase, returned_from_step, round, directorate_id, facility_id, cost_centre_id, category, position_id, positions_count, reason, oay_specialty_id (nullable), need_text, alternatives_text, absence_flag, absence_text, new_need_origin, new_need_cover_so_far, new_need_plan, external_funding_flag, external_funding_text, route_snapshot_json, created_by → user, created_at, submitted_at, closed_at, returned_at (set while `returned`, else null), withdrawal_warned (default false; reset on each return) |
| `request_leaver` | id, request_id, round, name, leave_date, employment [`okypy_contract`, `civil_servant`], annual_employer_cost (filled at step 4) |
| `request_action` | id, request_id, round, step, phase (`inputs` \| `decision`, step 3 only, else null), role, actor_user_id, on_behalf_of_user_id, redirect_reason, action, payload_json, comment, supersedes_action_id → request_action, is_superseded, created_at |
| `request_financials` | id, request_id, round, period [`prev_year`, `ytd`], visits, procedures, revenue, payroll_cost, headcount, oay_specialty_id, oay_data_month, payroll_to_month, source [`manual`, `provider`], source_snapshot_json. Unique on (request_id, round, period) |
| `request_document` | id, request_id, round, file_name, mime, size, storage_ref, sha256, uploaded_by, uploaded_at |
| `task` | id, request_id, round, step, phase (`inputs` \| `decision`, step 3 only, else null), role, assignee_user_id (nullable = unassigned), on_behalf_of_user_id, redirect_reason, status, may_replace, opened_at, clock_started_at, reminded_at, escalated_at, closed_at |
| `number_counter` | stem (primary key, `EHIRE-<DIR>-<POS>-<YYYYMMDD>`), last_value. Updated under the write lock in the same transaction as the submit (migration 0006) |
| `number_sequence` | year (primary key), last_value. The old yearly counter. No longer used for new numbers, kept in place |

`reason` values: `retirement`, `resignation`, `secondment_end`, `contract_end`, `new_need`, `other`. The first four are departures.

Revenue per €1 of payroll is not stored. It is `revenue / payroll_cost`, calculated where shown, blank when payroll is zero or missing.

## Email (`models/mail.py`)

| Table | Columns |
|---|---|
| `mail_outbox` | id, event, request_id, to_user_id → user, to_email, language, subject, html, text, state [`queued`, `sent`, `failed`], attempts, last_error, created_at, sent_at |

One row per email, written in the same transaction as the action that caused it (a rolled-back action leaves nothing). `flask send-mail` and a best-effort flush after each successful web request send queued rows through the backend named by the `mail_backend` setting (`outbox_only` default, `smtp`, `graph`). Failed rows are retried up to 5 attempts. A recipient with no address is stored as `failed` with a clear `last_error`. With `outbox_only` rows stay `queued`: the Settings email log is how admins read them. The stored `html` is only ever shown inside a sandboxed iframe.

## eArchive deposits (`models/archive.py`, migrations 0004 and 0005)

| Table | Columns |
|---|---|
| `archive_deposit` | id, request_id → request, kind [`submitted`, `decided`], round, state [`queued`, `stored`, `failed`, `blocked`], attempts, last_error, error_code (why a row is blocked), next_attempt_at (backoff), meta_json (the meta part as first built), protocol_id, protocol_number, url (from eArchive's receipt), legal_hold, disposed_at (from eArchive's notices), pdf_storage_ref (relative to the storage folder, under `archive/`), pdf_sha256, manifest_json, archive_ref, request_outcome (old rows only; nothing relies on it), created_at, sent_at. Unique on (request_id, kind); index on state |

At most one deposit of each kind per request. `facility.archive_site_code` (nullable, one of twelve codes, migration 0005) says where eArchive files it. Written in the same transaction as the action (a rolled-back action leaves none). Until the PDF is made, `manifest_json` holds only `{"as_of": {action_id, status, round}}` (the moment the deposit stands for); afterwards it holds the manifest of contract 06. Setting `archive_transport` (`none` default, `folder`, `http`). Full rules: `docs/contracts/06-earchive-deposit.md`.

## Audit (`models/audit.py`)

| Table | Columns |
|---|---|
| `audit_log` | id, at, user_id (null = system), event, request_id (nullable), object_type, object_id, detail_json, ip |

Append-only: the model exposes insert only, and the database user gets no UPDATE or DELETE on this table where the engine allows it. Events: every `request_action`, `document_view`, `document_download`, `task_redirected`, `setting_changed`, `list_changed`, `role_changed`, `password_changed` (also from CLI `reset-password`, detail `by: cli`, and from Settings > Users, detail `by: admin` and `target_user_id`, user_id the administrator), `login`, `login_failed`, `login_locked` (the failure that starts a lock), `login_unlocked` (CLI `unlock-user`), `out_of_office_changed`, `mail_queued` (one per email), `user_changed`, `answer_kept`, `archive_queued`, `archive_stored`, `archive_failed`, `archive_blocked`, `archive_unblocked`, `archive_deferred`, `archive_duplicate`, `archive_event`, `archive_event_ignored`, `archive_outcome` (old), `archive_retry`, `archive_pdf_view`, `mail_settings_saved`, `mail_secret_set`, `mail_secret_removed`, `mail_test_sent`, `mail_sending_on`, `mail_sending_off` (Settings > Email; object_type `setting`; detail names the fields changed with before and after for tenant, client id, sender and expiry, and for the client secret only `credential: set` or `removed`, never the secret). `notification_due` is no longer written. `setting_changed` also covers public holidays (object_type `public_holiday`, also from CLI `load-holidays` with `by: cli`). `list_changed` also records each cost-centre sync that changed something (object_type `cost_centre`, object_id `efinance_sync`, detail `source: efinance_sync` with counts, up to 40 changed codes per kind and the unknown entity codes; `user_id` is the administrator who pressed «Συγχρονισμός τώρα», empty from cron) and `flask load-test-data` and `flask clear-test-data` (object_type `test_data`, detail `action` `load` or `clear`; a clear lists the removed users and request numbers, and sets `user_id` to empty on the audit rows of the removed test users, the one case where audit rows are changed). `role_changed` covers holders, substitutes, requester lists, `viewer` and `admin` holders and the reassignment button. The audit page shows each event by its string `audit.event.<name>` (raw name kept as small text and tooltip); an event without a string shows its raw name.

## Sign-in protection and schema version (`models/security.py`, `migrations/`, Phase 6)

| Table | Columns |
|---|---|
| `login_attempt` | id, username (lower case, 80), ip, at. One row per failed sign-in. Success deletes the username's rows; rows older than a day are swept. Indexes `(username, at)`, `(ip, at)` |
| `schema_version` | version (primary key), name, applied_at. Made by `flask upgrade-db` or `flask init-db`, not by the models. See `ehire/migrations/README.md` |

Lock rule (config `LOGIN_MAX_FAILURES` 5, `LOGIN_IP_MAX_FAILURES` 20, `LOGIN_WINDOW_MINUTES` 15): that many failures inside the window lock the username (or the address) until the window after the latest failure. A failure for a username that matches no user is stored in `audit_log` only as a short hash, because it may be a password typed into the wrong box.

## ΟΑΥ data, only if eHire loads it (`models/oay.py`, Phase 5)

| Table | Columns |
|---|---|
| `oay_load` | id, month, report_type [`is_auditor`, `all_okypy`], file_hash (unique), loaded_by, loaded_at |
| `oay_activity` | id, load_id, month, facility_id, oay_specialty_id, visits, procedures, revenue |

## Indexes

`request(status, current_step)`, `request(directorate_id)`, `request(created_by)`, `task(assignee_user_id, status)`, `task(request_id)`, `request_action(request_id, created_at)`, `audit_log(request_id)`, `audit_log(at)`.

## Request number

Shape: `<prefix>-<directorate code>-<position code>-<YYYYMMDD>-<NN>`, for example `EHIRE-NGH-NUR-20261120-01`. Decided by Marios on 20/11/2026.

- Prefix: `number_prefix` if an administrator recorded one, else `EHIRE`.
- Directorate code: the request's Directorate code, upper-cased, anything that is not a Latin letter or digit removed (`T-NIC` becomes `TNIC`); `X` if nothing is left.
- Position code: `position.code`; when a position has none, one fixed code per staff category: medical `MED`, nursing `NUR`, allied `ALH`, admin `ADM`, other `OTH`. Two posts may share a code.
- Date: the submission day in Cyprus time (`EHIRE_TIMEZONE`), not UTC.
- `NN`: counter per prefix, Directorate, position code and day, starting at 01, two digits, three once it passes 99. It lives in `number_counter` and is taken inside the submit transaction, so two submissions cannot get the same number.
- A draft has no number. A resubmission keeps it. Numbers already issued (`ΑΕΘ-2026-0007`, `EHIRE-2026-0003`) are never changed; they still open, display, search and export.
- The format and code-cleaning rules are in `ehire/workflow/numbering.py`; the counter is in `ehire/services/numbering.py`. The longest number is about 46 characters, so `number` and `number_search` are declared 60 long (SQLite does not enforce the length).

## Number search

Store `number` as issued. Store also `number_search`: upper-cased, with Greek letters that look like Latin ones mapped to Latin (Α→A, Β→B, Ε→E, Ζ→Z, Η→H, Θ→U, Ι→I, Κ→K, Μ→M, Ν→N, Ο→O, Ρ→P, Τ→T, Υ→Y, Χ→X) and dashes and spaces removed. Θ maps to U because that is the key a person presses for it on a Latin keyboard, so «ΑΕΘ-2026-0007» is found by typing `AEU-2026-0007`. Accents are removed first. Search input goes through the same function. The map exists twice, in `ehire/workflow/numbering.py` and in `ehire/models/request.py` (the column filler), and a test keeps them equal. Migration 0002 recomputes the stored column for rows saved before Θ was mapped. The new Latin numbers go through the same function: `EHIRE-NGH-NUR-20261120-01` is stored as `EHIRENGHNUR2026112001`, and any part typed in any case, with or without dashes or spaces (`ngh nur`, `20261120`, `NGH-NUR-20261120-01`), is found because the search is a substring match. The request list and the audit page's request filter both use it.

## Personal data

`request_leaver.name`, `leave_date`, `employment`, `annual_employer_cost` and free-text fields that may name people. Nothing here is copied to eFinance. `retention_years` = 10 is an assumption, recorded in `setting` so a future job can use it once the DPO confirms it. No retention job exists or runs, and nothing is deleted.
