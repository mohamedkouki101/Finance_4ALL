# Merge guide: Dimension 3 (Fit — insurance discovery)

Branch: `feature/3-fit-insurance` · Owner: point 3 · Keep this file updated on every change to the branch.

## Changelog

| Date | Change |
|---|---|
| 2026-12-05 | v1: SDD specs (`specs/`), Fit backend (catalog, compare, consent, suggestions, feedback), web demo screen `/demo/`, synthetic seed data (320 txns), PostgreSQL storage, Fineract adapter + seed loader + read-only service user, rule-based categorization v1, CI workflow. 478 tests (468 + 10 that need PostgreSQL). |

## 1. What this branch adds

### New files (cannot conflict)
| Path | What |
|---|---|
| `specs/` | Spec-driven development: `README.md`, `mission/`, `techstack/`, `roadmap/`, `features/fit-insurance-discovery.md` |
| `.github/` | `workflows/tests.yml` (pytest + postgres on every PR), `pull_request_template.md` |
| `prototype/backend/api_gateway/` | FastAPI app: `main.py` (`create_app`), `config.py`, middleware (auth, error envelope, idempotency), routes `system`, `consents`, `insurance` |
| `prototype/backend/product_services/insurance/` | Fit feature: `rules.py`, `messages.py` (FR/AR), `catalog.py`, `activity.py`, `service.py`, `store.py` |
| `prototype/backend/product_services/consents/` | Consent store (purposes `insurance_personalization`, `cashflow_headsup`) |
| `prototype/backend/mifos_integration/` | `client.py` (Fineract REST), `transactions.py` (read wallet history), `seed_loader.py` (loads the seed via REST) |
| `prototype/backend/ai_engine/transaction_categorization/rules.py` | Rule-based categorization v1 (versioned, `uncategorized` allowed) |
| `prototype/backend/storage/` | PostgreSQL helper, migration runner, Pg stores |
| `prototype/database/migrations/001_initial.sql`, `002_user_account_map.sql` | Fit tables + user → Fineract account ids (ids only, never balances) |
| `prototype/data/synthetic/` | `generate_seed.py`, `seed/`, `personas/`, `insurance_catalog.json` |
| `prototype/web-demo/` | Demo screen (stand-in until the Mifos Pay screen exists) |
| `prototype/tests/{api,ai,data,integration,product/insurance,storage}/`, `prototype/pytest.ini` | Tests |
| `prototype/backend/requirements*.txt` | `fastapi`, `uvicorn`, `psycopg[binary]`; dev: `pytest`, `httpx2` |
| `prototype/docs/architecture.drawio`, `prototype/docs/merge-dimension-3.md` | Diagram + this file |

### Shared files modified (conflicts expected)
| File | Change | If it conflicts |
|---|---|---|
| `.gitignore` | Full list (secrets, Python, Gradle, node, data, IDE, logs) | Keep **all** lines from both sides. Keep `!.env.example` |
| `prototype/.env.example` | Fit block: `FINFORALL_DEMO_TOKENS`, `POSTGRES_*`, `FINFORALL_DATABASE_URL`, `FINFORALL_ACTIVITY_SOURCE`, `FINERACT_*` | Keep both sides. Keep **one** copy of `FINERACT_DB_PASSWORD` and `FINERACT_MASTER_PASSWORD` |
| `prototype/infrastructure/docker-compose.yml` | `postgres` (app DB, 127.0.0.1:55432) + a Fineract from Docker Hub | **Keep main's Fineract** (`fineract-db` + `fineract` 1.16.1 built from the release, HTTP 127.0.0.1:8090). Add only this branch's `postgres` service and the `pgdata` volume. Delete `infrastructure/config/fineract-db/` (duplicate of `infrastructure/fineract/postgres-init/`) |
| `prototype/docs/api-contracts.md`, `setup-guide.md`, `architecture.md` | Fit sections | Keep both sides, one header, then each dimension's section |
| `CLAUDE.md` | Underscore folders, Mifos Pay exception, Circles decided, external services rule, SDD rule 0 | Take this branch's version, then re-check with the team |
| `prototype/IMPLEMENTATION_PLAN.md` | Folder names, D4 = Circles | Take this branch's version |
| Backend folders | **Renamed** `api-gateway`, `ai-engine`, `mifos-integration`, `product-services` → underscores (Python packages) | See decision 1 below |

