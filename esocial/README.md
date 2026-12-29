# eSocial

Social media planning and approval tool for the SHSO / ΟΚΥπΥ Communications & Marketing team.
Built from the handover package of 30/11/2026 (build brief v0.7, prototype v0.4).

This is a **server web application** that also installs on phones as a PWA. It is not a desktop app:
several people work on the same posts, approvals need segregation of duties and a tamper-proof log,
and people sign in with a user name and password (eSocial's own for now, Active Directory later).

## What is in this build (v1 core)

| Area | Status |
|---|---|
| Data model (brief §8), PostgreSQL migrations | Done |
| Rights layer copied from the prototype `PERMS` table, hospital scoping, no self-approval | Done, tested |
| Activity log on every write, append-only (database trigger) | Done, tested |
| Calendar (month, drag to move, health days), phone agenda | Done |
| Post editor: accounts, formats, GR/EN text, previews, blockers, best time, campaign hashtags | Done |
| Approval workflow, version history, second approval for sensitive posts | Done, tested |
| External approval by secure link + one-time code | **Removed** on 01/12/2026 (owner's decision) |
| Media library with consent records, 4 GB limit, thumbnails | Done, tested |
| Library drag and drop of files and folders (folder name becomes a tag); staff-photo tick that stands in for the consent form, logged with who set it | Done, tested (folder walk checked in the browser with faked entries only) |
| Campaigns (target, budget, spend, cost per click, timeline), ideas | Done, tested |
| Users, rights matrix, activity log export, health days | Done |
| Bilingual UI (Greek default), phone layout at 375 px | Done |
| Statistics from network CSV files (preview, then save; re-loading replaces) | Done, tested |
| Reports in Excel, PDF, PowerPoint and HTML, for statistics and for a campaign, Greek or English | Done, tested |
| Network accounts and hospitals administration | Done, tested |
| Video and HEIC conversion (original kept), video thumbnails | Done, tested |
| 24-hour reminder for posts due and not approved (background worker) | Done, tested |
| Calendar month, week and list views; filters by network, hospital, campaign, status, own posts | Done |
| Post templates (nine generic ones plus doctor profile and equipment update; kept by editors, approvers and the administrator; "save this text as a template"); unfilled [brackets] block submission | Done, tested |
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

SHSO has seven official social accounts and one podcast on Spotify («Διάλογοι Υγείας», added 03/12/2026), all at head office, and no hospital-specific ones (owner, 01/12/2026). They are the
only accounts loaded in production: Facebook `facebook.com/shsocy`, Instagram `@okypy.cy`, LinkedIn (company 13008676),
X `@okypycy`, TikTok `@okypycy`, Threads `@okypy.cy` and YouTube. The YouTube channel "ΟΚΥΠΥ" (`@shsocy`) was found by
web search; it carries the podcast series «Διάλογοι Υγείας». The owner should check it is the channel meant.

Three sample hospital pages exist only in dev and test data (`python -m app.seed` without `--reference`), so the
"own hospital" rules can be exercised. The hospital-contributor role stays in the rights matrix but has nothing to post
to today. Units cover the nine hospitals, the Ambulance Service and the Health Centres.

## How eSocial connects to the rest (owner's decisions of 01/12/2026)

| Connection | How | Status |
|---|---|---|
| Users | Four people from Marketing, through the browser, on the SHSO network or VPN only. Nothing is exposed to the internet | Decided |
| Sign-in | User name and password (`AUTH_MODE=ldap`). Active Directory is not set up for eFinance yet (owner, 02/12/2026), so `AD_ENABLED=0`: every account is local, the administrator sets a temporary password on the Users screen, the person must set their own (`PASSWORD_MIN_LENGTH`, 8 for now, to be raised later) at first sign-in, only a scrypt hash is stored. With `AD_ENABLED=1`, the eFinance way: direct bind to Active Directory as `<user>@ihcis.local`, StartTLS before the bind, certificate always checked. Only people the administrator has added get in. Five wrong passwords lock the account for 15 minutes. | Local accounts tested. Directory sign-in written, tested with the directory stubbed; **not tested** against the SHSO directory |
| External reviewers | Removed. A sensitive post needs two different approvers | Done |
| E-mail | Microsoft Graph `sendMail` with raw MIME, the way eFinance does it (`MAIL_MODE=graph`, `GRAPH_*`), own registration and mailbox as for eHire | Written, tested against a stand-in only |
| Writing assistant | As eFinance: Anthropic API directly, through `AI_PROXY`, own key | Written, **not tested** from the server |
| Records | Published posts (PDF with approval trail, plus images) and a monthly audit-log CSV are pushed to eArchive's ingest API on the same server. Registry ΚΔ, category `Εγκύκλιοι`, kept 10 years under eArchive's class «Επικοινωνία και μέσα κοινωνικής δικτύωσης» (owner, 02/12/2026), site code `HQ`. Consent forms stay in eSocial | Written, tested against a stand-in; **off** until eArchive adds eSocial and issues its token |
| Cloud files | The OneDrive / SharePoint picker needs Entra sign-in, so it is off | Code stays |
| Teams | Not used | Code stays, switched off |
| Entra ID sign-in | Not used. Still selectable with `AUTH_MODE=entra` | Code stays |
| Ports | 127.0.0.1:5009 internal, 8446 (TLS) public; both free on 01/12/2026 | To confirm on the day |

Known gaps in the eArchive hand-over: the post PDF is not PDF/A-2b yet (accepted for now), and videos are not sent
because eArchive does not take them. Withdrawal notices are switched off in eArchive, so eSocial does not send any.

## Phones

Install from Safari (Share → Add to Home Screen) or Chrome (menu → Install app). Tested with Chromium emulating a
Pixel 7 and an iPhone 13 screen. **Not tested on a real iPhone or in Safari's engine**, and installation needs HTTPS,
so it has to be checked on the QA server with real devices.

## Not built yet

Canva, Google Drive and Dropbox as file sources (each needs its own vendor registration), and PDF/A-2b output for
eArchive. Still to come in phase 2: publishing straight to the networks, replying from inside eSocial, the crisis
pause, the link page and phone notifications.

## Share, version log, hard refresh (17/12/2026)

Three buttons at the bottom of the menu, for every user. "Share" copies the app's own address (`location.origin`);
on plain http the clipboard API is missing, so it falls back to `execCommand` and then to a prompt. "Hard refresh"
unregisters the service worker, empties the caches and reloads. "Version" opens the log from
`backend/app/changelog.py` (`GET /api/version`). **Add an entry to that file with every release**; its first entry is
the version shown. The build fingerprint comes from the `VERSION` file the release script writes.

## Spend from the ad accounts, built 17/12/2026

Owner's decisions (17/12/2026): SHSO pays for ads on Meta, LinkedIn, Google/YouTube, TikTok and X; spend comes in by
file upload now and by a direct Meta read later; each ad campaign is paired once with an eSocial campaign and the
pairing is remembered; imported spend replaces the hand-typed figure.

- `backend/app/adspend.py` reads the export file (CSV, Excel, zip) of the five platforms and adds up spend, clicks and
  impressions per ad campaign. **The column names were written from memory, not checked against real SHSO exports.**
  The preview lists the columns used and ignored, so the first real file shows what is missing. Files not in euro are refused.
- Tables `ad_campaigns` (the platform's campaign, its pairing, or "not ours") and `ad_spend` (one figure per file and
  period). Loading the same days again replaces the earlier figure; a file without dates replaces everything held.
- `adspend.apply()` writes the total onto `campaign_budgets` (`source = import`, `imported_at`). Such a line cannot be
  typed over or dropped from the campaign form; the budget stays hand-typed. Unpaired or removed, the line goes back to
  hand entry with the figures left as they were.
- Meta spend goes under Facebook unless the file has a `Platform` column; Google Ads goes under YouTube. This is a
  shortcut: `campaign_budgets` is per network and an ad platform is not always one network.
- Screen: Campaigns > "Ad spend" (`frontend/src/pages/AdSpend.tsx`), right `camp.edit`. Every import, pairing and
  removal is in the audit log.
- Direct Meta read (`collect_meta`, settings `meta_ads` and `meta_ad_account`, once a day in the worker): **not tested
  against Meta**. It needs the `ads_read` permission on the key (name from memory) and the ad account number. Off by default.

## Inbox (phase 2b) and listening (phase 3), built 17/12/2026

Owner's decisions (17/12/2026): build now and connect Meta later; public comments only, no private messages; the reply
is written on the network and eSocial only tracks it; listening is in-house and limited, with no bought tool.

- One table, `inbox_items`, holds comments, mentions and news items (`backend/app/inbox.py`, `routers/inbox.py`,
  migration 0012). Screens: Inbox (`inbox.view`) and Listening (`stats.view`); acting needs `inbox.reply`, assigning and
  referring need `inbox.assign`. An administrator without another role does not see the inbox.
- A referral e-mails the Patient Rights Office (address in Connection settings) the agent's note and two links, never
  the comment's text or its author. With no address it is only recorded.
- The assistant suggests a reply from the comment's text alone. Nothing is ever sent to a network.
- News: RSS or Atom feeds from Connection settings, filtered by the listening keywords (case and accents ignored),
  collected hourly by the worker. The default feed is a Google News search for «ΟΚΥπΥ»; **not tested from the build
  session**, and the server must be allowed to reach each feed's host through the proxy.
- Meta: comments under the last ten posts and posts that tag the page or the Instagram account, every five minutes,
  **off by default and NOT TESTED against Meta**. The link check on the Settings screen now also reports whether the key
  may read comments and tags (`figures.inbox`). The owner agreed on 17/12/2026 that the key may carry
  `pages_read_user_content` and `instagram_manage_comments`; both names are from memory, not from Meta's documentation,
  and the steps documents now list them. eSocial still only reads.
- Answered and closed items are deleted after `inbox_keep_months` (12 by default). Open ones stay.
- Tone (added 17/12/2026): the worker asks the assistant to rate unrated items, twenty per call, text only, never the
  author (`inbox.rate`). No key or `tone_auto` off means no rating; nothing is guessed. A user's choice is never
  overwritten. The real call was not tested from the build session; the answer format is checked against a mock.
- Trends: `/api/inbox/trends` counts per week by tone and by network or source, totals by category, and the median time
  to answer. On screen only; the exported reports are unchanged (owner's choice).
- The two ready replies (clinical question, complaint) in `frontend/src/pages/Inbox.tsx` were drafted in the build and
  are not yet approved by Marketing.

### Spokesperson (owner's decisions, 18/12/2026)

- Settings (group "inbox"): `spokesperson_name`, `spokesperson_email`, `brief_daily`, `brief_hour`, `alert_negative`,
  `listen_topics`. The name joins the listening keywords and adds a Google News search feed for it.
- `inbox.send_brief` mails once a day after the set hour (Cyprus time, marker `_brief_day` in app settings);
  `inbox.send_alerts` mails once per negative mention or news item (`inbox_items.alerted_at`). Both run in the worker's
  inbox job. `POST /api/inbox/brief` sends the brief on demand (`inbox.assign`).
- Statements log: table `statements` (migration 0015), `GET/POST /api/statements`, `PUT/DELETE /api/statements/{id}`.
  Read with `stats.view`; write with a full `inbox.reply` grant.
- Not tested against real services: Google News from the server (needs proxy access to news.google.com), Graph mail.

### Cards, Spokesperson role and desk (v1.14, 18/12/2026)

The owner asked for all of this on 18/12/2026 and did not answer the questions on layout, sizes and rights, so the
choices below are the builder's and are open to change.

- **Card maker.** `app/cards.py` draws with Pillow, 1080 × 1080 only, two kinds: `doctor` and `equipment`. Fonts are
  bundled in `app/fonts/` (Liberation Sans, SIL OFL). `POST /api/cards/preview` returns a JPEG, `POST /api/cards` saves
  a PNG asset (`source="card"`, `made_from` = the photo). The card inherits the photo's people/staff/consent fields and
  is deleted with the photo. A doctor card refuses a photo not marked as showing people. Partner logos must be
  brand-kit images. Needs `lib.upload`. The design is close to the specimens Marketing sent, not a copy of them.
- **Role `spokes`** (7th column in `rules.PERMS`): read-only on posts, library, campaigns and statistics, plus
  `spokes.view` and `spokes.edit`. Statements moved from `stats.view`/`inbox.reply` to these two rights.
- **Desk** (`app/routers/spokes.py`, `app/spokes.py`, screen `Spokes.tsx`): briefing (`GET /api/spokes/summary`),
  Q&A sheet (`qa_items`, `/api/qa`), journalist enquiries with deadlines (`enquiries`, `/api/enquiries`, `spokes.edit`
  only), weekly summary (`WEEKLY_SUMMARY`, `WEEKLY_SUMMARY_TO`; Mondays after `brief_hour`; marker `_weekly_day`).
  Migration 0016.
- **Retention.** `spokes.purge` blanks the journalist's name and contact on closed enquiries after
  `inbox_keep_months`. The question and the answer stay.
- Not tested against real services: Graph mail for the weekly summary. The assigned role must be given to the real
  person in Administration → Users after install.

### Personal folders, brand guidelines, SHSO (general) (v1.15, 18/12/2026)

Owner's answers on 18/12/2026: folders are personal but the files stay shared; a folder may hold any library file; the
guidelines are stored, shown and fed to the assistant; keep "Κεντρικά" and add "ΟΚΥπΥ (γενικά)".

- **Folders** (`folders`, `folder_items`, migration 0017, `app/routers/library.py`): owned by one user, up to 4 levels,
  200 per user. They only group files; visibility, consent and deletion of files are untouched. `GET /api/assets`
  takes `folder=` and returns `folders` (the caller's own) per file.
- **Brand guidelines**: library files with `assets.guide`; the rules text is the app setting `_brand_rules` (max 4,000
  characters), read with `post.view`, written by a full `post.approve` or `admin.settings`. `ai.system()` appends it
  for draft, translate, shorten, hashtags, check, reply and the two image actions, never for tone or report summaries.
  Shortcut taken: the assistant does not read the uploaded PDF, only the rules text.
- **Enquiry from an e-mail, draft reply** (asked 18/12/2026). `app/mailfile.py` reads `.msg` (classic Outlook) and
  `.eml` with the standard library only; the `.msg` reader is hand-written so that no package is added to the server
  install. `POST /api/spokes/mail` returns the fields and stores nothing; attachments are never opened; of a reply
  chain only the newest message is kept. `POST /api/spokes/draft` calls the assistant with `ai.PRESS`, a prompt that
  carries the owner's Greek writing rules (native Greek, SHSO terms, monotonic spelling, plain document style, no
  machine-sounding phrasing), grounded on matching `qa_items`, recent `statements` and the brand rules. Gaps are
  written as `[να συμπληρωθεί: …]`. The journalist's name and address are not sent. `enquiries.draft` holds the draft
  (migration 0017). eSocial sends no reply. Checked on six real Outlook files; `.msg` has no committed test because
  real mail may not be committed. The same route takes `.docx` (read with `zipfile`) and PDF (`pypdf`, added to
  `requirements.txt`, imported only when a PDF arrives; a scanned PDF has no text and is refused). The drop zone is on
  the tab itself; dragging from classic Outlook needs Edge or Chrome and was not tested from a real Outlook.
  The administrator was given `spokes.view` and `spokes.edit` on 18/12/2026 (the owner could not see the screen).
- **v1.16 (18/12/2026), owner's requests.** Shared library folders ("shelves", `common.shelf()`): guide, then logo
  (`assets.brand`), then card, else by file type; one folder per file, `GET /api/assets/shelves` gives the counts. The
  two tick boxes are how a file gets into the Logos and Guidelines folders. Card maker is a menu line (`CardPage`) and
  hands the card to a new post through `sessionStorage`. Starter questions (`app/faq.py`, loaded once by the reference
  seed, marker `_qa_starter`) are stored with `qa_items.template` and are never fed to a draft reply; saving an answer
  with no `[να συμπληρωθεί` left clears the flag. Statements take a Word or PDF: `POST /api/statements/read` fills the
  form, `PUT/GET/DELETE /api/statements/{id}/file` keeps the document under `desk/statements/` in storage. Migration 0018.
- **v1.17 (18/12/2026), owner's requests.** Enquiries and statements are tables (From / Who spoke, date, subject,
  tone) with a tone filter; `tone` and `tone_by` on both, rated by the worker (`spokes.rate`, prompts `tone_enquiry`
  and `tone_statement`, only subject and text are sent) and overruled by a user (`routers/spokes.set_tone`). The card
  maker is no longer a menu line: it is the primary button of the attachments step in New post. Key calendar dates
  (`app/keydays.py`): health days within the longest lead time (`KEYDATE_DAYS`, default `7,2`) with no post linked to
  them (`posts.health_day_id`, the tick under the date) show under "Needs attention"; one e-mail a day after 08:00 to
  active editors and approvers on the exact lead days (marker `_keydays_day`); `POST /api/health-days/{id}/proposal`
  returns a first text (assistant draft, or a starter line with a gap). Migration 0019.
- **v1.19 and v1.20 (19/12/2026), owner's request "build the look package then the spokesperson package".** Look: new
  tokens in `styles.css` (borderless cards, filled buttons, `.ptabs`, `.seg` track), side menu in four groups with
  "New post" as a button, account menu on the user's name (language, password, share, install, hard refresh, version,
  sign out), the app's own confirm dialog (`ask()` in `ui.tsx`, replaces every `confirm()`), page name in the browser
  tab. Spokesperson: `today` block in `/api/spokes/summary`, `GET /api/enquiries/{id}/related`, `enq` in
  `/api/inbox/count`, enquiry groups and time left, landing page and phone bar for a user who holds only the
  spokesperson role. Not asked, decided here: "due" means overdue or within 24 hours; Admin and Manuals stay in the
  side menu under "System"; the "Coming later" note was removed. Screenshots: `node docs/screenshots.js` now takes all 18.
- **v1.18 (18/12/2026), owner's requests.** New shared folder `design` ("Υλικό γραφίστα", `assets.design`), filed
  after guide and logo; migration 0020 moves every `brand` file there (the owner said none were logos) and flags the
  two card captions (`post_templates.card` = `doctor` | `equipment`). Upload and edit forms have one Folder select
  instead of the two ticks. New post hides templates with a `card` kind; `cardCaption()` in `Compose.tsx` writes the
  caption into an empty post when a card is saved, with the card's details in place of the brackets.
- **Unit `shso`** "ΟΚΥπΥ (γενικά)": added by the reference seed, listed first, shared with every hospital like
  `central` (`rules.SHARED_UNITS`).
- **Briefing**: `GET /api/spokes/summary` also returns `items` (up to 300), so a click on a tone box lists them.
- **v1.21 (21/12/2026), owner's requests "build 1-8 all" and the library and approvals changes of the same day.**
  Enquiries: `owner_id`, `notes` (JSON list), `GET /api/enquiries/journalists` (derived from the log, no separate
  store), `POST /api/enquiries/{id}/notes`. Q&A holding lines (`holding`, `approved_by` required, `valid_until`;
  expired ones are not offered). `GET /api/spokes/topic` (subject view, nothing saved). Campaign `audience` and
  `messages`, passed to the assistant on a draft (`campaign_id` in `/api/ai`). `More` ("…") menu in `ui.tsx`;
  calendar filters collapsed. Migration 0021. Library: `folders.shared` and `folders.shelf` make team folders
  (`library.py`): the administrator adds top folders and logo groups, anyone with `lib.upload` adds subfolders and
  files in them; migration 0022 seeds two folders and four logo groups once. Existing logos were left unsorted on
  purpose. The card maker picks logos by group or search. Approvals is a click-to-open list; "theme" is the
  campaign, else the health day, else the start of the text (posts have no theme field).
- **v1.22 (21/12/2026).** Listening list takes `since` and `until` (Cyprus days, inclusive) on `GET /api/inbox`;
  the two date fields show on Listening and, from v1.23, on the Inbox.
- **v1.23 (21/12/2026).** `folders.name_en` (team folders show it in English mode; `fname()` in `LibraryExtras.tsx`).
  Migration 0023 files existing logos into the seeded groups once, by title, file name and tags (owner: "physically move
  the logos to their folders"); rules are in the migration. English-mode scan of every screen found no other label in
  Greek; what remains Greek is content people typed (posts, subjects, file titles, listening words).
- **v1.24 (21/12/2026).** Events module, for the spokesperson and Marketing only (`events.view` / `events.edit`: admin, approver, editor,
  spokesperson). Migration 0024: table `events` (checklist and guests are JSON on the row), `posts.event_id`, `statements.event_id`.
  `routers/events.py`; `mailfile.meeting()` reads an Outlook meeting request (place and times are named properties, invitees from the
  recipient storages). The invitation is an `.eml` with `X-Unsent: 1` and guests in Bcc, opened in Outlook; eSocial sends nothing.
  Guests' names stay out of the audit log. Uploaded invitations are never stored.
- **v1.25 (21/12/2026).** Several invitations dropped together on Events are saved straight away (front end only: `many()` in `Events.tsx`);
  past ones as held, duplicates by title and start skipped.
- **v1.26 (21/12/2026).** `GET /api/events/people` (events.edit): guests of the events in the register, most often invited first,
  for the pick list on the Guests tab. "Delete event" is a visible button on the event, no longer behind the "…" menu.
- **v1.27 (21/12/2026).** Fix: on a computer the account menu's buttons (language, password, share, refresh, sign out) did not take a
  click, because the layer that closes the menu sat above the side menu (`.side` is sticky, so its own z-index did not count). Events get
  a library folder: migration 0025 (`events.folder_id`, team folder "Εκδηλώσεις"/"Events"); `POST /api/events/{id}/files` files a file,
  or the attachments of an Outlook `.msg` (`mailfile.attachments()`), in the event's folder. Needs `events.edit`, not `lib.upload`
  (the spokesperson can file event material); files go in as "no people shown"; video is refused there. `#/library/f<id>` opens a folder.
- **v1.28 (21/12/2026).** Frontend only: the guest pick list on an event is a tick list (search, "Select all", one box per person,
  "Add ticked") instead of a drop-down with "Add" / "Add all". The invitation draft defaults to Greek, no longer to the screen language.
- **v1.29 (21/12/2026).** `POST /api/events/{id}/library` puts existing library files in the event's folder (no copy; needs `events.edit`
  and `lib.view`). `GET /api/events/folders` (`lib.view`) lists the folders inside "Events" by date with a picture; the library shows
  that list when the Events folder is open, in place of the subfolder chips.
- **v1.30 (21/12/2026).** Event page: a "Material" tab (`material` in `GET /api/events/{id}`; `DELETE /api/events/{id}/library/{asset}` takes a
  file out of the folder, the file stays). Fix: the event's file count included files deleted from the library.
- **v1.31 (21/12/2026).** `GET /api/events/{id}/invitation` stamps `mailed` (date) on each guest it includes; `?only=new` takes only guests
  without it. The server carries `mailed` over on a guest-list save (by e-mail, else name); the screen cannot set it. No migration (JSON).
- **v1.32 (21/12/2026).** The invitation draft attaches the files of the event's folder (`_mail_files`: no video, 20 MB in total, in
  upload order; `attach=false` leaves them out). `mail` in `GET /api/events/{id}` says how many go and how many are left out.
