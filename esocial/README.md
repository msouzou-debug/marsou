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
| Post templates (nine generic ones, editable by the administrator); unfilled [brackets] block submission | Done, tested |
| Reports by e-mail, weekly or monthly, to the Marketing team plus added addresses | Done, tested |
| 60-day inactive-user flag | Done, tested |
| Share link for a statistics report (expires, can be revoked, address shown once) | Done, tested |
| Short links that add the campaign's UTM tags and count clicks | Done, tested |
| Help for each screen (“?”) and the manuals inside the app | Done, tested |
| Quarterly access review with recorded confirmation | Done, tested |
| Brand-kit files in the library; calendar filter by account | Done, tested |
| Teams notice when a post is submitted | Written behind `TEAMS_WEBHOOK_URL`, **not tested** |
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

Seven official accounts are loaded as active. The owner confirmed six on 01/12/2026: Facebook `facebook.com/shsocy`,
Instagram `@okypy.cy`, LinkedIn (company 13008676), X `@okypycy`, TikTok `@okypycy` and Threads `@okypy.cy`. The owner
also said SHSO has a YouTube channel; a web search the same day found the channel "ΟΚΥΠΥ" (`@shsocy`, channel id
`UCJnl9BEBAdWeTdxdRti1A9A`), and the podcast series «Διάλογοι Υγείας» on shso.org.cy/podcast. The search did not show
the series title on the channel itself, so the owner should check that this is the channel meant.

The prototype's Google Business Profile and per-hospital Facebook pages are loaded as "needs confirming". The
administrator confirms, edits or switches them off under Administration → Network accounts. Units cover the nine
hospitals, the Ambulance Service and the Health Centres.

## Phones

Install from Safari (Share → Add to Home Screen) or Chrome (menu → Install app). Tested with Chromium emulating a
Pixel 7 and an iPhone 13 screen. **Not tested on a real iPhone or in Safari's engine**, and installation needs HTTPS,
so it has to be checked on the QA server with real devices.

## Not built yet

OneDrive/SharePoint/Canva file sources (need Microsoft Graph permissions from IT) and LDAP sign-in (only if IT
chooses Active Directory over Entra ID). Everything else in the v1 scope is built. Phase 2 and 3 are out of scope.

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

## Decisions of 30/11/2026

- Training: 2 hours for Marketing, 1 hour for hospital contributors.
- UAT exit: 95% of v1 scenarios pass and no critical defect is open.
- Inactive users: flagged at 60 days without sign-in; nothing is switched off automatically.
- Sample data, manual and UAT use role names ("Συντάκτης 1"), not people's names.
- Administrator contact in the manual: "admin" for the time being.
- Reports go to the Marketing team; more addresses are added under Statistics → Reports by e-mail (also in Administration).
- Phones are personal devices.
- eSocial goes on the server where eFinance runs.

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

## Install on the e-apps server (where eFinance runs)

Facts below come from the eFinance session's read-only check of the server on 30/11/2026.

| On the server | What eSocial does about it |
|---|---|
| Apps run as systemd services behind nginx, not Docker | `deploy/` has the service files, an nginx site and an install script in the eFinance style |
| Python 3.10 and 3.11 only | The code and tests run on 3.11 (checked) as well as 3.13 |
| Shared PostgreSQL 16 on 127.0.0.1 | Own database and role `esocial`, created by the install script |
| No MinIO | Files go to the folder `/var/lib/esocial/media` (`STORAGE=local`). MinIO stays supported if IT adds it |
| ffmpeg and Liberation fonts installed, no Arial | Video conversion works; PDFs use Liberation Sans |
| No separate UAT: production is the UAT | First install with `ESOCIAL_ENV=qa` if the user picker is needed for UAT before sign-in is ready |
| Outbound HTTPS only through the proxy; services don't inherit it | `HTTPS_PROXY` is in the env template |
| Nightly backup timers per app | `esocial-backup.timer`: database dump (14 kept) and media mirror |
| Pentest asks for clickjacking protection | `X-Frame-Options: DENY` and `frame-ancestors 'none'` |

