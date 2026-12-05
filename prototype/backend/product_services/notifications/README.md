# Dimension 4: Quality & security (build trust proactively)

Source of the ideas: *FinALL Feature Brainstorm & Developer Brief*, pillar 4. The table below covers all seven features in that pillar.

| Brief feature | What is built here | Status |
|---|---|---|
| Real-time transaction notifications | A receipt for every completed, failed or reversed transaction: amount, merchant/recipient, date/time, status, plus fee and balance when the wallet supplies them. **Lock-screen privacy:** push/SMS hide details by default. | in-app **implemented**, push/SMS **simulated** |
| Spending thresholds | User-set `single_transaction` and `day`/`week`/`month` limits, optionally per category, with an early warning (`warn_at_percent`) and a "reached" alert. **Never blocks** a payment. | **implemented** |
| Anomaly detection | A rules-based, explainable risk engine covering unusual amount, velocity, repeated failures, new device, new region, failed authentication and possible duplicates. Output is a score, a level, reasons, the checks that passed and a recommended action. It is an indicator, not a fraud verdict. | **implemented** (rules; no ML) |
| Additional verification | The engine recommends provider step-up verification for medium/high risk. The wallet would control it, and no integration exists, so it shows as `suggested_not_supported_simulated`. | **simulated** |
| Emergency freeze / support | A fraud-report workflow ("not me", suspicious message, lost phone…) that returns a `FIN-XXXXXX` reference, the support contact route and next steps. A freeze is **recorded as a request only**: FinALL cannot freeze an external wallet, and it says so. | report **implemented**, freeze **simulated** |
| Trusted contact alerts | Up to 2 nominated contacts get a simulated SMS on a high-risk alert or a fraud report. The text has no amounts and gives **no account access**. The user can see exactly what was sent. | **simulated** |
| Transparent transaction history | `GET /security/transactions/{txn_id}` shows the status timeline in plain FR/AR, the fee, the counterparty, the wallet-provided balance snapshot, the risk assessment and notifications sent, and **lists the missing fields** explicitly. | **implemented** (from received events) |
| Security metrics (brief §17) | Duplicate events ignored, alerts by level, alert latency, a false-positive proxy (alerts the user marked "it was me"), reports. Labelled as prototype results. | **implemented** (internal) |
| Webhook security (brief §12) | Optional HMAC-SHA256 signature + timestamp window on event intake (`NOTIFICATIONS_WEBHOOK_SECRET`). Replays inside the window are harmless (idempotent). | **implemented** |
| Auditability (brief §11) | `GET /security/audit`: the user's own log of consent changes, settings changes, thresholds, contacts, reports, feedback, and system risk decisions. No amounts or phone numbers. | **implemented** |
| Consent withdrawal = erasure | Turning `security_signals_consent` off deletes the stored device/region hashes and logs the count. | **implemented** |
| Cross-module notifications (AUTONOMY C5, dimensions 1 and 2) | `notify_user()` for opt-in `learning_suggestion` nudges, dimension 2 `escrow_update` / `reward_earned` / `payment_reminder`, and dimension 1 `account_security` notices (USSD PIN locked, transfers blocked…): namespaced dedupe, lock-screen privacy and quiet hours apply (security notices ignore quiet hours), never raises. | **implemented** |
| Language set from another channel | `set_user_language(user_id, lang, via)`: a language chosen on USSD changes the app language too; audited as a settings change, never raises. | **implemented** |

## Feature card (CLAUDE.md §11.3)

