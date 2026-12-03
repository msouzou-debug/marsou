# Data protection and governance

This is a description of how ePulse behaves, for the Data Protection Officer to review. It is not a DPIA and not
legal advice.

## What is stored

Daily counts per page, source, device, language, district, event, search query and campaign. Users
of ePulse itself (name, user name, e-mail, role, password hash). An audit log.

## What is never stored

Visitor or client IDs, IP addresses, anything typed into a form on the website, patient data.
Page paths are cut at `?`, because query strings can carry personal data.

## Small numbers

GA4 withholds rows below its own thresholds and ePulse records when it did. ePulse does not yet
suppress small cells itself. With filters stacked (one health centre, one district, one day) a count of 1 or 2 could
appear. Recommendation: decide a minimum cell size with the DPO and add it before wide rollout. It is a small change.

## No inference

ePulse reports page views per service category. It does not label any visitor, and the Audience page
says so. Age, gender and interest data are not requested from Google.

## Advertising platforms

ePulse reads spend and delivery from Google Ads and Meta. It does not call the Meta
Conversions API and sends no page or visitor information anywhere. Separately from ePulse: the website check lists
third-party scripts on pages with a form. If the Meta Pixel loads on doctor or appointment pages, that is a question
for the DPO and the agency regardless of this tool.

## Heatmaps and session recording

Left out. They record individual behaviour on pages about health.

## Consent

ePulse depends on what GA4 collects, so it inherits the site's consent banner. Visits without analytics
consent are not in the figures. ePulse does not check the banner's behaviour.

## Access

Three roles. Local accounts with scrypt hashes, forced change of the temporary password, lock after five
wrong attempts, eight-hour sessions. Management can read and export but not change anything.

## Audit

Sign-ins, exports, reports, settings changes (names of settings only, never values), user changes, data
runs. On PostgreSQL a trigger refuses updates and deletes on the log.

## Retention

60 months by default (`RETENTION_MONTHS`), enforced by the nightly run. Backups: 14 nightly dumps.

## Assistant

When a key is set, the text sent to the Anthropic API is the list of findings with their aggregated
figures. No personal data is in it. Without a key, reports use the system's own wording.

## Care in recommendations

The rules propose making services easier to find and forms easier to finish. None
proposes promoting a service to people who do not need it.