**Blockers on that server, for the owner and IT**

1. **Disk.** About 6.7 GB free. eSocial accepts files up to 4 GB and keeps a converted copy of some videos. It will not fit:
   IT extends the disk or gives a separate volume for `/var/lib/esocial`, or `MAX_FILE_BYTES` is lowered until then.
2. **HTTPS.** Most ports on the server are plain HTTP. Phones install the app only over HTTPS, and the sign-in cookie is
   HTTPS-only (`COOKIE_SECURE=0` relaxes that on the internal network, as a stopgap).
3. **Reaching it from personal phones.** The phones are personal devices (decided 30/11/2026) and the server is on the
   internal network. IT decides how they reach it: public address behind sign-in, or VPN. No Intune.
4. **Sign-in.** The handover says Entra ID. eFinance uses on-prem Active Directory over LDAPS and no e-app has Entra live.
   eSocial has Entra and the dev picker only. If IT prefers AD, an LDAP sign-in has to be added.
5. **Writing assistant.** The handover says "SHSO Claude Gateway"; eFinance calls the Anthropic API directly through the
   proxy. eSocial posts to `<CLAUDE_GATEWAY_URL>/v1/messages`, so either works once the address, key and model are set.

**Steps** (the install script has not been run on the real server; the database and start-up steps were rehearsed on
Python 3.11 with production settings):

```bash
bash deploy/build-release.sh
```

```bash
scp esocial-release.tar.gz administrator@<server>:/tmp/
```

```bash
ssh -t administrator@<server> "cd /tmp && tar xzf esocial-release.tar.gz && sudo bash esocial-release/deploy/install.sh"
```

The first run creates the user, folders, database and `/etc/esocial/esocial.env`, then stops and prints what to fill in
and how to start the services. Later runs back up the database, install, restart only eSocial's two services, check
`/api/health` and print a restore line. The script never reloads nginx; that step is printed for the owner.

Docker Compose files remain for a developer's machine (`docker compose up --build`); they were never run.

## Manual, UAT pack and the questions for IT

| File | What it is | Rebuild |
|---|---|---|
| `backend/app/static/docs/eSocial_Manual_v1.2.docx` / `.pdf` | User manual, Greek then English, 12 figures per language from the real app | `python docs/build_manual.py docs/brand_assets docs/screenshots backend/app/static/docs/eSocial_Manual_v1.2.docx`, then convert to PDF |
| `backend/app/static/docs/eSocial_UAT_v1.2.xlsx` | 83 scenarios, defect log, summary with live formulas, sign-off | `python docs/build_uat.py backend/app/static/docs/eSocial_UAT_v1.2.xlsx` |
| `docs/eSocial_Erotimata_Pliroforikis.docx` | Eleven questions for the IT Department about the installation, in Greek, with a box for each answer | `python docs/build_it_questions.py docs/brand_assets docs/eSocial_Erotimata_Pliroforikis.docx` |
| `docs/screenshots/` | The manual's figures | start the app with sample data, then `node docs/screenshots.js http://localhost:8000 docs/screenshots docs/sample_meta_export.csv` |

The manual and the UAT workbook are served inside the application under «Εγχειρίδια» (signed-in users only); the file
names are listed in `backend/app/routers/extras.py`. The manual's rights table is read from `backend/app/rules.py`.
The UAT scenarios are in `docs/uat_scenarios.py`. `docs/sample_meta_export.csv` is an invented file in the shape of a
Meta export.

## Layout

```
backend/app/rules.py      rights matrix, network limits, formats, file compatibility, blockers, campaign maths
backend/app/auth.py       sign-in (Entra / dev) and permission checks
backend/app/routers/      posts + approvals, public review, assets, campaigns + ideas, meta + admin
backend/alembic/          migrations
backend/tests/            acceptance tests
frontend/src/pages/       one file per screen
```
