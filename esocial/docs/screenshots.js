// Takes the manual's screenshots from a running eSocial with the sample data (python -m app.seed).
// Usage: node docs/screenshots.js http://localhost:8000 docs/screenshots docs/sample_meta_export.csv
const { chromium, devices } = require('playwright');
const [BASE, OUT, CSV] = process.argv.slice(2);
const WHO = { editor: /^Συντάκτης 1/, approver: /^Υπεύθυνος έγκρισης/, admin: /^Διαχειριστής/ };

(async () => {
  const b = await chromium.launch();
  const open = async (who, lang, opts = {}) => {
    const ctx = await b.newContext({ viewport: { width: 1360, height: 850 }, deviceScaleFactor: 1.5, locale: 'el-GR', timezoneId: 'Asia/Nicosia', ...opts });
    await ctx.addInitScript(l => localStorage.setItem('esocial.lang', l), lang);
    const p = await ctx.newPage();
    await p.goto(BASE + '/'); await p.getByRole('button', { name: WHO[who] }).click(); await p.waitForSelector('.nav');
    return p;
  };
  const shot = async (p, path, name, wait) => { await p.goto(`${BASE}/#/${path}`); if (wait) await p.waitForSelector(wait); await p.waitForTimeout(700); await p.screenshot({ path: `${OUT}/${name}.png` }); };

  // one-off data: statistics from the sample CSV
  const ed0 = await open('editor', 'el');
  const api = ed0.request, H = { 'X-ESocial': '1' };
  await api.post(BASE + '/api/stats/import', { headers: H, multipart: { account_id: '1', date_format: 'mdy', commit: 'true', file: { name: 'meta_export.csv', mimeType: 'text/csv', buffer: require('fs').readFileSync(CSV) } } });
  for (const lang of ['el', 'en']) {
    const ed = await open('editor', lang);
    await shot(ed, 'overview', `overview_${lang}`);
    await shot(ed, 'compose/3', `compose_${lang}`, '.prev');
    await shot(ed, 'library', `library_${lang}`, '.asset');
    await ed.evaluate(() => localStorage.setItem('esocial.calview', 'week'));
    await shot(ed, 'calendar', `calendar_${lang}`, '.cal');
    await shot(ed, 'campaigns/1', `campaign_${lang}`, '.kpi');
    await ed.goto(`${BASE}/#/campaigns/ads`); await ed.waitForSelector('input[type=file]');  // ad spend: the preview only, nothing is saved
    await ed.setInputFiles('input[type=file]', __dirname + '/sample_meta_ads.csv'); await ed.getByRole('button', { name: /Ανάγνωση αρχείου|Read the file/ }).click();
    await ed.waitForSelector('form table'); await ed.waitForTimeout(400); await ed.screenshot({ path: `${OUT}/adspend_${lang}.png` });
    await shot(ed, 'stats', `stats_${lang}`, 'svg[role=img]');
    await shot(ed, 'inbox', `inbox_${lang}`, 'article');
    await shot(ed, 'listen', `listen_${lang}`, 'article');
    await ed.goto(`${BASE}/#/inbox`); await ed.getByRole('button', { name: /^Τάσεις$|^Trends$/ }).click(); await ed.waitForSelector('svg[role=img]'); await ed.waitForTimeout(500); await ed.screenshot({ path: `${OUT}/trends_${lang}.png` });
    await ed.getByRole('button', { name: /Εισαγωγή CSV|Import CSV/ }).click();
    await ed.getByRole('dialog').locator('input[type=file]').setInputFiles(CSV);
    await ed.getByRole('dialog').locator('select').nth(1).selectOption('mdy');
    await ed.getByRole('dialog').getByRole('button', { name: /Έλεγχος αρχείου|Check the file/ }).click();
    await ed.getByRole('dialog').locator('.box.info').waitFor(); await ed.waitForTimeout(300);
    await ed.screenshot({ path: `${OUT}/import_${lang}.png` });
    const ap = await open('approver', lang);
    await shot(ap, 'approvals', `approvals_${lang}`, 'article');
    const ad = await open('admin', lang);
    await shot(ad, 'admin', `users_${lang}`, 'table');
    await ad.getByRole('button', { name: /Πρότυπα αναρτήσεων|Post templates/ }).click(); await ad.waitForTimeout(500);
    await ad.screenshot({ path: `${OUT}/templates_${lang}.png` });
    const ph = await open('editor', lang, { ...devices['iPhone 13'], deviceScaleFactor: 2 });
    await shot(ph, 'overview', `mobile_${lang}`);
  }
  await b.close(); console.log('screenshots saved to', OUT);
})().catch(e => { console.error(e); process.exit(1); });
