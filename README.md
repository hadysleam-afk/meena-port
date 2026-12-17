# Meena (مِينا) — port, vessel, container and cargo management

![Sign-in screen](docs/screenshots/login.png)

[![Live demo](https://img.shields.io/badge/live%20demo-meena--port.onrender.com-0f766e)](https://meena-port.onrender.com)
[![React](https://img.shields.io/badge/React-18-61dafb)](https://react.dev/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Python-009688)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-RLS-4169e1)](https://www.postgresql.org/)

A port operations system: ports, vessels, containers and cargo, with an import-compliance screen that flags goods Egypt restricts and a customs-hold queue that an officer clears before a container can be released.

**Live demo:** [meena-port.onrender.com](https://meena-port.onrender.com) — sample data; the free server sleeps, so the first load can take up to a minute.

---

## The problem

Import paperwork is where shipments stop. A container arrives, the shipping agent files the cargo description, and whether it clears or sits in the yard depends on a rule someone has to look up — drones, birds of prey, poultry parts, asbestos, used vehicles. When that check lives in someone's memory, a release decision is a guess.

Meena keeps the whole chain in one place: the port, the vessel, the container (with a real ISO 6346 check digit), its cargo, and a compliance result per item with the rule that matched and the authority to verify it against. A container with an open flag cannot be released until an officer records a decision.

---

## What it does

- **Ports, vessels, containers, cargo** — vessel status flow, container validation, cargo items, movement log.
- **Compliance screen** — each cargo description is checked against rule data and returns no match, permit required, or prohibited, with the rule and source link.
- **Customs-hold queue** — an officer clears or rejects flagged items; a container with an open flag cannot be released.
- **Roles** — admin, customs officer, shipping agent, each with a different view of the same data.
- **Dashboard and map** — Egypt port map, search, filters and formula-injection-safe CSV export.
- **Bilingual** — Arabic RTL first, with an English toggle.

### Security

- Secrets only from environment variables; nothing sensitive in the repository or the client bundle.
- scrypt password hashing, signed HttpOnly SameSite cookies, constant-time checks, login and global rate limits, a 100 KB body limit.
- Strict CSP, `X-Frame-Options`, `nosniff`, HSTS, no-referrer; origin check on writes; JSON only.
- **Row Level Security on all six tables**, forced, with every query running under a `NOBYPASSRLS` role and the user id set per transaction — 17 tests prove the policies.

---

## Stack

| Layer | Choice |
| --- | --- |
| Web | React (Vite), Arabic RTL and English |
| Gateway | Node.js — security headers, rate limits, body limits, static files, proxy |
| API | FastAPI (Python) with pydantic validation |
| Database | PostgreSQL with Row Level Security (Neon free tier) |
| Tests | pytest (API and RLS), `node --test` (gateway) |

---

## Run it locally

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r api/requirements.txt
cd web && npm install && npm run build && cd ..
export DATABASE_URL=postgresql://...            # any PostgreSQL 14+
cd gateway && PYTHON=../.venv/bin/python node server.js   # http://localhost:3000
```

Tests: `cd api && python -m pytest`, and `cd gateway && node --test`.

---

## Author

**Hady Sleam** — full-stack developer (Node.js, Laravel, SQL).

- GitHub: [@hadysleam-afk](https://github.com/hadysleam-afk)
- Portfolio: [hady-portfolio.pages.dev](https://hady-portfolio.pages.dev)
- LinkedIn: [hady-sleam](https://www.linkedin.com/in/hady-sleam/)

---

## Honest limits

- All data is sample data. The import compliance rules are samples built from public sources: they are **not official, not complete and not legal advice** — verify with the Egyptian Customs Authority and the relevant ministries.
- No live vessel data and no customs system integration.
- Demo accounts have random passwords; demo access is a switch (`DEMO_MODE`).
- RLS protects the data inside PostgreSQL, but the app has not had an external penetration test, and capacity numbers in the sample data are invented.
