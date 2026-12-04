// Build: node build.mjs  →  dist/ (static files, deploy as-is behind the platform API)
import { build } from 'esbuild';
import fs from 'node:fs';
import { execSync } from 'node:child_process';

execSync('python3 scripts/assemble_farm.py', { stdio: 'inherit' });
fs.rmSync('dist', { recursive: true, force: true });
fs.mkdirSync('dist/assets', { recursive: true });
const common = { bundle: true, minify: true, format: 'iife', target: 'es2020', sourcemap: true, legalComments: 'none' };
await build({ ...common, entryPoints: ['src/farm/entry.js'], outfile: 'dist/assets/farm.js' });
await build({ ...common, entryPoints: ['src/dash/entry.js'], outfile: 'dist/assets/dashboard.js' });
// one platform event stream per browser origin, shared by every page and iframe
await build({ ...common, entryPoints: ['src/shared/events-worker.js'], outfile: 'dist/assets/events-worker.js' });
for (const f of fs.readdirSync('public', { recursive: true })) {
  const src = `public/${f}`, dst = `dist/${f}`;
  if (fs.statSync(src).isDirectory()) fs.mkdirSync(dst, { recursive: true }); else fs.copyFileSync(src, dst);
}
const size = (p) => (fs.statSync(p).size / 1024).toFixed(0) + ' KB';
console.log('dist ready:', ['index.html', 'dashboard.html', 'assets/farm.js', 'assets/dashboard.js'].map((p) => `${p} ${fs.existsSync('dist/' + p) ? size('dist/' + p) : 'missing'}`).join(' · '));
