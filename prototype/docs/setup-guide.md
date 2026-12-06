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

**Status: implemented (local).** Apache Fineract (a pinned **develop** build) with the Mifos
**self-service plugins**, its own PostgreSQL, and **Mailpit** (a simulated email inbox) run in Docker.
It's reachable from this PC only, at `http://localhost:8090/fineract-provider/api/v1/`.

### Prerequisites
- Docker Desktop running (Windows). From WSL, either enable *Settings → Resources → WSL Integration*
  or call `docker.exe` / run the commands below in PowerShell.
- About 3 GB of free RAM for Fineract. The first build downloads the Fineract image (about 600 MB).

### First start
```powershell
cd Finance_4ALL\prototype
copy .env.example .env      # then replace every change-me with a long random value
docker compose -f infrastructure/docker-compose.yml --env-file .env up -d --build
```
On first start Fineract creates its schema and the plugin runs its migrations, which takes 1–3 minutes. Check that it's up:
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
| Simulated email inbox | open <http://localhost:8025> |
| **Wipe all Fineract data** | `docker compose -f infrastructure/docker-compose.yml --env-file .env down -v` |

`.env` passwords are only applied when the database volume is first created. If you change them later,
wipe the volume with `down -v`; otherwise Fineract can't log in to its database.

### How it's built and why
| Choice | Reason |
|---|---|
| `apache/fineract` **develop** build `23c0f7f3b8`, pinned by digest (`fineract/Dockerfile`) | Mifos Pay logs in through the self-service API (`/self/...`). Fineract core no longer has it (1.16.1 returns 404); it moved to Mifos's [`selfservice-plugin`](https://github.com/openMF/selfservice-plugin), which is built and tested against Fineract develop, not 1.16.1. |
| `selfservice-plugin` + `savings-plugin` snapshot JARs in `/app/plugins`, pinned by exact file name and SHA-256 | No releases exist, only dated snapshots on Mifos's Artifactory. The plugin needs `savings-plugin` to start. |
| `SPRING_MAIN_ALLOW_BEAN_DEFINITION_OVERRIDING=true`, `-Xmx2G` | As in the plugin's own compose file: it replaces some Fineract beans |
| `mailpit` service (pinned), UI on `127.0.0.1:8025` | The plugin always emails a one-time code to confirm a sign-up, with no switch to skip it. Mailpit catches that mail locally (**simulated**, nothing is delivered). |
| Separate `fineract-db` container, **no host port** | Fineract owns its database. FINFORALL must never read or write it directly; it uses the REST API only. |
| Plain HTTP on `127.0.0.1` | Upstream uses a self-signed HTTPS certificate that local clients would have to trust. Local-only HTTP avoids that. **Not suitable for LAN or internet hosting.** |
| Host port **8090** | Port 8080 is used by the Mifos Pay web dev server |
| Tenant timezone `Africa/Tunis` | The upstream default is `Asia/Kolkata` |
| `fineract/postgres-init/01-init.sh` | Copied unchanged from Fineract 1.16.1 (Apache-2.0): creates the `fineract_tenants` and `fineract_default` databases |

Upstream references: `docker-compose-postgresql.yml` and `config/docker/` in <https://github.com/apache/fineract>,
and `docker-compose.yml` in <https://github.com/openMF/selfservice-plugin>.

**Upgrading** (e.g. to pick up plugin fixes): choose a newer `apache/fineract` commit tag and its digest
(Docker Hub), plus newer `selfservice-plugin` / `savings-plugin` snapshot files and their SHA-256
(`https://mifos.jfrog.io/artifactory/api/storage/libs-snapshot-local/community/mifos/<plugin>/1.16.0-SNAPSHOT/`).
Update `fineract/Dockerfile`, then wipe and reload (`down -v`, `up -d --build`, seed loader).

### Known limitations
- Single node, no backups, HTTP only. Not for production or for hosting beyond this PC.
- Fineract develop and the plugins are **not official releases**. They are pinned, but a newer pin can change behaviour.
- The plugin's onboarding steps are Spanish-labelled and KYC-oriented (built for another deployment).
  The seed loader skips them by having staff activate the synthetic logins.
- Mifos Pay sends a hard-coded staff login (`mifos:password`) to the staff API (upstream
  `InstanceConfigManager`/`InstanceNetworkConfigBridge`). That conflicts with CLAUDE.md §9, so it is acceptable
  only on this local, synthetic setup. **Open issue:** replace it before anything leaves this PC.

## 1b. Synthetic seed data