## 2. Merge commands (on the merge PC)

```bash
git fetch origin
git checkout main
git pull origin main
git merge --no-ff origin/feature/3-fit-insurance
# resolve the shared files as described above, then:
git add <files>
git commit
cd prototype
python -m pip install -r backend/requirements-dev.txt
python -m pytest -q        # expect all passed (PostgreSQL tests skip without FINFORALL_TEST_DATABASE_URL)
```
Merge branches one at a time and run the tests after each merge.

## 3. Decisions to settle at merge time

| # | Topic | Who | What to decide |
|---|---|---|---|
| 1 | **Folder names** | team | This branch uses underscores (`product_services`) so the backend is importable Python packages of one FastAPI service. Main has `product-services/notifications/`. Recommended: `git mv prototype/backend/product-services/notifications prototype/backend/product_services/notifications`, then fix its `sys.path` line. |
| 2 | **Fineract address** | 3 | After keeping main's Fineract, set `FINERACT_BASE_URL=http://localhost:8090/fineract-provider/api/v1` and `FINERACT_VERIFY_TLS=true` in `.env`. The default in `mifos_integration/client.py` and `seed_loader.py` is still `https://localhost:8443/...`: change it to the 8090 URL. Then re-run `python -m mifos_integration.seed_loader` on the fresh Fineract. |
| 3 | **Shared settings names** | team | Same idea, two names: `FINFORALL_DEV_TOKENS` (main) vs `FINFORALL_DEMO_TOKENS` (this branch), and `DATABASE_URL` vs `FINFORALL_DATABASE_URL`. Pick one name each and update `api_gateway/app/config.py`. |
| 4 | **One FastAPI app** | backend owner | This branch has `api_gateway/app/main.py` with `create_app()`. Notifications has its own `dev_app.py`. Include `notifications.router` in `create_app()` so there is one app. |
| 5 | **Category slugs** | spending-tracker owner + 3 + 4 | Fit uses `transport`, `agri_inputs`, `business_income`, `school`, `electronics` (see `ai_engine/transaction_categorization/rules.py`). Notifications' demo uses `groceries`, `restaurants`… One list for everyone. |
| 6 | **Migrations** | backend owner | This branch's runner (`storage/migrate.py`) applies every `database/migrations/*.sql` once. Check that `ntf_001_notifications_thresholds.sql` runs with it, or keep its own init. |

## 4. Remove when done (stand-ins and simulations)

These pieces only exist until the real one works. **When the real one is done, delete the stand-in** (code, tests, docs and `.env.example` lines) in the same PR:

| Stand-in (simulated / fake) | Delete when | What to delete |
|---|---|---|
| Demo bearer tokens (`FINFORALL_DEMO_TOKENS`, `api_gateway/app/middleware/auth.py`) | Real login from Mifos Pay / shared auth works | Token parsing in `config.py`, the token check in `auth.py`, demo users in docs |
| Persona activity (`PersonaActivitySource`, `data/synthetic/personas/`) | `FINFORALL_ACTIVITY_SOURCE=fineract` is the default everywhere | `PersonaActivitySource`, the persona files, `fit_view` in `generate_seed.py`, the `personas` option |
| Web demo screen (`prototype/web-demo/`, `/demo` mount in `main.py`) | The Mifos Pay "Protection" screen (C1) works | The folder, the mount, its tests in `test_fit_personalization_api.py` |
| Fineract from Docker Hub in this branch's compose | Main's pinned Fineract is kept (see §1) | `infrastructure/config/fineract-db/`, the `fineract-db`/`fineract` services from this branch |
| In-memory stores (`ConsentStore`, `SuggestionStore`, `FeedbackStore`, `IdempotencyStore`) | Only if the team decides PostgreSQL is always required | Keep for tests unless decided otherwise |

Never remove the `simulated` labels on the insurance catalog: the catalog stays information-only and simulated by design (no real insurers, prices or underwriting).

## 5. Run it after the merge

See `prototype/docs/setup-guide.md` §4 (backend + demo screen) and §6 (PostgreSQL + Fineract + seed loader).
