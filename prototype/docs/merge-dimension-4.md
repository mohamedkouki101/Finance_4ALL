# Merge guide: Dimension 4 (Quality & safety)

Branch: `feature/4-quality-security` · Feature: notifications + user-set spending thresholds
Status: in-app notifications **implemented**, push/SMS **simulated**, events **synthetic** until the wallet integration emits real ones.

## 1. What this branch adds

### New files (cannot conflict)
| Path | What |
|---|---|
| `prototype/backend/product-services/notifications/` | The whole module: `router.py` (API), `service.py` (logic), `models.py` (tables), `schemas.py`, `templates.py` (FR/AR texts), `channels.py`, `auth.py`, `db.py`, `config.py`, `money.py`, `periods.py`, `dev_app.py`, `demo.py`, `requirements.txt`, `README.md` |
| `prototype/tests/product/quality_safety/` | 23 tests (`conftest.py`, `test_ntf_service.py`, `test_ntf_api.py`) |
| `prototype/database/migrations/ntf_001_notifications_thresholds.sql` | PostgreSQL tables, all prefixed `ntf_` |
| `prototype/docs/merge-dimension-4.md` | This file |

### Shared files modified (possible conflicts, all easy)
| File | Change | If it conflicts |
|---|---|---|
| `.gitignore` (repo root, **new**) | `.env`, `__pycache__/`, `.pytest_cache/`, venvs, `*.db` | Keep **all** lines from both sides (union). Keep `!.env.example` |
| `prototype/.env.example` | Shared block (`FINFORALL_ENV`, `DATABASE_URL`) + `NOTIFICATIONS_*` block | Keep both sides. Keep only one copy of `FINFORALL_ENV` / `DATABASE_URL` |
| `prototype/docs/api-contracts.md` | Header + section "Dimension 4" | Keep both sides. Keep one header, then each dimension's section |

Nothing else outside these paths was touched: no `main.py`, no `mifos-integration/`, no other product service.

## 2. Merge commands (on the merge PC)

```bash
git fetch origin
git checkout main
git pull origin main
git merge --no-ff origin/feature/4-quality-security
# if conflicts: only the 3 shared files above. Resolve as described, then:
git add <files>
git commit
```

Tip: merge branches one at a time and run the tests after each merge.

## 3. Wiring after merge (needs the other branches)

These are the only touch points with the other teams' code.

### a) API gateway (`backend/api-gateway/app/main.py`), owner: whoever builds the backend skeleton
```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "product-services"))  # or set PYTHONPATH

import notifications

notifications.configure()          # uses DATABASE_URL, or pass the shared SQLAlchemy engine
app.include_router(notifications.router)
```
- **Auth:** the gateway's auth middleware must set `request.state.user_id` (the backend-resolved user, never a client value). Alternative: `app.dependency_overrides[notifications.auth.get_current_user_id] = <gateway dependency>`.
- **Route clash check:** this module owns `/api/v1/notifications*`, `/api/v1/spending-thresholds*`, `/api/v1/internal/transaction-events` and `/api/v1/internal/notifications/retry`. Make sure no other branch defines them.
- `/health` is in `dev_app.py` only. The gateway keeps its own `/health`.

### b) Database
- PostgreSQL: run `prototype/database/migrations/ntf_001_notifications_thresholds.sql` once. If the team uses another migration tool, port it there.
- Dev/SQLite: `notifications.init_db()` creates the `ntf_*` tables.
- The tables don't reference other teams' tables, so migration order doesn't matter.

### c) Wallet integration (Fineract adapter / USSD), owner: e-wallet integration and points 1–2
Call this **after** a Fineract transaction is final (completed, failed or reversed):
```python
from notifications import TransactionEvent, handle_transaction_event
handle_transaction_event(TransactionEvent(...))   # never raises, never blocks the payment
```
Or POST the same JSON to `/api/v1/internal/transaction-events` with `X-Internal-Token`. The fields are in `docs/api-contracts.md` (Dimension 4). Rules:
- `event_id` must be unique per event (replays are ignored). `txn_id` is the Fineract transaction id.
- `user_id` is resolved by the backend from the account owner.
- Use `status="reversed"` with the **same `txn_id`** to cancel a debit.

### d) Spending tracker / categorization, owner: points 5–6
Optional: put the category in the event's `category` field (lowercase slug, e.g. `groceries`). Per-category thresholds only work when it's filled. Agree on the category list with points 5–6.

### e) Mobile (Mifos Pay)
The screens are not built yet. The app needs: a notification list (`GET /notifications`), a "my limits" screen (`GET/POST/PATCH/DELETE /spending-thresholds`, `GET /spending-thresholds/status`) and settings (`/notifications/preferences`). Show a **"simulé"** badge on push/SMS.

## 4. Environment variables to add to the real `.env`
```
NOTIFICATIONS_INTERNAL_TOKEN=<random string>
NOTIFICATIONS_DEV_TOKENS=          # dev only, e.g. demo-token-baya:demo-baya
NOTIFICATIONS_MAX_DELIVERY_ATTEMPTS=5
NOTIFICATIONS_MAX_THRESHOLDS_PER_USER=20
```
Python deps (`notifications/requirements.txt`): fastapi, pydantic v2, sqlalchemy 2, psycopg (Postgres), plus uvicorn/pytest/httpx for dev. Merge them into the backend's main requirements file if there is one.

## 5. Post-merge checklist
- [ ] `python -m pytest prototype/tests/product/quality_safety -q` → 23 passed
- [ ] The full test suite still passes (other teams' tests)
- [ ] The gateway starts, and `/docs` lists the notification and threshold routes
- [ ] A real or synthetic transaction produces a receipt in `GET /api/v1/notifications`
- [ ] Turn off the push channel (or make it fail) and the payment still succeeds
- [ ] The push/SMS "simulated" label shows in the UI and the docs

## 6. Known limitations
- In-process handling plus a DB inbox, no broker. Retry with `POST /api/v1/internal/notifications/retry`, or schedule it.
- Threshold totals come from observed events, not from the Fineract ledger. They are labelled as indicative.
- "Signalez-le" is only text; there is no dispute flow.
- Anomaly/fraud detection is not included (P3, `ai-engine`).
