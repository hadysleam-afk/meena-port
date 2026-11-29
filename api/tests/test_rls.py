"""Row Level Security proofs, run against a real PostgreSQL. Each test sets an identity the way the API does."""
import pytest, psycopg
from fastapi.testclient import TestClient
from app.main import app
from app import db, security, iso6346

def OWN(sql, args=()):
    with db.as_owner(): return db.q(sql, args)

def as_user(username):
    u = OWN("SELECT id, role FROM users WHERE username=%s", (username,))[0]
    return db.set_identity(u["id"], u["role"]), u

@pytest.fixture(autouse=True)
def _boot():
    with TestClient(app):   # runs migrations + seed once
        yield
    db.IDENT.set(db.ANON)

def test_every_table_has_rls_enabled_and_forced():
    rows = OWN("SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind='r' ORDER BY relname")
    names = {r["relname"] for r in rows}
    assert {"users", "ports", "vessels", "containers", "items", "events"} <= names
    for r in rows:
        assert r["relrowsecurity"] and r["relforcerowsecurity"], r["relname"]

def test_every_table_has_policies():
    have = {r["tablename"] for r in OWN("SELECT DISTINCT tablename FROM pg_policies WHERE schemaname='public'")}
    assert {"users", "ports", "vessels", "containers", "items", "events"} <= have

def test_app_role_cannot_bypass_rls():
    r = OWN("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname='meena_app'")[0]
    assert not r["rolsuper"] and not r["rolbypassrls"]

def test_anonymous_sees_nothing():
    db.IDENT.set(db.ANON)
    for t in ["users", "ports", "vessels", "containers", "items", "events"]:
        assert db.q(f"SELECT 1 FROM {t} LIMIT 1") == [], t

def test_agent_sees_only_own_containers():
    total = OWN("SELECT count(*) n FROM containers")[0]["n"]
    own1 = OWN("SELECT count(*) n FROM containers c JOIN users u ON u.id=c.owner_id WHERE u.username='agent'")[0]["n"]
    own2 = OWN("SELECT count(*) n FROM containers c JOIN users u ON u.id=c.owner_id WHERE u.username='agent2'")[0]["n"]
    assert own1 > 0 and own2 > 0 and own1 + own2 <= total
    as_user("agent"); assert db.one("SELECT count(*) n FROM containers")["n"] == own1
    as_user("agent2"); assert db.one("SELECT count(*) n FROM containers")["n"] == own2
    as_user("officer"); assert db.one("SELECT count(*) n FROM containers")["n"] == total
    as_user("admin"); assert db.one("SELECT count(*) n FROM containers")["n"] == total

def test_items_and_events_follow_container_visibility():
    as_user("agent2")
    vis = {r["id"] for r in db.q("SELECT id FROM containers")}
    assert {r["container_id"] for r in db.q("SELECT container_id FROM items")} <= vis
    assert {r["container_id"] for r in db.q("SELECT container_id FROM events")} <= vis

def test_agent_cannot_touch_other_agents_container():
    other = OWN("SELECT c.id FROM containers c JOIN users u ON u.id=c.owner_id WHERE u.username='agent2' LIMIT 1")[0]["id"]
    as_user("agent")
    assert db.q("SELECT 1 FROM containers WHERE id=%s", (other,)) == []
    assert db.run("UPDATE containers SET status='in_yard' WHERE id=%s", (other,)) == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.run("INSERT INTO items(container_id,description) VALUES(%s,'sneaky')", (other,))

def test_agent_cannot_insert_container_for_someone_else():
    _, me = as_user("agent")
    other = OWN("SELECT id FROM users WHERE username='agent2'")[0]["id"]
    v = OWN("SELECT id, port_id FROM vessels LIMIT 1")[0]
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.run("INSERT INTO containers(number,ctype,vessel_id,port_id,owner_id) VALUES(%s,'20GP',%s,%s,%s)", (iso6346.make("RLS", 1), v["id"], v["port_id"], other))

