import json, os, re
_P = os.path.join(os.path.dirname(__file__), "rules.json")
DATA = json.load(open(_P, encoding="utf-8"))
RULES = DATA["rules"]
ORDER = {"clear": 0, "restricted": 1, "prohibited": 2}

def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower()).strip()

def check(description: str) -> dict:
    t = _norm(description or "")
    matches = []
    for r in RULES:
        for k in r["keywords"]:
            kk = k.lower()
            hit = (kk in t) if re.search(r"[\u0600-\u06FF]", kk) else re.search(r"(?<![a-z0-9])" + re.escape(kk) + r"(?![a-z0-9])", t)
            if hit:
                matches.append({k2: r[k2] for k2 in ("id", "category", "action", "reason", "authority", "sources")} | {"matched": k})
                break
    status = "clear"
    for m in matches:
        if ORDER[m["action"]] > ORDER[status]: status = m["action"]
    return {"status": status, "matches": matches, "disclaimer": DATA["disclaimer_en"], "disclaimer_ar": DATA["disclaimer_ar"],
            "note": "Keyword screening only. 'clear' does NOT mean the goods are legal to import."}
