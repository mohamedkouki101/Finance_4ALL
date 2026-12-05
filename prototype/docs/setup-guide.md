# Setup guide

Works on Windows (PowerShell). Synthetic data only — no real money.

## 1. Tools
```powershell
winget install -e --id Git.Git
winget install -e --id Python.Python.3.12
```
Later (Fineract, PostgreSQL, Mifos Pay): Docker Desktop, a JDK, Android Studio.

## 2. Get the code
```powershell
git clone --recurse-submodules https://github.com/mohamedkouki101/Finance_4ALL.git
cd Finance_4ALL\prototype
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
```

## 3. Run the tests
```powershell
.venv\Scripts\python -m pytest
```

## 4. Run the backend and the Protection demo screen
```powershell
cd backend
$env:FINFORALL_DEMO_TOKENS="demo-baya:baya,demo-producer:producer,demo-shop:shopkeeper,demo-parent:parent,demo-new:newuser"
..\.venv\Scripts\python -m uvicorn api_gateway.app.main:create_app --factory --reload
```
- Demo screen: http://127.0.0.1:8000/demo/ — pick a persona, switch FR / ع, turn on "Pour toi".
- API docs: http://127.0.0.1:8000/docs

## 5. Regenerate the synthetic seed data (only if you change the generator)
```powershell
.venv\Scripts\python data\synthetic\generate_seed.py
```
Writes `data/synthetic/seed/` (personas, 320 transactions, JSON + CSV) and the Fit persona files. A test fails if the committed files differ from the generator.

## 6. PostgreSQL + Fineract (optional, Docker Desktop)
Fill `prototype/.env` from `.env.example` (random passwords; never commit `.env`), then from `prototype/`:
```powershell
docker compose --env-file .env -f infrastructure/docker-compose.yml up -d
```
- `postgres` (127.0.0.1:55432): FINFORALL app data. Set `FINFORALL_DATABASE_URL` and consents/suggestions/feedback survive restarts. Migrations run at start-up.
- `fineract` (https://localhost:8443, self-signed cert): the ledger, with its own database `fineract-db`. **First start takes ~10 minutes**; wait for `APACHE FINERACT IS READY` in `docker logs finforall-fineract-1`.
- Load the synthetic history into Fineract (REST only, re-runnable, a few minutes on a slow machine):
```powershell
cd backend
# load prototype/.env into the shell first (Git Bash: set -a; . ../.env; set +a)
..\.venv\Scripts\python -m mifos_integration.seed_loader
```
It adds TND, a simulated wallet product, a client + wallet per persona, the transactions (reversals as Fineract `undo`), a **read-only** service user for the backend, and saves user → account ids in Postgres.
- Then set `FINFORALL_ACTIVITY_SOURCE=fineract`: Fit suggestions are computed from the wallet history in Fineract, categorized by rules v1.
- Tests against Postgres: set `FINFORALL_TEST_DATABASE_URL` to a **separate** database (`finforall_test`); those tests wipe it.

## Known limitations
- Without `FINFORALL_DATABASE_URL`, data is kept in memory and a restart resets it.
- With the default `FINFORALL_ACTIVITY_SOURCE=personas`, activity comes from synthetic persona files (simulated).
- The Fineract Docker image is a dev/test image (not production-ready); TLS verification is off only for the local self-signed certificate.
- The demo screen is a stand-in until the Mifos Pay screen exists (C1). It loads its font from Google Fonts and falls back to system fonts offline.
