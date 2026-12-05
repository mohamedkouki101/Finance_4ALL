# Integration merge: all dimensions in one backend

Branch: `merge/integration` (from `main` 5786f53) · Keep this file updated until `main` is updated and every decision below is closed.

## Changelog

| Date | Change |
|---|---|
| 2026-12-05 | v1: merged dimensions 4, 2, 1, 5-6 and 3; one `product_services/` folder; every module mounted in the API gateway; Fineract client pointed at `main`'s Fineract. **1168 tests pass, 15 skipped** (5 live Groq, 10 need PostgreSQL). |

## 1. What was merged, in order

| # | Branch | Commit | Conflicts and how they were resolved |
|---|---|---|---|
| 1 | `feature/4-quality-security` (v4.2) | 6557e5e | none |
| 2 | `feature/2-usage` | 173fda9 | `.gitignore` (kept `main`'s), `.env.example` (kept `main`'s header, both blocks), `api-contracts.md` (both sections) |
| 3 | `feature/1-access-ussd` | b4ade0c | `.env.example`, `api-contracts.md`: both blocks / sections |
| 4 | `feature/5-6-education-autonomy` | 2a19f6b | `.gitignore` (kept ours + `.venv*/`, `.superpowers/`), `.env.example` (our header, both blocks), `api-contracts.md` (their conventions paragraph moved next to the header, their section last) |
| 5 | `feature/3-fit-insurance` | 2b1759b | see below |

Dimension 3 conflicts:
- `.gitignore`: their full list + the lines only the other branches had (`*.env`, `*.sqlite3`, `.venv*/`, `.superpowers/`).
- `infrastructure/docker-compose.yml`: **kept `main`'s Fineract 1.16.1** (pinned release, HTTP on 127.0.0.1:8090) and added only their app `postgres` service + `pgdata` volume. Deleted `infrastructure/config/fineract-db/` (duplicate of `infrastructure/fineract/postgres-init/`).
- `.env.example`: one copy of every variable. Fineract REST settings (`FINERACT_BASE_URL` = `http://localhost:8090/...`, `FINERACT_VERIFY_TLS=true`, service and seed-loader logins) moved into the Fineract block; a "Dimension 3" block for `FINFORALL_DEMO_TOKENS`, `POSTGRES_*`, `FINFORALL_DATABASE_URL`, `FINFORALL_ACTIVITY_SOURCE`, `FINFORALL_MODULES`.
- `setup-guide.md`: one guide (tools, code, tests, Fineract, app PostgreSQL + seed loader, backend, seed data, Mifos Pay). Their "Fineract on 8443 with a self-signed certificate" text was dropped.
- `api-contracts.md`: their content became the "Dimension 3: Fit + API gateway" section.
- `CLAUDE.md`, `IMPLEMENTATION_PLAN.md`, `architecture.md`: merged by git with no conflict, so **dimension 3's versions of the changed lines are now in place** (underscore folders, Circles decided, no ntfy push, spec-driven rule 0, feature decisions). See decision 1.

## 2. Changes made after the merges (commit d5f71ef and the gateway commit)

