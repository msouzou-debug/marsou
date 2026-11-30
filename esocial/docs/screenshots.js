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

  // one-off data: statistics from the sample CSV, and an external review link
  const ed0 = await open('editor', 'el');
  const api = ed0.request, H = { 'X-ESocial': '1' };
  await api.post(BASE + '/api/stats/import', { headers: H, multipart: { account_id: '1', date_format: 'mdy', commit: 'true', file: { name: 'meta_export.csv', mimeType: 'text/csv', buffer: require('fs').readFileSync(CSV) } } });
  await api.post(BASE + '/api/posts/7/external', { headers: H, data: { email: 'medical.director@example.org', role: 'Ιατρικός Διευθυντής', hours: 72 } });
  const mail = (await (await api.get(BASE + '/api/dev/outbox')).json()).find(m => m.to === 'medical.director@example.org');
  const token = mail.body.match(/#\/r\/(\S+)/)[1];

  for (const lang of ['el', 'en']) {
    const ed = await open('editor', lang);
    await shot(ed, 'overview', `overview_${lang}`);
    await shot(ed, 'compose/3', `compose_${lang}`, '.prev');
    await shot(ed, 'library', `library_${lang}`, '.asset');
    await ed.evaluate(() => localStorage.setItem('esocial.calview', 'week'));
    await shot(ed, 'calendar', `calendar_${lang}`, '.cal');
    await shot(ed, 'campaigns/1', `campaign_${lang}`, '.kpi');
    await shot(ed, 'stats', `stats_${lang}`, 'svg[role=img]');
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
    await ad.getByRole('tab', { name: /Πρότυπα αναρτήσεων|Post templates/ }).click(); await ad.waitForTimeout(500);
    await ad.screenshot({ path: `${OUT}/templates_${lang}.png` });
    const ph = await open('editor', lang, { ...devices['iPhone 13'], deviceScaleFactor: 2 });
    await shot(ph, 'overview', `mobile_${lang}`);
    // the external reviewer's page, on a phone, without an account
    const ctx = await b.newContext({ ...devices['iPhone 13'], deviceScaleFactor: 2, locale: 'el-GR' });
    await ctx.addInitScript(l => localStorage.setItem('esocial.lang', l), lang);
    const ex = await ctx.newPage(); await ex.goto(`${BASE}/#/r/${token}`);
    await ex.getByRole('button', { name: /Στείλτε μου κωδικό|Send me a code/ }).click().catch(() => {});
    await ex.waitForSelector('#otp', { timeout: 5000 }).catch(() => {});
    if (await ex.locator('#otp').count()) {
      const code = (await (await api.get(BASE + '/api/dev/outbox')).json()).find(m => /one-time/.test(m.subject)).body.match(/\d{6}/)[0];
      await ex.locator('#otp').fill(code); await ex.getByRole('button', { name: /Συνέχεια|Continue/ }).click();
      await ex.waitForSelector('.prev'); await ex.waitForTimeout(400);
      await ex.screenshot({ path: `${OUT}/review_${lang}.png` });
    }
    if (lang === 'el') await new Promise(r => setTimeout(r, 61000));   // a new code can be asked for after a minute
  }
  await b.close(); console.log('screenshots saved to', OUT);
})().catch(e => { console.error(e); process.exit(1); });
