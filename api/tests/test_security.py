import os, tempfile, time
os.environ["SECRET_KEY"] = "test-secret-not-real"
from fastapi.testclient import TestClient
from app.main import app
from app import security, db

def OWN(sql, many=False):
    with db.as_owner():
        return db.q(sql) if many else db.one(sql)

def demo(c, role):
    assert c.post("/api/auth/demo/" + role).status_code == 200

def test_every_data_route_needs_login():
    with TestClient(app) as c:
        for p in ["/api/dashboard", "/api/ports", "/api/vessels", "/api/containers", "/api/containers/1", "/api/rules", "/api/holds", "/api/export/containers.csv", "/api/me"]:
            assert c.get(p).status_code == 401, p

def test_tampered_and_expired_tokens_rejected():
    tok = security.make_token(1, "admin")
    body, sig = tok.split(".")
    assert security.read_token(tok) is not None
    assert security.read_token(body + "." + sig[:-2] + "AA") is None
    assert security.read_token(body + "x." + sig) is None
    old = security.TTL; security.TTL = -5
    expired = security.make_token(1, "admin"); security.TTL = old
    assert security.read_token(expired) is None
    with TestClient(app) as c:
        c.cookies.set("sid", expired)
        assert c.get("/api/me").status_code == 401

def test_role_cannot_be_forged_in_cookie():
    # role inside the token is ignored: the server reads the role from the database
    with TestClient(app) as c:
        demo(c, "agent")
        forged = security.make_token(OWN("SELECT id FROM users WHERE username='agent'")["id"], "admin")
        c.cookies.set("sid", forged)
        assert c.get("/api/me").json()["role"] == "agent"
        assert c.get("/api/holds").status_code == 403

def test_agent_cannot_decide_or_release():
    with TestClient(app) as c:
        demo(c, "agent")
        assert c.post("/api/items/1/decision", json={"decision": "cleared"}).status_code == 403
        assert c.patch("/api/vessels/1", json={"status": "departed"}).status_code == 403

def test_sql_injection_strings_are_inert():
    with TestClient(app) as c:
        demo(c, "admin")
        n = c.get("/api/containers").json()["total"]
        r = c.get("/api/containers", params={"q": "' OR 1=1; DROP TABLE users;--"})
        assert r.status_code == 200 and r.json()["total"] == 0
        assert c.get("/api/containers", params={"status": "x' OR '1'='1"}).status_code == 422
        assert c.get("/api/containers/1%20OR%201=1").status_code == 422
        assert c.get("/api/containers").json()["total"] == n
        assert OWN("SELECT count(*) n FROM users")["n"] == 4

def test_login_injection_and_bad_input():
    with TestClient(app) as c:
        assert c.post("/api/auth/login", json={"username": "admin' --", "password": "x"}).status_code == 422
        assert c.post("/api/auth/login", json={"username": "admin", "password": "x" * 500}).status_code == 422
        assert c.post("/api/auth/login", content=b"not json", headers={"content-type": "application/json"}).status_code == 422

def test_html_is_stripped_from_text_fields():
    with TestClient(app) as c:
        demo(c, "admin")
        from app import iso6346
        r = c.post("/api/containers", json={"number": iso6346.make("TST", 77), "ctype": "20GP", "vessel_id": 1, "weight_kg": 10})
        cid = r.json()["id"]
        c.post(f"/api/containers/{cid}/items", json={"description": "<script>alert(1)</script>Tiles", "origin": "<img src=x onerror=1>"})
        items = c.get(f"/api/containers/{cid}").json()["items"]
        assert "<" not in items[0]["description"] and "<" not in items[0]["origin"]

def test_seal_and_location_patterns_enforced():
    with TestClient(app) as c:
        demo(c, "admin")
        assert c.post("/api/containers", json={"number": "CSQU3054383", "ctype": "20GP", "seal": "<x>", "vessel_id": 1, "weight_kg": 1}).status_code in (422, 409)
        assert c.patch("/api/containers/1", json={"status": "in_yard", "location": "<script>"}).status_code == 422

def test_non_json_write_rejected_and_cross_origin_blocked():
    with TestClient(app) as c:
        demo(c, "admin")
        assert c.post("/api/compliance/check", content="description=drone", headers={"content-type": "application/x-www-form-urlencoded"}).status_code == 415
        assert c.post("/api/compliance/check", json={"description": "drone"}, headers={"origin": "https://evil.example"}).status_code == 403

def test_csv_formula_injection_neutralised():
    from app.main import _safe
    assert _safe("=cmd|' /C calc'!A0").startswith("'")
    assert _safe("+1") .startswith("'") and _safe("@x").startswith("'") and _safe("-2").startswith("'")
    assert _safe("MSCU1234567") == "MSCU1234567"

def test_login_rate_limit_and_cookie_flags():
    with TestClient(app) as c:
        codes = [c.post("/api/auth/login", json={"username": "admin", "password": "wrong"}, headers={"x-real-ip": "9.9.9.9"}).status_code for _ in range(10)]
        assert codes[:8] == [401] * 8 and codes[8] == 429
        r = c.post("/api/auth/demo/admin")
        ck = r.headers["set-cookie"].lower()
        assert "httponly" in ck and "samesite=strict" in ck

def test_passwords_are_hashed_and_secret_not_leaked():
    rows = OWN("SELECT pw FROM users", many=True)
    assert all(r["pw"].startswith("scrypt$") for r in rows)
    with TestClient(app) as c:
        demo(c, "admin")
        blob = c.get("/api/me").text + c.get("/api/rules").text + c.get("/api/dashboard").text
        assert "test-secret-not-real" not in blob and "scrypt$" not in blob

def test_rules_are_flagged_sample_not_official():
    with TestClient(app) as c:
        demo(c, "agent")
        d = c.get("/api/rules").json()
        assert "not official" in d["disclaimer_en"].lower()
        assert c.post("/api/compliance/check", json={"description": "tiles"}).json()["note"].startswith("Keyword screening only")
