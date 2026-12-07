import csv, io, json, os, re
from typing import Literal, Optional
from fastapi.concurrency import run_in_threadpool
from fastapi import Query, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field, field_validator
from . import compliance, db, iso6346, seed as seedmod
from .security import RateLimiter, hash_password, make_token, read_token, verify_password

DEMO = os.environ.get("DEMO_MODE", "1") == "1"
SECURE = os.environ.get("COOKIE_SECURE", "0") == "1"
from contextlib import asynccontextmanager
@asynccontextmanager
async def lifespan(_):
    db.migrate()
    with db.as_owner():
        seedmod.seed()
    yield
    db.close()
app = FastAPI(lifespan=lifespan, title="Port Cargo API", docs_url=None if os.environ.get("HIDE_DOCS") else "/api/docs", openapi_url=None if os.environ.get("HIDE_DOCS") else "/api/openapi.json", redoc_url=None)
rl = RateLimiter()
import psycopg

@app.exception_handler(psycopg.errors.InsufficientPrivilege)
async def _rls_denied(request, exc):
    return JSONResponse({"detail": "Blocked by database row-level security"}, status_code=403)

@app.exception_handler(psycopg.errors.UniqueViolation)
async def _dup(request, exc):
    return JSONResponse({"detail": "Already exists"}, status_code=409)


@app.middleware("http")
async def guard(request: Request, call_next):
    ip = (request.headers.get("x-real-ip") or (request.client.host if request.client else "x"))
    if not rl.allow("g:" + ip, 300, 60):
        return JSONResponse({"detail": "Too many requests"}, status_code=429)
    if request.method in ("POST", "PATCH", "PUT", "DELETE"):
        ct = request.headers.get("content-type", "")
        if request.method != "DELETE" and request.headers.get("content-length", "0") != "0" and "application/json" not in ct:
            return JSONResponse({"detail": "JSON only"}, status_code=415)
        origin, host = request.headers.get("origin"), request.headers.get("x-forwarded-host") or request.headers.get("host", "")
        if origin and origin.split("://")[-1] != host:
            return JSONResponse({"detail": "Bad origin"}, status_code=403)
    request.state.user = None
    d = read_token(request.cookies.get("sid", ""))
    if d:
        db.set_identity(None, "")
        u = await run_in_threadpool(lambda: db.one("SELECT * FROM auth_user(?)", (d["u"],)))
        if u:
            request.state.user = u
            db.set_identity(u["id"], u["role"])
    r = await call_next(request)
    r.headers["Cache-Control"] = "no-store"
    return r

def user(request: Request):
    u = getattr(request.state, "user", None)
    if not u: raise HTTPException(401, "Not signed in")
    return u
def need(*roles):
    def dep(u=Depends(user)):
        if u["role"] not in roles: raise HTTPException(403, "Your role cannot do this")
        return u
    return dep

def setcookie(resp: Response, u):
    resp.set_cookie("sid", make_token(u["id"], u["role"]), httponly=True, samesite="strict", secure=SECURE, max_age=28800, path="/")

class Login(BaseModel):
    username: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=1, max_length=200)

@app.post("/api/auth/login")
def login(b: Login, request: Request, resp: Response):
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "x")
    if not rl.allow("login:" + ip, 8, 300): raise HTTPException(429, "Too many attempts, wait a few minutes")
    row = db.one("SELECT * FROM auth_lookup(?)", (b.username,))
    ok = verify_password(b.password, row["pw"]) if row else verify_password(b.password, "scrypt$00$00")
    if not (row and ok): raise HTTPException(401, "Wrong username or password")
    setcookie(resp, row); return {"ok": True}

@app.post("/api/auth/demo/{role}")
def demo(role: Literal["admin", "officer", "agent"], request: Request, resp: Response):
    if not DEMO: raise HTTPException(404, "Not found")
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "x")
    if not rl.allow("demo:" + ip, 30, 300): raise HTTPException(429, "Slow down")
    u = db.one("SELECT * FROM auth_demo(?)", (role,))
    setcookie(resp, u); return {"ok": True}

@app.post("/api/auth/logout")
def logout(resp: Response):
    resp.delete_cookie("sid", path="/"); return {"ok": True}

