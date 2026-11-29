import base64, hashlib, hmac, json, os, secrets, time

SECRET = os.environ.get("SECRET_KEY") or secrets.token_hex(32)  # random per start if not set
TTL = int(os.environ.get("SESSION_TTL", "28800"))

def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${h.hex()}"

def verify_password(pw: str, stored: str) -> bool:
    try:
        _, salt, h = stored.split("$")
        c = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(c.hex(), h)
    except Exception:
        return False

def _b(x: bytes) -> str: return base64.urlsafe_b64encode(x).decode().rstrip("=")
def _ub(s: str) -> bytes: return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))

def make_token(uid: int, role: str) -> str:
    body = _b(json.dumps({"u": uid, "r": role, "e": int(time.time()) + TTL}).encode())
    sig = _b(hmac.new(SECRET.encode(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"

def read_token(tok: str):
    try:
        body, sig = tok.split(".")
        good = _b(hmac.new(SECRET.encode(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, good): return None
        d = json.loads(_ub(body))
        return d if d["e"] > time.time() else None
    except Exception:
        return None

class RateLimiter:
    def __init__(self): self.hits = {}
    def allow(self, key: str, limit: int, window: int) -> bool:
        now = time.time()
        q = [t for t in self.hits.get(key, []) if now - t < window]
        ok = len(q) < limit
        if ok: q.append(now)
        self.hits[key] = q
        if len(self.hits) > 5000: self.hits = {k: v for k, v in self.hits.items() if v and now - v[-1] < window}
        return ok
