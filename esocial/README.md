# eSocial

Social media planning and approval tool for the SHSO / ΟΚΥπΥ Communications & Marketing team.
Built from the handover package of 30/11/2026 (build brief v0.7, prototype v0.4).

This is a **server web application** that also installs on phones as a PWA. It is not a desktop app:
several people work on the same posts, approvals need segregation of duties and a tamper-proof log,
sign-in goes through Entra ID, and external reviewers open a public link.

## What is in this build (v1 core)

| Area | Status |
|---|---|
| Data model (brief §8), PostgreSQL migrations | Done |
| Rights layer copied from the prototype `PERMS` table, hospital scoping, no self-approval | Done, tested |
| Activity log on every write, append-only (database trigger) | Done, tested |
| Calendar (month, drag to move, health days), phone agenda | Done |
| Post editor: accounts, formats, GR/EN text, previews, blockers, best time, campaign hashtags | Done |
| Approval workflow, version history, second approval for sensitive posts | Done, tested |
| External approval by secure link + one-time code | Done, tested |
| Media library with consent records, 4 GB limit, thumbnails | Done, tested |
| Campaigns (target, budget, spend, cost per click, timeline), ideas | Done, tested |
| Users, rights matrix, activity log export, health days | Done |
| Bilingual UI (Greek default), phone layout at 375 px | Done |
| Statistics from network CSV files (preview, then save; re-loading replaces) | Done, tested |
| Reports in Excel, PDF, PowerPoint and HTML, for statistics and for a campaign, Greek or English | Done, tested |
| Network accounts and hospitals administration | Done, tested |
| Video and HEIC conversion (original kept), video thumbnails | Done, tested |
| 24-hour reminder for posts due and not approved (background worker) | Done, tested |
| Calendar month, week and list views; filters by network, hospital, campaign, status, own posts | Done |
| Installable on phones (manifest, icons, service worker, offline shell) | Done, tested on emulated Android and iPhone screens |
| Entra ID sign-in | Written, **not tested** (no tenant access from the build environment) |
| Claude Gateway assistant | Written behind config, **not tested**; a stub answers until the URL is set |
| MinIO storage | Written (S3 API), **not tested**; local-folder storage was used in testing |

## Statistics and reports

- **Import.** Statistics and reports → Import CSV. The reader matches column names (English and Greek) instead of
  positions, shows what it read and which columns it ignored, and only then saves. It was written against the
  documented shape of Meta Business Suite exports; **it has not been tried on a real SHSO export file yet**.
  Meta writes dates month-first; when a file is ambiguous the user is asked.
- **Excel.** Every total and ratio is a formula. Blue = typed figures, black = formulas, green = links to another
  sheet. No XLOOKUP/LET/FILTER/UNIQUE/IFS. The Summary sheet has a check cell (weekly reach minus account reach = 0).
  The tests recalculate the file with LibreOffice and compare it with the CSV totals.
- **PDF.** Landscape A4, selectable text. Uses Arial where installed, otherwise Liberation Sans (same metrics,
  has Greek). The Docker image installs `fonts-liberation`.
- **PowerPoint.** Editable native chart and tables, 16:9.
- **Reach** is the sum of each post's reach, so one person can be counted more than once. The reports say so.

## SHSO accounts and hospitals

Web search on 30/11/2026 confirmed four official accounts: Facebook `facebook.com/shsocy`, Instagram `@okypy.cy`,
LinkedIn `linkedin.com/company/shsocy`, Threads `@okypy.cy`. No official X, YouTube or TikTok account was found, and
shso.org.cy could not be opened from the build environment, so those and the per-hospital pages are loaded as
"needs confirming". The administrator confirms, edits or switches them off under Administration → Network accounts.
Units now cover the nine hospitals, the Ambulance Service and the Health Centres.

## Phones

Install from Safari (Share → Add to Home Screen) or Chrome (menu → Install app). Tested with Chromium emulating a
Pixel 7 and an iPhone 13 screen. **Not tested on a real iPhone or in Safari's engine**, and installation needs HTTPS,
so it has to be checked on the QA server with real devices.

## Not built yet

Scheduled report e-mails and share links, OneDrive/SharePoint/Canva file sources, Teams notices, post templates,
short links, brand kit per hospital. Phase 2 and 3 items are out of scope.

## Decisions taken during the build (confirmed by the owner on 30/11/2026)

1. **Approved, then "Mark as published".** v1 has no network connections, so an approved post stays
   *Approved* until a person posts it by hand and records it. The prototype showed *Scheduled*.
2. **Reject** is stored as its own decision but puts the post in *Changes requested*, because the brief's
   status list has no *Rejected*.
3. **External approval is a second signature.** It never replaces the SHSO approver. A post marked as
   sensitive needs two approvals: two approvers, or one approver plus the external reviewer.
4. **Any change to a submitted or approved post** (not only the date) starts a new version and sends it
   back for approval.
5. **Deleting a library file** removes it from unpublished posts and returns those posts to the editor.
6. Contributors see head-office library files as well as their own hospital's.

## Run it locally

```bash
cd backend
pip install -r requirements.txt
alembic upgrade head            # SQLite file by default; set DATABASE_URL for PostgreSQL
python -m app.seed              # reference data + the prototype's sample users and posts
uvicorn app.main:app --port 8000
python -m app.worker            # second terminal: conversions and the 24-hour reminder
```

```bash
cd frontend
npm install
npm run dev                     # http://localhost:5173, proxies /api to :8000
```

`npm run build` writes `frontend/dist`, which the API then serves itself on port 8000.

Tests: `cd backend && pytest`. Set `TEST_DATABASE_URL` to run them on PostgreSQL.

## Deploy (Dev / QA / Prod)

`docker compose up --build` starts PostgreSQL, MinIO and the app (the compose file was not run in the
build environment; there was no Docker daemon). For the SHSO server, IT needs to supply:

- `DATABASE_URL`, MinIO endpoint and keys, `SECRET_KEY`, `PUBLIC_URL`
- Entra app registration: redirect URI `<PUBLIC_URL>/api/auth/callback`, a `groups` claim in the ID token,
  and the `ESOCIAL-*` groups. If Entra sends group ids, fill `ENTRA_GROUP_MAP`.
- SMTP relay, Claude Gateway URL and key
- HTTPS in front of the app (the session cookie is `Secure` outside dev)

The first start runs the migrations and loads units, network accounts and health days
(`python -m app.seed --reference`). Sample users are refused when `ESOCIAL_ENV=prod`.

## Layout

```
backend/app/rules.py      rights matrix, network limits, formats, file compatibility, blockers, campaign maths
backend/app/auth.py       sign-in (Entra / dev) and permission checks
backend/app/routers/      posts + approvals, public review, assets, campaigns + ideas, meta + admin
backend/alembic/          migrations
backend/tests/            acceptance tests
frontend/src/pages/       one file per screen
```