- **v1.33 (22/12/2026).** Fix, frontend only: the event page replaced its state with the answer to `PUT /api/events/{id}`, which lacks
  `material`, `mail` and the rights, so the Guests and Material tabs crashed after any save (blank screen). The answer is now merged
  into the state. `Guard` in `app.tsx` is an error boundary around every page.
- **v1.34 (22/12/2026).** Checklist actions carry a section (`g` for the usual ones, `group` for imported ones), `owner` and `org`.
  New defaults in five sections; a new event takes `owner`/`org` from the latest event with the same wording. `POST
  /api/events/{id}/checklist/file` reads a Word table (action, organisation, person; `mailfile.docx_tables`). No migration (JSON).
  `GET /api/events/{id}/calendar.ics` and the same file attached to every invitation draft. `STAFF_MAIL_DOMAINS` (default
  `shso.org.cy`) says which guests are staff. Names of responsible people stay out of the audit log.
- **v1.35 (22/12/2026).** The responsible person is picked from a list: `team` (active users), `others` (people named with an
  e-mail on the last 60 events) and "someone else" (name, e-mail, service). Actions carry `owner_email`. One person can be set for a
  whole section; filters All / Mine / Open / Nobody responsible. `GET /api/events/{id}` returns `team`, `others`, `me`.
