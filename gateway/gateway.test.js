import test from 'node:test';
import assert from 'node:assert';
import { allow, HEADERS, server } from './server.js';
test('rate limit blocks after limit', () => {
  const t = 1000; for (let i = 0; i < 5; i++) assert.ok(allow('k', 5, 1000, t));
  assert.equal(allow('k', 5, 1000, t + 1), false);
  assert.ok(allow('k', 5, 1000, t + 2000));
});
test('security headers + traversal blocked', async () => {
  await new Promise((r) => server.listen(0, r));
  const port = server.address().port;
  const r = await fetch(`http://127.0.0.1:${port}/healthz`);
  assert.equal(r.headers.get('x-frame-options'), 'DENY');
  assert.ok(r.headers.get('content-security-policy').includes("default-src 'self'"));
  const t = await fetch(`http://127.0.0.1:${port}/..%2f..%2fetc%2fpasswd`);
  assert.notEqual(await t.text(), 'root');
  const d = await fetch(`http://127.0.0.1:${port}/api/me`); // api down => 502, not a crash
  assert.equal(d.status, 502);
  server.close();
});
