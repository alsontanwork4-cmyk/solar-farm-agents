// node record_one.cjs <out.json> [full]: open the dashboard through the test gateway, click through it, save every API answer.
// Never clicks approval buttons (those POST decisions).
const { chromium } = require('playwright'); const fs = require('fs');
const full = process.argv[3] === 'full';
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  const rec = {}, errs = [], pend = [];
  p.on('pageerror', e => errs.push(e.message));
  p.on('response', r => { const u = new URL(r.url()); if (u.port !== '8081' || !/^\/(api\/v1\/|health)/.test(u.pathname) || u.pathname.endsWith('/events')) return;
    if (r.request().method() !== 'GET') return;
    const k = 'GET ' + u.pathname + u.search;
    pend.push(r.text().then(t => { rec[k] = { s: r.status(), b: t }; }).catch(() => {})); });
  await p.goto('http://127.0.0.1:8081/dashboard.html'); await p.waitForTimeout(6000);
  const w = (ms) => p.waitForTimeout(ms);
  const click = async (sel) => { for (const h of await p.$$(sel)) { try { await h.evaluate(e => e.click()); await w(500); } catch (e) {} } };
  const map = (code) => p.evaluate(code).catch(() => {});
  await click('[data-v="inv"]');
  const invs = full ? [...Array(12).keys()] : [8];
  for (const i of invs) { await map(`__dash.map && __dash.map.selectString(${i},0)`); await w(900); }
  for (let j = 0; j < 18; j++) { await map(`__dash.map && __dash.map.selectString(8,${j})`); await w(full ? 700 : 400); }
  for (const t of ['emi', 'ess', 'meter', 'acd', 'inverter', 'drone', 'robot']) { await map(`__dash.map && __dash.map.pickType('${t}')`); await w(700); }
  await map('__dash.map && __dash.map.clear()');
  await click('[data-v="days"]'); await click('[data-v="plant"]'); await click('[data-bv]'); await click('[data-mode]'); await click('[data-focus]');
  await click('#evl li.click'); await click('#clips [data-task]');
  await w(1500); await Promise.all(pend); await b.close();
  fs.writeFileSync(process.argv[2], JSON.stringify(rec)); console.log(Object.keys(rec).length, 'answers', errs.length ? 'ERR ' + errs.slice(0, 3).join('|') : 'ok');
})();