- **v1.36 (22/12/2026).** Actions carry `due` (YYYY-MM-DD); `late` on the event counts open actions past their date (Cyprus time).
  `GET /api/events/my-actions` (overview card), `GET /api/events/{id}/reminder?who=<e-mail>` (unsent .eml to one person),
  `GET /api/events/{id}/checklist.xlsx` (openpyxl; totals are formulas). No migration.
- **v1.37 (28/12/2026).** Listening: entries of a Google News *search* feed are kept without a second keyword check
  (`inbox.collect_feeds`). The feed gives the headline only, so the check dropped articles naming the Organisation in the text.
- **v1.38 (28/12/2026).** Listening: `inbox.feed_list` adds a Google News search for every keyword (up to `MAX_SEARCHES` = 40), so
  a keyword needs no feed address. The default `LISTEN_KEYWORDS` now names the hospitals. A value saved in Settings or in the env
  file overrides the default: there the hospitals have to be added by hand.
- **v1.39 (28/12/2026).** Listening: services and subjects added to the default keywords (53 in all) and subjects (28).
  `inbox.search_query`: a keyword written with the Organisation's name ("Παράπονα ΟΚΥπΥ") is searched as `"ΟΚΥπΥ" Παράπονα`,
  a plain name as an exact phrase. `MAX_SEARCHES` = 80, half a second between searches, 40 subjects.
