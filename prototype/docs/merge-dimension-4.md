# Merge guide: Dimension 4 (Quality & security)

Branch: `feature/4-quality-security` · Owner: point 4 · Keep this file updated on every change to the branch.

## Changelog

| Date | Change |
|---|---|
| 2026-12-05 | v4.2: for dimension 1 (USSD, branch `feature/1-access-ussd`): `set_user_language(user_id, lang, via)` so a language chosen on USSD also changes the app language (audited), and `notify_user` type `account_security` (USSD PIN locked, transfers blocked, PIN changed, activation), not gated and ignoring quiet hours like our security alerts. 64 tests, no schema change. |
| 2026-12-05 | v4.1: added section 8, a cleanup reminder to delete stand-ins (dev server, dev-token fallback, duplicated helpers, simulated channels) once the real pieces exist. No code change. |
| 2026-12-05 | v4: `notify_user` accepts the dimension 2 types `escrow_update`, `reward_earned`, `payment_reminder` (branch `feature/2-usage`). Those types aren't gated by a preference here (the user opted in on the dimension 2 side). Decision 3 settled: pillar 2 reuses our duplicate rule. 61 tests, still 13 tables (no schema change). |
| 2026-12-05 | v3: AUTONOMY contract (points 5–6) implemented on our side: `notify_user` + opt-in `learning_suggestions` (C5), `get_user_language` (C2), shared `FINFORALL_DEV_TOKENS` (C1). Added: signed and replay-protected event intake, user-visible audit log, consent withdrawal erases stored signals. Demo categories aligned (`groceries`). 58 tests, 13 tables. |
| 2026-12-05 | v2: covers the whole pillar 4 from the FinALL brief: rules-based anomaly detection, "was this you?" feedback, fraud report + freeze request (simulated), trusted contacts (simulated SMS), transparent transaction history, lock-screen privacy, quiet hours, security metrics. 45 tests. |
| 2026-12-05 | v1: notifications + user-set spending thresholds, event inbox, FR/AR messages. 23 tests. |

## 1. What this branch adds

### New files (cannot conflict)
| Path | What |
|---|---|
| `prototype/backend/product_services/notifications/` | The whole module. `router.py` + `security_router.py` (API), `service.py` (event pipeline, thresholds, delivery, `notify_user`, `get_user_language`, `set_user_language`), `risk.py` (security rules), `security.py` (reports, contacts, history, metrics), `audit.py` (activity log), `models.py`, `schemas.py`, `templates.py` (FR/AR), `channels.py`, `auth.py`, `idempotency.py`, `db.py`, `config.py`, `money.py`, `periods.py`, `dev_app.py`, `demo.py`, `requirements.txt`, `README.md` |
| `prototype/tests/product/quality_safety/` | 64 tests: `conftest.py`, `test_ntf_service.py`, `test_ntf_api.py`, `test_ntf_security.py`, `test_ntf_contracts.py` |
| `prototype/database/migrations/ntf_001_notifications_thresholds.sql` | 13 PostgreSQL tables, all prefixed `ntf_` (checked against the models) |
| `prototype/docs/merge-dimension-4.md` | This file |

### Shared files modified (possible conflicts, all easy)
| File | Change | If it conflicts |
|---|---|---|
| `.gitignore` (repo root, **new**) | `.env`, `__pycache__/`, `.pytest_cache/`, venvs, `*.db` | Keep **all** lines from both sides. Keep `!.env.example` |
| `prototype/.env.example` | Shared block (`FINFORALL_ENV`, `DATABASE_URL`, `FINFORALL_DEV_TOKENS`) + `NOTIFICATIONS_*` and `SECURITY_*` blocks | Keep both sides. Keep only one copy of each shared variable |
| `prototype/docs/api-contracts.md` | Header + section "Dimension 4" | Keep both sides. Keep one header, then each dimension's section |

