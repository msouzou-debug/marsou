// Screenshots for the manual, Greek and English. Needs the dev server:  node docs/screenshots_manual.js http://localhost:8123 [only,list]
const { chromium } = require('playwright');
const path = require('path');
const base = process.argv[2] || 'http://localhost:8123';
const only = process.argv[3] ? process.argv[3].split(',') : null;
const out = path.join(__dirname, 'shots_manual');
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1360, height: 850 }, deviceScaleFactor: 1.5, locale: 'en-GB' });
  const p = await ctx.newPage();
  const shot = async (lang, name) => { if (!only || only.includes(name)) await p.screenshot({ path: path.join(out, lang, name + '.png') }); };
  await p.goto(base + '/'); await p.waitForTimeout(600);
  await shot('el', 'login');
  await p.click('button:has-text("English")'); await p.waitForTimeout(300); await shot('en', 'login');
  await p.click('button:has-text("Ελληνικά")'); await p.waitForTimeout(300);
  await p.click('.form button >> nth=0'); await p.waitForTimeout(900);
  for (const lang of ['el', 'en']) {
    if (lang === 'en') { await p.click('.foot button:has-text("English")'); await p.waitForTimeout(600); }
    for (const r of ['a', 'c', 'd', 'e', 'g', 'h', 'i', 'j', 'reports', 'sources', 'admin', 'help']) {
      await p.goto(base + '/#/' + r); await p.waitForTimeout(1300); await shot(lang, r);
    }
  }
  await p.click('.foot button:has-text("Ελληνικά")'); await p.waitForTimeout(300);
  // phone screens (section 12): one analysis screen, the menu, the filters
  const { devices } = require('playwright');
  for (const lang of ['el', 'en']) {
    const pc = await b.newContext({ ...devices['iPhone 13'], deviceScaleFactor: 2, locale: 'en-GB' }); const m = await pc.newPage();
    const ms = async (name) => { if (!only || only.includes(name)) await m.screenshot({ path: path.join(out, lang, name + '.png') }); };
    await m.goto(base + '/'); await m.waitForTimeout(600);
    if (lang === 'en') { await m.click('button:has-text("English")'); await m.waitForTimeout(300); }
    await m.click('.form button >> nth=0'); await m.waitForTimeout(1200);
    await m.goto(base + '/#/a'); await m.waitForTimeout(1300); await ms('m_a');
    await m.tap('.menu-btn'); await m.waitForTimeout(500); await ms('m_menu');
    await m.tap('.scrim', { position: { x: 370, y: 400 } }); await m.waitForTimeout(400);
    await m.tap('.fbtn'); await m.waitForTimeout(400); await ms('m_filters');
    await pc.close();
  }
  // the logo as PNG for the cover
  const lp = await ctx.newPage(); await lp.setViewportSize({ width: 700, height: 240 });
  await lp.setContent('<body style="margin:0;background:#fff;display:grid;place-items:center;height:240px"><img src="' + base + '/logo/epulse_logo.svg" style="height:150px"></body>');
  await lp.waitForTimeout(500); await lp.screenshot({ path: path.join(out, 'epulse_logo.png') });
  await b.close(); console.log('done');
})();