- **v1.40 (28/12/2026).** Listening: `GET/PUT /inbox/words` keep the keywords and subjects as lists (rights: `spokes.edit`,
  `inbox.assign` or `admin.settings`); the screen and Settings show them as tables (`WordList` in `ui.tsx`). `POST /inbox/link`
  reads one article on the server and reports the keywords it holds (`inbox.check_url` refuses anything but public https).
  Feeds in `LISTEN_FEEDS` that give the headline only: the article page is read once (`LISTEN_READ_PAGES=false` turns it off).
- **v1.41 (28/12/2026).** Listening: the server reported `news.google.com: HTTPStatusError` on six of 54 searches.
  `inbox.searches` now joins names with OR, six to a search (19 searches for the default 53 keywords), waits 1,5 s between
  searches and asks once more after HTTP 429/5xx. An error now names the search and the HTTP code.
- **v1.42 (28/12/2026).** Documents only: the manual says what listening watches (news; Facebook and Instagram comments
  and tags with a Meta key) and what it does not; two UAT scenarios.
- **v1.43 (28/12/2026).** Weekly note to the Board (`boardnote.py`, `routers/boardnote.py`, table `board_notes`, migration 0026,
  screen `BoardNote.tsx` under the Spokesperson). The worker drafts it on `BOARD_NOTE_DAY` (3 = Thursday) from `BOARD_NOTE_HOUR`
  (8) out of the week's listening items and e-mails it to `SPOKESPERSON_EMAIL` with the Word file. The assistant (`ai.BOARD`)
  picks, sorts and summarises; without it `boardnote.RULES` sorts the headlines. Word is written by hand (no python-docx),
  PDF with reportlab. Search links from Google News are not opened for the article text: those summaries rest on the headline.
