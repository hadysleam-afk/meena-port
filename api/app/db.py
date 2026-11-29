"""Postgres access. Every query runs as the low-privilege role meena_app with the caller's identity set
for the transaction, so Row Level Security policies decide what each request can see or change."""
import contextlib, contextvars, os, re
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

URL = os.environ.get("DATABASE_URL", "")
ANON = (None, "")
IDENT = contextvars.ContextVar("ident", default=ANON)  # (user_id, role)
OWNER = ("owner", "owner")                              # migrations and seeding only
_pool = None

def pool():
    global _pool
    if _pool is None:
        if not URL: raise RuntimeError("DATABASE_URL is not set")
        _pool = ConnectionPool(URL, min_size=1, max_size=int(os.environ.get("DB_POOL", "5")), kwargs={"row_factory": dict_row, "autocommit": False, "prepare_threshold": None}, open=True)
    return _pool

def close():
    global _pool
    if _pool is not None: _pool.close(); _pool = None

def set_identity(uid, role): return IDENT.set((uid, role))

@contextlib.contextmanager
def as_owner():
    t = IDENT.set(OWNER)
    try: yield
    finally: IDENT.reset(t)

def _sql(s): return s.replace("?", "%s")

@contextlib.contextmanager
def _cx():
    with pool().connection() as c:
        uid, role = IDENT.get()
        if (uid, role) != OWNER:
            c.execute("SET LOCAL ROLE meena_app")
            c.execute("SELECT set_config('app.user_id', %s, true), set_config('app.role', %s, true)", (str(uid or ""), role or ""))
        yield c

def q(sql, args=()):
    with _cx() as c:
        cur = c.execute(_sql(sql), args)
        return cur.fetchall() if cur.description else []

def one(sql, args=()):
    r = q(sql, args); return r[0] if r else None

def run(sql, args=()):
    s = sql.strip()
    ins = s.upper().startswith("INSERT") and "RETURNING" not in s.upper()
    with _cx() as c:
        cur = c.execute(_sql(s + (" RETURNING id" if ins else "")), args)
        if ins:
            r = cur.fetchone(); return r["id"] if r else None
        return cur.rowcount

def migrate():
    sql = open(os.path.join(os.path.dirname(__file__), "schema.sql"), encoding="utf-8").read()
    with psycopg.connect(URL, autocommit=True) as c:
        c.execute(sql)