1. **One package folder.** `product-services/{access,autonomy,escrow,notifications,rewards}` moved to `product_services/` (CLAUDE.md: underscore folders, one FastAPI service). Placeholder `.gitkeep` files removed where code now lives. Every reference to `product-services`, `api-gateway`, `mifos-integration` and `ai-engine` was updated in code comments, tests, dev servers, docs and migration headers (except `merge-dimension-3.md`, which describes the rename).
2. **Fineract address.** `mifos_integration/client.py` and `seed_loader.py` default to `http://localhost:8090/fineract-provider/api/v1` (dimension 3 decision 2); `specs/techstack/tech-stack.md` updated.
3. **One FastAPI app.** `api_gateway/app/modules.py` mounts notifications, escrow, rewards, ussd, access and autonomy in `create_app()`:
   - one identity: each module's `get_current_user_id` is overridden by the gateway's `current_user` (tokens from `FINFORALL_DEMO_TOKENS`, plus `FINFORALL_DEV_TOKENS` in dev);
   - one error format through the gateway, `{"error": {code, message, details}}`, keeping each module's own `code` (the modules alone still answer `{"detail": ...}`);
   - hooks wired: protected purchase → rewards, every module → dimension 4 notifications, USSD language sync and security notices, access ← language/USSD status, AUTONOMY C2 language;
   - dev only: `/ussd-simulator` + synthetic USSD personas, `/autonomy-demo/`, next to dimension 3's `/demo/`;
   - `FINFORALL_MODULES=none` serves dimension 3 only; `Settings()` built directly (dimension 3's tests) mounts nothing.
   - The modules import each other by top-level name (`import notifications`), so `modules.py` puts `backend/product_services` on `sys.path`. **Never import them as `product_services.notifications`**: Python would load a second copy with separate state.
4. Tests: `tests/api/test_gateway_modules.py` (one identity on every route, error format, a USSD transfer reaching dimension 4, a protected purchase granting rewards).

Run everything: `cd prototype/backend && uvicorn api_gateway.app.main:create_app --factory --reload` (see `setup-guide.md` §6).

## 3. Decisions for the team (open)

| # | Topic | Recommendation |
|---|---|---|
| 1 | **`CLAUDE.md` / `IMPLEMENTATION_PLAN.md` now carry dimension 3's decisions** (Circles chosen, USSD v1 menu, rewards v1, alerts v1, no ntfy, spec-driven rule 0) | Confirm with the product owner. Note: USSD and rewards already do more than the "v1" lines; nothing contradicts them |
| 2 | **Token names**: `FINFORALL_DEMO_TOKENS` (gateway) vs `FINFORALL_DEV_TOKENS` (modules) vs `AUTONOMY_DEV_TOKENS` | Keep only `FINFORALL_DEMO_TOKENS` once the per-module dev servers are deleted |
| 3 | **Database URLs**: `FINFORALL_DATABASE_URL` (dimension 3, psycopg, plain SQL) vs `DATABASE_URL` (other modules, SQLAlchemy) | One PostgreSQL database, two settings for now; unify the name. `specs/techstack` says "no ORM": the other modules use SQLAlchemy (already the case on `main` since dimension 4) |
| 4 | **Error envelope** | Done at the gateway (`{"error": ...}`); the modules' own format stays for their standalone tests |
| 5 | **Category slugs**: dimension 3 rules v1, dimension 4 demo, AUTONOMY `cat-v1` differ | Publish one list (spending-tracker owner) |
| 6 | **Language owner** | Dimension 4 (`get_user_language` / `set_user_language`); AUTONOMY keeps its own profile language: pick one |
| 7 | **Real ledger** | `mifos_integration` now exists: USSD (`ussd.set_ledger`), escrow (`set_wallet`) and AUTONOMY (`WalletSource`) can get Fineract adapters; verify the transfer endpoint against the running Fineract first |
| 8 | **Migrations runner** | `storage/migrate.py` applies every `database/migrations/*.sql`: check it runs the `ntf_`, `esc_`, `rwd_`, `ussd_`, `acc_`, `aut_` files in order (they use `IF NOT EXISTS`) or keep `init_db()` |

The per-dimension guides (`merge-dimension-1.md`, `-2`, `-3`, `-4`, `merge-dimensions-5-6.md`) keep their own decision lists.

## 4. Cleanup reminder: delete the stand-ins once the real pieces exist

| Delete | When |
|---|---|
| The per-module dev servers (`*/dev_app.py`) and `NOTIFICATIONS_DEV_TOKENS` / `AUTONOMY_DEV_TOKENS` fallbacks | Now possible: the gateway serves everything. Delete once the team runs only the gateway |
| `backend/ussd/spike/` and `backend/ussd/IMPLEMENTATION_SPEC.md` | When the point 1 owner has checked the USSD module |
| `SimulatedLedger` (USSD), `SimulatedWallet` (escrow), AUTONOMY synthetic wallet, dimension 3 persona activity | When each has a Fineract adapter through `mifos_integration` (decision 7) |
| Duplicated helpers (`auth.py`, `config.py` token parsing, `db.py` in each module) | When the team agrees on shared ones in the gateway |
| `web-demo/`, `/ussd-simulator`, `/autonomy-demo/` | The two simulators stay for the demo (labelled); `web-demo/` goes when the Mifos Pay screen exists |
| Local files: `*.db`, `__pycache__/`, extra worktrees, copies | Before the demo: `git status --ignored` and `git worktree list` clean |

## 5. Not done yet

- `main` is not updated and nothing is pushed: `merge/integration` is local until the team agrees.
- Mifos Pay screens for the new endpoints (planned, D5 in `IMPLEMENTATION_PLAN.md`).
- Fineract-backed adapters (decision 7) need a running Fineract to verify endpoints.