- **v1.44 (28/12/2026).** Listening keeps only news about Cyprus (`LISTEN_CYPRUS_ONLY`, default on): `inbox.cypriot()` keeps an entry when
  the search named the Organisation or a place in Cyprus, when the outlet is in `LISTEN_OUTLETS` or ends in .cy (read from the `<source url>`
  of a Google News entry), or when the headline holds a stem in `inbox.CYPRUS`. General keywords are searched together with `inbox.PLACE`.
  The four default service keywords now carry «ΟΚΥπΥ»; saved lists are not rewritten, the screen marks general words instead. Word tables
  edit in place. Subjects ignore «ΟΚΥπΥ» when matching (`inbox.needle`).
- **v1.45 (28/12/2026).** Keywords in Latin letters only («SHSO», «OKYPY») are no longer trusted as searched: they are asked with
  `inbox.PLACE` and their results go through `inbox.cypriot()`. That was a guess at why news from Vietnam appeared; see v1.46.
- **v1.46 (28/12/2026).** Every feed entry goes through `inbox.cypriot()`; no search is trusted. The Vietnam item was a Greek-language
  page of vietnam.vn on health stations, returned by Google News for a search that named the Organisation. Cost: an article that
  names the Organisation only in its text, from an outlet outside `LISTEN_OUTLETS` and not on .cy, is no longer kept.
