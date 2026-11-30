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
| Entra ID sign-in | Written, **not tested** (no tenant access from the build environment) |
| Claude Gateway assistant | Written behind config, **not tested**; a stub answers until the URL is set |
| MinIO storage | Written (S3 API), **not tested**; local-folder storage was used in testing |

## Not built yet

Statistics from CSV, report exports (PDF/HTML/Excel/PowerPoint), scheduled e-mails and share links,
OneDrive/SharePoint/Canva file sources, video and HEIC conversion, Teams notices, the 24-hour reminder job,
post templates, short links, service worker for offline use. Phase 2 and 3 items are out of scope.

## Decisions taken during the build (please confirm)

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
