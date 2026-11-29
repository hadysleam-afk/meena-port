import os, tempfile
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "t.db")
from fastapi.testclient import TestClient
from app.main import app
from app import compliance, iso6346

def login(c, role):
    assert c.post("/api/auth/demo/" + role).status_code == 200

def test_iso():
    assert iso6346.valid("CSQU3054383") and not iso6346.valid("CSQU3054384") and not iso6346.valid("DROP TABLE")

def test_compliance():
    assert compliance.check("Consumer drones with cameras")["status"] == "restricted"
    assert compliance.check("طائرة مسيرة")["status"] == "restricted"
    assert compliance.check("Frozen chicken parts")["status"] == "prohibited"
    assert compliance.check("Ceramic tiles")["status"] == "clear"
    assert compliance.check("undrone")["status"] == "clear"

def test_auth_required_and_roles():
    with TestClient(app) as c:
        assert c.get("/api/dashboard").status_code == 401
        login(c, "agent")
        assert c.get("/api/dashboard").status_code == 200
        assert c.get("/api/holds").status_code == 403
        assert c.post("/api/auth/login", json={"username": "admin", "password": "x"}).status_code == 401

def test_bad_token_and_origin():
    with TestClient(app) as c:
        c.cookies.set("sid", "abc.def")
        assert c.get("/api/me").status_code == 401
        r = c.post("/api/auth/demo/admin", headers={"origin": "https://evil.example"})
        assert r.status_code == 403

def test_container_flow():
    with TestClient(app) as c:
        login(c, "agent")
        assert c.post("/api/containers", json={"number": "CSQU3054384", "ctype": "20GP", "vessel_id": 1, "weight_kg": 100}).status_code == 422
        r = c.post("/api/containers", json={"number": "CSQU3054383", "ctype": "20GP", "vessel_id": 1, "weight_kg": 1000})
        assert r.status_code == 201; cid = r.json()["id"]
        assert c.post("/api/containers", json={"number": "CSQU3054383", "ctype": "20GP", "vessel_id": 1, "weight_kg": 1}).status_code == 409
        r = c.post(f"/api/containers/{cid}/items", json={"description": "Camera drones"})
        assert r.json()["compliance"]["status"] == "restricted"
        assert c.patch(f"/api/containers/{cid}", json={"status": "released"}).status_code == 403
        c.cookies.clear(); login(c, "officer")
        assert c.patch(f"/api/containers/{cid}", json={"status": "released"}).status_code == 409
        iid = c.get(f"/api/containers/{cid}").json()["items"][0]["id"]
        assert c.post(f"/api/items/{iid}/decision", json={"decision": "cleared", "note": "permit seen (sample)"}).status_code == 200
        assert c.patch(f"/api/containers/{cid}", json={"status": "released"}).status_code == 200

def test_validation_and_csv():
    with TestClient(app) as c:
        login(c, "admin")
        assert c.get("/api/containers?status=bad").status_code == 422
        assert c.post("/api/vessels", json={"name": "X", "port_id": 1, "eta": "tomorrow"}).status_code == 422
        t = c.get("/api/export/containers.csv"); assert t.status_code == 200 and t.text.startswith("number,")