- **v1.47 (28/12/2026).** `mailer.draft_bytes()` writes the subject of the Outlook drafts (.eml: Board note, event invitation, reminder)
  so that no encoded piece starts or ends with a space; Outlook had joined «αναφορικά με» into one word.
- **v1.48 (28/12/2026).** Board note: the subject is the whole headline (`boardnote.headline`), the assistant writes the summary only; each
  row carries `outlet` and `at` (publication time, Cyprus) and prints «Πηγή: …»; items closed in Listening are left out of the draft.
- **v1.49 (28/12/2026).** `boardnote.fill()` completes `outlet` and `at` from the press item behind a row whenever a note is opened, saved
  or exported, so older notes get them too; the screen shows them as a line with a “Correct” button, not as empty fields.
- **v1.50 (28/12/2026).** Board note PDF: page numbers «Σελίδα N από M» and `boardnote.link_text()` (a link over 110 characters reads
  «Άνοιγμα του δημοσιεύματος»). The user saw 3 articles in the PDF against 9 in Word: the PDF had three pages of three.
- **v1.51 (29/12/2026).** Listening keeps one article once: `inbox.story()` keys it by headline, `inbox.twin()` refuses a second copy,
  `inbox.tidy()` closes copies stored earlier (note, same tone, nothing deleted).
