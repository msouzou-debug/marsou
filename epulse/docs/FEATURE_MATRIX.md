# ePulse against off-the-shelf platforms

The full research is in `reports/Website analytics platform capabilities.md` at the repository root. It rests on
search-result extracts, because direct fetches of vendor sites were blocked in the build environment. Treat vendor
details as needing a second check before a purchase decision.

| Capability | Typically found in | ePulse 1.0 |
|---|---|---|
| Traffic, users, engagement, channels, devices, geography | GA4, Matomo, Piwik PRO, Plausible | Yes |
| Period and year-on-year comparison | all | Yes |
| Filters shared across reports | Looker Studio, Power BI | Yes, ten filters |
| Chart annotations | Matomo, Plausible, Looker Studio | Yes |
| Targets on KPIs | Databox, Klipfolio | Yes |
| Funnel with drop-off | GA4 explorations, Matomo, Piwik PRO | Yes, fixed five-stage funnel |
| Search queries, CTR, position, striking distance | Search Console, Semrush, Ahrefs | Yes, own-site data only |
| Keyword volume, competitor visibility, backlinks | Semrush, Ahrefs | No. Needs a paid tool; nothing is estimated |
| Ad spend, CPC, cost per result across platforms | Supermetrics, Whatagraph, AgencyAnalytics | Yes, Google and Meta |
| Budget pacing | Whatagraph, AgencyAnalytics | Yes |
| Site health score, broken links, accessibility basics | Siteimprove, Semrush Site Audit | Yes, twelve checks. Not a WCAG audit |
| Core Web Vitals | PageSpeed Insights, Siteimprove | LCP on mobile, with a PageSpeed key |
| Tag and consent audit | ObservePoint, Piwik PRO | Lists third-party scripts per page. Does not read consent state |
| AI-assistant traffic as a channel | GA4 (custom channel group) | Yes |
| Scheduled PDF reports by e-mail | AgencyAnalytics, Whatagraph, Looker Studio | PDF on demand. No e-mail schedule yet |
| Narrative insights | GA4 Insights, Whatagraph AI, Databox | Yes, rule-based with evidence; assistant rewrites the text |
| Excel export with formulas | rare | Yes |
| Heatmaps and session recordings | Hotjar, Microsoft Clarity | No, on purpose (see GOVERNANCE.md) |
| A/B testing | Optimizely, VWO | No |
| User-level journeys, cohorts, audiences | GA4, Adobe Analytics, Piwik PRO | No, on purpose: aggregates only |
| Booking and revenue attribution | Freshpaint, CRM-connected BI | Not until the booking system and Finance are connected |

What ePulse adds that the products above do not: the SHSO service catalogue (hospitals, health centres, clinics) as a
filter on everything, Greek throughout, and the rule that an unmeasured figure is shown as unmeasured.

Where a product would do better: if SHSO later wants competitor and keyword-volume data, a Semrush or Ahrefs licence
is the simple answer, and its exports can be read alongside ePulse.
