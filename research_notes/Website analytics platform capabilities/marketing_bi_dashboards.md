# Marketing BI dashboards, paid-media reporting, AI insights and healthcare marketing analytics (state as of Dec 2026)

Method note for the report writer: direct page fetches were blocked in this session (vendor sites, developers.google.com and stape.io did not resolve from the sandbox). Every finding below therefore comes from web-search result extracts of the cited pages, not from a full read of the page. Items marked [secondary] come from third-party or competitor blogs; items marked [vendor] are the vendor's own marketing or docs; items marked [official] are Google/Meta/Microsoft documentation. Prices conflict between sources for almost every vendor and must be re-checked on the live pricing page before they go into a build-versus-buy table.

## 1. What standard dashboard templates, report sections and platform capabilities do these tools ship for website + SEO + paid media + social reporting?

### Takeaway
The off-the-shelf tools converge on the same skeleton: an executive summary, a cross-channel KPI overview, then one section each for SEO, paid media, social and (optionally) email/content, closing with learnings and next actions; around that sit goals, alerts, budget pacing, benchmarks, forecasting, scheduled PDF/email delivery and white-labelling. The differentiators in 2026 are AI layers (summaries, chat, agents) and how pricing is metered (per client, per data source, per credit, per seat).

### Cited Findings