**Status: implemented (local, synthetic).** Run from `prototype/data/synthetic` while Fineract and Mailpit are up:
```bash
python3 -m finforall_seed.load               # history ends today
python3 -m finforall_seed.load --dry-run     # only write out/plan.json + out/expected_totals.json
```
Through the REST API only, the loader creates:
- TND currency, the payment type `Cash agent (simulated)`, and the product `FINFORALL Wallet (synthetic)`
- 17 clients with wallets: 4 personas, 10 merchants, and 3 counterparties (`externalId` = `SYN-...`)
- 418 transactions over 365 days (deterministic for a given seed and end date)
- one wallet login per persona: self-service sign-up → code read from Mailpit → confirm → staff activate,
  then each login is checked with `self/authentication`. Passwords go to `prototype/.env` as `SEED_PASSWORD_<USER>`.

It is safe to rerun: setup, clients, and logins are looked up before creation, and transactions are only
loaded into wallets that have none. To reload everything: `down -v`, `up -d`, then run the loader again.

| Login | Persona (synthetic) | Fineract client id = FINFORALL `user_id` |
|---|---|---|
| `baya` | seasonal farm worker, Kairouan (223 transactions) | 1 |
| `hedi` | small producer, milk + olive oil (173 transactions) | 2 |
| `nour` | new user, 14-day history | 3 |
| `amel` | empty history | 4 |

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

**Demo alerts (simulated, dev only).** A fresh backend has no activity, so the app's Alertes tab is empty. With `FINFORALL_ENV=dev` and `$env:FINFORALL_DEMO_ALERTS="1"`, start-up replays the dimension-4 demo scenario for the demo user `baya` through the real rules (`product_services/notifications/dev_seed.py`):
- receipts;
- the weekly-budget and large-expense threshold alerts;
- a failed transfer;
- one pending "C'était vous ?" security alert.

It runs once per user (a restart adds nothing). Other users keep their empty state.

## 7. Regenerate the synthetic seed data (only if you change the generator)
```powershell
.venv\Scripts\python data\synthetic\generate_seed.py
```
Writes `data/synthetic/seed/` (personas, 320 transactions, JSON + CSV) and the Fit persona files. A test fails if the committed files differ from the generator.

## 8. Mifos Pay (wallet app)

**Status: upstream app with a small FINFORALL change** (branch `finforall/local-fineract`): it uses the local
Fineract (`http://10.0.2.2:8090/`, tenant `default`) instead of the public Mifos demo server.

| File | Change |
|---|---|
| `app-profile/app.yaml` (+ generated `AppAccessPoints.kt`, relay allowlists) | `main` / `selfservice` access points → `http://10.0.2.2:8090/`, tenant `default` |
| `core/network/.../InstanceConfigManager.kt` | The default server instance. This one is what the app actually uses at runtime; it overrides `app.yaml`. |
| `cmp-android/src/debug/res/xml/network_security_config.xml` | **Debug builds only:** plain HTTP allowed for `10.0.2.2` and `localhost`. Release builds stay HTTPS-only. |
| `cmp-android/src/debug/AndroidManifest.xml` | **Debug builds only:** declares `ACCESS_LOCAL_NETWORK`. Android 17 (the app targets SDK 37) silently drops app traffic to local addresses such as `10.0.2.2` without it, which shows up as a login *connect timeout*. |

`10.0.2.2` is this PC as seen from the **Android emulator**. A physical phone can't reach it, because
Fineract listens on `127.0.0.1` only; that needs a LAN setup (not done).

Build and install from PowerShell in `prototype/mobile/mifos-pay` (JDK 17):
```powershell
.\gradlew.bat :cmp-android:assembleDemoDebug
adb install -r cmp-android\build\outputs\apk\demo\debug\cmp-android-demo-debug.apk
adb shell pm grant org.mifospay android.permission.ACCESS_LOCAL_NETWORK   # once per install
```
The app doesn't ask for that permission itself (upstream code), so grant it with `adb` as above.
The build reruns `syncForkConfig`, which rewrites about 15 unrelated files with Windows line endings only.
Discard those with `git checkout -- <file>` (`git diff --ignore-cr-at-eol --stat` shows the real changes).
The desktop app (`:cmp-desktop:run`) crashes after login because of an upstream bug; use Android.

## Known limitations
- Without `FINFORALL_DATABASE_URL`, data is kept in memory and a restart resets it.
- With the default `FINFORALL_ACTIVITY_SOURCE=personas`, activity comes from synthetic persona files (simulated).
- Fineract is local-only plain HTTP (see section 4). Not for LAN or internet hosting.
- The demo screen is a stand-in until the Mifos Pay screen exists (C1). It loads its font from Google Fonts and falls back to system fonts offline.
