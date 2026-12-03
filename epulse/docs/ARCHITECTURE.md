# ePulse: site audit, sources, events and architecture

This follows the "development approach" list in the brief. One limit applies to the whole of section 1: the build
environment could not open www.shso.org.cy, so the site structure below comes from search-engine results, not from a
crawl. The first run of the page catalogue on the server replaces it with the real list.

## 1. Website structure as far as it could be seen

The site runs on WordPress. Greek sits at the root and English under `/en/` with the same slugs.

| Path pattern | What it is | ePulse category |
|---|---|---|
| `/` | Home | home |
| `/anazitisi-iatrou/` | Doctor search (26,084 views in November 2026, the top page) | doctor_search |
| `/doctor/<slug>/` | Doctor page with the appointment request form | doctors |
| `/hospital/<slug>/` | Hospital | hospitals |
| `/clinic/<slug>/` | Clinic or department | departments, mental_health, diagnostics by keyword |
| `/health-centre/kentro-ygeias-<place>/`, `/health-centres/` | Health centres | health_centres |
| `/patient-and-visitor/<slug>/` | Patient information, outpatients, personal doctors | by keyword |
| `/job-position/<slug>/` | Vacancies | recruitment |
| `/news/` and flat root slugs | News, press releases, announcements | needs the WordPress category |
| `/epikoinonia-okypy/` | Contact | contact |

News, press releases and announcements share flat root slugs, so a path alone cannot tell them apart. The catalogue
run reads each post's WordPress category for that. Anything it gets wrong can be corrected by hand under
Administration, and a manual choice is never overwritten.

Nine hospitals and twelve health centres are in the filter lists. One health centre (Paphos) is marked unverified.

Something for the Data Protection Officer: the appointment form on doctor pages asks for name, e-mail, phone, date of
birth and ID number. ePulse never sees those. It counts that a form was sent. The website check reports which
third-party scripts load on pages with a form.

## 2. Data sources

| Source | State | Feeds |
|---|---|---|
| Google Analytics 4 (Data API) | connector written, not tested | A, B, C, D, F, H |
| Google Search Console | connector written, not tested | C, E, F, H |
| Google Ads | connector written, not tested | G |
| Meta Ads (Insights API, read only) | connector written, not tested | G |
| WordPress REST (public) | connector written, not tested | page catalogue |
| Website check (own crawler, PageSpeed optional) | parser tested on sample HTML | I |
| CSV upload | tested | site search, ads, events |
| Booking system | not connected | completed appointments |
| Finance | not connected | revenue |
| Meta Conversions API | deliberately not used | (would send data out) |

## 3. Analytics events the site must send

The table is on the Data sources screen, ready to hand to the agency. In short: `doctor_search`, `hospital_search`,
`health_centre_search`, `appointment_click`, `appointment_form_start`, `appointment_form_submit`,
`external_booking_click`, `phone_click`, `email_click`, `contact_form_submit`, `doctor_contact_submit`,
`hospital_contact_submit`, `paid_service_enquiry`, `directions_click`, `file_download`, `ai_assistant_open`.
No event carries a name, e-mail, phone or form content. After each GA4 run, ePulse lists the events it did not receive.

The agency's November report already counts appointment requests (653) and three contact forms, so some of these exist
under other names. The names need to be matched once, in `backend/app/catalog.py` (`EVENTS`).

## 4. Missing integrations

Booking system (completed appointments), Finance (revenue from non-beneficiaries), site search terms, call tracking and
competitor visibility. For each, the Data sources screen says what is missing and what would be needed. Until the
booking system is connected, monthly totals can be uploaded as a CSV with `event = booking_complete`.

## 5. Technical architecture

```
GA4 · Search Console · Google Ads · Meta Ads · WordPress · website
        |  nightly, 04:20, through the HTTPS proxy (read only)
        v
  connectors  ->  daily aggregate tables in PostgreSQL (origin on every row)
                       |
          analytics.py (modules A to I)  ->  insights.py (J, rules with evidence)
                       |                         |
                 FastAPI /api  <----  ai.py (narrative only, number check)
                       |
        React screens · Excel (openpyxl) · PDF (reportlab)
```

One process (uvicorn, two workers) serves the API and the built front end on 127.0.0.1:5013. nginx publishes it.
systemd timers run the nightly data run and the database backup. Same stack as eSocial: FastAPI, SQLAlchemy 2,
Alembic, PostgreSQL 16, React 18, Vite, TypeScript. Charts are hand-written SVG, so there is no chart library to patch.

Roles: Administrator (everything), Marketing (reports, notes, targets, data runs), Management (read and export only).

## 6. Dashboard structure

See the table in the README. The filter bar (period, comparison, service category, hospital, health centre, district,
language, device, source, campaign) is shared by modules A to J.
