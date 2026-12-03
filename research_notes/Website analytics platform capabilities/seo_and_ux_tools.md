# SEO, search-intelligence and UX / site-quality tools: capability inventory (as of December 2026)

Method note for the report writer. Direct page fetches were blocked in this session (developers.google.com, developer.chrome.com and help.siteimprove.com did not resolve), so every finding below rests on web-search result summaries, not on a full read of the page. Where the summary named an official page, that page is cited; where the claim came from third-party guides, it is marked "third-party". Items marked UNVERIFIED must be checked against the vendor page before they go in a requirements document. Exact numeric quotas in particular conflict between sources.

## 1. What does each tool report out of the box and how is it scored?

### Takeaway
The commercial suites all reduce to a small set of composite scores (Siteimprove DCI = equal thirds of QA, SEO and Accessibility; Semrush Site Health = errors and warnings weighted; Ahrefs Health Score = share of crawled internal URLs without errors; Lighthouse Performance = weighted mix of five lab metrics), and each of these formulas is simple enough to reproduce in-house. Behaviour tools (Clarity, Hotjar) report frustration signals (rage clicks, dead clicks, excessive scrolling, quick backs) on top of heatmaps and recordings.

### Cited Findings

**Google Search Console (UI)**
- The Performance report metrics are clicks, impressions, CTR and average position; the API returns the same four metrics and the web UI holds 16 months of history — [Google API reference, via search summary](https://developers.google.com/webmaster-tools/v1/searchanalytics/query); [third-party guide](https://heyseo.app/blog/google-search-console-api-guide)
- Search Console now has a "Generative AI performance report" covering AI Overviews and AI Mode, with clicks and impressions; Google's help page says it was rolled out to all properties worldwide as of 31 August 2026 — [Search Console Help](https://support.google.com/webmasters/answer/16984139?hl=en)
- Third-party guides say the generative-AI report does not expose the underlying queries, does not give separate click totals for AI Overviews versus AI Mode, and is UI-only (not available through the API or BigQuery export). These claims conflict in part with the help page and are unverified — [cogny.com](https://cogny.com/blog/google-search-console-generative-ai-performance-report); [pragma-code.de](https://www.pragma-code.de/en/blog-search-console-generative-ai-performance); contradicted in part by [Search Console Help](https://support.google.com/webmasters/answer/16984139?hl=en)
- Hourly data: the UI shows only the last 24 hours by hour, while the API gives up to 10 days — [Google Search Central blog, April 2025](https://developers.google.com/search/blog/2025/04/san-hourly-data)

**Siteimprove**
- The DCI (Digital Certainty Index) score is calculated from three equally weighted modules: Quality Assurance, SEO and Accessibility (one third each). Worked example from the help centre: 86, 74 and 69 give 76.3 — [Siteimprove help](https://help.siteimprove.com/support/solutions/articles/80000448555-what-is-the-digital-certainty-index-dci-)
- Without the Accessibility module the maximum reachable DCI is about 66.6% — [Siteimprove help](https://help.siteimprove.com/support/solutions/articles/80000448223-how-is-the-dci-score-calculated-when-seo-or-accessibility-modules-are-not-enabled-)
- DCI points per issue depend on site-wide impact (number of occurrences across the site, ratio of inaccessible elements to total elements); WCAG Level A and AA issues are weighted more heavily than other levels. The score draws on more than 200 checkpoints and Siteimprove says it regularly adjusts the scoring model — [Siteimprove DCI page](https://siteimprove.com/dci); [Penn State Siteimprove guide](https://web-digital.psu.edu/siteimprove/support/digital-certainty-index-dashboard)
- The Siteimprove SEO sub-score is split into Technical, Content, User Experience and Mobile categories, each weighted by SEO impact (numeric weights not published in the results) — [Siteimprove help](https://help.siteimprove.com/support/solutions/articles/80000448374-what-is-the-seo-score-)
- Siteimprove Readability offers seven readability tests; its documentation says the Automated Readability Index works well with English and Western European languages — [Siteimprove help](https://help.siteimprove.com/support/solutions/articles/80000448325-readability-tests)

**Silktide and Monsido / Acquia Optimize**
- Silktide covers content quality: spelling, links and readability — [Silktide](https://silktide.com/content/)
- Silktide's newer FAQ says readability is scored in 29 languages and Greek is in the list, using the formula for the language of the page; an older help article says reading age is only supported for English. The conflict is unresolved — [Silktide docs FAQ](https://docs.silktide.com/faqs/which-languages-does-silktide-support); contradicted by [Silktide readability check article](https://help.silktide.com/en/articles/8013451-readability-check)
- Monsido was retired as a brand and rebranded Acquia Optimize in October 2024 — [Silktide blog (competitor source)](https://silktide.com/blog/what-happened-to-monsido/)
- Monsido crawls for content-quality issues including readability scores; some pages get no readability score — [Monsido help](https://help.monsido.com/en/articles/8413074-why-is-there-no-readability-score-on-some-of-my-pages)

**Semrush**
- Site Health (Site Audit) is based on the number of errors and warnings found across crawled pages, with errors weighted more heavily than warnings; notices count far less. The score does not depend on the number of pages crawled — [Semrush KB](https://www.semrush.com/kb/114-total-score)
- Semrush publishes no official "good score" band; the 80% or 90% thresholds and a claimed "errors weigh five times warnings" ratio are third-party statements, not confirmed — [Semrush KB](https://www.semrush.com/kb/114-total-score); [third-party](https://seofix.ai/blog/semrush-site-audit-errors)
- Semrush AI Visibility Toolkit: about $99/month for 25 tracked prompts and one domain; features include an AI Visibility Score, competitor and prompt research, Brand Performance reports with sentiment and share of voice; engines reported as ChatGPT, Google AI Mode, Gemini, with Perplexity in Brand Performance only (sources differ on the engine list). Third-party figures — [brandvector.io](https://www.brandvector.io/ai-visibility-tools/compare/semrush-ai-toolkit-vs-ahrefs-brand-radar); [cite42.dev](https://www.cite42.dev/blog/semrush-ai-visibility-toolkit)

**Ahrefs**
- Site Audit Health Score is the proportion of crawled internal URLs that have no errors; only errors (not warnings or notices) lower it. Bands: Weak 0-30, Fair 31-70, Good 71-90, Excellent 91-100 — [Ahrefs help](https://help.ahrefs.com/en/articles/1424673-what-is-health-score-and-how-is-it-calculated-in-ahrefs-site-audit)
- Site Audit runs 140+ checks (third-party count) and is free for a verified own site through Ahrefs Webmaster Tools, reported at 5,000 crawl credits per month per project (third-party figure, confirm) — [allable.ai](https://www.allable.ai/blog/ahrefs-site-audit/); [webharu.com](https://www.webharu.com/en/posts/ai-site-ahrefs-audit)
- Ahrefs Brand Radar (AI visibility): tracks AI Overviews, Google AI Mode, Gemini, ChatGPT, Perplexity, Copilot and (in custom prompts) Claude; reports AI responses and cited pages; custom prompt tracking daily, weekly or monthly; reported pricing from $199 per AI platform or $699 for all platforms. Third-party figures; prompt-database size is quoted inconsistently (405M+ versus 512M+) — [sightivo.com](https://sightivo.com/blog/ahrefs-brand-radar-vs-semrush-ai-visibility-toolkit); [bloggerjet.com](https://bloggerjet.com/semrush-ai-toolkit-vs-ahrefs-brand-radar/)

**Lighthouse / PageSpeed Insights**
- Lighthouse Performance score (versions 10 to 13) is a weighted average of five lab metrics: Total Blocking Time 30%, Largest Contentful Paint 25%, Cumulative Layout Shift 25%, First Contentful Paint 10%, Speed Index 10%. Each metric is mapped to 0-100 on a log-normal curve defined by the values that score 90 and 50. Third-party sources, consistent with each other — [lighthouse-aimetrics.com](https://www.lighthouse-aimetrics.com/lighthouse-metrics); [apogeewatcher.com](https://apogeewatcher.com/blog/how-lighthouse-performance-scores-recorded-calculated)

**Microsoft Clarity**
- Dead clicks: a click that gets no response within a reasonable time. Rage clicks: several rapid clicks in the same small area. Excessive scrolling: sessions with more up-and-down scrolling than expected for the page. Quick backs: the visitor leaves a page and returns to the previous one quickly, judged by dwell time (threshold not published in results) — [meganvwalker.com](https://meganvwalker.com/overview-of-microsoft-clarity-dashboard/); [keepersdigital.com](https://keepersdigital.com/en-us/resources/paid-search/clarity-rage-clicks-dead-clicks/)
- Clarity masks sensitive text in replays by default — [bitrupt.co](https://bitrupt.co/blog/microsoft-clarity)

**Hotjar (now sold through Contentsquare)**
- Core features are heatmaps, session recordings and surveys; Hotjar's pricing now runs through Contentsquare with Free (€0), Growth (from about €39/month billed yearly), and Pro and Enterprise on quote. Session limits for the free plan are reported inconsistently (35 daily sessions in the legacy plan versus a Contentsquare free tier quoted at up to 200,000 sessions a month with replays on a 5% sample). Third-party figures — [formbricks.com](https://formbricks.com/blog/hotjar-pricing); [userpilot.com](https://userpilot.com/blog/hotjar-pricing/)
- Rage-click and u-turn analysis were reported as part of the older Business tier; whether current plans keep them is unconfirmed — [fullsession.io](https://www.fullsession.io/blog/hotjar-review)

**Accessibility engines**
- axe-core's own README says it finds on average 57% of WCAG issues automatically and returns uncertain items as "incomplete" for manual review; Deque marketing elsewhere claims 80%, and some third parties say 30-40% — [axe-core GitHub](https://github.com/dequelabs/axe-core); [GitHub issue #4415](https://github.com/dequelabs/axe-core/issues/4415)
- axe-core rules cover WCAG 2.0, 2.1 and 2.2 at levels A, AA and AAA; of the new WCAG 2.2 criteria, only target size (2.5.8) is described as reliably automatable — [axe-core GitHub](https://github.com/dequelabs/axe-core); [crosscheck.cloud](https://crosscheck.cloud/blogs/axe-vs-wave-vs-pa11y-accessibility-testing/)

### Inferences
- A feature checklist for the in-house tool can mirror the commercial structure: one technical-SEO health score (error-free URL share, as in Ahrefs, is the easiest to explain to non-specialists), one accessibility score, one content-quality score, and a Lighthouse performance score, optionally rolled into a DCI-style equal-weight index.
- Since automated accessibility checks catch roughly half of WCAG issues at best, any in-house accessibility score must be labelled as automated coverage only, not as proof of conformance.
- The Search Console generative-AI report appears to be the only first-party source of AI Overviews / AI Mode visibility, and if it is UI-only the in-house tool cannot pull it automatically.

### Gaps
- Moz (Domain Authority, Keyword Explorer, Site Crawl): no search result covered Moz in this session. No finding is reported.
- WAVE (WebAIM) features and API pricing: not found.
- Acquia Optimize current feature list and scoring: not found beyond the rebrand.
- Siteimprove internal weights inside QA and SEO: not published in the results.
- Lighthouse Accessibility, Best Practices and SEO category scoring, and the status of the PWA category: not covered by the results.
- Hotjar current tier-by-tier feature list and EU data residency: not confirmed.
- Semrush and Ahrefs backlink, keyword-gap and competitor-visibility report details: not covered beyond the AI toolkits and site audit.
- Search Console mobile usability reporting status, Core Web Vitals report and URL Inspection features: not covered.

## 2. What do the free APIs expose and with what limits?

### Takeaway
Search Console API, PageSpeed Insights API and CrUX API are all free and need only a Google Cloud project (OAuth or service account for Search Console, an API key for the other two). Search Console is capped at 25,000 rows per request and returns top rows only; the exact request quotas are quoted inconsistently and must be read from Google's limits page.

### Cited Findings

**Search Console API (searchAnalytics.query)**
- rowLimit ranges from 1 to 25,000 per request with a default of 1,000; startRow is used for paging — [Google API reference, via search summary](https://developers.google.com/webmaster-tools/v1/searchanalytics/query); [windsor.ai](https://windsor.ai/guide-to-google-search-console-api/)
- Google's reference states the API "does not guarantee to return all data rows but rather top ones" — [Google API reference](https://developers.google.com/webmaster-tools/v1/searchanalytics/query)
- One guide says the method exposes at most 50,000 rows per day per search type, sorted by clicks, and that paging cannot recover rows beyond that. Third-party; Google's "all your data" how-to is the page to confirm — [similar.ai](https://similar.ai/guides/google-search-console-api/); to verify at [Google how-to](https://developers.google.com/webmaster-tools/v1/how-tos/all-your-data)
- History is 16 months, matching the web UI; data typically runs two to three days behind (third-party) — [heyseo.app](https://heyseo.app/blog/google-search-console-api-guide); [trafficmonitor.app](https://trafficmonitor.app/blog/google-search-console-api)
- Hourly data: since 9 April 2025 the API accepts an HOUR dimension with dataState HOURLY_ALL, for a window of up to 10 days; hourly figures may be partial — [Google Search Central blog](https://developers.google.com/search/blog/2025/04/san-hourly-data)
- Quotas are quoted inconsistently: some guides give 1,200 queries per minute per site and per user, and 40,000 per minute and 30 million per day per project; an older guide gives 1,200 per 100 seconds and 30,000 per day per project. Short-term (10-minute) and long-term (1-day) load quotas also apply — [searchconsole.ai](https://searchconsole.ai/knowledge-base/api-quota-reference); [crawlraven.com](https://crawlraven.com/blog/google-search-console-api); authoritative page (not readable in this session): [Google limits](https://developers.google.com/webmaster-tools/limits)

**PageSpeed Insights API (v5)**
- Free with an API key; default quota reported as 25,000 requests per day. The per-minute limit is quoted inconsistently (400 per 100 seconds versus 240 per minute). Keyless use shares an anonymous quota that is often exhausted — [unlighthouse.dev](https://unlighthouse.dev/learn-lighthouse/pagespeed-insights-api); [pulldata.io](https://www.pulldata.io/blog/pagespeed-insights-api-pricing); [busyless.space](https://busyless.space/seo-apis/pagespeed-insights)
- Google plans to stop including CrUX field data in the PageSpeed Insights API and recommends the CrUX API or CrUX History API instead; no date given in the result. Third-party report, UNVERIFIED — [pulldata.io](https://www.pulldata.io/blog/pagespeed-insights-api-pricing)

**CrUX API and CrUX History API**
- The CrUX API's only quota is on queries per minute, reported as 150 (source about two years old, not reconfirmed) — [Search Engine Journal](https://www.searchenginejournal.com/extracting-cwv-crux-seo/430020/)
- The CrUX History API returns up to 40 weekly collection periods — [Search Engine Journal](https://www.searchenginejournal.com/extracting-cwv-crux-seo/430020/)

### Inferences
- All three Google APIs run without a paid licence, so queries, impressions, clicks, CTR, position, gaining/losing pages (by comparing two date ranges), lab performance and field Core Web Vitals can all be built at zero licence cost.
- Because Search Console keeps only 16 months and returns top rows only, the in-house tool should pull daily and store its own history from day one; data lost before the first pull cannot be recovered.
- If field data is removed from the PageSpeed Insights API, the tool should read field Core Web Vitals from the CrUX API directly and use PageSpeed Insights (or a local Lighthouse) for lab data only.
- A Cyprus hospital site may fall below CrUX traffic thresholds for many individual URLs, in which case only origin-level field data will exist; the tool needs a fallback to lab data per page.

### Gaps
- Full list of searchAnalytics.query dimensions, search types, filter operators and aggregationType values could not be read from the official page (host blocked). From model knowledge, UNVERIFIED: dimensions are date, query, page, country, device, searchAppearance (plus hour); types are web, image, video, news, discover, googleNews.
- Anonymised queries: no source in the results explained the privacy threshold or the share of clicks hidden. From model knowledge, UNVERIFIED: rare queries are omitted from query-level rows, so totals grouped by query are lower than property totals. Confirm on Google's Performance report help page.
- Exact Search Console quota numbers: sources conflict; read the official limits page.
- CrUX metric list (LCP, INP, CLS, FCP, TTFB), 28-day rolling window, and eligibility thresholds: not confirmed in this session.
- URL Inspection API and Sitemaps API limits: not covered.

## 3. Which keyword-demand and competitor-visibility data need a paid source, and is Cyprus / Greek covered?

### Takeaway
Keyword search volume, keyword gap and competitor visibility are not available from any free Google API for sites you do not own, so they need Semrush, Ahrefs, DataForSEO or the Google Ads API. No vendor documentation confirming a Cyprus database or Greek-language quality was found, and practitioners report that the big databases under-report small markets such as Cyprus.

### Cited Findings
- Semrush is described as having 142 or 143 geographic databases and roughly 28 to 29 billion keywords (two reviews give different totals); whether Cyprus is a separate database is not stated — [selecthub.com](https://www.selecthub.com/seo-software/semrush-vs-dataforseo/); [jacks-seo.com](https://jacks-seo.com/blog/keyword-research-api)
- Ahrefs keyword data blends Google Keyword Planner, Google Trends, Search Console and other sources; its coverage of Cyprus or Greek is not addressed — [nextgrowth.ai](https://nextgrowth.ai/dataforseo-vs-ahrefs-vs-semrush/)
- DataForSEO takes location and language as API parameters; one guide lists 7B+ keywords across 195 locations and 70+ languages, another reports about 4.8B keywords and thinner coverage for non-Latin scripts (not confirmed for Greek) — [nextgrowth.ai](https://nextgrowth.ai/dataforseo-api-guide/); [evenreviews.com](https://evenreviews.com/dataforseo-vs-semrush-ahrefs/)
- DataForSEO sells a Keyword Planner API that returns Google Ads search volume data — [DataForSEO](https://dataforseo.com/keyword-planner-api)
- A Cyprus SEO blog argues that Ahrefs and Semrush under-report volumes for small regions and often show zero volume for Cypriot terms; single source, no data — [muflon.com](https://www.muflon.com/blog/the-cyprus-seo-playbook-how-local-businesses-can-outrank-global-competitors)
- Google Ads Keyword Planner: the UI shows volume ranges to low-spend accounts; the Google Ads API needs a developer token with Google approval plus an Ads account and OAuth. Sources disagree on whether the API returns exact or bucketed averages — [keywordseverywhere.com](https://keywordseverywhere.com/google-keyword-planner-volume.html); [lysible.com](https://www.lysible.com/en/blog/google-ads-keyword-planner)
- AI-search visibility tracking is a paid add-on in both suites (Semrush AI Visibility Toolkit about $99/month; Ahrefs Brand Radar from $199 per platform); third-party figures — [brandvector.io](https://www.brandvector.io/ai-visibility-tools/compare/semrush-ai-toolkit-vs-ahrefs-brand-radar)

### Inferences
- For a Cyprus hospital organisation, the most reliable demand signal is the site's own Search Console impressions (real Cypriot queries in Greek and English), with a paid volume source used only to find terms the site does not yet rank for.
- A pay-per-request source (DataForSEO, backed by Google Ads data with location set to Cyprus and language Greek) is likely a better fit than a Semrush or Ahrefs subscription for occasional keyword-demand lookups, but coverage should be tested on a sample of Greek health terms before committing.
- ChatGPT and other AI-assistant referrals can be measured for free in the site's own analytics by referrer; only "share of AI answers" tracking needs a paid tool.

### Gaps
- No official vendor page confirming Cyprus as a location or Greek as a language was read for Semrush, Ahrefs, DataForSEO or Google Ads. Check each provider's location and language list.
- Semrush and Ahrefs API pricing and plan requirements: not found.
- Competitor visibility for Cypriot health sites (data quality at small volumes): no evidence found.
- Moz keyword data coverage: not found.

## 4. Which open-source tools can run on a Linux server for in-house audits?

### Takeaway
Page speed (Lighthouse CLI, Unlighthouse, Lighthouse CI), accessibility (axe-core, Pa11y) and broken links (lychee, linkchecker) can all run on a Linux server with headless Chrome and no licence fee. The main operational needs are Node.js, a Chrome or Chromium binary and sandbox configuration.

### Cited Findings
- Unlighthouse scans a whole site with Lighthouse from the CLI (`npx unlighthouse --site example.com`), uses system Chrome or downloads Chromium, requires Node.js 22.18+, and in Docker needs the Chrome sandbox disabled through a config file — [Unlighthouse installation](https://unlighthouse.dev/guide/getting-started/installation); [Unlighthouse Docker guide](https://unlighthouse.dev/guide/guides/docker)
- Unlighthouse has a CI mode (unlighthouse-ci) with score budgets; its docs say Lighthouse CI is the better fit for assertions and budgets while Unlighthouse gives a site-wide report UI — [Unlighthouse CLI](https://unlighthouse.dev/integrations/cli)
- Lighthouse itself runs from the command line — [Unlighthouse Lighthouse CLI guide](https://unlighthouse.dev/learn-lighthouse/lighthouse-cli)
- axe-core is Deque's open-source accessibility engine covering WCAG 2.0, 2.1 and 2.2 at A, AA and AAA, finding on average 57% of WCAG issues automatically — [axe-core GitHub](https://github.com/dequelabs/axe-core)
- Pa11y can use axe-core or HTML_CodeSniffer as its engine; WCAG 2.2 coverage comes through the axe runner — [crosscheck.cloud](https://crosscheck.cloud/blogs/axe-vs-wave-vs-pa11y-accessibility-testing/)
- lychee is a fast async link checker written in Rust that finds broken URLs and mail addresses in HTML, Markdown and websites; available as CLI, library, Docker image and GitHub Action, with Linux packages and release binaries; licence listed as Apache-2.0 OR MIT — [lychee GitHub](https://github.com/lycheeverse/lychee); [lychee docs](https://lychee.cli.rs/); [lib.rs](https://lib.rs/crates/lychee)
- linkchecker is a Python-based alternative listed in lychee's comparison table — [lychee GitHub](https://github.com/lycheeverse/lychee)

### Inferences
- A nightly job on the Linux server can cover the three quality audits: Lighthouse or Unlighthouse for speed and Lighthouse SEO checks, Pa11y with the axe runner for WCAG 2.1/2.2 AA rules, and lychee or linkchecker for broken links.
- Headless Chrome is memory-heavy; site-wide Lighthouse runs should be scheduled off-peak and throttled, especially on a shared server.
- Automated results need a manual review queue: axe "incomplete" items and the roughly half of WCAG criteria that no tool can test.

### Gaps
- axe-core licence (MPL 2.0 from model knowledge, UNVERIFIED): check the repository LICENSE file.
- pa11y-ci sitemap support and current maintenance status: not confirmed.
- linkchecker current maintenance, recursion and robots.txt behaviour: not confirmed.
- Open-source Greek spell-check or readability libraries: not researched.

## 5. Privacy concerns of session recording and heatmap tools on health websites (GDPR), and accessibility law for Cyprus public bodies

### Takeaway
Session replay on a hospital website is high-risk: regulators treat it as needing prior consent, Microsoft Clarity's own terms bar sensitive data such as health, and replays can capture special-category data typed or viewed by patients. Cyprus public bodies are bound by Law 50(I)/2019 (transposing Directive (EU) 2016/2102), with gov.cy sites declaring against WCAG 2.1 AA.

### Cited Findings

**Session recording and heatmaps**
- Clarity's terms bar use with sensitive content and name health care explicitly ("You will not knowingly disclose Personal Data that includes Sensitive Data to Microsoft"); commentators read this as ruling out HIPAA-regulated use — [harvv.com](https://harvv.com/microsoft-clarity-privacy); [paubox.com](https://www.paubox.com/blog/is-microsoft-clarity-hipaa-compliant); [Microsoft Q&A](https://learn.microsoft.com/en-us/answers/questions/1477820/is-ms-clarity-hipaa-compliant)
- Clarity recordings are retained for up to 30 days from recording, with favourited recordings or a retained sample kept longer — [Microsoft Q&A](https://learn.microsoft.com/en-us/answers/questions/5652908/use-microsoft-clarity-for-a-customer-portal-with-s)
- From 31 October 2025 Clarity enforces consent-signal requirements for visits from the EEA, UK and Switzerland; without consent it runs in a cookieless mode that changes session counts. A Google Consent Mode setup does not cover Clarity by itself (third-party) — [bitrupt.co](https://bitrupt.co/blog/microsoft-clarity); [uniconsent.com](https://www.uniconsent.com/blog/session-replay-gdpr-consent-hotjar-clarity-fullstory)
- CNIL (France) put a draft recommendation on session replay to consultation until 22 April 2026 — [Lexology](https://www.lexology.com/library/detail.aspx?g=a53dabb7-3435-4e61-9e7a-82e4b70cfb1d)
- A final CNIL recommendation was reportedly published in November 2026, confirming prior consent is required with no exemption and recommending that session replay be named on the first layer of the consent banner. Secondary source only, UNVERIFIED against cnil.fr — [datagovernancesignal.com](https://datagovernancesignal.com/news/cnil-publishes-final-recommendation-on-session-replay-tools-confirming/)
- Secondary summaries say the UK ICO, Italian Garante and Spanish AEPD also treat individual visitor recordings as needing consent — [flexyconsent.com](https://flexyconsent.com/blog/session-replay-heatmap-tools-consent-guide/)
- Commentary sources warn that replay often captures special-category data inadvertently (typed health information) and that health pages should be excluded from capture altogether; they also recommend masking all inputs and doing a DPIA — [nhimg.org](https://nhimg.org/session-replay-and-heatmap-tools-privacy-guide); [mslogic.gr](https://mslogic.gr/en/blog/heatmaps-session-recordings-gdpr/)
- No regulator fine against a hospital or health site specifically for a session replay tool was found — [flexyconsent.com](https://flexyconsent.com/blog/session-replay-heatmap-tools-consent-guide/)

**Accessibility law (Cyprus)**
- Law 50(I)/2019 transposes Directive (EU) 2016/2102 on the accessibility of public sector websites and mobile apps; published in the Official Gazette on 5 April 2019 — [EU Digital Public Administration factsheet, Cyprus](https://interoperable-europe.ec.europa.eu/sites/default/files/inline-files/Digital_Public_Administration_Factsheets_Cyprus_vFINAL.pdf)
- Gov.cy accessibility statements cite the law, apply WCAG 2.1 level AA and describe the sites as partially conformant; complaints go to the Deputy Ministry of Research, Innovation and Digital Policy and can be escalated to the Ombudsman — [Gov.cy accessibility statement](https://www.gov.cy/en/accessibility-statement/); [Ministry of Interior statement](https://www.gov.cy/moi/en/accessibility-statement-for-ministry-of-interior/)
- The EU page on national monitoring bodies lists the Department of Information Technology Services under the Deputy Ministry as enforcement body and a Monitoring Committee as monitoring and reporting body — [European Commission](https://digital-strategy.ec.europa.eu/en/policies/web-accessibility-monitoring)
- Wikipedia states that all member states except France and Cyprus have published their monitoring reports (date of the statement unclear) — [Wikipedia](https://en.wikipedia.org/wiki/Web_Accessibility_Directive)
- Penalty figures (up to €10,000 for a first administrative offence) appear only on an uncited commercial site and are UNVERIFIED — [wcag.ogd-solutions.com](https://wcag.ogd-solutions.com/wcag-fines-cyprus/)

### Inferences
- For a public hospital site, aggregate, cookieless heatmaps and click maps built from the organisation's own first-party analytics are far lower risk than third-party session replay. If replay is used at all, it should be consent-gated, input-masked, and switched off on any page that reveals a health condition, appointment or patient portal.
- Clarity's contractual bar on sensitive data makes it a poor fit for a hospital site regardless of technical masking; the page URL alone (for example a clinic or condition page) can reveal health information.
- An in-house tool can derive rage-click, dead-click and quick-back signals from its own event data without storing replays.
- The accessibility checklist should target WCAG 2.1 AA as the legal baseline (as gov.cy declares) and track WCAG 2.2 AA as the forward target, plus the required accessibility statement and feedback mechanism.

### Gaps
- EN 301 549 as the harmonised standard for the directive, and its current version: not confirmed in this session (well established from model knowledge, UNVERIFIED here).
- Whether the hospital organisation falls within "public sector body" under Law 50(I)/2019: not researched; needs legal confirmation.
- EDPB guidance naming session replay: sources conflict, not verified.
- Position of the Cyprus Commissioner for Personal Data Protection on session replay or analytics cookies: not found.
- Hotjar / Contentsquare data residency and DPA terms: not found.
- Internal site-search analysis and content policy checks (features of Siteimprove Policy, Silktide policies, GA4 site-search events): not covered by the results.
