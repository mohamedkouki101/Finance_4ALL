# Dimension 4: Quality & safety (trust in digital finance)

**Feature:** notifications + user-set spending thresholds.
**Status:** in-app notifications are **implemented**. Push and SMS are **simulated** (nothing leaves the system). Events come from a **synthetic** source until the wallet integration emits real ones.

## Feature card (CLAUDE.md §11.3)

| | |
|---|---|
| **Barrier** | **Trust**: people who are new to digital money worry about invisible debits, mistakes and losing track of cash. **Control**: the user sets their own limits. |
| **Dimension** | 4. Quality & safety |
| **Owning layer** | `backend/product-services/notifications` (FastAPI router + service). No Kotlin/UI code and no AI here. |
| **Data and source** | Transaction events emitted *after* a Fineract operation is final (wallet integration, USSD simulator, or synthetic seed). We keep only the derived data needed to evaluate thresholds (`ntf_observed_spending`, keyed by Fineract `txn_id`). **No balances, no ledger copy.** |
| **API** | See [API](#api) below and `docs/api-contracts.md`. |
| **Security / consent** | User id always comes from auth (never the body/query). Every query is scoped to that user, and other users' resources return 404. Thresholds and channels are opt-in or opt-out by the user. Logs carry ids only (no amounts, text or phone numbers). |
| **Failure handling** | `handle_transaction_event()` **never raises**, so a notification failure can never fail a payment. Events go to a DB inbox (`ntf_event_inbox`) and are retryable. Each channel delivery is tracked and retryable. Alerts are **informational only** and never block, delay or reverse a transaction. |
| **Idempotency** | `event_id` dedupes events, `(user_id, txn_id)` dedupes spending, and `(user_id, dedupe_key)` dedupes alerts (one warning and one "reached" per threshold per period). `Idempotency-Key` header on `POST /spending-thresholds`. |
| **Tests** | `prototype/tests/product/quality_safety/` (23 tests) |

## What the user gets

1. **Transaction receipt** on every completed debit or credit, with a *"Ce n'est pas vous ? Signalez-le"* line. This builds trust because every movement is visible.
2. **Failed transaction** notice: *"Aucun montant n'a été débité"*, so people don't worry about a lost payment.
3. **Reversal** notice. The reversed amount is removed from threshold totals.
4. **Spending thresholds** the user chooses:
   - `single_transaction`: alert when one debit ≥ limit (also a light "was this you?" safety check).
   - `period_total`: alert when debits in a `day` / `week` / `month` reach the limit, with an optional early warning at `warn_at_percent` (50–95%). Optional `category` filter.
5. Messages in **French and Arabic** (`language` preference). The tone is non-judgmental. Each threshold alert reminds the user that they set the limit, that they can change it, and that **nothing is blocked**.

Periods use Tunisia local time (UTC+1, no DST) and weeks start on Monday. Amounts are TND, stored as integer millimes and shown as `12.500 DT`.

## Integration contract (for the other branches)

### 1. Wallet integration / USSD: emit an event after each final transaction

In-process (preferred once merged):

```python
from notifications import TransactionEvent, handle_transaction_event

handle_transaction_event(TransactionEvent(
    event_id="fineract-txn-8812-completed",   # unique per event: replay-safe
    txn_id="8812",                            # Fineract transaction id
    user_id="<backend-resolved owner>",       # NEVER from the client
    direction="debit",                        # debit | credit
    txn_type="merchant_payment",
    amount=Decimal("12.500"), currency="TND",
    status="completed",                       # completed | pending | failed | reversed
    occurred_at=datetime(..., tzinfo=timezone.utc),
    category="groceries",                     # optional, from the categorization module
    counterparty_label="Épicerie",            # optional, generic label
    source="fineract", simulated=False,
))  # returns EventResult, never raises
```

Over HTTP: `POST /api/v1/internal/transaction-events` with header `X-Internal-Token: $NOTIFICATIONS_INTERNAL_TOKEN` and the same JSON body.

### 2. API gateway: mount the router

```python
import sys; sys.path.insert(0, "<prototype>/backend/product-services")   # or PYTHONPATH
import notifications

notifications.configure(shared_engine_or_url)   # optional: defaults to DATABASE_URL
notifications.init_db()                          # dev only; Postgres uses database/migrations/ntf_001_*.sql
app.include_router(notifications.router)
```

Auth: set `request.state.user_id` in the gateway auth middleware, or override the dependency with `app.dependency_overrides[notifications.auth.get_current_user_id] = ...`. The dev bearer tokens only work when `FINFORALL_ENV=dev`.

### 3. Spending tracker (dimensions 5/6)

Fill `category` in the event if categorization is available. Thresholds with a `category` only match events carrying that category.

## API

| Method | Path | Status | Purpose |
|---|---|---|---|
| GET | `/api/v1/notifications?page=&page_size=&unread_only=` | functional | Paginated in-app notifications (`total`, `unread`) |
| POST | `/api/v1/notifications/{id}/read` | functional | Mark as read (idempotent) |
| GET | `/api/v1/notifications/preferences` | functional | Current preferences (defaults if unset) |
| POST | `/api/v1/notifications/preferences` | functional (push/SMS **simulated**) | Partial update: `language`, `transaction_receipts`, `threshold_alerts`, `push_simulated`, `sms_simulated` |
| POST | `/api/v1/spending-thresholds` | functional | Create (supports `Idempotency-Key`) |
| GET | `/api/v1/spending-thresholds?include_inactive=` | functional | List my thresholds |
| GET | `/api/v1/spending-thresholds/status` | functional | Current-period progress (observed, indicative) |
| PATCH | `/api/v1/spending-thresholds/{id}` | functional | Change amount / warn / label / active |
| DELETE | `/api/v1/spending-thresholds/{id}` | functional | Deactivate (soft delete) |
| POST | `/api/v1/internal/transaction-events` | internal | Event ingestion (service token) |
| POST | `/api/v1/internal/notifications/retry` | internal | Retry failed events and deliveries |

Errors: `{"detail": {"code": "...", "message": "..."}}` with 401 / 403 / 404 / 409 / 422. Validation errors use FastAPI's standard 422 body.

## Run it alone

```bash
cd prototype/backend/product-services
pip install -r notifications/requirements.txt

# demo story in the terminal (synthetic persona Baya)
python -m notifications.demo            # or --lang ar

# dev server: http://localhost:8004/docs
FINFORALL_ENV=dev NOTIFICATIONS_DEV_TOKENS="demo-token-baya:demo-baya" \
NOTIFICATIONS_INTERNAL_TOKEN=change-me uvicorn notifications.dev_app:app --port 8004

# tests (from prototype/)
python -m pytest tests/product/quality_safety -q
```

For PostgreSQL use `DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/finforall`.

## Limitations

- In-process handling plus a DB inbox, with no broker. An event lost before it is written to the inbox is not recovered. A scheduled call to `/internal/notifications/retry` (or `process_pending_events()`) covers failed events.
- Threshold totals are based on **observed** events since tracking started, not on the Fineract ledger. The API labels them as indicative.
- The "Signalez-le" (report it) action is only a message for now. There is no dispute flow yet.
- Push and SMS are **simulated**. There is no telecom or push provider.
- Anomaly / fraud detection is **planned** (P3, `ai-engine/anomaly_detection`, flag-only) and is not part of this module.
