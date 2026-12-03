# Website analytics platform capabilities (GA4, Matomo, Piwik PRO, Adobe, Plausible, Fathom, Freshpaint) — state as of late 2026

Research method note (read first): in this session the hosts `support.google.com` and `developers.google.com` could not be fetched directly (blocked by the session's network settings), so every finding below comes from web-search result summaries of the cited pages, not from a full read of the page. Where the search summary itself flagged a conflict or an unofficial mirror, that is repeated here. Items I know only from prior knowledge and could not confirm in this session are listed under "Gaps", never under "Cited Findings".

## What standard reports, metrics and dimensions does each platform provide out of the box?

### Takeaway
All platforms cover the same core (traffic sources, pages, landing pages, geo, device, events, goals); they differ in depth: GA4 and Adobe add a free-form analysis workspace, Matomo and Piwik PRO add funnels/heatmaps/consent tooling as paid or plan-gated modules, and Plausible/Fathom deliberately offer one fixed dashboard with few reports. Funnels, path analysis and custom reporting are the usual paid or "advanced" tier line.

### Cited Findings

**Google Analytics 4**
- Standard reports are grouped into topics: Acquisition (overview, User acquisition, Traffic acquisition), Engagement (overview, Events, Pages and screens), plus Monetization and Retention, with a Reports snapshot at the top — [Google help, report collections](https://support.google.com/analytics/answer/12924233); [CallRail guide](https://callrail.com/blog/google-analytics-4-reporting-guide)
- User reports cover demographics; Tech has an overview plus Tech details — [DreamHost GA4 reports guide](https://www.dreamhost.com/blog/ga4-reports/)
- Path and funnel-style analysis lives in Explorations, not in the standard reports — [Neil Patel GA reports guide](https://neilpatel.com/blog/google-analytics-reports/)
- Explorations give access to dimensions and metrics not available in standard reports — [MeasureSchool, GA4 exploration reports](https://measureschool.com/ga4-exploration-reports/)
- Path exploration is described as the only native way in the GA4 UI to do clickstream tree analysis — [MB Adv, GA4 reports and explorations reference](https://www.mbadv.agency/google-analytics-4/reports-and-explorations)
- Google publishes a comparison of its reporting surfaces (standard reports vs Explorations vs API vs BigQuery) — [Google help, Reporting surfaces comparison](https://support.google.com/analytics/answer/13644080)

**Matomo (Cloud and On-Premise)**
- Goals are a standard report category; Matomo's feature page counts "Goals/Ecommerce, 30+ reports" — [Matomo features list](https://matomo.org/features/)
- Funnels are a premium feature (Marketplace); funnels can be segmented and the funnel report can be scheduled by email or SMS — [Matomo blog on Funnels](https://matomo.org/blog/2017/01/funnel-piwik-analytics-enriches-piwik-experience-giving-ultimate-insights-debugging-capabilities/); [Matomo premium features](https://matomo.org/docs/premium-features/)
- Heatmaps (heatmaps, scroll maps, click maps) are a premium feature — [Matomo premium features](https://matomo.org/docs/premium-features/)
- Custom Alerts notify by email or text when a key metric rises or falls — [Matomo features list](https://matomo.org/features/)
- Scheduled reports can be sent as PDF or HTML email — [Matomo features list](https://matomo.org/features/)
- Annotations: text notes attached to graphs to mark events — [Matomo features list](https://matomo.org/features/)
- Segmentation by demographics, action sequences, time and custom criteria — [Matomo features list](https://matomo.org/features/)
- Roll-Up Reporting exists as a documented topic/plugin (the search did not describe its behaviour) — [Matomo plugins marketplace](https://plugins.matomo.org)
- Acquisition includes an "AI Assistants" channel tracking visits from ChatGPT, Claude, Gemini, Copilot and Perplexity, plus separate AI-agent detection and AI chatbot tracking — [Matomo features list](https://matomo.org/features/)

**Piwik PRO**
- Suite combines analytics, tag management and a built-in Consent Manager (added 2018) — [Wikipedia, Piwik PRO Analytics Suite](https://www.wikipedia.org/wiki/Piwik_PRO_Analytics_Suite); [Piwik PRO platform page](https://piwik.pro/platform/)
- Vendor lists "Advanced funnel reporting" and "Easy-to-use reports & dashboards", tied to Business / Enterprise plans — [Piwik PRO comparison page](https://piwik.pro/?p=708)
- Real-time reports are offered — [Piwik PRO campaign page](https://campaign.piwik.pro/?p=1375)

**Adobe Analytics / Customer Journey Analytics (CJA)**
- Analysis Workspace is the analysis surface; freeform tables support anomaly detection at daily, hourly, weekly and monthly granularity — [Adobe Experience League, Anomaly detection overview](https://experienceleague.adobe.com/docs/analytics/analyze/analysis-workspace/virtual-analyst/overview.html?lang=en)
- CJA feature set is described on Adobe's product page — [Adobe CJA features](https://business.adobe.com/ie/products/customer-journey-analytics/features.html)

**Plausible**
- One fixed dashboard per site, no custom report builder (competitor's description) — [OpenPanel comparison](https://openpanel.dev/compare/plausible-alternative)
- Funnels are a paid (Business plan) feature and can be set to strict order; the self-hosted Community Edition has no funnels, user journeys or revenue goals — [Plausible changelog](https://plausible.io/changelog); [PostHog comparison](https://posthog.com/compare/best-plausible-alternatives)
- Weekly or monthly email reports, traffic spike/drop notifications and Slack reports — [Plausible docs](https://plausible.io/docs)
- Stats API for programmatic queries on paid tiers; a 600 requests/hour figure appeared only on an unofficial mirror of the pricing page — [Plausible docs](https://plausible.io/docs)
- Retention by plan: Growth 3 years, Business 5 years, Enterprise 5+ years (taken from a mirror of the pricing page; verify on plausible.io) — [mirror of Plausible pricing](https://ingest.plausible.io)

**Fathom**
- Cookieless by default — [Simple Analytics review of Fathom](https://www.simpleanalytics.com/resources/analytics-review/fathom-analytics-review-and-a-better-review)
- CSV exports and an API; "ongoing data retention" on every plan — [Fathom features](https://usefathom.com/features)
- Scheduled email reports; API reported as included on all plans (third-party source) — [Tailkits guide](https://tailkits.com/tools/fathom-analytics/)

**Freshpaint** (not an analytics tool; a data-governance layer in front of analytics/ad tools)
- Project allowlist: any event property not on the allowlist is removed before events go to non-HIPAA destinations; each server-side destination also has its own allowlist — [Freshpaint HIPAA mode docs](https://documentation.freshpaint.io/readme/guides/hipaa-mode)

### Inferences
- A feature checklist for an in-house tool can treat these as "table stakes" because every platform has them: channel/source/medium, pages and landing pages, country/city, device, events, goals/key events, date comparison, email reports, CSV export.
- Features that vendors gate behind paid tiers (funnels, heatmaps, roll-up across sites, custom reports) are the ones to decide on deliberately rather than build by default.
- "AI assistant traffic" as its own acquisition channel (Matomo) is a 2026-era report worth copying: it separates ChatGPT/Gemini/Copilot referrals from ordinary referral traffic.

### Gaps
- The full, authoritative list of GA4 report names (for example Landing page, Demographic details, Audiences, Search Console collection, Realtime) and the seven Exploration techniques (free form, funnel, path, segment overlap, cohort, user lifetime, user explorer) are from my prior knowledge; the search confirmed only the items cited above. Verify at support.google.com/analytics/answer/12924233 and /answer/7579450.
- Matomo core report list beyond what is cited (Visitors: locations, devices, software, times, visit log, real-time map; Behaviour: pages, entry/exit pages, site search, outlinks, downloads, events, transitions; Acquisition: channels, search engines and keywords, websites, social, campaigns) is from prior knowledge; verify at matomo.org/features/.
- Which Matomo premium features are bundled in Matomo Cloud plans versus paid plugins on-premise, and current prices, were not confirmed.
- Piwik PRO's standard report list, custom-report builder limits, annotations, alerts and export formats were not confirmed from documentation; vendor marketing only.
- Adobe Analytics standard dimensions/metrics, scheduled project delivery (PDF/CSV), Report Builder (Excel) and Data Warehouse were not searched and are unverified here.
- Plausible's and Fathom's exact metric lists (visitors, pageviews, bounce rate, visit duration, sources, UTM, countries/regions/cities, devices, goals) are from prior knowledge; verify at plausible.io/docs and usefathom.com/features.
- No source found on Fathom uptime monitoring.
- Roles and permissions models per platform (GA4 Viewer/Analyst/Marketer/Editor/Administrator; Matomo view/write/admin/superuser) were not verified in this session.

## What do the GA4 Data API and Admin API expose, and what are GA4 limits (thresholding, sampling, retention, Cyprus geo granularity)?

### Takeaway
A standard GA4 property gives 200,000 Data API tokens/day and 40,000/hour with 10 concurrent requests, which is ample for a nightly pull by one in-house tool; the real constraints are thresholding of low-count rows (worse with Google signals), 10-million-event sampling in explorations, and 2 or 14 month retention of event-level data (aggregated standard reports are not affected).

### Cited Findings

**Data API quotas (standard vs Analytics 360)**
- Core tokens per property per day: 200,000 (360: 2,000,000); daily quota resets at midnight PST — [Data API limits and quotas](https://developers.google.com/analytics/devguides/reporting/data/v1/quotas)
- Core tokens per property per hour: 40,000 (360: 400,000) — [Data API limits and quotas](https://developers.google.com/analytics/devguides/reporting/data/v1/quotas)
- Concurrent requests per property: 10 (360: 50) — [Data API limits and quotas](https://developers.google.com/analytics/devguides/reporting/data/v1/quotas)
- Tokens per project per property per hour: 14,000 standard / 140,000 for 360 in the Realtime and Funnel tables; the per-property hourly quota is usually four times this. An older Google blog quotes 1,250 for the Core bucket, which conflicts with the current table — [Data API limits and quotas](https://developers.google.com/analytics/devguides/reporting/data/v1/quotas); conflicting older figure in [Google blog, Managing quota (2023)](https://developers.google.com/analytics/blog/2023/data-api-quota-management?hl=en)
- Server errors (HTTP 500/503): 10 per project per property per hour on standard; once exhausted, all requests from that project to the property are blocked — [Data API limits and quotas](https://developers.google.com/analytics/devguides/reporting/data/v1/quotas)
- Most requests cost 10 tokens or fewer; complex requests cost more — [Data API limits and quotas](https://developers.google.com/analytics/devguides/reporting/data/v1/quotas)
- The quotas page lists separate Core, Realtime and Funnel quota categories — [Data API limits and quotas](https://developers.google.com/analytics/devguides/reporting/data/v1/quotas)

**Admin API**
- Exposes access bindings (list, batch get, batch create, batch update), data streams (list/get), custom dimensions (list) and key events — [Admin API RPC reference](https://developers.google.com/analytics/devguides/config/admin/v1/rpc)
- KeyEvent methods were added 2024-05-06; ConversionEvent is deprecated in favour of KeyEvent — [Admin API changelog](https://developers.google.com/analytics/devguides/config/admin/v1/changelog?hl=en)
- Authorisation is by OAuth scope; Get methods accept `analytics.readonly` or `analytics.edit`; editing key events needs `https://www.googleapis.com/auth/analytics.edit` — [Admin API RPC reference](https://developers.google.com/analytics/devguides/config/admin/v1/rpc)

**Thresholding**
- Thresholds exist to stop a report viewer inferring the identity or sensitive information of individual users from demographics, interests or other signals — [Google help, About data thresholds](https://support.google.com/analytics/answer/9383630?hl=en)
- Thresholds are system-defined and cannot be adjusted; configuration choices can only reduce how often they appear — [Google help, About data thresholds](https://support.google.com/analytics/answer/9383630?hl=en)
- Data may be withheld when Google signals is on, the blended or observed reporting identity is used and the user count in the date range is low — [Google help, About data thresholds](https://support.google.com/analytics/answer/9383630?hl=en)
- Thresholds also apply to the Data API; daily rows hold fewer users than aggregated rows and so trigger them more often — [Funnel.io help](https://help.funnel.io/en/articles/16746941-troubleshoot-missing-data-caused-by-thresholding-in-ga4)
- Device-based reporting identity ignores Google signals in standard reports and is the usual workaround; widening the date range can bring thresholded rows back; switching signals off does not restore past data — [Optimize Smart](https://optimizesmart.com/blog/fixing-data-threshold-issue-in-google-analytics-4-ga4/); [Analytics Mania](https://www.analyticsmania.com/?p=20885)
- Conflict: a GOV.UK data-community page says Google removed Google signals from the reporting identity hierarchy in early 2024, while other sources still describe signals as part of blended/observed identity — [GOV.UK GA4 docs](https://docs.data-community.publishing.service.gov.uk/analysis/govuk-ga4/use-ga4/google-signals/); contradicted by [Google help, About data thresholds](https://support.google.com/analytics/answer/9383630?hl=en) as summarised

**Sampling**
- Event-level query quota: 10 million events for standard properties, up to 1 billion for 360; sampling may occur when a report, exploration or request exceeds the quota — [Google help, How data is stored and displayed](https://support.google.com/analytics/answer/13331292?hl=en)
- Unsampled explorations and the "More detailed results" option (1B events) are 360-only — [Google help, Unsampled explorations for 360](https://support.google.com/analytics/answer/10896953?hl=en)
- Adding segments, extra dimensions, long date ranges or several comparisons can push a query into sampling — [Ruler Analytics](https://www.ruleranalytics.com/blog/analytics/google-analytics-data-sampling/); [Usercentrics guide](https://usercentrics.com/guides/marketing-measurement/data-sampling-in-ga4/)

**Data retention**
- Options for user-level and event-level data are 2 months or 14 months on standard properties; the period also covers key event data — [Google help, Data retention](https://support.google.com/analytics/answer/7667196?hl=en)
- The setting affects only explorations and funnel reports; standard aggregated reports (including primary and secondary dimensions, even with comparisons) are not affected — [Google help, Data retention](https://support.google.com/analytics/answer/7667196?hl=en)
- An exploration with a date range longer than the retention period returns no data for the excess period — [Google help, Data retention](https://support.google.com/analytics/answer/7667196?hl=en)
- For properties classed as Large, event-level data older than 2 months becomes inaccessible and is permanently deleted — [Google help, Data retention](https://support.google.com/analytics/answer/7667196?hl=en)

### Inferences
- A nightly pull of, say, 30 reports at about 10 tokens each uses a few hundred tokens against a 200,000/day budget, so quota is not a practical constraint for one hospital site; the 10-concurrent-request limit and the 10 server-errors/hour lockout matter more for the client design (queue requests, back off on 5xx).
- Because the retention setting does not touch aggregated data, an in-house tool that stores daily aggregates pulled from the Data API keeps history indefinitely, which removes the 14-month ceiling for month-on-month and year-on-year comparisons.
- For a Cyprus site with modest traffic, city-level rows and daily granularity are exactly the low-count rows most exposed to thresholding. Keeping Google signals off and using device-based identity is the configuration that minimises missing rows, and it is also the more privacy-conservative one for a hospital.
- The tool should surface a "data may be incomplete" marker per report; the Data API reports thresholding/sampling in response metadata (see Gaps for the unverified field names).

### Gaps
- Could not fetch the Data API schema page, so the dimension and metric names below are from prior knowledge only and must be verified at developers.google.com/analytics/devguides/reporting/data/v1/api-schema: dimensions `date`, `hour`, `dayOfWeek`, `country`, `region`, `city`, `cityId`, `language`, `deviceCategory`, `browser`, `operatingSystem`, `screenResolution`, `newVsReturning`, `sessionDefaultChannelGroup`, `sessionSource`, `sessionMedium`, `sessionSourceMedium`, `sessionCampaignName`, `sessionManualTerm`, `sessionManualAdContent`, `firstUserDefaultChannelGroup`, `pagePath`, `pageTitle`, `landingPage`, `hostName`, `pageReferrer`, `searchTerm`, `eventName`, `linkUrl`, `fileName`, `outbound`; metrics `activeUsers`, `totalUsers`, `newUsers`, `sessions`, `engagedSessions`, `engagementRate`, `bounceRate`, `screenPageViews`, `averageSessionDuration`, `userEngagementDuration`, `sessionsPerUser`, `screenPageViewsPerSession`, `eventCount`, `keyEvents`, `sessionKeyEventRate`.
- Data API methods (`runReport`, `batchRunReports`, `runPivotReport`, `runRealtimeReport`, `runFunnelReport` in v1alpha, `getMetadata`, `checkCompatibility`) and per-request limits (prior knowledge: up to 9 dimensions and 10 metrics per request, 250,000 rows per response page, 5 reports per batch) were not confirmed by the search.
- Service-account authentication: the search confirmed only that access is governed by OAuth scopes. The usual pattern (create a Google Cloud service account, enable the Analytics Data API, add the service account's email as a Viewer on the property, use scope `analytics.readonly`) is from prior knowledge and unverified here.
- Response metadata fields signalling thresholding or sampling (`metadata.subjectToThresholding`, `samplingMetadatas`, `dataLossFromOtherRow`) are from prior knowledge, unverified.
- City/region granularity for Cyprus: no source found on how well GA4 resolves Cypriot cities or districts. From prior knowledge, GA4 has a per-region "granular location and device data" setting that, when switched off, stops city, latitude/longitude and detailed device data being collected; in the EU, IP addresses are not logged and geo is derived at collection time. Verify at support.google.com/analytics/answer/12017362. Accuracy of IP geolocation in a small country (mobile carrier IPs resolving to Nicosia or Limassol regardless of the user's location) should be tested on real data.
- The "(other)" row / cardinality limits, the 24-48 hour data freshness of standard properties and BigQuery export limits (prior knowledge: 1 million events/day on standard) were not searched.
- Whether Google signals is currently part of the reporting identity remains unresolved between sources.

## Which AI / automated insight features exist?

### Takeaway
GA4 has automated and custom insights with email alerts plus, in 2025-2026, a Gemini-based chat assistant (Analytics Advisor); Adobe has statistical anomaly detection, token-metered contribution analysis and a generative AI Assistant; Matomo has no built-in anomaly detection that I could confirm but shipped an MCP server in May 2026 and announced an "Ask Matomo" chat for November 2026. The simpler tools offer only spike/drop notifications.

### Cited Findings

**GA4**
- Custom insights can use either an anomaly-detection condition or a fixed threshold; alerts are delivered by email; with the anomaly option the cutoff cannot be set by the user — [Bounteous, GA4 anomaly detection guide (Sept 2026)](https://www.bounteous.com/insights/2026/09/21/practical-guide-ga4-anomaly-detection/); [FindAnomaly guide](https://www.findanomaly.ai/ga4-anomaly-detection-guide)
- Automated insights appear on the Home screen; the engine scans the property for anomalies, trends and shifts; "Generated insights" summarises the three most significant changes — [Egochi, GA4 AI features](https://www.egochi.com/blog/google-analytics-4-ai-features/); [FindAnomaly, GA4 AI features](https://www.findanomaly.ai/ga4-ai-features-explained-2026)
- Analytics Advisor (Gemini chat inside GA4): launch dates conflict between third-party sources (general availability for English-language properties "late 2025" vs "early 2026"); a separate source reports a Gemini chatbot named "Ask Advisor" launched 18 June 2026, possibly the same product — [Aumlytics](https://aumlytics.com/blog/ga4-analytics-advisor-gemini/); [Nathan Mzumara](https://nathanmzumara.com/insights/google-analytics-ask-advisor-gemini-ga4-natural-language-insights)
- Reported limitations of the advisor: answers may reflect sampled figures without saying so, and complex custom analysis is limited to standard reporting dimensions — [Aumlytics](https://aumlytics.com/blog/ga4-analytics-advisor-gemini/)

**Adobe Analytics / CJA**
- Anomaly Detection is a statistical method comparing a metric with prior data; supports hourly, daily, weekly and monthly granularity and accounts for seasonality and holidays — [Adobe Experience League, Anomaly detection overview](https://experienceleague.adobe.com/docs/analytics/analyze/analysis-workspace/virtual-analyst/overview.html?lang=en)
- Contribution Analysis is a machine-learning process that finds contributors to an anomaly; run from a context menu on a daily-granularity freeform table row; analyses the top 50,000 items per dimension — [Adobe Experience League, Run contribution analysis](https://experienceleague.adobe.com/docs/analytics/analyze/analysis-workspace/virtual-analyst/contribution-analysis/run-contribution-analysis.html?lang=en)
- Contribution Analysis is metered by monthly tokens per login company (one token per analysis); Analytics Select and Foundation customers get only daily-granularity anomaly detection — [Adobe Experience League, tokens](https://experienceleague.adobe.com/docs/analytics/analyze/analysis-workspace/virtual-analyst/contribution-analysis/ca-tokens.html)
- CJA's AI Assistant uses generative AI to answer data questions asked in natural language; CJA also offers AI-assisted storytelling that identifies trends, anomalies and relationships in Workspace projects — [Adobe, CJA AI-driven insights](https://business.adobe.com/products/adobe-analytics/customer-journey-analytics/ai-driven-insights.html)

**Matomo**
- Matomo MCP Server announced 26 May 2026; connects Claude, ChatGPT and OpenAI Codex to Matomo data; available on Cloud and On-Premise — [Matomo blog, MCP now available](https://matomo.org/blog/2026/05/matomo-mcp-ai-now-available/); [Matomo MCP user guide](https://matomo.org/guide/apis/mcp-model-context-protocol/)
- "Ask Matomo": optional natural-language chat for signed-in users, slated for November 2026; has prompt-injection protections and cannot change Matomo data or configuration — [Matomo FAQ, Ask Matomo](https://matomo.org/faq/general/ask-matomo/)
- A third-party review marks Matomo "AI Insights (anomaly detection and summaries)" as "Not yet" (may predate the above) — [analytics-alternatives review](https://analytics-alternatives.com/tools/matomo/)

**Plausible**
- Traffic spike and drop notifications by email — [Plausible docs](https://plausible.io/docs)

### Inferences
- Three distinct patterns exist and can each be a checklist line: (1) threshold alerts the user defines, (2) automatic statistical anomaly flags on time series with seasonality, (3) natural-language question answering over the data. Adobe adds a fourth worth noting: automatic "why did it change" breakdown (contribution analysis).
- Both Matomo (MCP) and Google (Gemini advisor) moved in 2026 towards letting an LLM query the analytics store. An in-house tool can follow the same design: expose aggregated metrics through a narrow, read-only query interface and let the model answer from that. Matomo's stated safeguards (read-only, prompt-injection protection) are a sensible minimum.
- The advisor limitation reported for GA4 (answering from sampled data without flagging it) is a design lesson: AI summaries should carry the same data-quality flags as the reports.

### Gaps
- No official Google page was read for Insights or Analytics Advisor; all GA4 AI findings are from third-party blogs with conflicting dates. Verify at support.google.com/analytics/answer/9443595.
- Limits on custom insights (prior knowledge: 50 per property; evaluation hourly for web, daily, weekly or monthly) are unverified.
- GA4 predictive metrics (purchase/churn probability) and predictive audiences exist per prior knowledge but are ecommerce-oriented and were not verified.
- Whether "Ask Matomo" actually launched in November 2026 could not be confirmed.
- Adobe's "Data Insights Agent" versus "AI Assistant": no documentation found distinguishing them.
- Piwik PRO, Fathom: no AI or anomaly features found; absence not confirmed either.

## What privacy and healthcare-specific safeguards do these tools offer, and what have EU regulators said about GA and health websites?

### Takeaway
EU regulators have not banned Google Analytics, and EU-US transfers currently rest on the Data Privacy Framework (upheld by the EU General Court in September 2025, appeal pending); the sharper enforcement risk for health sites is advertising pixels leaking health-related browsing to Meta (Sweden: SEK 37m and 8m fines in 2024; Norway: June 2025 sweep including a health information site). Analytics still needs prior consent in Cyprus under the Commissioner's position, unless a strictly configured, consent-exempt setup is accepted.

### Cited Findings

**Regulators — Google Analytics generally**
- DPAs in Austria, France, Italy and Sweden (sources also list Denmark and Norway) found specific Google Analytics setups unlawful in 2022-2023 because of EU-US transfers; Sweden's IMY fined a site in 2023. The rulings targeted specific implementations, mostly Universal Analytics, not the tool as such — [Consently, what the rulings say](https://consently.net/blog/is-google-analytics-legal); [Plausible blog summary](https://plausible.io/blog/google-analytics-illegal)
- The Commission adopted the EU-US Data Privacy Framework on 10 July 2023; the EU General Court upheld it in September 2025; an appeal is pending. Google relies on the DPF for analytics transfers, with SCCs as fallback — [Clickport, Schrems III analysis](https://clickport.io/blog/schrems-iii-google-analytics); [CookieConfirm guide](https://cookieconfirm.com/guides/google-analytics-gdpr/)
- The DPF addresses only the transfer question; the ePrivacy consent requirement for analytics cookies still applies — [ConsentPixel](https://consentpixel.com/blogs/google-analytics-gdpr-compliance/)

**Regulators — health-related sites and pixels**
- Sweden: IMY fined Apoteket AB SEK 37 million and Apohem AB SEK 8 million for transferring sensitive personal data to Meta through the Meta Pixel; the transfer started after the companies enabled a new pixel sub-feature — [IMY press release](https://www.imy.se/en/news/administrative-fines-against-apoteket-and-apohem-for-transferring-personal-data-to-meta/)
- Apohem decision IMY-2022-3272, dated 29 August 2024, found a breach of Article 32(1) GDPR (security measures); Apohem disabled the pixel only after an external notification on 26 April 2022 — [GDPR server-tracking case note](https://gdpr-server-tracking.eu/cases/imy-2024-08-30)
- Norway: on 30 June 2025 Datatilsynet announced the outcome of an inspection of six websites using tracking pixels; all six shared personal data with third parties without a legal basis (Articles 6, 12, 13 GDPR); one NOK 250,000 fine, reprimands for the rest; health site nhi.no was among those named; the authority warned future penalties would be much stricter — [Cookie Information summary](https://cookieinformation.com/blog/norway-tracking-pixel-violation-sanctions/); [DataGuidance](https://www.dataguidance.com/news/norway-datatilsynet-fines-company-nok-250000-part)
- Sources disagree on who received the Norwegian fine (Kristiansand Municipality for the Alarmphone site vs 116111.no) — [DataGuidance](https://www.dataguidance.com/news/norway-datatilsynet-fines-company-nok-250000-part); contradicted by [Aphaia](https://aphaia.co.uk/the-norwegian-data-protection-authority-issues-fine-and-reprimands-over-unlawful-tracking-pixel-use-on-six-websites/)
- In the Norwegian health-portal case the authority held that the visit to the website may on its own be enough to constitute special-category data (reported by a Swiss blog) — [aiara.ch](https://www.aiara.ch/en/blog/spital-website-datenschutz-tracking)
- The same blog claims there is, to date, no supervisory decision anywhere in Europe against a hospital specifically for Google Analytics or a Meta pixel, and that the Belgian authority dismissed a comparable complaint in 2022 because the link to the page visited had not been technically demonstrated — [aiara.ch](https://www.aiara.ch/en/blog/spital-website-datenschutz-tracking)

**Cyprus**
- The Cyprus Commissioner completed a cookie audit of 30 news and public-information websites; some did not disclose cookie purposes and others did not obtain express consent — [IAPP](https://iapp.org/news/a/cyprus-privacy-commissioner-completes-cookie-audit-of-30-websites)
- Secondary sources say the Commissioner's updated cookie guidance treats analytics cookies as not strictly necessary, requiring prior consent, with accept and reject equally easy and withdrawal accessible — [VLO law firm, Cyprus Q4 2025 update](https://vlolawfirm.com/legal-updates/cyprus-2025-q4-data-protection?amp=true); [Zeno Legal](https://www.zenolegal.com/resources/cyprus-cookie-consent)

**Platform safeguards**
- GA4 consent mode v2 added the `ad_user_data` and `ad_personalization` signals in March 2024 — [CookieScript, basic vs advanced](https://cookie-script.com/blog/basic-advanced-google-consent-mode-v2)
- Advanced consent mode sends cookieless pings when users decline, enabling GA4 behavioural modelling; basic mode blocks GA4 behavioural modelling for decliners — [Google help, Behavioral modeling for consent mode](https://support.google.com/analytics/answer/11161109?hl=en); [CookieYes](https://www.cookieyes.com/documentation/basic-vs-advanced-consent-mode/)
- Modelling eligibility thresholds are reported inconsistently by vendors (at least 1,000 daily users/events with consent denied for 7 days, and 1,000 daily users with consent granted for 7 of the previous 28 days) — [consentmanager help](https://help.consentmanager.net/books/cmp/page/working-with-google-consent-mode-google-analytics-%28ga4%29)
- Matomo has a Compliance page (Administration > Privacy > Compliance) that assesses a Cloud or On-Premise configuration against the CNIL consent-exemption criteria and can enforce supported settings in one step (April 2026) — [Matomo FAQ, CNIL exemption](https://matomo.org/faq/how-do-i-configure-matomo-without-tracking-consent-for-french-visitors-cnil-exemption/); [Matomo blog, 1-click CNIL feature](https://matomo.org/blog/2026/04/gpdr-cnil-compliance-single-click-feature-new/)
- Matomo states the CNIL exemption is strict (if any condition is unmet, consent is required), that the self-assessment covers only Matomo's configuration, and that outside clear regulator guidance JavaScript tracking should be treated as requiring consent — [Matomo FAQ, using Matomo without consent](https://matomo.org/faq/how-do-i-use-matomo-analytics-without-consent-or-cookie-banner/)
- CNIL publishes its own Matomo exemption configuration guide covering both self-hosted and cloud — [CNIL guide (2023)](https://www.cnil.fr/sites/cnil/files/2023-06/matomo_analytics_exemption_guide_de_configuration.pdf)
- Piwik PRO: built-in consent manager; hosting options include EU-owned servers (Elastx, Orange) plus Azure/AWS regions; vendor claims anonymous data collection before consent; BAAs available; ISO 27001 and SOC 2 Type II — [Piwik PRO privacy page](https://piwik.pro/privacy); [Wikipedia](https://www.wikipedia.org/wiki/Piwik_PRO_Analytics_Suite); [Software Advice profile](https://www.softwareadvice.com/marketing/piwik-pro-profile/)
- Plausible: made and hosted in the EU on European-owned infrastructure — [Plausible docs](https://plausible.io/docs)
- Fathom: EU Isolation is on by default on every plan; EU visitors' personal data stays in the EU while anonymised analytics are stored on US infrastructure; "Extreme EU Isolation" routes all requests through Europe — [Fathom EU isolation](https://usefathom.com/features/eu-isolation); [Fathom data isolation](https://usefathom.com/features/data-isolation)
- Freshpaint: HIPAA mode requires server-side destinations; data is collected under a BAA and forwarded from Freshpaint's servers; user identifiers are hashed server-side with a secret; RBAC gives legal staff final approval over newly shared data — [Freshpaint HIPAA mode docs](https://documentation.freshpaint.io/readme/guides/hipaa-mode); [Freshpaint Safe by Default](https://freshpaint.io/product/safe-by-default); [Freshpaint blog](https://freshpaint.io/blog/healthcare-privacy-platform)

### Inferences
- For a public hospital, the main lesson from Sweden and Norway is about URL and event content, not the analytics vendor: page paths such as a clinic or condition page are health-revealing when tied to an identifier. The safeguards to copy are Freshpaint's allowlist model (send nothing to third parties unless explicitly approved) and no advertising pixels on clinical content.
- An in-house tool that only reads aggregated GA4 data adds little new privacy risk itself; the risk sits in what the site's tags collect. The checklist should therefore include a tag/consent audit view (which tags fire before consent, which page groups are health-sensitive).
- Freshpaint is built for US HIPAA; its concepts transfer to GDPR Article 9, but its legal instruments (BAA) do not, and it is not evidence of GDPR compliance.
- EU-hosted first-party analytics (Matomo On-Premise, Piwik PRO EU hosting, Plausible) remove the transfer question entirely, which matters if the DPF appeal succeeds.

### Gaps
- I did not read primary regulator texts (DSB, CNIL, Garante, IMY, Datatilsynet decisions); the regulatory findings come from the IMY press release summary plus secondary blogs, several of them vendors with an interest. Dates for the IMY decision vary between sources (29/30 August 2024 vs 3 July).
- The Cyprus Commissioner's own cookie guidance was not located; the consent position is from law-firm and vendor summaries. I found no Cyprus-specific statement on Google Analytics, on consent-exempt audience measurement, or on hospital websites.
- No EDPB or national DPA guidance specifically on analytics for hospital/health websites was found.
- A blog reported a June 2026 US Supreme Court ruling and a noyb demand to withdraw the DPF; no corroboration found, treat as unverified — [Clickport](https://clickport.io/blog/schrems-iii-google-analytics).
- An Austrian ruling that the Meta Pixel violates GDPR was mentioned without date or case details — unverified.
- GA4 specifics from prior knowledge, unverified here: IP addresses are not logged or stored by GA4; EU traffic is collected on EU servers; per-region toggles for granular location/device data and Google signals; Google policy forbids sending PII and restricts sensitive-category use. Verify at support.google.com/analytics/answer/12017362.
- Matomo IP anonymisation (masking 1-3 bytes), cookieless mode, configurable raw-data deletion and Matomo Cloud hosting location (prior knowledge: Frankfurt) were not confirmed by the search.

## Which features are commonly cited as the ones users actually rely on vs. rarely used?

### Takeaway
No measured usage survey was found; practitioner sources consistently say users rely on a handful of standard reports (traffic and user acquisition, pages, landing pages, events) and under-use explorations, funnels, path analysis and custom dimensions. Treat this as informed opinion, not data.

### Cited Findings
- Reports marketers use most: Traffic acquisition, User acquisition, Pages and screens, Landing page, Events and Monetization — [OWOX, GA4 reports every marketer should know](https://www.owox.com/blog/articles/ga4-reports-every-marketer-should-know)
- Funnel exploration is called one of the most under-used custom reporting features; path exploration is called powerful but under-used — [Growth Rocket](https://www.growth-rocket.com/blog/ga4-custom-reporting-for-marketers-who-hate-default-dashboards/); [Analytics to Action](https://analyticstoaction.com/5-ways-to-transform-data-insights-into-strategy/)
- Custom dimensions are described as essential for business-specific context yet rarely set up correctly — [Nico Digital](https://www.nicodigital.com/analytics/google-analytics-insights-you-are-missing/)
- Explorations are constrained by sampling of large queries, 14-month maximum event-level retention on standard properties, and joins to outside data only through imports — [MB Adv reference](https://www.mbadv.agency/google-analytics-4/reports-and-explorations)
- Matomo itself recommends keeping custom alerts to a handful of key use cases — [Matomo features list](https://matomo.org/features/)
- Plausible's product position is a single fixed dashboard with no report builder, i.e. the vendor bets most users need only the core numbers — [OpenPanel comparison](https://openpanel.dev/compare/plausible-alternative)

### Inferences
- A sensible build order for the in-house tool: (1) the five or six reports everyone uses, with period comparison; (2) scheduled email/PDF summary and a small number of alerts; (3) funnels for the few real patient-facing journeys (for example appointment or contact flows); (4) free-form exploration last, if at all.
- The existence and commercial success of Plausible and Fathom is itself evidence that a small fixed set of reports satisfies many organisations; the complexity of GA4 is the most common complaint in the practitioner sources found.
- Under-use of funnels and path analysis seems driven by setup effort and interface complexity rather than lack of value, so pre-configured funnels for known journeys are likelier to be used than a generic builder.

### Gaps
- No quantitative survey (Google, analyst firm, G2/Capterra aggregate) of feature usage was found. All "most used / rarely used" statements are agency or vendor blog opinion.
- G2 and Capterra review summaries for each platform were not read in this session, so user-reported pros and cons per platform are missing.
- No evidence specific to hospital or public-sector web teams on which reports they rely on.
