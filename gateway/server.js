// Node gateway: security headers, rate limit, body limit, static React build, proxy to FastAPI.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const DIST = process.env.WEB_DIST || path.join(here, '..', 'web', 'dist');
const PORT = Number(process.env.PORT || 3000);
const API_PORT = Number(process.env.API_PORT || 8000);
const MAX_BODY = 100 * 1024;
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png', '.ico': 'image/x-icon', '.json': 'application/json', '.woff2': 'font/woff2' };

export const HEADERS = {
  'Content-Security-Policy': "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'no-referrer',
  'Permissions-Policy': 'geolocation=(), camera=(), microphone=()',
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Strict-Transport-Security': 'max-age=15552000; includeSubDomains',
};

const hits = new Map();
export function allow(key, limit, windowMs, now = Date.now()) {
  const arr = (hits.get(key) || []).filter((t) => now - t < windowMs);
  const ok = arr.length < limit;
  if (ok) arr.push(now);
  hits.set(key, arr);
  if (hits.size > 5000) for (const [k, v] of hits) if (!v.length || now - v.at(-1) > windowMs) hits.delete(k);
  return ok;
}
const clientIp = (req) => (process.env.TRUST_PROXY === '1' ? String(req.headers['x-forwarded-for'] || '').split(',')[0].trim() : '') || req.socket.remoteAddress || 'x';

function send(res, code, body, type = 'application/json', extra = {}) {
  res.writeHead(code, { ...HEADERS, 'Content-Type': type, ...extra });
  res.end(body);
}

function serveStatic(req, res) {
  let p = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  if (p.includes('\0')) return send(res, 400, '{"detail":"bad path"}');
  let file = path.normalize(path.join(DIST, p));
  if (file !== DIST && !file.startsWith(DIST + path.sep)) return send(res, 403, '{"detail":"forbidden"}');
  if (!fs.existsSync(file) || fs.statSync(file).isDirectory()) file = path.join(DIST, 'index.html');
  if (!fs.existsSync(file)) return send(res, 404, 'Frontend not built', 'text/plain');
  const ext = path.extname(file);
  const cache = file.includes(`${path.sep}assets${path.sep}`) ? 'public, max-age=31536000, immutable' : 'no-cache';
  res.writeHead(200, { ...HEADERS, 'Content-Type': MIME[ext] || 'application/octet-stream', 'Cache-Control': cache });
  fs.createReadStream(file).pipe(res);
}

function proxy(req, res, ip) {
  let size = 0, aborted = false;
  const headers = { ...req.headers, host: req.headers.host || '', 'x-real-ip': ip, 'x-forwarded-host': req.headers.host || '' };
  delete headers['x-forwarded-for'];
  const up = http.request({ host: '127.0.0.1', port: API_PORT, method: req.method, path: req.url, headers, timeout: 15000 }, (r) => {
    const h = { ...r.headers, ...HEADERS };
    res.writeHead(r.statusCode, h);
    r.pipe(res);
  });
  up.on('timeout', () => up.destroy());
  up.on('error', () => { if (!res.headersSent) send(res, 502, '{"detail":"API unavailable, try again in a moment"}'); else res.end(); });
  req.on('data', (c) => { size += c.length; if (size > MAX_BODY && !aborted) { aborted = true; up.destroy(); send(res, 413, '{"detail":"Body too large"}'); } });
  req.pipe(up);
}

export const server = http.createServer((req, res) => {
  const ip = clientIp(req);
  if (!allow('ip:' + ip, 600, 60_000)) return send(res, 429, '{"detail":"Too many requests"}', 'application/json', { 'Retry-After': '30' });
  if (!['GET', 'HEAD', 'POST', 'PATCH', 'DELETE'].includes(req.method)) return send(res, 405, '{"detail":"method not allowed"}');
  if (req.url.startsWith('/api/')) return proxy(req, res, ip);
  if (req.url === '/healthz') return send(res, 200, 'ok', 'text/plain');
  if (!['GET', 'HEAD'].includes(req.method)) return send(res, 405, '{"detail":"method not allowed"}');
  try { serveStatic(req, res); } catch { send(res, 400, '{"detail":"bad request"}'); }
});

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  if (process.env.SPAWN_API !== '0') {
    const py = process.env.PYTHON || 'python';
    const api = spawn(py, ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', String(API_PORT), '--no-server-header'], { cwd: path.join(here, '..', 'api'), stdio: 'inherit' });
    api.on('exit', (c) => { console.error('API exited', c); process.exit(1); });
    process.on('SIGTERM', () => api.kill());
  }
  server.listen(PORT, '0.0.0.0', () => console.log('gateway on', PORT));
}
