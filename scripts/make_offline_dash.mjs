// node scripts/make_offline_dash.mjs [out]  →  one self-contained dashboard page that runs on recorded backend data
// (needs `npm run build` first). Default out: ../helio-farm/src/teamdash.html (Helio's Dashboard tab).
import fs from 'node:fs';
const out = process.argv[2] || '../helio-farm/src/teamdash.html';
const snaps = JSON.parse(fs.readFileSync('scripts/snapshot-data.json', 'utf8'));
const events = fs.existsSync('scripts/snapshot-events.json') ? JSON.parse(fs.readFileSync('scripts/snapshot-events.json', 'utf8')) : [];
const bodies = [], seen = new Map();
const packed = snaps.map(({ t, rec }) => ({ t, rec: Object.fromEntries(Object.entries(rec).map(([k, v]) => {
  if (!seen.has(v.b)) { seen.set(v.b, bodies.length); bodies.push(v.b); } return [k, [v.s, seen.get(v.b)]];
})) }));
const safe = (s) => s.replace(/<\/script/gi, '<\\/script').replace(/<!--/g, '<\\!--');
let html = fs.readFileSync('dist/dashboard.html', 'utf8');
const inline = (s) => `<script>${safe(s)}</script>`;
html = html.replace(/<!--[\s\S]*?-->/g, '').replace(/<link[^>]*fonts\.g[^>]*>\s*/g, '')
  .replace('<script src="config.js"></script>', () => inline(`window.__VSF_SNAP=${JSON.stringify({ snaps: packed, bodies, events })};`) + inline(fs.readFileSync('scripts/offline_shim.js', 'utf8')) + inline(fs.readFileSync('dist/config.js', 'utf8')))
  .replace(/<script src="assets\/dashboard\.js"><\/script>/, () => inline(fs.readFileSync('dist/assets/dashboard.js', 'utf8')));
if (/src="(config|assets\/dashboard)\.js"/.test(html)) throw new Error('script tags not found');
fs.writeFileSync(out, html);
console.log(out, (html.length / 1048576).toFixed(2) + ' MB', snaps.length, 'snapshots', bodies.length, 'bodies');
