# مِينا (Meena): port, vessel, container and cargo management

A portfolio project. Arabic (RTL) first, English toggle. **All data is sample data.** The import compliance rules are **samples** built from public sources and are **not official, not complete and not legal advice**: verify with the Egyptian Customs Authority and the relevant ministries.

## What it does
- Ports, vessels (status flow), containers (ISO 6346 check-digit validation), cargo items, movement log
- Compliance screen: each cargo description is checked against rule data (drones, birds of prey, poultry parts, asbestos, used vehicles, and more). Result: no match, permit needed, or prohibited, with the rule, the authority to verify and source links
- Customs-hold queue: an officer clears or rejects flagged items. A container with an open flag cannot be released
- Roles: admin, customs officer, shipping agent
- Dashboard, Egypt port map, search and filters, CSV export (formula-injection safe)

## Stack
React (Vite) front end, Node.js gateway (security headers, rate limit, body limit, static files, proxy), FastAPI core API (pydantic validation), PostgreSQL with Row Level Security (hosted on Neon free tier; tests run on a local real PostgreSQL).

## Security
- Secrets only from environment variables (`SECRET_KEY`); nothing sensitive in the repo or the client
- scrypt password hashing, signed HttpOnly SameSite=Strict cookies, constant-time checks
- Login rate limit, global rate limits at the gateway and the API, 100 KB body limit
- Strict CSP, X-Frame-Options, nosniff, HSTS, no-referrer; origin check on writes; JSON only
- **Row Level Security (real, PostgreSQL):** RLS is enabled and FORCED on all 6 tables (users, ports, vessels, containers, items, events). The API connects as the database owner but every query runs under `SET LOCAL ROLE meena_app`, a role with NOBYPASSRLS, with the user id and role set per transaction. Policies: an agent sees and edits only containers it owns (items and events follow); only officer/admin release or hold containers and record decisions; only admin writes ports/vessels; events are append-only; users see only themselves; anonymous sees nothing. 17 tests prove this (`api/tests/test_rls.py`).
- `SECRET_KEY` and `DATABASE_URL` live only in the server environment variables (Render), never in the repo, the client bundle or logs
- Parameterised SQL everywhere, strict input validation, per-role access
- Demo accounts have random unknown passwords; demo access is a switch (`DEMO_MODE`)
- `npm audit` and `pip-audit` clean at release time

## Run
```
python -m venv .venv && . .venv/bin/activate && pip install -r api/requirements.txt
cd web && npm install && npm run build && cd ..
export DATABASE_URL=postgresql://...   # any PostgreSQL 14+ (e.g. free Neon)
cd gateway && PYTHON=../.venv/bin/python node server.js     # http://localhost:3000
```
Tests: `cd api && python -m pytest`, `cd gateway && node --test`.

## Credit
Built by Hady Sleam.

## Honest limits
No live vessel data, no customs system integration, no real users. Demo data is re-seeded only when the database is empty; the free database sleeps when idle, so the first request can be slow. RLS protects data inside PostgreSQL, but the app is still a demo and has not had an external penetration test. Capacity numbers are invented.
