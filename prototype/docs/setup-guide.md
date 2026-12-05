# FINFORALL setup guide

Local prototype only: synthetic data, no real money, not a production or regulated system. Works on Windows (PowerShell).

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

## 4. Fineract (ledger) in Docker

**Status: implemented (local).** Apache Fineract **1.16.1** plus its own PostgreSQL run in Docker.
It's reachable from this PC only, at `http://localhost:8090/fineract-provider/api/v1/`.

### Prerequisites
- Docker Desktop running (Windows). From WSL, either enable *Settings → Resources → WSL Integration*
  or call `docker.exe` / run the commands below in PowerShell.
- About 2 GB of free RAM for Fineract. The first build downloads about 470 MB (the Apache release binary).

### First start
```powershell
cd Finance_4ALL\prototype
copy .env.example .env      # then replace every change-me with a long random value
docker compose -f infrastructure/docker-compose.yml --env-file .env up -d --build
```
On first start Fineract creates its schema, which takes 1–3 minutes. Check that it's up:
```powershell
curl http://localhost:8090/fineract-provider/actuator/health
# {"status":"UP",...}
```

### Calling the API
Every request needs the tenant header and HTTP Basic auth:
```powershell
curl -u mifos:password -H "Fineract-Platform-TenantId: default" `
  http://localhost:8090/fineract-provider/api/v1/offices
```
- **Tenant:** `default`
- **Admin user:** `mifos` / `password`. This is Fineract's built-in default and is publicly known.
  That's acceptable only because the port is bound to `127.0.0.1`. Change it before exposing Fineract
  anywhere else, and never give these admin credentials to the mobile app, the LLM, or logs
  (see CLAUDE.md §9). The backend should get its own least-privilege Fineract user.

### Everyday commands (run from `prototype/`)
| Task | Command |
|---|---|
| Start | `docker compose -f infrastructure/docker-compose.yml --env-file .env up -d` |
| Stop (keeps data) | `docker compose -f infrastructure/docker-compose.yml --env-file .env down` |
| Logs | `docker compose -f infrastructure/docker-compose.yml --env-file .env logs -f fineract` |
| **Wipe all Fineract data** | `docker compose -f infrastructure/docker-compose.yml --env-file .env down -v` |

`.env` passwords are only applied when the database volume is first created. If you change them later,
wipe the volume with `down -v`; otherwise Fineract can't log in to its database.

### How it's built and why
| Choice | Reason |
|---|---|
| Built from the Apache **release binary** (`fineract/Dockerfile`, SHA-512 checked) | Docker Hub's `apache/fineract` has only per-commit development images, with no release tags. Pinning a release keeps every machine and the demo on the same version. |
| Runtime image `azul/zulu-openjdk-alpine:25-jre-headless` | The same base image Fineract 1.16.1's own build uses |
| Separate `fineract-db` container, **no host port** | Fineract owns its database. FINFORALL must never read or write it directly; it uses the REST API only. |
| Plain HTTP on `127.0.0.1` | Upstream uses a self-signed HTTPS certificate that local clients would have to trust. Local-only HTTP avoids that. **Not suitable for LAN or internet hosting.** |
| Host port **8090** | Port 8080 is used by the Mifos Pay web dev server |
| Tenant timezone `Africa/Tunis` | The upstream default is `Asia/Kolkata` |
| `fineract/postgres-init/01-init.sh` | Copied unchanged from Fineract 1.16.1 (Apache-2.0): creates the `fineract_tenants` and `fineract_default` databases |

Upstream reference: `docker-compose-postgresql.yml` and `config/docker/` at tag `1.16.1` in
<https://github.com/apache/fineract>.

### Known limitations
- Single node, no backups, HTTP only. Not for production or for hosting beyond this PC.
- Synthetic personas are loaded through the REST API with the seed loader (section 5).
- Mifos Pay still points at the public demo server until `app-profile/app.yaml` is switched
  (desktop/web: `http://localhost:8090/`; Android emulator: `http://10.0.2.2:8090/`, which may also need a cleartext-traffic exception).