@app.get("/api/me")
def me(u=Depends(user)): return {**u, "demo": DEMO}

@app.get("/api/health")
def health(): return {"ok": True}

@app.get("/api/dashboard")
def dashboard(u=Depends(user)):
    cstat = {r["status"]: r["n"] for r in db.q("SELECT status,count(*) n FROM containers GROUP BY status")}
    vstat = {r["status"]: r["n"] for r in db.q("SELECT status,count(*) n FROM vessels GROUP BY status")}
    per_port = db.q("SELECT p.code,p.name,p.name_ar,count(c.id) containers,coalesce(sum((c.status='customs_hold')::int),0) holds FROM ports p LEFT JOIN containers c ON c.port_id=p.id GROUP BY p.id ORDER BY containers DESC")
    flagged = db.one("SELECT count(*) n FROM items WHERE compliance!='clear' AND decision IS NULL")["n"]
    arrivals = db.q("SELECT v.id,v.name,v.status,v.eta,p.name port FROM vessels v JOIN ports p ON p.id=v.port_id WHERE v.status IN('scheduled','arrived') ORDER BY v.eta LIMIT 6")
    recent = db.q("SELECT e.at,e.text,e.actor AS \"by\",c.number FROM events e JOIN containers c ON c.id=e.container_id ORDER BY e.id DESC LIMIT 8")
    return {"containers": cstat, "vessels": vstat, "total_containers": sum(cstat.values()), "per_port": per_port, "open_flags": flagged, "arrivals": arrivals, "recent": recent}

@app.get("/api/ports")
def ports(u=Depends(user)):
    return db.q("SELECT p.*,(SELECT count(*) FROM vessels v WHERE v.port_id=p.id) vessels,(SELECT count(*) FROM containers c WHERE c.port_id=p.id) containers FROM ports p ORDER BY p.name")

@app.get("/api/vessels")
def vessels(status: Optional[Literal["scheduled","arrived","berthed","departed"]] = None, u=Depends(user)):
    sql = "SELECT v.*,p.name port,(SELECT count(*) FROM containers c WHERE c.vessel_id=v.id) containers FROM vessels v JOIN ports p ON p.id=v.port_id"
    return db.q(sql + (" WHERE v.status=?" if status else "") + " ORDER BY v.eta", (status,) if status else ())

class VesselIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    flag: str = Field(max_length=40, default="")
    kind: Literal["container","feeder","general cargo","bulk","tanker"] = "container"
    port_id: int
    eta: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}( \d{2}:\d{2}(:\d{2})?)?$")
    berth: str = Field(max_length=10, default="")
    @field_validator("name","flag","berth")
    @classmethod
    def clean(cls, v): return re.sub(r"[<>]", "", v).strip()

@app.post("/api/vessels", status_code=201)
def add_vessel(b: VesselIn, u=Depends(need("admin","agent"))):
    if not db.one("SELECT 1 x FROM ports WHERE id=?", (b.port_id,)): raise HTTPException(422, "Unknown port")
    vid = db.run("INSERT INTO vessels(name,flag,kind,port_id,eta,berth) VALUES(?,?,?,?,?,?)", (b.name, b.flag, b.kind, b.port_id, b.eta, b.berth))
    return {"id": vid}

class StatusIn(BaseModel):
    status: Literal["scheduled","arrived","berthed","departed"]

@app.patch("/api/vessels/{vid}")
def vessel_status(vid: int, b: StatusIn, u=Depends(need("admin","officer"))):
    if not db.one("SELECT 1 x FROM vessels WHERE id=?", (vid,)): raise HTTPException(404, "Vessel not found")
    if not db.run("UPDATE vessels SET status=? WHERE id=?", (b.status, vid)): raise HTTPException(403, "Not allowed")
    return {"ok": True}