def test_agent_cannot_release_or_hold():
    as_user("agent")
    mine = db.one("SELECT id FROM containers WHERE status IN ('discharged','in_yard') LIMIT 1")
    assert mine
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.run("UPDATE containers SET status='released' WHERE id=%s", (mine["id"],))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.run("UPDATE containers SET status='customs_hold' WHERE id=%s", (mine["id"],))

def test_only_admin_and_officer_record_decisions():
    iid = OWN("SELECT id FROM items WHERE compliance<>'clear' LIMIT 1")[0]["id"]
    as_user("agent")
    assert db.run("UPDATE items SET decision='cleared' WHERE id=%s", (iid,)) == 0
    as_user("officer")
    assert db.run("UPDATE items SET decision='cleared', decided_by='officer' WHERE id=%s", (iid,)) == 1

def test_events_are_append_only():
    as_user("admin")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.run("UPDATE events SET text='tampered'")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.run("DELETE FROM events")

def test_users_table_is_private_and_read_only():
    _, me = as_user("agent")
    assert [r["id"] for r in db.q("SELECT id FROM users")] == [me["id"]]
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.run("UPDATE users SET role='admin' WHERE id=%s", (me["id"],))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.run("DELETE FROM users")

def test_only_admin_writes_ports():
    as_user("officer")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.run("INSERT INTO ports(code,name) VALUES('XX','x')")
    assert db.run("UPDATE ports SET berths=1 WHERE id=1") == 0

def test_api_level_idor_agent2_cannot_read_agent1_container():
    other = OWN("SELECT c.id FROM containers c JOIN users u ON u.id=c.owner_id WHERE u.username='agent' LIMIT 1")[0]["id"]
    uid2 = OWN("SELECT id FROM users WHERE username='agent2'")[0]["id"]
    with TestClient(app) as c:
        c.cookies.set("sid", security.make_token(uid2, "agent"))
        assert c.get(f"/api/containers/{other}").status_code == 404
        assert c.patch(f"/api/containers/{other}", json={"status": "in_yard"}).status_code == 404
        assert c.post(f"/api/containers/{other}/items", json={"description": "xx"}).status_code == 404
        ids = {r["id"] for r in c.get("/api/containers?limit=200").json()["rows"]}
        assert other not in ids
        assert c.get("/api/dashboard").json()["total_containers"] == len(ids)

def test_set_role_is_transaction_local_no_identity_leak():
    as_user("admin"); db.q("SELECT 1 FROM containers")
    db.IDENT.set(db.ANON)
    assert db.q("SELECT 1 FROM containers LIMIT 1") == []

def test_column_level_update_privileges():
    as_user("admin")
    cid = db.one("SELECT id FROM containers LIMIT 1")["id"]
    for col, val in [("owner_id", 1), ("number", "'X'"), ("weight_kg", 1), ("vessel_id", 1)]:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.run(f"UPDATE containers SET {col}={val} WHERE id=%s", (cid,))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.run("UPDATE items SET container_id=container_id")

def test_concurrent_users_never_see_each_others_rows():
    from concurrent.futures import ThreadPoolExecutor
    ids = {n: OWN("SELECT id FROM users WHERE username=%s", (n,))[0]["id"] for n in ("agent", "agent2")}
    want = {n: OWN("SELECT count(*) n FROM containers WHERE owner_id=%s", (i,))[0]["n"] for n, i in ids.items()}
    with TestClient(app) as c:
        def hit(k):
            n = "agent" if k % 2 == 0 else "agent2"
            cl = TestClient(app)   # no lifespan: shares the pool opened by the outer client
            cl.cookies.set("sid", security.make_token(ids[n], "agent"))
            return n, len(cl.get("/api/containers?limit=500").json()["rows"])
        with ThreadPoolExecutor(8) as ex:
            res = list(ex.map(hit, range(40)))
    assert all(want[n] == cnt for n, cnt in res)