- **v1.52 (29/12/2026).** Documents only: manual and UAT (243 scenarios) cover v1.48 to v1.51.
- **v1.53 (29/12/2026).** TV and radio: `POST /api/inbox/broadcast` logs a mention heard on air (kind `news`, source `tv`/`radio`,
  channel and programme in `author`); `inbox.TV_SITES` (from memory, unverified) always count as Cypriot outlets and get one search (`LISTEN_TV_SITES`).
- **v1.54 (29/12/2026).** `inbox.relevant()`: a result of a search that is not made only of quoted names is kept only when its headline
  holds a health stem (`inbox.HEALTH`) or a listening word (`LISTEN_RELEVANT`); the run reports `other`.
  `inbox.foreign()` drops a Cypriot outlet's story about Greece or abroad (headline place or link section).
- **v1.55 (29/12/2026).** A mention or news item closed in Listening is left out of the spokesperson summary, subject view, daily brief,
  negative alert, weekly summary and event coverage.


## Decisions taken during the build (confirmed by the owner on 30/11/2026)

1. **Approved, then "Mark as published".** v1 has no network connections, so an approved post stays
   *Approved* until a person posts it by hand and records it. The prototype showed *Scheduled*.
2. **Reject** is stored as its own decision but puts the post in *Changes requested*, because the brief's
   status list has no *Rejected*.
