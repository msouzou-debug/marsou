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

To check before relying on it: Google Ads has changed how API access is granted during 2026. Our research found that
developer tokens are being retired in favour of access through the Cloud project, but we could not open Google's own
documentation from the build environment. If the first Google Ads run fails with an authentication error, this is the
first place to look.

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

## CSV

Columns are listed on the screen for each table. `date` is `YYYY-MM-DD`. A file with a column that looks personal
(name, e-mail, phone, patient, ID) is refused whole.