@app.get("/api/containers")
def containers(q: str = Query("", max_length=40), status: Optional[str] = None, port_id: Optional[int] = None, limit: int = 60, offset: int = 0, u=Depends(user)):
    where, a = [], []
    if q: where.append("(c.number ILIKE ? OR v.name ILIKE ?)"); a += [f"%{q[:40]}%"] * 2
    if status:
        if status not in ("on_vessel","discharged","in_yard","customs_hold","released","gated_out"): raise HTTPException(422, "Bad status")
        where.append("c.status=?"); a.append(status)
    if port_id: where.append("c.port_id=?"); a.append(port_id)
    w = (" WHERE " + " AND ".join(where)) if where else ""
    total = db.one(f"SELECT count(*) n FROM containers c JOIN vessels v ON v.id=c.vessel_id{w}", a)["n"]
    rows = db.q(f"SELECT c.id,c.number,c.ctype,c.status,c.location,c.weight_kg,v.name vessel,p.name port,(SELECT count(*) FROM items i WHERE i.container_id=c.id AND i.compliance!='clear') flags FROM containers c JOIN vessels v ON v.id=c.vessel_id JOIN ports p ON p.id=c.port_id{w} ORDER BY c.id DESC LIMIT ? OFFSET ?", a + [min(max(limit,1),200), max(offset,0)])
    return {"total": total, "rows": rows}

@app.get("/api/containers/{cid}")
def container(cid: int, u=Depends(user)):
    c = db.one("SELECT c.*,v.name vessel,p.name port FROM containers c JOIN vessels v ON v.id=c.vessel_id JOIN ports p ON p.id=c.port_id WHERE c.id=?", (cid,))
    if not c: raise HTTPException(404, "Container not found")
    items = db.q("SELECT * FROM items WHERE container_id=?", (cid,))
    for i in items: i["matches"] = json.loads(i["matches"] or "[]")
    return {**c, "items": items, "events": db.q("SELECT at,text,actor AS \"by\" FROM events WHERE container_id=? ORDER BY id DESC", (cid,))}

class ContainerIn(BaseModel):
    number: str = Field(min_length=11, max_length=13)
    ctype: Literal["20GP","40GP","40HC","20RF","40RF"]
    seal: str = Field(max_length=20, default="", pattern=r"^[A-Za-z0-9-]*$")
    vessel_id: int
    weight_kg: int = Field(ge=0, le=40000)

@app.post("/api/containers", status_code=201)
def add_container(b: ContainerIn, u=Depends(need("admin","agent"))):
    num = b.number.upper().replace(" ", "")
    if not iso6346.valid(num): raise HTTPException(422, "Invalid container number (ISO 6346 check digit failed)")
    v = db.one("SELECT port_id FROM vessels WHERE id=?", (b.vessel_id,))
    if not v: raise HTTPException(422, "Unknown vessel")
    if db.one("SELECT 1 x FROM containers WHERE number=?", (num,)): raise HTTPException(409, "Container already registered")
    cid = db.run("INSERT INTO containers(number,ctype,seal,vessel_id,port_id,weight_kg,owner_id) VALUES(?,?,?,?,?,?,?)", (num, b.ctype, b.seal, b.vessel_id, v["port_id"], b.weight_kg, u["id"] if u["role"] == "agent" else None))
    db.run("INSERT INTO events(container_id,text,actor) VALUES(?,?,?)", (cid, "Container registered", u["username"]))
    return {"id": cid}

class CStatus(BaseModel):
    status: Literal["on_vessel","discharged","in_yard","customs_hold","released","gated_out"]
    location: str = Field(max_length=30, default="", pattern=r"^[A-Za-z0-9 _-]*$")

@app.patch("/api/containers/{cid}")
def move(cid: int, b: CStatus, u=Depends(need("admin","officer","agent"))):
    c = db.one("SELECT status FROM containers WHERE id=?", (cid,))
    if not c: raise HTTPException(404, "Container not found")
    if b.status in ("released","gated_out") and u["role"] == "agent": raise HTTPException(403, "Only customs or admin can release")
    if b.status in ("released","gated_out"):
        open_ = db.one("SELECT count(*) n FROM items WHERE container_id=? AND compliance!='clear' AND (decision IS NULL OR decision='rejected')", (cid,))["n"]
        if open_: raise HTTPException(409, f"{open_} flagged item(s) not cleared by a customs decision")
    if not db.run("UPDATE containers SET status=?,location=?,updated_at=now() WHERE id=?", (b.status, b.location or None, cid)):
        raise HTTPException(403, "Not allowed for this container")
    db.run("INSERT INTO events(container_id,text,actor) VALUES(?,?,?)", (cid, f"Status {c['status']} -> {b.status}", u["username"]))
    return {"ok": True}