3. **A post marked as sensitive needs two approvals**, from two different approvers. (External approval by link
   was removed on 01/12/2026.)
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

**Connection settings screen** (Administration, administrator only): mail (Graph), the assistant's key and model, eArchive
and sign-in rules can be set there, with no server access. A saved value wins over the settings file and reaches both
web processes and the worker within 30 seconds. Secrets are encrypted with a key derived from `SECRET_KEY`, never
returned to the browser and never written to the audit log. Changing `SECRET_KEY` makes saved secrets unreadable; the
screen then asks for them again. Test buttons: a message to yourself, one question to the assistant.

**Installed on the server on 02/12/2026** (install script, upgrade path and `deploy/publish-http.sh` all ran on the real
server). For the testing period eSocial answers at `http://10.227.56.22:8083` over plain HTTP (owner's choice, as
eFinance on 8081); checked from two PCs on 03/12/2026. A PC running the Cloudflare client may block the address until
the client is paused or the address is allowed. Move to the TLS name once IT answers question 1.

**Phase 2a, statistics straight from the networks (started 15/12/2026).** Owner's decisions: start with Facebook and
Instagram, the Meta Business administrator is the Head of Marketing, X will be paid for. Built so far: the Meta access
key in Connection settings and a link check (`backend/app/netstats.py`) that lists the pages the key reads and which
figures Meta accepts for them. Meta withdrew many figures in 2026 and its documentation could not be read from the
build session, so the nightly collection waits for the result of that check on the real account. Steps for the
administrator: `docs/eSocial_Vimata_Meta.docx`. Steps for LinkedIn, TikTok and X (applications and X's pay-per-use account): `docs/eSocial_Vimata_LinkedIn_TikTok_X.docx`, written from web searches, not from the networks' consoles. The same steps for all four networks in one English document: `docs/eSocial_Network_Access_Steps.docx` (`python docs/build_network_steps_en.py docs/brand_assets docs/eSocial_Network_Access_Steps.docx`). The server must be allowed to reach `graph.facebook.com` through the proxy.

**Open points on that server**

1. **Name and certificate** for port 8446. Users type a password, so the site should run on TLS.
2. **Active Directory**: later, once it is set up for eFinance. Then set `AD_ENABLED=1` and the `AD_*` values.
3. **Graph mail**: tenant, application id and mailbox `esocial@shso.org.cy` are in the env example (owner, 02/12/2026). Still needed: the client secret, typed on the server, and the application permission Mail.Send with admin consent.
4. **Disk.** About 6.7 GB free on 30/11/2026; size of eSocial's storage still to be decided. Until then set
   `MAX_FILE_BYTES` low (for example 200000000).

After the first install, add the first administrator on the server:
`python -m app.users add <user name> "<full name>" <e-mail> --roles admin,approver --local` (it asks for the password).
The administrator then adds the other three people from the Users screen.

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
| `backend/app/static/docs/eSocial_Manual_v1.55.docx` / `.pdf` | User manual, Greek then English, 19 figures per language from the real app | `python docs/build_manual.py docs/brand_assets docs/screenshots backend/app/static/docs/eSocial_Manual_v1.55.docx`, then convert to PDF |
| `backend/app/static/docs/eSocial_UAT_v1.55.xlsx` | 243 scenarios, defect log, summary with live formulas, sign-off | `python docs/build_uat.py backend/app/static/docs/eSocial_UAT_v1.55.xlsx` |
| `docs/eSocial_Erotimata_Pliroforikis.docx` | Six questions for the IT Department about the installation, in Greek, with a box for each answer and a table of what is already decided | `python docs/build_it_questions.py docs/brand_assets docs/eSocial_Erotimata_Pliroforikis.docx` |
| `docs/eSocial_Email_Pliroforikis.docx` | Cover e-mail text for the questions | `python docs/build_it_email.py docs/brand_assets docs/eSocial_Email_Pliroforikis.docx` |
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
