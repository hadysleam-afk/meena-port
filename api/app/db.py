import os, sqlite3, threading
PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), "..", "port.db"))
_lock = threading.Lock()
_conn = None
SCHEMA = """
PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, name TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN('admin','officer','agent')), pw TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ports(id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, name TEXT NOT NULL, name_ar TEXT, sea TEXT, lat REAL, lon REAL, berths INTEGER DEFAULT 0, capacity_teu INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS vessels(id INTEGER PRIMARY KEY, name TEXT NOT NULL, imo TEXT, flag TEXT, kind TEXT, port_id INTEGER REFERENCES ports(id), status TEXT NOT NULL DEFAULT 'scheduled' CHECK(status IN('scheduled','arrived','berthed','departed')), eta TEXT, berth TEXT, teu_capacity INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS containers(id INTEGER PRIMARY KEY, number TEXT UNIQUE NOT NULL, ctype TEXT NOT NULL, seal TEXT, vessel_id INTEGER REFERENCES vessels(id), port_id INTEGER REFERENCES ports(id), status TEXT NOT NULL DEFAULT 'on_vessel' CHECK(status IN('on_vessel','discharged','in_yard','customs_hold','released','gated_out')), location TEXT, weight_kg INTEGER DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, container_id INTEGER NOT NULL REFERENCES containers(id) ON DELETE CASCADE, description TEXT NOT NULL, hs_code TEXT, qty INTEGER DEFAULT 1, origin TEXT, compliance TEXT NOT NULL DEFAULT 'clear', matches TEXT DEFAULT '[]', decision TEXT, decided_by TEXT, decided_at TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, container_id INTEGER NOT NULL REFERENCES containers(id) ON DELETE CASCADE, at TEXT DEFAULT CURRENT_TIMESTAMP, text TEXT NOT NULL, by TEXT);
CREATE INDEX IF NOT EXISTS ix_c_status ON containers(status); CREATE INDEX IF NOT EXISTS ix_c_port ON containers(port_id); CREATE INDEX IF NOT EXISTS ix_i_c ON items(container_id); CREATE INDEX IF NOT EXISTS ix_e_c ON events(container_id);
"""
def conn():
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.executescript(SCHEMA)
    return _conn
def q(sql, args=()):
    with _lock: return [dict(r) for r in conn().execute(sql, args).fetchall()]
def one(sql, args=()):
    r = q(sql, args); return r[0] if r else None
def run(sql, args=()):
    with _lock:
        c = conn().execute(sql, args); conn().commit(); return c.lastrowid