class ItemIn(BaseModel):
    description: str = Field(min_length=2, max_length=200)
    hs_code: str = Field(max_length=14, default="", pattern=r"^[0-9. ]*$")
    qty: int = Field(ge=1, le=1_000_000, default=1)
    origin: str = Field(max_length=40, default="")
    @field_validator("description","origin")
    @classmethod
    def clean(cls, v): return re.sub(r"[<>]", "", v).strip()

@app.post("/api/containers/{cid}/items", status_code=201)
def add_item(cid: int, b: ItemIn, u=Depends(need("admin","agent"))):
    if not db.one("SELECT 1 x FROM containers WHERE id=?", (cid,)): raise HTTPException(404, "Container not found")
    res = compliance.check(b.description)
    iid = db.run("INSERT INTO items(container_id,description,hs_code,qty,origin,compliance,matches) VALUES(?,?,?,?,?,?,?)", (cid, b.description, b.hs_code, b.qty, b.origin, res["status"], json.dumps(res["matches"])))
    db.run("INSERT INTO events(container_id,text,actor) VALUES(?,?,?)", (cid, f"Item added: {b.description[:50]} ({res['status']})", u["username"]))
    if res["status"] != "clear": db.run("UPDATE containers SET status='customs_hold' WHERE id=? AND status!='on_vessel'", (cid,))
    return {"id": iid, "compliance": res}

class Check(BaseModel):
    description: str = Field(min_length=2, max_length=300)

@app.post("/api/compliance/check")
def check(b: Check, u=Depends(user)): return compliance.check(b.description)

@app.get("/api/rules")
def rules(u=Depends(user)): return compliance.DATA

@app.get("/api/holds")
def holds(u=Depends(need("admin","officer"))):
    rows = db.q("SELECT i.id,i.description,i.qty,i.origin,i.compliance,i.matches,i.decision,i.note,c.id container_id,c.number,v.name vessel FROM items i JOIN containers c ON c.id=i.container_id JOIN vessels v ON v.id=c.vessel_id WHERE i.compliance!='clear' ORDER BY (i.decision IS NOT NULL), i.id DESC LIMIT 200")
    for r in rows: r["matches"] = json.loads(r["matches"] or "[]")
    return rows

class Decision(BaseModel):
    decision: Literal["cleared","rejected"]
    note: str = Field(max_length=300, default="")

@app.post("/api/items/{iid}/decision")
def decide(iid: int, b: Decision, u=Depends(need("admin","officer"))):
    it = db.one("SELECT container_id,description FROM items WHERE id=?", (iid,))
    if not it: raise HTTPException(404, "Item not found")
    if not db.run("UPDATE items SET decision=?,decided_by=?,decided_at=now(),note=? WHERE id=?", (b.decision, u["username"], re.sub(r"[<>]", "", b.note), iid)):
        raise HTTPException(403, "Not allowed")
    db.run("INSERT INTO events(container_id,text,actor) VALUES(?,?,?)", (it["container_id"], f"Customs decision: {b.decision} - {it['description'][:40]}", u["username"]))
    return {"ok": True}

def _safe(v):
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in "=+-@" else s

@app.get("/api/export/containers.csv")
def export(u=Depends(user)):
    out = io.StringIO(); w = csv.writer(out)
    w.writerow(["number","type","status","vessel","port","location","weight_kg","flagged_items"])
    for r in db.q("SELECT c.number,c.ctype,c.status,v.name vessel,p.name port,c.location,c.weight_kg,(SELECT count(*) FROM items i WHERE i.container_id=c.id AND i.compliance!='clear') f FROM containers c JOIN vessels v ON v.id=c.vessel_id JOIN ports p ON p.id=c.port_id ORDER BY c.id"):
        w.writerow([_safe(x) for x in r.values()])
    return PlainTextResponse(out.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=containers.csv"})