Report structure and sections
- A commonly recommended monthly report structure is: Executive Summary, Overall Performance Dashboard, SEO Performance, PPC Performance, Social Media Performance, Email Marketing Performance, Content Performance, Key Learnings, Recommendations [secondary] — [Beta Digital Marketing](https://betadigitalmarketing.com/digital-marketing-report-format/)
- SEO section metrics typically listed: organic sessions, organic conversions, organic landing pages, organic keyword rankings, top pages, backlinks [vendor blog] — [Whatagraph monthly marketing report](https://whatagraph.com/blog/articles/monthly-marketing-report); [DashThis templates](https://dashthis.com/blog/7-marketing-report-templates-every-digital-marketer-needs/)
- PPC section metrics typically listed: spend, clicks, CTR, CPC, conversions, CPA and ROAS, plus results by platform, top ad groups and budget versus spend [secondary] — [Trackingplan template](https://www.trackingplan.com/blog/marketing-report-template)
- Social section typically covers engagement, reach, follower growth and top content per platform, e.g. "top 3 posts or Reels and why they worked" [secondary] — [Pitchsite guide](https://pitchsite.io/guides/monthly-reporting-template)
- Structure advice: open with an executive summary; include a highlight win, what changed and why, next month's priorities and a clear ask; include one thing that underperformed, because reports that only show wins are not credible [secondary] — [Pitchsite guide](https://pitchsite.io/guides/monthly-reporting-template)

Budget pacing
- Typical pacing dashboard cards: month-to-date spend vs budget, projected end-of-month spend vs plan, pacing deviation by campaign, days of budget remaining at the current rate, with alerts on breach conditions; rule of thumb that by day 15 of a 30-day month about 50% of budget should be spent for always-on campaigns — [Metabase ad spend pacing](https://www.metabase.com/dashboards/ad-spend-pacing)
- Whatagraph Goals & Alerts (launched May 2025) monitors budget pacing across clients from an Overview dashboard that puts KPIs for all clients and campaigns side by side [vendor] — [Whatagraph goals and alerts](https://whatagraph.com/blog/articles/goals-and-alerts)
- Whatagraph markets a budget-pacing agent that checks daily spend and flags campaigns that spent less than half of their daily budget [vendor] — [Whatagraph budget pacing](https://whatagraph.com/ai-agents-for-marketing/budget-pacing)
- Swydo has "Monitoring and Alerts" for tracking KPIs against targets [vendor] — [Swydo help](https://help.swydo.com/en/articles/9820183-how-to-track-kpis-using-monitoring-and-alerts)
- Supermetrics and AgencyAnalytics both advertise budget-pacing reports/templates [vendor] — [Supermetrics](https://supermetrics.com/solutions/budget-pacing); [AgencyAnalytics](https://agencyanalytics.com/blog/budget-pacing)

Looker Studio / Looker Studio Pro (Google)
- Scheduled delivery sends an email with a PDF attachment, a preview of the first page and a link back to the report; the email preview covers up to five pages while the PDF contains all selected pages; schedules use the OS time zone [official] — [Google Cloud docs](https://docs.cloud.google.com/looker/docs/studio/schedule-automatic-report-delivery)
- Only owners, editors or users with scheduling permission can create schedules; Workspace admins can restrict email delivery to an allowlist of domains [official] — [Google Workspace admin help](https://support.google.com/a/answer/13889857?hl=en)
- Pro adds multiple schedules per report and delivery to Google Chat (Slack delivery also reported as Pro) [official] — [Google Cloud docs](https://docs.cloud.google.com/looker/docs/studio/schedule-automatic-report-delivery)
- Gemini in Looker (Pro only) lets users ask questions about their data, create calculated fields from natural-language prompts and push report content into Google Slides [official] — [About Looker Studio Pro](https://docs.cloud.google.com/looker/docs/studio/about-pro)
- A third-party comparison says Gemini in Pro does not produce dashboard-level insights the way dedicated reporting tools do [secondary] — [Coupler.io](https://blog.coupler.io/looker-studio-vs-looker-studio-pro/)
- Rebrand: a Google Cloud blog post dated 10 Apr 2026 says the product returns to the name "Data Studio" (Pro becomes "Data Studio Pro") — [Google Cloud blog](https://cloud.google.com/blog/products/data-analytics/looker-studio-is-data-studio); a third-party page adds that a June 2026 release gave Pro customer-managed encryption keys, customer-managed storage and data residency, not confirmed from a Google source [secondary] — [datastudios.org](https://www.datastudios.org/post/looker-vs-data-studio-formerly-looker-studio-pro-pricing-9-per-user)
- Known weakness: a community thread reports scheduled PDFs from third-party connectors arriving with missing data until data credentials were switched from viewer's to owner's (anecdotal) — [Google developer forum](https://discuss.google.dev/t/issue-gbp-data-missing-from-scheduled-email-pdf/395167)

AgencyAnalytics
- Forecasting projects a metric's future trend from history and is toggled on line/area chart widgets; anomaly detection flags unusual spikes and dips; Staff and Admin users control both [vendor] — [AgencyAnalytics help: Metric Insights](https://help.agencyanalytics.com/en/articles/10763213-metric-insights)
- Benchmarks tool compares performance against industry standards [vendor] — [AgencyAnalytics insights](https://agencyanalytics.com/features/insights)
- Goal and budget tracking sit alongside reporting metrics [secondary] — [Cuspera](https://www.cuspera.com/products/agencyanalytics-x-3750)
- AI: "AgencyAI" (formerly Ask AI) answers natural-language questions on a client's data; "AI Summary" is a draggable widget that writes an editable narrative paragraph for a report [secondary] — [CyberTrendLab review](https://cybertrendlab.com/agencyanalytics-review-client-reporting-pricing-2026)

Whatagraph
- Whatagraph IQ comprises IQ report creation, IQ themes, IQ summary and IQ chat, on every plan; IQ+ is reserved for the Prime plan [competitor source] — [Databox review of Whatagraph](https://databox.com/whatagraph-review)
- IQ Agents moved from waitlist to general availability in 2026 with usage tiers (Base, Mid, Heavy) on Max and Prime; usage above Base requires a sales conversation [secondary] — [PricingSaaS tracker](https://pricingsaas.com/companies/whatagraph/diffs/2026W45); [Madgicx review](https://madgicx.com/compare/whatagraph-review)
- Alerts for goals and pacing can be delivered by email or Slack, daily or weekly [vendor] — [Whatagraph goals and alerts](https://whatagraph.com/blog/articles/goals-and-alerts)
- BigQuery transfer is a Prime-plan feature [secondary] — [Coupler.io](https://blog.coupler.io/whatagraph-pricing-overview/amp/)

Databox
- Feature set marketed: AI performance summaries that explain results and suggest next steps; forecasting over a month, quarter or year; benchmarking against industry peers; goals [vendor] — [Databox pricing](https://databox.com/pricing)
- "Genie" AI analyst works over any connected data, citing 130+ native integrations plus cloud databases and spreadsheets [vendor] — [Databox Genie](https://databox.com/genie)
- Databox MCP server is included for all users at no extra cost; a directory lists 15 tools [vendor/secondary] — [Databox MCP](https://databox.com/how-to-feature/mcp); [mcpservers.org](https://mcpservers.org/en/servers/databox/databox-mcp)
- Anomaly detection, goals and pre-built plus custom metrics are named in the Analyst-plan trial [vendor] — [Databox AI analyst](https://databox.com/ai-analyst)

DashThis, Swydo, Klipfolio
- DashThis: branding removed on every plan with custom report URLs and colour themes, and automated emails of updated dashboards on every plan, per one comparison [secondary] — [Madgicx DashThis vs Swydo](https://madgicx.com/compare/dashthis-vs-swydo); a competitor review says custom colours/logo, custom email address and own domain need higher plans — [Swydo vs DashThis](https://www.swydo.com/?p=19576). The two conflict.
- Swydo: white-labelling on every plan; scheduled reports are core rather than an add-on [secondary] — [Zite comparison](https://www.zite.com/blog/best-client-dashboard-tools-for-agencies)
- Klipfolio: PDF and scheduled reports, published links and 1-hour refresh arrive at the Grow tier — [G2 Klipfolio pricing](https://www.g2.com/products/klipfolio/pricing)

Supermetrics and Funnel.io (data pipeline layer, not dashboards)
- Funnel plans are built on "Flexpoints", a pool spent on connectors, accounts and destinations; reported connector counts are 117 on Starter, 579 on Business, 600+ on Enterprise [secondary] — [Coupler.io on Funnel pricing](https://blog.coupler.io/funnel-io-pricing/)
- Supermetrics uses tiered subscriptions with paid add-ons for extra accounts, users and data sources [secondary] — [Windsor.ai overview](https://windsor.ai/supermetrics-pricing-overview/)

GA4 native
- GA4 "Generated insights" (Feb 2026 release, on the Home page) surfaces three kinds of change: configuration updates, performance anomalies and seasonality trends [secondary] — [North Digital](https://north-digital.eu/blog/ga4-generated-insights-home-page)
- GA4 anomaly detection needs training history of two weeks for hourly, 90 days for daily and 32 weeks for weekly anomalies [secondary] — [ALM Corp](https://almcorp.com/blog/ai-powered-insights-in-ga4/)

### Inferences
- A feature checklist for the in-house tool can be grouped into eight blocks that every vendor above covers in some form: (1) connectors, (2) KPI cards with period comparison, (3) per-channel sections, (4) goals/targets and pacing, (5) alerts and anomaly flags, (6) scheduled PDF/email and share links, (7) AI narrative and chat, (8) roles and admin controls.
- For a single organisation (one "client"), agency features such as per-client white-labelling and client portals matter less than scheduled delivery, goals, pacing and a monthly/quarterly narrative builder.
- The pacing card set from Metabase (MTD spend vs budget, projected month-end, deviation per campaign, days remaining) is concrete enough to specify directly.
- The Looker Studio scheduling details (first-page preview in the email body, PDF attached, link back, domain allowlist) are a good reference specification for the tool's own scheduled reports.

### Gaps
- Not verified from any source in this session: annotations (chart notes), audit logs, Excel/CSV export specifics, and granular role models for each vendor. These features are widely assumed to exist in several of these tools, but no search result confirmed them, so treat them as unverified per vendor.
- No result described Power BI marketing template apps (Google Analytics, Facebook Ads); only licensing was found.
- No result covered the Looker Studio template gallery, partner-connector marketplace or share-link access controls.
- Narrative BI: no feature or pricing information surfaced.
- AgencyAnalytics template catalogue and integration count were not retrieved.
- Vendor sites could not be opened, so feature-by-plan gating is taken from extracts and third parties.

## 2. How do AI summary/recommendation features work, what do they output, what are their weaknesses, and what makes recommendations evidence-linked?

### Takeaway
The AI layers in these products fall into four types: a narrative-summary widget, natural-language chat over connected data, automatic anomaly/"what changed" insights, and (new in 2026) scheduled agents plus MCP servers. The documented weakness is numeric error rather than prose quality, and the recommended control is to compute every number in code and check the generated text against it.

### Cited Findings
- Output types in the market: editable narrative paragraph widget (AgencyAnalytics AI Summary) — [CyberTrendLab](https://cybertrendlab.com/agencyanalytics-review-client-reporting-pricing-2026); AI report creation, summary and chat (Whatagraph IQ) — [Databox review](https://databox.com/whatagraph-review); performance summaries that explain results and suggest next steps (Databox) — [Databox pricing](https://databox.com/pricing); question answering and calculated-field generation (Gemini in Looker Studio Pro) — [Google Cloud docs](https://docs.cloud.google.com/looker/docs/studio/about-pro)
- GA4's Analytics Advisor is a Gemini chatbot for plain-language questions; a tester reports clicking an anomaly in a generated chart to ask a follow-up [secondary] — [GA Optimizer](https://www.gaoptimizer.com/blog/google-analytics-advisor-ai-first-impresions/)
- GA4 insights inside detail reports analyse combinations of dimensions and metrics to propose probable causes [secondary] — [RW Digital](https://www.rwdigital.ca/blog/google-analytics-4-unveils-generated-insights-feature-to-explain-data-fluctuations/)
- GA4 Generated insights limitations: they show what changed since the last visit with no history log, are English-only, and strongly seasonal traffic can be flagged as anomalous [secondary] — [Aumlytics](https://aumlytics.com/blog/ga4-generated-insights/); [1ClickReport](https://www.1clickreport.com/blog/ga4-generated-insights-2026-ai-summaries-guide)
- AI usage is metered: Databox tiers carry 50, 150, 500 or 1,000 AI credits per month [vendor] — [Databox pricing](https://databox.com/pricing); Whatagraph agents have Base/Mid/Heavy usage tiers [secondary] — [Madgicx](https://madgicx.com/compare/whatagraph-review)
- Numeric hallucination: one article cites a study of LLM summaries of financial reports with numeric error rates of about 4–6.5% and argues this implies several wrong figures in a marketing report containing 80–100 numbers (the study is not about marketing reports) [secondary] — [DEV Community](https://dev.to/vikyathhjui/your-ai-written-marketing-report-has-wrong-numbers-heres-a-deterministic-way-to-catch-them-3ei3)
- Typical error patterns: direction flips (up reported as down), rounding drift, averaged ratios, invented totals [secondary] — [PulseAugur](https://pulseaugur.com/cluster/367195-llms-often-hallucinate-numbers-in-reports-deterministic-checks-are-key)
- Retrieval grounding does not fully solve it: a model can retrieve correct numbers and still double-count or misattribute lift across channels [secondary] — [Influencers Time](https://www.influencers-time.com/rag-stops-ai-hallucinated-sales-lift-numbers-in-reports/)
- Polished formatting makes wrong figures less likely to be questioned, and reviewers often lack the source data to check [secondary] — [Brian Gershon](https://www.briangershon.com/blog/feedback-loops-fix-ai-hallucinations)
- Recommended practice: compute metrics in code, then check the generated text against those values and flag discrepancies; cross-reference critical metrics against the source database [secondary] — [PulseAugur](https://pulseaugur.com/cluster/367195-llms-often-hallucinate-numbers-in-reports-deterministic-checks-are-key); [Pingax](https://pingax.com/ai-generated-reports-from-data-2/)

### Inferences
- Evidence-linked design for the in-house tool, derived from the findings: (a) the model receives pre-computed metric values with IDs and may only cite those; (b) every sentence containing a number carries a reference to metric, period and source; (c) a deterministic post-check compares each number and direction word in the text to the computed values and blocks or flags mismatches; (d) ratios (CTR, CPC, ROAS) are recomputed from totals, never averaged; (e) recommendations state the triggering observation and its threshold; (f) drafts are editable and marked as AI-generated before they go into a monthly report.
- Seasonality-aware baselines (same period last year, not only previous period) reduce false anomaly flags, which matters for a hospital with seasonal demand.
- An insight history log is a gap in GA4 that an in-house tool can close cheaply.
- English-only AI output in GA4 is relevant for a Greek-language organisation; the in-house tool should produce Greek and English.

### Gaps
- No vendor documentation was found that explains how any product grounds its summaries or what guardrails it applies.
- "Generic advice" as a weakness is widely claimed but no measured evidence surfaced; only numeric errors have a cited figure, and that figure comes from financial reports.
- Narrative BI was not covered by any result.

## 3. What do the Google Ads API and Meta Marketing/Insights API expose, what is needed to connect, what is the Conversions API, and what do Meta and Google restrict for health?

### Takeaway
Google changed API access in 2026: developer tokens were sunset on 9 Sep 2026 and access levels now attach to the Google Cloud project, with brand verification needed for Basic access. For Meta, reading one's own ad accounts needs only a system-user token with ads_read, but health-classified advertisers lose mid- and lower-funnel conversion events on both Pixel and Conversions API, and Google bars remarketing and Customer Match for health content.

### Cited Findings

Google Ads API access
- "We sunset developer tokens on September 9, 2026. Your API access levels are now determined by the Google Cloud project you used to generate your OAuth credentials." For user authentication it is the project owning the OAuth client; for service accounts, the project owning the service account [official] — [Google Ads API developer token page](https://developers.google.com/google-ads/api/docs/first-call/dev-token)
- Existing access was migrated on the basis of API activity in the 90 days before the sunset; updated client libraries, the Google Ads MCP server and the Developer Assistant make calls without a developer token [official] — [Google Ads Developer Blog, Sep 2026](https://developers.google.com/ads/blog/posts/2026/09/new-onboarding-experience-for-google-ads-api)
- Basic Access requires a successfully verified OAuth brand profile on the Cloud project; applications without it were rejected and reviews were delayed [official] — [Google Ads Developer Blog, Feb 2026](https://developers.google.com/ads/blog/posts/2026/02/an-update-on-google-ads-api-developer)
- Permissible-use rules apply to Basic and Standard access; Required Minimum Functionality applies only to Standard [official] — [Access levels](https://developers.google.com/google-ads/api/docs/access-levels)
- Daily limits reported by third parties: Explorer 2,880 operations/day on production accounts shared across the project and no planning services; Basic 15,000 operations/day; Standard no daily cap for most services including GoogleAdsService.Search and SearchStream, with a manual review [secondary] — [Activepieces](https://www.activepieces.com/blog/google-ads-api-access-levels-costs-and-setup-2026); [Climent Media](https://climentmedia.com/learn/google-ads-api-access/); [mureo](https://mureo.io/blog/google-ads-api-access-level/)

Meta Marketing API / Insights API access
- For an app that only manages the organisation's own ad accounts, standard access to ads_read and ads_management is enough; managing other businesses' accounts needs Advanced Access through App Review per permission [secondary] — [Climent Media](https://climentmedia.com/learn/meta-marketing-api-access/); [Tofu Ads](https://tofuads.com/resources/meta-marketing-api-access-own-ad-accounts)
- A system-user token is the usual choice for automated reporting; a read-only reporting tool needs ads_read (some guides add read_insights); the Access Token Debugger confirms scopes and expiry [secondary] — [Unified.to](https://unified.to/blog/how_to_get_your_meta_ads_api_key); [Adamigo](https://www.adamigo.ai/blog/api-key-permissions-for-meta-ads)
- Business verification: required in practice for Advanced Access; Meta's verification page is cited as saying apps used only by people with a role on the app do not need it; it can take days to weeks [secondary] — [Aman Deep Singh guide](https://singhamandeep.com/facebook-ads-api-permission-app-review/)
- One source reports that on 4 May 2026 Meta renamed the access tiers: Standard Access became "Limited Access" and Advanced Access became "Full Access" (single secondary source, unverified) — [Skaler](https://skaler.app/blog/meta-marketing-api)

Meta Conversions API (CAPI)
- CAPI sends server-side events to a dataset (the Pixel); a browser Pixel event and a server event are deduplicated when the Pixel eventID matches the server event_id and the event names match, within 48 hours; two identical server events are not deduplicated against each other [official] — [Meta: deduplicate Pixel and server events](https://developers.facebook.com/docs/marketing-api/conversions-api/deduplicate-pixel-and-server-events)
- Event Match Quality is a 1–10 score of how well the customer information sent matches events to Meta accounts; Meta recommends 6.0 or higher; available for web events only [official] — [Meta CAPI best practices](https://developers.facebook.com/docs/marketing-api/conversions-api/best-practices)
- The Dataset Quality API returns event_match_quality per event for a dataset_id with an access token [official] — [Meta Dataset Quality API](https://developers.facebook.com/docs/marketing-api/conversions-api/dataset-quality-api)

Meta health and wellness data restrictions
- From early 2025 a business placed in a sensitive category can no longer send Meta mid- and lower-funnel data, and the rules also constrain CAPI [law firm] — [Foley Hoag, Jan 2025](https://foleyhoag.com/news-and-insights/blogs/security-privacy-and-the-law/2025/january/meta-s-new-advertising-rules-key-considerations-for-health-and-wellness-businesses/)
- Meta applies three restriction levels (core setup, standard event restrictions, full restrictions); checks cover both Pixel and CAPI, and CAPI does not bypass them [secondary, dated Nov 2026] — [Stape](https://stape.io/news/meta-data-sharing-restrictions-healthcare)
- Lower-funnel events such as "Schedule" and "Find Location" are the ones most affected [vendor] — [Freshpaint](https://freshpaint.io/blog/meta-data-restrictions)
- Status is visible in Events Manager under the dataset's Data restrictions view [secondary] — [WeTracked](https://www.wetracked.io/post/meta-health-and-wellness-restrictions)
- Media buyers expected affected brands to shift towards upper-funnel/brand campaigns because optimisation data is lost — [Digiday](https://digiday.com/marketing/as-health-and-wellness-brands-brace-for-ad-restrictions-on-meta-marketers-and-advertisers-seek-more-transparency)

Google personalised advertising, health
- Health is a sensitive interest category covering personal health content such as physical or mental health conditions [official] — [Google: Health in personalized advertising](https://support.google.com/adspolicy/answer/16701855?hl=en)
- Advertiser-curated audiences (remarketing/data segments, Customer Match) cannot be used when promoting in sensitive categories; predefined Google audiences can, because sensitive signals are excluded automatically; custom segments with sensitive creatives or landing pages serve only contextually or to non-sensitive audiences on display; Demand Gen campaigns may be restricted; users under 18 get no personalised ads [official] — [Google: Restricted targeting](https://support.google.com/adspolicy/answer/143465?hl=en)
- May 2025 update clarified an exclusion for content aimed at healthcare professionals in their professional capacity [official] — [Google policy update May 2025](https://support.google.com/adspolicy/answer/16258024)

### Inferences
- For a hospital reading only its own accounts, the connection work is: Google Cloud project with Google Ads API enabled, OAuth client or service account, OAuth brand verification to reach Basic access, read access to the Ads account; and on Meta a Business portfolio, an app, and a system user with ads_read assigned to the ad account. No Meta App Review should be needed for own-account reading, based on the secondary sources.
- Explorer-level 2,880 operations/day is likely enough for daily reporting pulls of one hospital account, but this rests on third-party figures.
- A hospital should assume its Meta dataset will be classified as health: booking/appointment events will probably not be available as optimisation or reporting conversions in Meta, so the in-house tool should measure the booking funnel in first-party analytics and join it to ad spend by UTM/campaign ID, not rely on Meta-reported conversions or ROAS.
- "Cost per conversion" and "ROAS" tiles need a clear definition for a public hospital: ROAS has no revenue basis and should be replaced by cost per appointment request or cost per qualified action, computed from first-party data.
- Remarketing lists and Customer Match are off the table on Google for health content, so audience-list features do not belong in the checklist.

### Gaps
- Exact field lists exposed by each API (Google Ads metrics.* resources; Meta Insights fields such as reach, impressions, clicks, ctr, cpc, spend, actions, cost_per_action_type, purchase_roas) could not be confirmed from official docs because developers.google.com could not be fetched and no Meta Insights field reference surfaced. These need confirmation from the official references.
- Google's exact post-sunset access-level limits come only from third-party blogs; one outlier source contradicts the 15,000/day Basic figure.
- Meta's own Business Help Center wording on the health restrictions, EU-specific handling and the appeal route were not retrieved.
- Rate limits, attribution-window settings and data-retention limits of the Meta Insights API were not researched.
- The Meta tier rename (Limited/Full Access, May 2026) rests on one source.

## 4. How do healthcare organisations measure appointment/booking funnels and call tracking while staying compliant (HIPAA reference; GDPR special-category data)?

### Takeaway
US practice has moved to a default-deny, server-side model: a privacy layer collects events first-party, strips identifiers and health context, and forwards only allow-listed data to ad and analytics tools under a BAA; call tracking adds classification of calls into booked/not booked with reasons. In the EU the equivalent guardrail is prior consent and keeping health-revealing page or booking context away from ad platforms, with regulators holding the website operator responsible.

### Cited Findings
- Freshpaint's Healthcare Privacy Platform is "always off" by default: no data is shared until a marketer adds it to an Allow List; integrations run server-side from BAA-covered infrastructure [vendor] — [Freshpaint launch post](https://www.freshpaint.io/blog/healthcare-privacy-platform)
- Freshpaint offers a tracker audit that scans all pages of a domain to show which trackers run where, and a healthcare consent manager [vendor] — [Freshpaint protect privacy](https://www.freshpaint.io/protect-privacy-compliance); [Freshpaint consent manager](https://www.freshpaint.io/consent-manager)
- Freshpaint markets attribution that connects leads to actual appointments across web and phone, and campaign measurement across Google, Meta, TikTok and DSPs [vendor] — [Freshpaint](https://info.freshpaint.io/meet-freshpaint)
- Liine is built only for healthcare practices and reports marketing attribution, booking rates, reasons not booked and treatments requested, classifying new-patient calls [secondary/directory] — [Capterra Liine](https://www.capterra.com/p/184326/Liine/)
- Invoca is reported as HIPAA compliant with BAAs and SOC 2 Type 2 and ISO 27001 [secondary] — [Improvado guide](https://improvado.io/blog/healthcare-call-tracking-hipaa-compliant-platforms-guide)
- A vendor catalogue review found that only two call-tracking vendors in its set confirm both HIPAA support and a signed BAA, and BAAs are obtained through sales rather than self-service [secondary] — [The Front Desk Review](https://frontdeskreview.com/guides/hipaa-compliant-call-tracking-with-baa/)
- US enforcement context: Advocate Aurora's Meta Pixel exposure of about 3 million patients' data led to a USD 12.25M settlement [secondary] — [Feroot](https://www.feroot.com/blog/pixel-tracking-violations-us-healthcare-100m/)
- EU: Sweden's IMY fined an online pharmacy SEK 8 million (about EUR 700k) over Meta Pixel use and held website operators, not Meta, responsible for their pixel deployments [secondary; amounts conflict between blogs, one headline cites EUR 15M] — [ConsentPixel](https://consentpixel.com/blogs/meta-pixel-gdpr-compliance/)
- EU: the Austrian DPA is reported to have ruled Meta Pixel use in breach of GDPR [secondary] — [ConsentPixel](https://consentpixel.com/blogs/meta-pixel-gdpr-compliance/)
- Commentary argues that visiting a condition-specific clinical page or booking an appointment is special-category health data by inference, and that clear affirmative consent is needed before any tracking tool collects or shares personal data on a health website; the controller must ensure Meta only receives data lawfully through Pixel or CAPI alike [secondary, interpretation] — [Dentli guide](https://dentli.io/digital-marketing/navigating-gdpr-limitations-for-meta-pixel-and-capi-in-healthcare/)

### Inferences
- Checklist items that follow for a Cyprus public hospital: consent-gated analytics; no ad pixels on booking, patient-portal or condition-specific pages; URL and event parameters scrubbed of specialty, condition and identifiers before any export to ad platforms; funnel reported in aggregate (page view of booking entry, form start, form submit, confirmation) from first-party data; minimum cell sizes in reports; a periodic tracker audit of the website as a built-in report.
- Call measurement can be done without recording content: dedicated numbers per channel/campaign and call counts and durations give attribution with far less risk than recording and transcription, which would process health data.
- "Reasons not booked" and "booking rate" (Liine's model) are useful KPI ideas for the hospital's call centre even if sourced from its own telephony system.
- HIPAA and BAAs do not apply in Cyprus; the equivalent artefacts are an Article 28 processor agreement, a DPIA for the tool, and the national regulator's cookie-consent rules.

### Gaps
- No primary regulator sources (IMY decisions, Austrian DSB decision, EDPB guidance on tracking, Cyprus Commissioner for Personal Data Protection guidance) were retrieved; all EU points are from vendor/compliance blogs and need legal confirmation.
- No EU fine against a hospital specifically for tracking on a booking page was found.
- Freshpaint pricing, and whether it has a named Meta CAPI integration, did not surface.
- No "hospital-marketing CRM analytics" product (e.g. healthcare CRM suites) was covered by the results.
- No official Invoca or Liine documentation on appointment attribution was retrieved.

## 5. Typical pricing tiers of these SaaS tools (for build versus buy)

### Takeaway
Dashboard/reporting tools for a single organisation range from free (Looker Studio, GA4) or about USD 20–70 per month at entry level (AgencyAnalytics, Swydo) to about USD 800 per month and above (Whatagraph Max), with data-pipeline tools and healthcare privacy or call-tracking platforms priced higher or on quote. Sources conflict for nearly every vendor, so each number below needs a check on the live pricing page.

### Cited Findings
- Looker Studio: free; Pro reported at USD 9 per user per project per month [secondary; Google's docs point to the marketing page without a number] — [datastudios.org](https://www.datastudios.org/post/looker-vs-data-studio-formerly-looker-studio-pro-pricing-9-per-user); [Google Cloud docs](https://docs.cloud.google.com/looker/docs/studio/about-pro)
- Power BI: Pro USD 14 and Premium Per User USD 24 per user per month billed yearly on Microsoft's US page; older listings still show USD 10 and 20 [official/secondary] — [Microsoft pricing](https://www.microsoft.com/en-us/power-platform/products/power-bi/pricing)
- Power BI Copilot reported to need Fabric F64 or Premium P1+ capacity, not unlocked by Pro or PPU alone (unverified, secondary) — [EPC Group](https://www.epcgroup.net/blog/power-bi-pricing-pro-vs-premium-2026)
- AgencyAnalytics: single "Core" plan at USD 20 per client per month billed annually, about USD 25 monthly, all features included; Enterprise custom from 25 clients; 14-day free trial; legacy tiers may persist for older customers [secondary] — [Swydo on AgencyAnalytics pricing](https://www.swydo.com/blog/agencyanalytics-pricing/); [Coupler.io](https://blog.coupler.io/agencyanalytics-pricing/). Conflict: other reviews still describe USD 179 and USD 349 tiers gating AI Summary, forecasting and anomaly detection — [CyberTrendLab](https://cybertrendlab.com/agencyanalytics-review-client-reporting-pricing-2026)
- Whatagraph: Max from USD 812 per month billed annually with 100+ source credits, unlimited users and reports; Prime custom [secondary, read 16 Nov 2026] — [Coupler.io](https://blog.coupler.io/whatagraph-pricing-overview/amp/). Older EUR tiers (Start EUR 249, Boost EUR 624, "from EUR 699") appear in stale reviews — [Porter Metrics](https://portermetrics.com/en/compare/whatagraph-overview/)
- Databox: older tier figures Professional USD 159, Growth USD 399 (AI summaries, benchmarks), Premium USD 799 (forecasting, OKRs) per month; free plan reported removed in 2026; the vendor page now shows credit-based tiers with 50/150/500/1,000 AI credits [secondary + vendor; inconsistent] — [Porter Metrics](https://portermetrics.com/en/compare/databox-overview/); [Databox pricing](https://databox.com/pricing)
- Swydo: USD 69 per month including 10 data sources, then USD 4.50 per extra source up to 100 [secondary] — [Madgicx](https://madgicx.com/compare/dashthis-vs-swydo)
- DashThis: no public price beyond 200 sources or 50 dashboards [secondary] — [Madgicx](https://madgicx.com/compare/dashthis-vs-swydo)
- Klipfolio: three editions from USD 90 to USD 350 per month, Grow at USD 190; white-label bundle reported as a USD 299 per month add-on [secondary] — [G2](https://www.g2.com/products/klipfolio/pricing); [Swydo blog](https://www.swydo.com/blog/klipfolio-alternatives/)
- Supermetrics: Starter reported at USD 37 or USD 44 per month, Growth USD 199, Pro USD 499 [secondary, conflicting] — [Windsor.ai](https://windsor.ai/supermetrics-pricing-overview/); [Coupler.io](https://blog.coupler.io/supermetrics-vs-funnel-io/)
- Funnel.io: new rate card from 4 Feb 2026; Starter reported at USD 200, 300 or 400 per month and Business at USD 600 or 800 depending on source; free plan removed Dec 2025 [secondary, conflicting] — [Coupler.io](https://blog.coupler.io/funnel-io-pricing/); [Two Minute Reports](https://twominutereports.com/blog/funnel-io-pricing)
- Invoca: no list prices; third-party estimates of USD 5,000–15,000 implementation plus USD 1,000–3,000 per month, unconfirmed by the vendor [secondary] — [Improvado](https://improvado.io/blog/healthcare-call-tracking-hipaa-compliant-platforms-guide)
- Liine: usage-based custom pricing; one directory lists USD 40 per user per month, uncorroborated [secondary] — [Capterra](https://www.capterra.com/p/184326/Liine/)
- GA4 with Gemini insights: free [low-authority source] — [AI Suggests](https://aisuggests.ai/tool/google-analytics-4)

### Inferences
- A realistic "buy" baseline for one hospital organisation is Looker Studio (free) plus a connector tool for Meta data, or a low-tier reporting tool at roughly USD 20–200 per month; the in-house build therefore has to justify itself on compliance control, Greek-language reporting, evidence-linked AI and integration with internal systems, not on licence cost.
- Per-client pricing (AgencyAnalytics) is cheap for a single organisation; per-source pricing (Swydo, Whatagraph, Funnel) scales with the number of connected accounts.
- Healthcare-specific privacy and call-tracking platforms are an order of magnitude more expensive and are built around US HIPAA.

### Gaps
- No EUR list prices were confirmed for any vendor; all current figures are in USD.
- Freshpaint and Narrative BI pricing were not found.
- DashThis entry-tier prices did not surface.
- None of the prices were read from the vendors' own live pricing pages in this session.
