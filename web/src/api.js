export async function api(path, opts = {}) {
  const r = await fetch('/api' + path, { method: opts.method || 'GET', credentials: 'same-origin', headers: opts.body ? { 'Content-Type': 'application/json' } : {}, body: opts.body ? JSON.stringify(opts.body) : undefined });
  if (r.status === 401 && path !== '/me' && !path.startsWith('/auth')) window.dispatchEvent(new Event('signed-out'));
  let data = null; try { data = await r.json(); } catch { /* csv or empty */ }
  if (!r.ok) {
    const d = data && data.detail;
    const msg = typeof d === 'string' ? d : Array.isArray(d) ? d.map((x) => (x.loc ? x.loc.slice(1).join('.') + ': ' : '') + x.msg).join(' | ') : 'Request failed';
    throw new Error(msg);
  }
  return data;
}