## 5. App PostgreSQL + synthetic history in Fineract (optional, Docker Desktop)
Fill `prototype/.env` from `.env.example` (random passwords; never commit `.env`), then from `prototype/`:
```powershell
docker compose --env-file .env -f infrastructure/docker-compose.yml up -d
```
- `postgres` (127.0.0.1:55432): FINFORALL app data. Set `FINFORALL_DATABASE_URL` and consents/suggestions/feedback survive restarts. Migrations run at start-up.
- `fineract` (http://localhost:8090, see section 4): the ledger, with its own database `fineract-db`. Wait until the health check answers `UP` before loading data.
- Load the synthetic history into Fineract (REST only, re-runnable, a few minutes on a slow machine):
```powershell
cd backend
# load prototype/.env into the shell first (Git Bash: set -a; . ../.env; set +a)
..\.venv\Scripts\python -m mifos_integration.seed_loader
```
It adds TND, a simulated wallet product, a client + wallet per persona, the transactions (reversals as Fineract `undo`), a **read-only** service user for the backend, and saves user → account ids in Postgres.
- Then set `FINFORALL_ACTIVITY_SOURCE=fineract`: Fit suggestions are computed from the wallet history in Fineract, categorized by rules v1.
- Tests against Postgres: set `FINFORALL_TEST_DATABASE_URL` to a **separate** database (`finforall_test`); those tests wipe it.

## 6. Run the backend (API gateway) and the demo screens
```powershell
cd backend
$env:FINFORALL_DEMO_TOKENS="demo-baya:baya,demo-producer:producer,demo-shop:shopkeeper,demo-parent:parent,demo-new:newuser"
..\.venv\Scripts\python -m uvicorn api_gateway.app.main:create_app --factory --reload
```
- Demo screen: http://127.0.0.1:8000/demo/ — pick a persona, switch FR / ع, turn on "Pour toi".
- API docs: http://127.0.0.1:8000/docs

The gateway serves **every dimension** in one app (`api_gateway/app/modules.py`): notifications and security (4), protected purchase, rewards and payment reminders (2), USSD and access preferences (1), AUTONOMY (5-6) and Fit (3). With `FINFORALL_ENV=dev` it also serves the demo pages:
- http://127.0.0.1:8000/demo/ (Protection, dimension 3)
- http://127.0.0.1:8000/ussd-simulator (USSD phone, dimension 1; demo PIN in `backend/ussd/seed.py`)
- http://127.0.0.1:8000/autonomy-demo/ (Lab and mentor, dimensions 5-6)

Set `USSD_GATEWAY_TOKEN` for `POST /api/v1/ussd`, and `DATABASE_URL` (SQLAlchemy URL) to keep the modules' data in one database; empty means a dev SQLite file per module in the current folder. `FINFORALL_MODULES=none` serves dimension 3 only.

## 7. Regenerate the synthetic seed data (only if you change the generator)
```powershell
.venv\Scripts\python data\synthetic\generate_seed.py
```
Writes `data/synthetic/seed/` (personas, 320 transactions, JSON + CSV) and the Fit persona files. A test fails if the committed files differ from the generator.

## 8. Mifos Pay (wallet app)

**Status: upstream app, runs unmodified** (currently against the public Mifos demo server).
Open `prototype/mobile/mifos-pay` in Android Studio with JDK 17 and run `cmp-desktop`, `cmp-android` or `cmp-web-js`.
Or, from PowerShell in that folder: `.\gradlew.bat :cmp-desktop:jvmRun`.

## Known limitations
- Without `FINFORALL_DATABASE_URL`, data is kept in memory and a restart resets it.
- With the default `FINFORALL_ACTIVITY_SOURCE=personas`, activity comes from synthetic persona files (simulated).
- Fineract is local-only plain HTTP (see section 4). Not for LAN or internet hosting.
- The demo screen is a stand-in until the Mifos Pay screen exists (C1). It loads its font from Google Fonts and falls back to system fonts offline.