Nothing else outside these paths was touched: no `main.py`, no `mifos_integration/`, no other product service, no `CLAUDE.md`.

## 2. Merge commands (on the merge PC)

```bash
git fetch origin
git checkout main
git pull origin main
git merge --no-ff origin/feature/4-quality-security
# conflicts only possible in the 3 shared files above → resolve as described, then:
git add <files>
git commit
python -m pytest prototype/tests/product/quality_safety -q   # expect 64 passed
```
Merge branches one at a time and run the tests after each merge.

## 3. Decisions to settle at merge time

| # | Topic | Who | What to decide |
|---|---|---|---|
| 1 | **Anomaly detection placement** | product owner | `CLAUDE.md` lists anomaly detection as P3 in `ai_engine/anomaly_detection`. The brief rates "security engine: explainable rules-based anomaly detection" as **Critical** for pillar 4, so it is built here as deterministic rules (no AI). Decide whether to keep it here (recommended) and update `CLAUDE.md`, or move `risk.py` to `ai_engine/`. |
| 2 | **Category slugs** | spending-tracker owner + 4 | Per-category thresholds match the event's `category` exactly (lowercase slug, `uncategorized` allowed). The AUTONOMY contract says "the same slug list that dimension 4 thresholds use", but the **spending-tracker owner** should publish the list. The demo uses `groceries`, `transport`, `shopping_online`, `restaurants`, `income`, `family`. |
| 3 | **Duplicate detection overlap** | points 1–2 + 4 | **Settled in `feature/2-usage`:** pillar 2 builds no second detector. It reuses our `possible_duplicate` rule (`ntf_risk_assessments`) and our transaction explanation (`GET /security/transactions/{txn_id}`) for failed/duplicate payments. Rewards ignore duplicate events by themselves (event id + unique `(user, rule, source)`). |
| 4 | **Optional event fields** | e-wallet integration | `fee`, `balance_after`, `device_id`, `location_region`, `auth_failed_attempts` are optional. Send them if Fineract/Mifos Pay can provide them. Missing ones are shown as "not provided", and the related rules are skipped. |
| 5 | **Shared auth** | backend skeleton owner | The gateway must set `request.state.user_id`. Dev tokens only work with `FINFORALL_ENV=dev`. We use the shared `FINFORALL_DEV_TOKENS` proposed in AUTONOMY C1; `NOTIFICATIONS_DEV_TOKENS` still works as a fallback. |
| 6 | **Language owner** | team | AUTONOMY C2 asks for one app-wide language setting. Today it lives in `ntf_preferences.language`, exposed as `get_user_language()`. Keep it here, or move it to a profile module and have this module read from there. |
| 7 | **Signed intake** | e-wallet integration | Set `NOTIFICATIONS_WEBHOOK_SECRET` and sign events with `notifications.auth.sign_event` (HMAC + timestamp). Leaving it unset keeps token-only intake for dev. |

## 4. Wiring after the merge

### a) API gateway (`backend/api_gateway/app/main.py`)
```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "product_services"))  # or PYTHONPATH

import notifications
notifications.configure()                 # DATABASE_URL, or pass the shared SQLAlchemy engine
app.include_router(notifications.router)  # one include = notifications + thresholds + /security
```
This module owns these paths, so check that no other branch defines them: `/api/v1/notifications*`, `/api/v1/spending-thresholds*`, `/api/v1/security/*` (incl. `/security/audit`), `/api/v1/internal/transaction-events`, `/api/v1/internal/notifications/retry` and `/api/v1/internal/security/metrics`. `/health` is in `dev_app.py` only.

### b) Database
Run `prototype/database/migrations/ntf_001_notifications_thresholds.sql` on PostgreSQL once. In dev/SQLite, `notifications.init_db()` creates the tables. There are no foreign keys to other teams' tables, so migration order doesn't matter.

