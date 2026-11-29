# مِينا (Meena): port, vessel, container and cargo management

A portfolio project. Arabic (RTL) first, English toggle. **All data is sample data.** The import compliance rules are **samples** built from public sources and are **not official, not complete and not legal advice**: verify with the Egyptian Customs Authority and the relevant ministries.

## What it does
- Ports, vessels (status flow), containers (ISO 6346 check-digit validation), cargo items, movement log
- Compliance screen: each cargo description is checked against rule data (drones, birds of prey, poultry parts, asbestos, used vehicles, and more). Result: no match, permit needed, or prohibited, with the rule, the authority to verify and source links
- Customs-hold queue: an officer clears or rejects flagged items. A container with an open flag cannot be released
- Roles: admin, customs officer, shipping agent
- Dashboard, Egypt port map, search and filters, CSV export (formula-injection safe)

## Stack
React (Vite) front end, Node.js gateway (security headers, rate limit, body limit, static files, proxy), FastAPI core API (pydantic validation), SQLite.

## Security
- Secrets only from environment variables (`SECRET_KEY`); nothing sensitive in the repo or the client
- scrypt password hashing, signed HttpOnly SameSite=Strict cookies, constant-time checks
- Login rate limit, global rate limits at the gateway and the API, 100 KB body limit
- Strict CSP, X-Frame-Options, nosniff, HSTS, no-referrer; origin check on writes; JSON only
- Parameterised SQL everywhere, strict input validation, per-role access
- Demo accounts have random unknown passwords; demo access is a switch (`DEMO_MODE`)
- `npm audit` and `pip-audit` clean at release time

## Run
```
python -m venv .venv && . .venv/bin/activate && pip install -r api/requirements.txt
cd web && npm install && npm run build && cd ..
cd gateway && PYTHON=../.venv/bin/python node server.js     # http://localhost:3000
```
Tests: `cd api && python -m pytest`, `cd gateway && node --test`.

## Honest limits
No live vessel data, no customs system integration, no real users. Free hosting resets data on redeploy. Capacity numbers are invented.
