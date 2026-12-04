// Same-origin gateway for the Command Centre.
//
//   browser ──► gateway (this file) ──► vsf_platform backend
//               serves dist/            /api/v1/*, /health, /admin/clock
//               adds the operator token
//
// Why it exists: the backend has no CORS and requires a Bearer token on every call, and a browser
// EventSource cannot send headers. The gateway keeps the token on the server, never in the page.
//
// Usage:
//   node gateway.mjs
// Environment (all optional):
//   VSF_BACKEND     backend base URL               default http://127.0.0.1:8001
//   VSF_TOKEN       Bearer token to inject          default: "human" entry of VSF_CREDENTIALS
//   VSF_CREDENTIALS path to the backend's credentials.json
//   PORT            gateway port                    default 8080
//   HOST            interface to listen on          default 127.0.0.1 (this laptop only)
//
// The injected token is the operator ("human") token, so anyone who can open the gateway can approve
// work and move the clock. Keep HOST=127.0.0.1 unless the whole network is trusted.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DIST = path.join(HERE, 'dist');
const BACKEND = new URL(process.env.VSF_BACKEND || 'http://127.0.0.1:8001');
const PORT = Number(process.env.PORT || 8080);
const HOST = process.env.HOST || '127.0.0.1';

function readToken() {
  if (process.env.VSF_TOKEN) return process.env.VSF_TOKEN;
  const file = process.env.VSF_CREDENTIALS;
  if (!file) throw new Error('Set VSF_TOKEN or VSF_CREDENTIALS (path to the backend var/credentials.json).');
  const creds = JSON.parse(fs.readFileSync(file, 'utf8'));
  if (!creds.human) throw new Error(`No "human" token in ${file}.`);
  return creds.human;
}
const TOKEN = readToken();

const TYPES = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.json': 'application/json', '.map': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.glb': 'model/gltf-binary', '.mp4': 'video/mp4', '.webm': 'video/webm',
};
const proxied = (p) => p.startsWith('/api/v1/') || p === '/health' || p === '/admin/clock';

function proxy(req, res) {
  const headers = { ...req.headers, host: BACKEND.host, authorization: `Bearer ${TOKEN}` };
  delete headers.cookie; // nothing from the browser's own session should reach the backend
  const up = http.request({ hostname: BACKEND.hostname, port: BACKEND.port, method: req.method, path: req.url, headers }, (r) => {
    const out = { ...r.headers };
    if (String(out['content-type'] || '').startsWith('text/event-stream')) {
      out['cache-control'] = 'no-cache'; out['x-accel-buffering'] = 'no';
      res.writeHead(r.statusCode, out); res.flushHeaders?.();
    } else res.writeHead(r.statusCode, out);
    r.pipe(res);
  });
  up.on('error', (err) => {
    console.error(`upstream ${req.method} ${req.url}: ${err.code || err.message}`);
    if (!res.headersSent) res.writeHead(502, { 'content-type': 'application/json' });
    res.end(JSON.stringify({ ok: false, error: { code: 'upstream_unavailable', message: 'Platform backend is not reachable.' } }));
  });
  // stop the upstream call (e.g. the SSE stream) when the browser goes away before the response ends.
  // (req 'close' fires as soon as the request body is read, so it must not be used for this)
  res.on('close', () => { if (!res.writableFinished) up.destroy(); });
  req.pipe(up);
}

function serveFile(req, res) {
  let p;
  try { p = decodeURIComponent(new URL(req.url, 'http://x').pathname); } catch { res.writeHead(400); return res.end(); }
  if (p === '/') p = '/index.html';
  const file = path.normalize(path.join(DIST, p));
  if (!file.startsWith(DIST + path.sep)) { res.writeHead(403); return res.end(); }
  fs.stat(file, (err, st) => {
    if (err || !st.isFile()) { res.writeHead(404, { 'content-type': 'text/plain' }); return res.end('Not found'); }
    res.writeHead(200, { 'content-type': TYPES[path.extname(file).toLowerCase()] || 'application/octet-stream', 'content-length': st.size });
    fs.createReadStream(file).pipe(res);
  });
}

http.createServer((req, res) => {
  const p = req.url.split('?')[0];
  if (proxied(p)) return proxy(req, res);
  if (req.method !== 'GET' && req.method !== 'HEAD') { res.writeHead(405); return res.end(); }
  serveFile(req, res);
}).listen(PORT, HOST, () => {
  console.log(`Command Centre on http://${HOST}:${PORT}  →  backend ${BACKEND.origin}`);
});