### c) Wallet integration (Fineract adapter) and USSD (point 1)
After each **final** transaction (completed / failed / reversed), call `handle_transaction_event(TransactionEvent(...))`, or POST to `/api/v1/internal/transaction-events` with `X-Internal-Token`. It never raises and never blocks the payment. Field reference: `docs/api-contracts.md`. USSD sends `source="ussd_simulator"`. A reversal reuses the **same `txn_id`** with `status="reversed"`.

USSD (`feature/1-access-ussd`, see `merge-dimension-1.md`) is wired with `ussd.hooks.wire_notifications()`, which uses three things from here when they are importable:
- `handle_transaction_event`: receipt alerts for the sender and the recipient of each USSD transfer;
- `get_user_language` / `set_user_language(user_id, lang, via="ussd")`: one language for the app, the alerts and USSD;
- `notify_user(type="account_security")`: PIN locked after 3 tries, transfers blocked or unblocked, PIN changed, USSD activated or activation cancelled. No amounts, PINs or full phone numbers in the text.

### d) Points 5–6 (AUTONOMY: learning + simulation)
Replies to their contract *"AUTONOMY — Teammate Integration Contracts"*:

| Their item | Our answer | Status |
|---|---|---|
| C1 shared dev tokens | Accepted: we read `FINFORALL_DEV_TOKENS` (old name kept as fallback). Same dependency shape: `request.state.user_id` first. | done |
| C2 language | `notifications.get_user_language(user_id) -> "fr" \| "ar" \| None`. Never raises. `None` = never set, so they use their own fallback. | done |
| C5 `notify_user` | Implemented exactly as proposed: `UserNotification` / `NotifyResult`, type `learning_suggestion`, opt-in `learning_suggestions` (default off) in `ntf_preferences` and `POST /notifications/preferences`. No new tables. We store `dedupe_key` namespaced as `ext:<key>`, so it can't collide with our keys. Quiet hours, lock-screen privacy and the user's push/SMS switches apply. Their caps (1/day, 3/week, none 21:00–08:00) stay on their side. | done |
| C6 `threshold_created` hook | Postponed (their call). Easy to add later as an in-process callback when a threshold is created. | not built |
| C3 / C4 / C7 | Not ours (spending tracker, savings goals, LLM client). | n/a |

Also for the coach and Copilot owner:
- Fill `category` in events (decision 2).
- The coach can explain security alerts using `GET /api/v1/security/alerts` (deterministic `explanation` field). Don't let an LLM re-compute risk.
- The brief's "contextual education → scams after a suspicious message" can link from a `fraud_report` with `reason="suspicious_message"`.

### e) Points 1–2 (branch `feature/2-usage`: escrow + rewards + payment reminders)
- Their modules call `notify_user` with `escrow_update`, `reward_earned` and `payment_reminder`, via `escrow.hooks.wire_notifications()` and `rewards.hooks.wire_notifications()`. This is accepted here since v4.
- The rewards rule `security_feature` pays for `lock_screen_privacy`, `trusted_contact`, `quiet_hours` and `spending_threshold`. **Never** for `security_signals_consent`: consent must stay free.
- To wire it after both merges, call `rewards.record_behavior(BehaviorEvent(kind="security_feature_enabled", ref=<feature>, source_module="notifications", ...))` when the user turns on lock-screen privacy (`lock_screen_details` → false), adds a trusted contact, sets quiet hours or creates a threshold. It's not wired yet, to keep the branches independent. It's a 4-line callback in `router.py` / `security_router.py`. See `merge-dimension-2.md`.
- The same transaction event JSON goes to `POST /api/v1/rewards/evaluate` (they ignore our extra fields).

### f) Mobile (Mifos Pay)
Screens needed:
- notification list
- "my limits" (thresholds + `/status`)
- security alerts with **"C'était moi" / "Ce n'était pas moi"** buttons (→ `/feedback`)
- report form
- trusted contacts
- transaction detail (`/security/transactions/{txn_id}`)
- settings (preferences, quiet hours, consent)

