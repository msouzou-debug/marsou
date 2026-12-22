# Connecting the sources

Nothing below needs a password typed into chat or stored in the repository. Keys are typed on the Data sources screen
by an administrator and stored encrypted.

## One Google service account for three products

1. IT or the agency creates a Google Cloud project and enables the Google Analytics Data API, the Search Console API
   and the Google Ads API.
2. Create a service account in it and download its JSON key.
3. Give the account's e-mail address access:
   - GA4: Admin, Property access management, add as Viewer.
   - Search Console: Settings, Users and permissions, add as Restricted or Full.
   - Google Ads: Access and security, add as Read only.
4. On the Data sources screen paste the JSON key and type the GA4 Property ID, the Search Console property
   (for example `sc-domain:shso.org.cy`) and the Google Ads Customer ID.

To check before relying on it: Google Ads changed how API access is granted during 2026. A search of Google's developer
site (15/12/2026) says developer tokens were retired on 9 September 2026 and that the access level now belongs to the
Cloud project: a new project starts at Test access and a higher level is requested from the Google Ads API page in the
Cloud Console. We could not open Google's own page from the build environment. The Data sources screen has an optional
developer token field for accounts that still hold one; ePulse sends it when saved and works without it. If the first
Google Ads run fails with an authentication or permission error, the project's access level is the first place to look.

## Meta Ads

In Meta Business Settings create a system user, give it the ad account with "View performance", and generate a token
with `ads_read`. Type the ad account ID (`act_…`) and the token on the Data sources screen.

## Network

The server reaches the internet through a proxy, and systemd services do not inherit it. Set `HTTPS_PROXY` in
`/etc/epulse/epulse.env`. Ask IT to allow: `analyticsdata.googleapis.com`, `www.googleapis.com`,
`oauth2.googleapis.com`, `googleads.googleapis.com`, `graph.facebook.com`, `www.shso.org.cy`. The assistant uses
`AI_PROXY`, as eFinance and eSocial do.

## First run

Press "Run now" on each source. The first run reads 14 months so that the same month last year can be compared. After
that the nightly run re-reads the last few days, because Google revises recent figures. Each run's answer, including
any error text from Google or Meta, is shown on the screen.

## Google Analytics files, until the connection is in place

On the Data sources screen, under Upload a CSV file, several files can be picked at once. ePulse recognises three
reports by their column names: Pages and screens, User acquisition (users per source) and Traffic acquisition (sessions
per source). A file covers one whole calendar month, or several months with a `Month` or `Year month` column added in
GA4 as a second dimension. A file with one total for a year is refused: it cannot be split into months. A month that is
not complete in the file is left out. Not yet checked against a real GA4 download that carries the Month column.

## CSV

Columns are listed on the screen for each table. `date` is `YYYY-MM-DD`. A file with a column that looks personal
(name, e-mail, phone, patient, ID) is refused whole.
