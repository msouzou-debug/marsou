# ePulse

Website intelligence for the State Health Services Organisation (SHSO / ΟΚΥπΥ). It reads aggregated figures about
www.shso.org.cy from Google Analytics 4, Search Console, Google Ads and Meta Ads, checks the public site itself, and
shows management and Marketing what people do on the site and what to do about it.

It was built from the brief in the e-mail "RE: WEBSITE REPORT" (03/12/2026) and follows the same server setup as
eSocial and eFinance.

## What is in it

| Screen | Brief module | What it answers |
|---|---|---|
| Executive dashboard | A | Users, sessions, views, engagement, requests, against last period and last year |
| Audience | B | District, country, language, device, new and returning, day and hour, landing and exit pages |
| Healthcare services | C | Interest and actions per service, hospital, health centre and district, with two flags |
| Appointments and contact | D | The path from doctor search to a sent request, and where people drop out |
| Google search | E | Queries, clicks, CTR, position, lost clicks, pages gaining and losing |
| Content | F | Which kinds of content get read, and topics people ask for |
| Advertising | G | Spend, clicks and cost per result for Google Ads and Meta, budget pacing |
| Revenue and opportunity | H | Interest in paid services. Revenue shows "not measured" until Finance data is connected |
| User experience | I | The first ten fixes, ranked, plus site-search terms and third-party code |
| Findings and recommendations | J | Up to five items per heading, each with its evidence, and a 90-day plan |
| Reports | | Monthly or quarterly PDF in Greek or English, eleven sections |
| Data sources | | Connection status, what each one needs, CSV upload, tracking plan |
| Administration | | Users, targets, page catalogue, audit log |

Every module exports to Excel with live formulas. Typed figures are blue, formulas black, and a Notes sheet says
which period, which filters and whether the data is demo.

## Rules the code keeps

1. Demo data is always labelled. A banner on every screen, a chip on every module, a line in every Excel file and a
   red header in every PDF. Demo rows are deleted when real rows for the same table arrive.
2. A figure that no source measures is shown as "Not measured". It is never zero and never an estimate. Completed
   appointments and revenue are in this state today.
3. Numbers are computed in code. The assistant only rewrites the narrative, and any number in its text that is not
   in the evidence gets the text rejected.
4. A filter that a table cannot apply is named on screen ("filters that do not apply here").
5. Daily totals only. No visitor IDs, no IP addresses, no patient data. Query strings are dropped from page paths.
6. ePulse reads from the ad platforms. It sends them nothing.

## Tested and not tested

Tested here: all nine modules, findings, PDF and Excel on demo data; sign-in, roles, CSV upload, settings; 17 automated
tests; the database migration on SQLite; every screen opened in a browser.

Not tested: the connectors against real Google and Meta accounts (no access existed), the website check against
shso.org.cy (the build environment could not reach it), the assistant against the real API, PostgreSQL, and the
install script on the server. Each of those files says so at the top. Expect to fix small things on the first real run.

## Run it locally

```bash
cd backend && pip install -r requirements.txt && python -m app.seed && uvicorn app.main:app --port 8000
```

```bash
cd frontend && npm ci && npm run dev
```

Open http://localhost:5173 and pick a role. `python -m pytest -q` runs the tests.

## Install on the e-apps server

Same pattern as eSocial: own user `epulse`, `/opt/epulse`, settings in `/etc/epulse/epulse.env`, its own PostgreSQL
database, bound to 127.0.0.1:5113 behind nginx. Planned public ports: 8085 (HTTP) and 8448 (TLS). Both must be checked
as free on the day.

```bash
bash deploy/build-release.sh
```

Copy `epulse-release.tar.gz` to the server, unpack it in `/tmp`, and run `sudo bash epulse-release/deploy/install.sh`.
The script prints the remaining steps: edit the settings file, copy the users from eSocial
(`deploy/import-users.sh`), start the services, publish the address (`deploy/publish-http.sh`). It restarts only
ePulse's own service and never reloads nginx by itself, except `publish-http.sh`, which reloads nginx only after
`nginx -t` passes.

## Docker

A second way to run ePulse, for IT: `Dockerfile`, `docker-compose.yml` and `docs/DOCKER.md`. The server install
above stays the one in use.

## E-mail

ePulse sends over SMTP (`backend/app/mail.py`) until IT sets up Microsoft Graph: report PDFs to ePulse users and
temporary passwords to their owner. The mail server, sender and account are typed on the Data sources screen.

## Manuals and acceptance tests

The Manuals screen in the tool serves three files from `backend/app/static/docs`: the user and administrator guide
(PDF and Word, Greek then English) and the UAT workbook (101 scenarios, 89 that can be run now and 12 that need the real
connections). To rebuild them after a change:

```bash
node docs/screenshots_manual.js http://localhost:8123
```

```bash
python docs/build_manual.py docs/brand_assets docs/shots_manual backend/app/static/docs/ePulse_Manual_v1.1.docx
```

```bash
soffice --headless --convert-to pdf --outdir backend/app/static/docs backend/app/static/docs/ePulse_Manual_v1.1.docx
```

```bash
python docs/build_uat.py backend/app/static/docs/ePulse_UAT_v1.1.xlsx
```

More: `docs/ARCHITECTURE.md`, `docs/CONNECTIONS.md`, `docs/FEATURE_MATRIX.md`, `docs/GOVERNANCE.md`,
`docs/AITIMATA_SYNDESEON.md` (Greek, for the agency and IT).