Show a **"simulé"** badge on push/SMS, trusted-contact SMS, freeze and provider verification.

## 5. Environment variables for the real `.env`
```
FINFORALL_DEV_TOKENS=                     # dev only, shared by every module
NOTIFICATIONS_INTERNAL_TOKEN=<random>
NOTIFICATIONS_WEBHOOK_SECRET=<random>     # optional: signed event intake
NOTIFICATIONS_WEBHOOK_TOLERANCE_SECONDS=300
NOTIFICATIONS_MAX_DELIVERY_ATTEMPTS=5
NOTIFICATIONS_MAX_THRESHOLDS_PER_USER=20
SECURITY_SIGNAL_SALT=<random>             # hashes device ids / regions
SECURITY_SUPPORT_CONTACT=                 # generic support route text
SECURITY_MAX_TRUSTED_CONTACTS=2
```
Python deps (`notifications/requirements.txt`): fastapi, pydantic v2, sqlalchemy 2, psycopg (Postgres), plus uvicorn/pytest/httpx for dev. Merge them into the backend's main requirements file.

## 6. Post-merge checklist
- [ ] `python -m pytest prototype/tests/product/quality_safety -q` → 64 passed
- [ ] The other teams' tests still pass
- [ ] Gateway `/docs` lists the notifications, thresholds and `/security` routes
- [ ] `python -m notifications.demo` (from `backend/product_services`) prints the full story
- [ ] A synthetic transaction produces a receipt. A large one from a new device produces a security alert
- [ ] Make the push channel fail and check the payment still succeeds
- [ ] Decisions 1–7 above are answered
- [ ] AUTONOMY's `notify_user` call creates a nudge only after the user opts in
- [ ] A protected purchase (dimension 2) produces `escrow_update` notifications in `/api/v1/notifications`
- [ ] A USSD transfer (dimension 1) produces receipts for both people; 3 wrong PINs produce an `account_security` notice; choosing Arabic on USSD switches the app language
- [ ] "Simulé" labels show in the UI and the docs

## 7. Known limitations
- Rules only: ML needs labelled data and evaluation.
- Step-up verification, wallet freeze, support routing, push/SMS and trusted-contact SMS are **simulated**.
- Thresholds and rule baselines use events observed since tracking started, not the ledger.
- Reports stay `submitted` (no back office).
- In-process handling plus a DB inbox, no broker.

## 8. Cleanup reminder: delete the stand-ins once the real pieces exist

Never leave a stand-in next to the real thing. Duplicate files or a second backend look fake in a demo.
Do this right after the merge and again before the demo.

| When this exists on `main` | Delete / replace |
|---|---|
| The real API gateway (`backend/api_gateway/app/main.py`) includes `notifications.router` | Delete `notifications/dev_app.py` (and `escrow/dev_app.py` from dimension 2). Remove the `uvicorn notifications.dev_app:app` line from `notifications/README.md` |
| The gateway auth middleware sets `request.state.user_id` | Don't use dev tokens in the demo. Delete the old `NOTIFICATIONS_DEV_TOKENS` fallback in `config.py` (the shared `FINFORALL_DEV_TOKENS` replaces it) |
| A shared DB engine / settings in the gateway | Call `notifications.configure(engine)` with it. Delete any local `finforall_notifications_dev.db` |
| A shared helper module agreed by the team (auth, db, config, idempotency, money, periods) | Delete the copies in `notifications/` and import the shared one |
| A real push/SMS provider (only if the team decides to integrate one) | Replace the simulated functions in `notifications/channels.py`. Remove the "simulated" label only from what became real |
| Seed data in Fineract + the wallet adapter sending real events | Keep `notifications/demo.py` only as a labelled synthetic demo, or delete it if the real demo flow replaces it |

Before the demo, check:
- `git status --ignored` shows nothing (no `*.db`, no `__pycache__`).
- `git worktree list` shows one checkout.
- There are no duplicate folders or copied repos.
