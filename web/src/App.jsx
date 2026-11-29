import { useCallback, useEffect, useMemo, useState, createContext, useContext } from 'react';
import { api } from './api.js';
import { T } from './i18n.js';

const L = createContext(null);
const useT = () => useContext(L);
const tone = { clear: 'ok', restricted: 'warn', prohibited: 'bad', on_vessel: 'info', discharged: 'info', in_yard: 'ok', customs_hold: 'bad', released: 'ok', gated_out: 'mute', scheduled: 'info', arrived: 'warn', berthed: 'ok', departed: 'mute', cleared: 'ok', rejected: 'bad' };
const Badge = ({ k, children }) => <span className={'badge ' + (tone[k] || 'mute')}>{children}</span>;
const fmt = (s) => (s || '').slice(0, 16).replace('T', ' ');

const NAV = [['dash', '▦'], ['containers', '▣'], ['vessels', '⛴'], ['compliance', '⚖'], ['holds', '⚑'], ['ports', '⚓']];

export default function App() {
  const [lang, setLang] = useState(localStorage.getItem('lang') || 'ar');
  const [me, setMe] = useState(undefined);
  const [page, setPage] = useState('dash');
  const t = T[lang];
  const tt = useMemo(() => ({ t, lang }), [t, lang]);
  useEffect(() => { document.documentElement.lang = lang; document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr'; localStorage.setItem('lang', lang); }, [lang]);
  const load = useCallback(() => api('/me').then(setMe).catch(() => setMe(null)), []);
  useEffect(() => { load(); const f = () => setMe(null); window.addEventListener('signed-out', f); return () => window.removeEventListener('signed-out', f); }, [load]);
  const toggle = <button className="ghost" data-act="lang" onClick={() => setLang(lang === 'ar' ? 'en' : 'ar')}>{t.lang}</button>;
  if (me === undefined) return <div className="center">…</div>;
  if (!me) return <L.Provider value={tt}><Login onDone={load} toggle={toggle} /></L.Provider>;
  const nav = NAV.filter(([k]) => k !== 'holds' || me.role !== 'agent');
  return (
    <L.Provider value={tt}>
      <div className="shell">
        <aside className="side">
          <div className="brand"><img src="/favicon.svg" width="34" height="34" alt="" /><div><b>{t.app}</b><small>{t.tag}</small></div></div>
          <nav>{nav.map(([k, ic]) => <button key={k} data-nav={k} className={page === k ? 'on' : ''} onClick={() => setPage(k)}><span>{ic}</span>{t[k]}</button>)}</nav>
          <div className="who"><div className="credit">{t.credit}</div><div>{me.name}</div><Badge k="info">{t[me.role]}</Badge>
            <div className="row">{toggle}<button className="ghost" onClick={() => api('/auth/logout', { method: 'POST' }).then(() => setMe(null))}>{t.logout}</button></div></div>
        </aside>
        <main>
          {me.demo && <div className="banner">{t.demoBanner}</div>}
          {page === 'dash' && <Dashboard go={setPage} />}
          {page === 'containers' && <Containers me={me} />}
          {page === 'vessels' && <Vessels me={me} />}
          {page === 'compliance' && <Compliance />}
          {page === 'holds' && <Holds />}
          {page === 'ports' && <Ports />}
        </main>
      </div>
    </L.Provider>
  );
}

function Login({ onDone, toggle }) {
  const { t } = useT();
  const [u, setU] = useState(''); const [p, setP] = useState(''); const [err, setErr] = useState('');
  const go = (e) => { e.preventDefault(); setErr(''); api('/auth/login', { method: 'POST', body: { username: u, password: p } }).then(onDone).catch((x) => setErr(x.message)); };
  const demo = (r) => api('/auth/demo/' + r, { method: 'POST' }).then(onDone).catch((x) => setErr(x.message));
  return (
    <div className="login">
      <div className="hero">
        <img src="/favicon.svg" width="64" height="64" alt="" />
        <h1>{t.app}</h1><h2>{t.welcomeH}</h2><p>{t.welcomeP}</p>
        <div className="chips"><span>React</span><span>Node.js</span><span>FastAPI</span><span>PostgreSQL</span></div>
        <svg className="waves" viewBox="0 0 400 60" preserveAspectRatio="none"><path d="M0 30q50-30 100 0t100 0 100 0 100 0v30H0z" fill="rgba(34,211,238,.12)" /><path d="M0 40q50-25 100 0t100 0 100 0 100 0v20H0z" fill="rgba(34,211,238,.18)" /></svg>
      </div>
      <div className="card form">
        <div className="top">{toggle}</div>
        <h3>{t.signin}</h3>
        <form onSubmit={go}>
          <label>{t.user}<input value={u} onChange={(e) => setU(e.target.value)} maxLength={40} autoComplete="username" /></label>
          <label>{t.pass}<input type="password" value={p} onChange={(e) => setP(e.target.value)} maxLength={200} autoComplete="current-password" /></label>
          <button className="primary" type="submit">{t.go}</button>
        </form>
        {err && <div className="err">{err}</div>}
        <div className="sep"><span>{t.tryDemo}</span></div>
        <div className="demo">{['agent', 'officer', 'admin'].map((r) => <button key={r} data-demo={r} onClick={() => demo(r)}>{t[r]}</button>)}</div>
        <p className="muted small">{t.demoBanner}</p>
      </div>
      <div className="credit foot">{t.credit}</div>
    </div>
  );
}

function useData(path, deps = []) {
  const [d, setD] = useState(null); const [err, setErr] = useState('');
  const reload = useCallback(() => api(path).then(setD).catch((e) => setErr(e.message)), [path]);
  useEffect(() => { setD(null); reload(); }, [reload, ...deps]); // eslint-disable-line
  return [d, reload, err];
}

const Kpi = ({ label, value, accent }) => <div className={'kpi ' + (accent || '')}><div className="v">{value}</div><div className="l">{label}</div></div>;

const EG = [[25, 31.6], [27, 31.3], [29, 30.9], [30.5, 31.5], [32.3, 31.3], [34.2, 31.3], [34.9, 29.5], [34.3, 27.75], [33.6, 28.5], [32.6, 29.95], [33.1, 28.4], [33.9, 26.6], [35.0, 24.7], [35.7, 23.9], [36.9, 22], [25, 22]];
function MapView({ ports, data }) {
  const { t, lang } = useT();
  const px = (lon, lat) => [(lon - 24.5) * 36 + 10, (32 - lat) * 36 + 10];
  const pts = EG.map(([x, y]) => px(x, y).join(',')).join(' ');
  const by = Object.fromEntries(data.map((d) => [d.code, d]));
  return (
    <svg viewBox="0 0 470 380" className="map" role="img" aria-label={t.map}>
      <polygon points={pts} fill="#12385f" stroke="#2a6a9f" strokeWidth="1.5" />
      {ports.map((p) => { const [x, y] = px(p.lon, p.lat); const d = by[p.code] || {}; const r = 5 + Math.sqrt(d.containers || 1) * 1.1; const OFF = { EGALY: ['l', -2], EGDEK: ['l', 12], EGDAM: ['r', -6], EGPSD: ['r', 8] }[p.code] || [p.lon > 33 ? 'l' : 'r', 4]; const left = OFF[0] === 'l';
        return <g key={p.code}><circle cx={x} cy={y} r={r + 5} fill="#22d3ee" opacity=".18" className="pulse" /><circle cx={x} cy={y} r={r} fill={d.holds ? '#f59e0b' : '#22d3ee'} />
          <text x={left ? x - r - 6 : x + r + 6} y={y + OFF[1]} textAnchor={left ? 'end' : 'start'} fontSize="11" fill="#cfe6fb">{lang === 'ar' ? p.name_ar : p.name}</text></g>; })}
    </svg>
  );
}

function Dashboard({ go }) {
  const { t, lang } = useT();
  const [d] = useData('/dashboard'); const [ports] = useData('/ports');
  if (!d || !ports) return <div className="muted">{t.loading}</div>;
  const max = Math.max(...d.per_port.map((p) => p.containers), 1);
  return (
    <div className="page">
      <h1>{t.dash}</h1>
      <div className="kpis">
        <Kpi label={t.totalC} value={d.total_containers} />
        <Kpi label={t.onHold} value={d.containers.customs_hold || 0} accent="warn" />
        <Kpi label={t.openFlags} value={d.open_flags} accent="bad" />
        <Kpi label={t.vesselsActive} value={(d.vessels.berthed || 0) + (d.vessels.arrived || 0)} accent="ok" />
      </div>
      <div className="grid2">
        <section className="card"><h3>{t.map}</h3><MapView ports={ports} data={d.per_port} /><small className="muted">{t.mapNote}</small></section>
        <section className="card"><h3>{t.perPort}</h3>
          {d.per_port.map((p) => <div className="bar" key={p.code}><span>{lang === 'ar' ? p.name_ar : p.name}</span><div><i style={{ width: (p.containers / max) * 100 + '%' }} />{p.holds > 0 && <i className="h" style={{ width: (p.holds / max) * 100 + '%' }} />}</div><b>{p.containers}</b></div>)}
        </section>
      </div>
      <div className="grid2">
        <section className="card"><h3>{t.arrivals}</h3>
          <table><tbody>{d.arrivals.map((v) => <tr key={v.id}><td>{v.name}</td><td>{v.port}</td><td>{fmt(v.eta)}</td><td><Badge k={v.status}>{t['v_' + v.status]}</Badge></td></tr>)}</tbody></table>
        </section>
        <section className="card"><h3>{t.recent}</h3>
          <ul className="log">{d.recent.map((e, i) => <li key={i}><b>{e.number}</b> {e.text}<small>{fmt(e.at)} · {e.by}</small></li>)}</ul>
        </section>
      </div>
    </div>
  );
}

function Containers({ me }) {
  const { t } = useT();
  const [q, setQ] = useState(''); const [st, setSt] = useState(''); const [sel, setSel] = useState(null); const [adding, setAdding] = useState(false); const [tick, setTick] = useState(0);
  const path = `/containers?q=${encodeURIComponent(q)}${st ? '&status=' + st : ''}&limit=80`;
  const [d, , err] = useData(path, [tick]);
  const stats = ['on_vessel', 'discharged', 'in_yard', 'customs_hold', 'released', 'gated_out'];
  return (
    <div className="page">
      <div className="head"><h1>{t.containers}</h1><div className="row">
        <a className="btn" href="/api/export/containers.csv">{t.csv}</a>
        {me.role !== 'officer' && <button className="primary" data-act="newc" onClick={() => setAdding(true)}>+ {t.newC}</button>}</div></div>
      <div className="filters"><input placeholder={t.search} value={q} onChange={(e) => setQ(e.target.value)} maxLength={40} />
        <div className="pills"><button className={!st ? 'on' : ''} onClick={() => setSt('')}>{t.all}</button>{stats.map((s) => <button key={s} className={st === s ? 'on' : ''} onClick={() => setSt(s)}>{t['s_' + s]}</button>)}</div></div>
      {err && <div className="err">{err}</div>}
      <div className="card tbl"><table>
        <thead><tr><th>{t.number}</th><th>{t.type}</th><th>{t.vessel}</th><th>{t.port}</th><th>{t.status}</th><th>{t.flags}</th></tr></thead>
        <tbody>{d ? d.rows.map((r) => <tr key={r.id} className="click" data-row onClick={() => setSel(r.id)}><td className="mono">{r.number}</td><td>{r.ctype}</td><td>{r.vessel}</td><td>{r.port}</td><td><Badge k={r.status}>{t['s_' + r.status]}</Badge></td><td>{r.flags > 0 && <Badge k="bad">⚑ {r.flags}</Badge>}</td></tr>) : <tr><td colSpan="6">{t.loading}</td></tr>}
          {d && !d.rows.length && <tr><td colSpan="6" className="muted">{t.noRows}</td></tr>}</tbody></table>
        {d && <div className="muted small pad">{d.total}</div>}</div>
      {sel && <Detail id={sel} me={me} onClose={() => { setSel(null); setTick(tick + 1); }} />}
      {adding && <NewContainer onClose={(ok) => { setAdding(false); if (ok) setTick(tick + 1); }} />}
    </div>
  );
}

function Verdict({ r }) {
  const { t, lang } = useT();
  if (!r) return null;
  return (
    <div className={'verdict ' + tone[r.status]}>
      <div className="vh"><Badge k={r.status}>{t[r.status]}</Badge>{r.status === 'clear' && <small>{t.note}</small>}</div>
      {r.matches.map((m) => <div className="match" key={m.id}><b>{m.category}</b> <Badge k={m.action}>{t[m.action]}</Badge><p>{m.reason}</p>
        <small>{t.authority}: {m.authority}</small></div>)}
      <small className="disc">{lang === 'ar' ? r.disclaimer_ar : r.disclaimer}</small>
    </div>
  );
}

function Detail({ id, me, onClose }) {
  const { t } = useT();
  const [c, reload] = useData('/containers/' + id);
  const [f, setF] = useState({ description: '', qty: 1, origin: '', hs_code: '' }); const [res, setRes] = useState(null); const [err, setErr] = useState('');
  const act = (p, body, method = 'POST') => api(p, { method, body }).then(() => { setErr(''); reload(); }).catch((e) => setErr(e.message));
  if (!c) return <Drawer onClose={onClose}><div className="muted">{t.loading}</div></Drawer>;
  const moves = me.role === 'agent' ? ['discharged', 'in_yard'] : ['discharged', 'in_yard', 'customs_hold', 'released', 'gated_out'];
  return (
    <Drawer onClose={onClose}>
      <div className="head"><h2 className="mono">{c.number}</h2><Badge k={c.status}>{t['s_' + c.status]}</Badge></div>
      <div className="facts"><div><small>{t.type}</small>{c.ctype}</div><div><small>{t.vessel}</small>{c.vessel}</div><div><small>{t.port}</small>{c.port}</div><div><small>{t.weight}</small><span dir="ltr">{c.weight_kg} kg</span></div><div><small>{t.seal}</small>{c.seal || '-'}</div><div><small>{t.location}</small>{c.location || '-'}</div></div>
      <div className="pills"><span className="muted small">{t.moveTo}</span>{moves.filter((m) => m !== c.status).map((m) => <button key={m} onClick={() => act('/containers/' + id, { status: m, location: m === 'in_yard' ? 'Yard A-' + (1 + (id % 40)) : '' }, 'PATCH')}>{t['s_' + m]}</button>)}</div>
      {err && <div className="err">{err}</div>}
      <h3>{t.items}</h3>
      {c.items.map((i) => <div key={i.id} className="item"><div><b>{i.description}</b><small> · {i.qty} · {i.origin} · {i.hs_code}</small></div>
        <div className="row">{i.compliance !== 'clear' && <Badge k={i.compliance}>{t[i.compliance]}</Badge>}{i.decision && <Badge k={i.decision}>{t[i.decision]}</Badge>}</div>
        {i.matches.map((m) => <small className="why" key={m.id}>{m.category}: {m.reason}</small>)}</div>)}
      {me.role !== 'officer' && <form className="addrow" onSubmit={(e) => { e.preventDefault(); api('/containers/' + id + '/items', { method: 'POST', body: { ...f, qty: Number(f.qty) || 1 } }).then((r) => { setRes(r.compliance); setF({ description: '', qty: 1, origin: '', hs_code: '' }); reload(); setErr(''); }).catch((x) => setErr(x.message)); }}>
        <input placeholder={t.desc} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} maxLength={200} required />
        <input placeholder={t.origin} value={f.origin} onChange={(e) => setF({ ...f, origin: e.target.value })} maxLength={40} />
        <input type="number" min="1" placeholder={t.qty} value={f.qty} onChange={(e) => setF({ ...f, qty: e.target.value })} />
        <button className="primary" data-act="additem">{t.add}</button></form>}
      <Verdict r={res} />
      <h3>{t.timeline}</h3>
      <ul className="log">{c.events.map((e, i) => <li key={i}>{e.text}<small>{fmt(e.at)} · {e.by}</small></li>)}</ul>
    </Drawer>
  );
}

const Drawer = ({ children, onClose }) => { const { t } = useT(); return <div className="overlay" onClick={onClose}><div className="drawer" onClick={(e) => e.stopPropagation()}><button className="x" onClick={onClose} aria-label={t.close}>×</button>{children}</div></div>; };

function NewContainer({ onClose }) {
  const { t } = useT();
  const [v] = useData('/vessels'); const [f, setF] = useState({ number: '', ctype: '40HC', seal: '', vessel_id: '', weight_kg: 12000 }); const [err, setErr] = useState('');
  const save = (e) => { e.preventDefault(); api('/containers', { method: 'POST', body: { ...f, vessel_id: Number(f.vessel_id), weight_kg: Number(f.weight_kg) } }).then(() => onClose(true)).catch((x) => setErr(x.message)); };
  return (
    <div className="overlay" onClick={() => onClose(false)}><form className="modal" onClick={(e) => e.stopPropagation()} onSubmit={save}>
      <h2>{t.newC}</h2>
      <label>{t.number}<input className="mono" placeholder="CSQU3054383" value={f.number} onChange={(e) => setF({ ...f, number: e.target.value.toUpperCase() })} maxLength={13} required /></label>
      <label>{t.type}<select value={f.ctype} onChange={(e) => setF({ ...f, ctype: e.target.value })}>{['20GP', '40GP', '40HC', '20RF', '40RF'].map((x) => <option key={x}>{x}</option>)}</select></label>
      <label>{t.vessel}<select value={f.vessel_id} onChange={(e) => setF({ ...f, vessel_id: e.target.value })} required><option value="" />{(v || []).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
      <label>{t.seal}<input value={f.seal} onChange={(e) => setF({ ...f, seal: e.target.value })} maxLength={20} /></label>
      <label>{t.weightKg}<input type="number" min="0" max="40000" value={f.weight_kg} onChange={(e) => setF({ ...f, weight_kg: e.target.value })} /></label>
      {err && <div className="err">{err}</div>}
      <div className="row"><button type="button" onClick={() => onClose(false)}>{t.cancel}</button><button className="primary">{t.save}</button></div>
    </form></div>
  );
}

function Vessels({ me }) {
  const { t } = useT(); const [tick, setTick] = useState(0); const [d, , err] = useData('/vessels', [tick]); const [e, setE] = useState('');
  const set = (id, status) => api('/vessels/' + id, { method: 'PATCH', body: { status } }).then(() => setTick(tick + 1)).catch((x) => setE(x.message));
  return (
    <div className="page"><h1>{t.vessels}</h1>{(err || e) && <div className="err">{err || e}</div>}
      <div className="cards">{d ? d.map((v) => <div className="card vessel" key={v.id}>
        <div className="vtop"><b>{v.name}</b><Badge k={v.status}>{t['v_' + v.status]}</Badge></div>
        <div className="muted small">{v.flag} · {v.kind} · {v.imo}</div>
        <div className="vrow"><span>{t.port}</span><b>{v.port}</b></div><div className="vrow"><span>{t.eta}</span><b>{fmt(v.eta)}</b></div><div className="vrow"><span>{t.containers}</span><b>{v.containers}</b></div>
        {me.role !== 'agent' && <div className="pills">{['scheduled', 'arrived', 'berthed', 'departed'].filter((s) => s !== v.status).map((s) => <button key={s} onClick={() => set(v.id, s)}>{t['v_' + s]}</button>)}</div>}
      </div>) : <div className="muted">{t.loading}</div>}</div></div>
  );
}

function Compliance() {
  const { t, lang } = useT();
  const [txt, setTxt] = useState(''); const [r, setR] = useState(null); const [err, setErr] = useState(''); const [rules] = useData('/rules');
  const go = (e) => { e?.preventDefault(); if (txt.trim().length < 2) return; api('/compliance/check', { method: 'POST', body: { description: txt } }).then((x) => { setR(x); setErr(''); }).catch((x) => setErr(x.message)); };
  return (
    <div className="page"><h1>{t.compliance}</h1>
      <div className="disclaimer">{t.disc}</div>
      <form className="checker" onSubmit={go}><input data-in="check" placeholder={t.try} value={txt} onChange={(e) => setTxt(e.target.value)} maxLength={300} /><button className="primary" data-act="check">{t.checkNow}</button></form>
      {err && <div className="err">{err}</div>}
      <Verdict r={r} />
      <h3>{t.rulesTitle}</h3>
      <div className="cards">{rules && rules.rules.map((x) => <div className="card rule" key={x.id}><div className="vtop"><b>{x.category}</b><Badge k={x.action}>{t[x.action]}</Badge></div><p className="small">{x.reason}</p><small className="muted">{t.authority}: {x.authority}</small>
        <div className="srcs">{x.sources.map((s, i) => <a key={i} href={s} target="_blank" rel="noopener noreferrer">{t.sources} {i + 1}</a>)}</div></div>)}</div>
    </div>
  );
}

function Holds() {
  const { t } = useT(); const [tick, setTick] = useState(0); const [d, , err] = useData('/holds', [tick]); const [e, setE] = useState('');
  const decide = (id, decision) => api(`/items/${id}/decision`, { method: 'POST', body: { decision, note: 'Sample decision' } }).then(() => setTick(tick + 1)).catch((x) => setE(x.message));
  return (
    <div className="page"><h1>{t.holds}</h1><div className="disclaimer">{t.disc}</div>{(err || e) && <div className="err">{err || e}</div>}
      <div className="card tbl"><table><thead><tr><th>{t.number}</th><th>{t.desc}</th><th>{t.status}</th><th>{t.decide}</th></tr></thead>
        <tbody>{d && d.map((i) => <tr key={i.id}><td className="mono">{i.number}</td><td>{i.description}<small className="muted block">{i.matches.map((m) => m.category).join(', ')}</small></td><td><Badge k={i.compliance}>{t[i.compliance]}</Badge></td>
          <td>{i.decision ? <Badge k={i.decision}>{t[i.decision]}</Badge> : <div className="row"><button onClick={() => decide(i.id, 'cleared')}>{t.cleared}</button><button className="danger" onClick={() => decide(i.id, 'rejected')}>{t.rejected}</button></div>}</td></tr>)}</tbody></table></div></div>
  );
}

function Ports() {
  const { t, lang } = useT(); const [d] = useData('/ports');
  return (
    <div className="page"><h1>{t.ports}</h1><div className="cards">{d ? d.map((p) => <div className="card vessel" key={p.id}><div className="vtop"><b>{lang === 'ar' ? p.name_ar : p.name}</b><span className="mono muted">{p.code}</span></div><div className="muted small">{p.sea}</div>
      <div className="vrow"><span>{t.berths}</span><b>{p.berths}</b></div><div className="vrow"><span>{t.teu}</span><b>{p.capacity_teu.toLocaleString()}</b></div><div className="vrow"><span>{t.vessels}</span><b>{p.vessels}</b></div><div className="vrow"><span>{t.containers}</span><b>{p.containers}</b></div></div>) : <div className="muted">{t.loading}</div>}</div>
      <p className="muted small">{t.mapNote}. Capacity and berth numbers are sample values.</p></div>
  );
}