| | |
|---|---|
| **Barrier** | **Trust.** People new to digital money fear invisible debits, fraud and mistakes. **Control.** The user sets limits, contacts and consent. |
| **Owning layer** | `backend/product_services/notifications` (FastAPI routers + services). No Kotlin/UI and no LLM. |
| **Data** | Transaction events emitted *after* the ledger operation is final. Only derived data needed for thresholds and rules is stored (keyed by Fineract `txn_id`). **No balances, no ledger copy.** A wallet-provided `balance_after` is shown as a dated snapshot only. |
| **Consent / privacy** | Device and region signals are used **only with `security_signals_consent`**. They are hashed (salted SHA-256) before storage, or dropped without consent. Push/SMS hide amounts and names unless the user sets `lock_screen_details`. Logs carry ids only. Trusted contacts get no amounts and no access. |
| **Fairness** | Short history is **never** a penalty: the amount check is skipped until 5 past payments exist, and says so. Everyday amounts are never flagged (≥ 4× the user's median **and** ≥ 100 DT). No credit, income or sensitive-trait inference. |
| **Failure handling** | `handle_transaction_event()` **never raises**, so a notification or security failure cannot fail a payment. A DB inbox plus retries handle failures, and each delivery is tracked. Alerts never block, delay or reverse anything. |
| **Idempotency** | `event_id` (event), `(user_id, txn_id)` (spending, risk assessment), `(user_id, dedupe_key)` (notification), `(contact, source)` (contact alert), and an `Idempotency-Key` header on `POST /spending-thresholds` and `POST /security/reports`. |
| **Tests** | `prototype/tests/product/quality_safety/`: 58 tests |

## Security rules (`risk.py`, version `risk-rules-v1`)

| Rule | Triggers when | Points |
|---|---|---|
| `amount_deviation` | amount ≥ 4× the median of the last 90 days of completed payments **and** ≥ 100 DT. Skipped with < 5 past payments. | 35 |
| `velocity` | ≥ 4 completed payments within 10 min | 30 |
| `possible_duplicate` | same amount + same counterparty, different `txn_id`, within ±5 min | 30 |
| `new_device` | consented `device_id` not seen before (the first device is just recorded) | 30 |
| `repeated_failures` | ≥ 3 failed debits within 15 min | 25 |
| `failed_auth` | wallet reports ≥ 2 failed authentication attempts | 25 |
| `new_region` | consented coarse region (e.g. governorate) not seen before | 20 |

Levels: **high** ≥ 70 → alert, trusted contacts, suggest provider verification · **medium** ≥ 30 → "Was this you?" alert · **low** → recorded, visible in `/security/alerts` · **none**.
Example from the brief: unusual amount + unfamiliar region, known device = 55 → **medium**, explained as *"Moyen — montant 4.8× plus élevé que d'habitude… ; région inhabituelle. Sans anomalie : fréquence, doublon, échecs répétés, appareil."*

## Integration contract (for the other branches)

### 1. Wallet integration / USSD: emit an event after each final transaction

```python
from notifications import TransactionEvent, handle_transaction_event

handle_transaction_event(TransactionEvent(
    event_id="fineract-txn-8812-completed",   # unique per event: replay-safe
    txn_id="8812",                            # Fineract transaction id
    user_id="<backend-resolved owner>",       # NEVER from the client
    direction="debit", txn_type="merchant_payment",
    amount=Decimal("12.500"), currency="TND",
    status="completed",                       # completed | pending | failed | reversed
    occurred_at=datetime(..., tzinfo=timezone.utc),
    category="food",                          # optional, from points 5/6 categorization
    counterparty_label="Épicerie",            # optional
    fee=Decimal("0.500"),                     # optional, if the wallet provides it
    balance_after=Decimal("120.250"),         # optional wallet snapshot (display only)
    device_id="<opaque id>", location_region="Kairouan",  # optional; used only with user consent
    auth_failed_attempts=0,                   # optional
    source="fineract", simulated=False,
))  # returns EventResult, never raises
```

Over HTTP: `POST /api/v1/internal/transaction-events` with `X-Internal-Token`.

### 2. Other modules: notify a user, read the language (AUTONOMY contract C2 / C5)

```python
from notifications import UserNotification, get_user_language, notify_user, set_user_language

lang = get_user_language(user_id) or "fr"           # "fr" | "ar" | None, never raises
res = notify_user(UserNotification(
    user_id=user_id, type="learning_suggestion",     # allowlisted types only
    title="Revenu saisonnier", body="Une leçon de 90 secondes…",   # already in `lang`, no amounts
    dedupe_key="aut:rec:r1", data={"deep_link": "autonomy/rec/r1"}, rule_version="aut-reco-v1",
))  # status: created | duplicate | suppressed_by_preference | error. Never raises
```
`learning_suggestions` is an **opt-in** preference (default off). The caller keeps its own frequency caps.
Dimension 2 types (`escrow_update`, `reward_earned`, `payment_reminder`) are not gated by a preference here: the user
opted in on their side (joined the order, enabled rewards, created the reminder). Quiet hours, lock-screen privacy and
the push/SMS switches still apply.
`account_security` (dimension 1) is not gated either and, like this module's security alerts, ignores quiet hours.
The title and body must not contain amounts, PINs or full phone numbers.

```python
set_user_language(user_id, "ar", via="ussd")   # True if saved; audited as preferences.updated {fields: [language], via}
```

### 3. Signed event intake (optional, recommended once merged)

```python
from notifications.auth import sign_event
body = json.dumps(event_dict).encode()
requests.post(url, data=body, headers={"X-Internal-Token": token, "Content-Type": "application/json",
                                       **sign_event(os.environ["NOTIFICATIONS_WEBHOOK_SECRET"], body)})
```

### 4. API gateway: mount one router

```python
import notifications                      # with backend/product_services on sys.path / PYTHONPATH
notifications.configure()                 # DATABASE_URL, or pass the shared engine
app.include_router(notifications.router)  # includes the /security routes
```
Auth: the gateway middleware sets `request.state.user_id`, or overrides `notifications.auth.get_current_user_id`.

## API (all under `/api/v1`)

| Method | Path | Status |
|---|---|---|
| GET | `/notifications?page=&page_size=&unread_only=` | functional |
| POST | `/notifications/{id}/read` | functional |
| GET / POST | `/notifications/preferences` | functional (push/SMS **simulated**) |
| POST / GET | `/spending-thresholds` | functional |
| GET | `/spending-thresholds/status` | functional (observed, indicative) |
| PATCH / DELETE | `/spending-thresholds/{id}` | functional |
| GET | `/security/alerts?min_level=&page=&page_size=` | functional |
| GET | `/security/alerts/{id}` | functional |
| POST | `/security/alerts/{id}/feedback` `{recognized, request_freeze}` | functional (freeze **simulated**) |
| POST / GET | `/security/reports` · GET `/security/reports/{id}` | functional, routing to support **simulated** |
| POST / GET | `/security/trusted-contacts` · DELETE `/security/trusted-contacts/{id}` | functional |
| GET | `/security/trusted-contacts/alerts` | functional (SMS **simulated**) |
| GET | `/security/transactions/{txn_id}` | functional |
| GET | `/security/audit?page=&page_size=` | functional |
| POST | `/internal/transaction-events` | internal |
| POST | `/internal/notifications/retry` | internal |
| GET | `/internal/security/metrics` | internal |

Errors: `{"detail": {"code", "message"}}` with 401/403/404/409/422.

## Run it alone

```bash
cd prototype/backend/product_services
pip install -r notifications/requirements.txt
python -m notifications.demo            # full synthetic story (or --lang ar)
FINFORALL_ENV=dev FINFORALL_DEV_TOKENS="demo-token-baya:demo-baya" \
NOTIFICATIONS_INTERNAL_TOKEN=change-me uvicorn notifications.dev_app:app --port 8004   # /docs
cd ../.. && python -m pytest tests/product/quality_safety -q
```

## Limitations

- Rules only. ML anomaly detection needs real labelled data and evaluation (brief: "rules first").
- Step-up verification, wallet freeze and support routing are **simulated**: no provider integration.
- Threshold totals and rule baselines use events observed since tracking started, not the Fineract ledger.
- Reports stay in `submitted`. There is no back-office workflow.
- In-process handling plus a DB inbox, no broker.
