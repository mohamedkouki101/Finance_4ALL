# FINFORALL API contracts

Base path `/api/v1`. Currency TND (shown as `DT`), amounts as decimal strings with 3 places. Datetimes are ISO 8601 with a timezone.
Status per endpoint: **functional**, **mocked**, **simulated** or **internal**.

## Dimension 4: Quality & security (notifications, spending thresholds, security engine)

Owner module: `backend/product-services/notifications`. Full details are in its README.

| Method | Path | Status | Auth |
|---|---|---|---|
| GET | `/notifications?page=1&page_size=20&unread_only=false` | functional | user |
| POST | `/notifications/{id}/read` | functional | user (owner only, else 404) |
| GET | `/notifications/preferences` | functional | user |
| POST | `/notifications/preferences` | functional; push/SMS channels **simulated** | user |
| POST | `/spending-thresholds` (`Idempotency-Key` supported) | functional | user |
| GET | `/spending-thresholds?include_inactive=false` | functional | user |
| GET | `/spending-thresholds/status` | functional (observed totals, indicative) | user |
| PATCH / DELETE | `/spending-thresholds/{id}` | functional (delete = soft) | user (owner only) |
| GET | `/security/alerts?min_level=low&page=1&page_size=20` | functional | user |
| GET | `/security/alerts/{id}` | functional | user (owner only) |
| POST | `/security/alerts/{id}/feedback` | functional; freeze **simulated** | user (owner only) |
| POST | `/security/reports` (`Idempotency-Key` supported) | functional; support routing **simulated** | user |
| GET | `/security/reports`, `/security/reports/{id}` | functional | user (owner only) |
| POST / GET | `/security/trusted-contacts` | functional | user |
| DELETE | `/security/trusted-contacts/{id}` | functional (soft) | user (owner only) |
| GET | `/security/trusted-contacts/alerts` | functional; SMS **simulated** | user |
| GET | `/security/transactions/{txn_id}` | functional | user (owner only) |
| GET | `/security/audit?page=1&page_size=20` | functional | user |
| POST | `/internal/transaction-events` | internal | `X-Internal-Token` (+ `X-FinALL-Timestamp` / `X-FinALL-Signature` when `NOTIFICATIONS_WEBHOOK_SECRET` is set) |
| POST | `/internal/notifications/retry` | internal | `X-Internal-Token` |
| GET | `/internal/security/metrics` | internal (prototype results) | `X-Internal-Token` |

**Transaction event** (emitted by the wallet integration after a Fineract operation is final)

```json
{"event_id": "fineract-txn-8812-completed", "txn_id": "8812", "user_id": "<backend-resolved>",
 "direction": "debit", "txn_type": "merchant_payment", "amount": "12.500", "currency": "TND",
 "status": "completed", "occurred_at": "2026-12-02T10:00:00+01:00", "category": "food",
 "counterparty_label": "Épicerie", "source": "fineract", "simulated": false,
 "fee": "0.500", "balance_after": "120.250",
 "device_id": "<opaque>", "location_region": "Kairouan", "auth_failed_attempts": 0}
```
The last five fields are optional. Device and region are used only with the user's consent and are stored hashed.
The response is `202 {"event_id", "status": "processed|duplicate|failed|error", "notifications_created"}`. It never returns 5xx because of a notification or security problem.

**Threshold body:** `{"kind": "period_total", "period": "week", "amount": "150.000", "category": "food", "warn_at_percent": 80, "label": "Courses"}`. `kind` is `single_transaction` or `period_total`. `period` is required for `period_total`.

**Preferences body (partial):** `language` (`fr`/`ar`), `transaction_receipts`, `threshold_alerts`, `push_simulated`, `sms_simulated`, `lock_screen_details`, `quiet_hours_start`/`quiet_hours_end` (`HH:MM`, null = off), `security_signals_consent` (turning it off erases stored device/region hashes), `learning_suggestions` (opt-in, default off).

**Signature:** `X-FinALL-Signature: sha256=<hex HMAC-SHA256(secret, "<X-FinALL-Timestamp>.<raw body>")>`. A timestamp older than 300 s returns 401 `stale_timestamp`. A bad signature returns 401 `bad_signature`.

**In-process functions for other modules (no HTTP):**
- `notify_user(UserNotification) -> NotifyResult`. `type` is `learning_suggestion`; `title` ≤ 120 chars, `body` ≤ 500 chars, `dedupe_key`, `data`, `rule_version`, `simulated`. `status` is `created`, `duplicate`, `suppressed_by_preference` or `error`. It never raises.
- `get_user_language(user_id) -> "fr" | "ar" | None`. It never raises.

**Risk assessment:** `{id, txn_id, risk_score, risk_level: none|low|medium|high, reasons: [{code, points, detail}], checks: [{code, result: triggered|passed|skipped, note}], explanation, recommended_action, provider_verification, rule_version, user_feedback, assessed_at, disclaimer}`.

**Fraud report body:** `{"reason": "not_me|suspicious_message|lost_phone|wrong_amount|other", "txn_id"?, "description"?, "request_freeze": false}`. The response carries `reference` (`FIN-XXXXXX`), `freeze: {requested, supported: false, message}`, `support_contact` and `next_steps`.

**Trusted contact body:** `{"display_name", "phone": "+216XXXXXXXX", "user_alias", "language", "events": ["security_alert_high", "fraud_report"]}`. Max 2. The phone is returned masked.

**Notification types:** `transaction_receipt`, `transaction_failed`, `transaction_reversed`, `threshold_warning`, `threshold_reached`, `security_alert`, `fraud_report_received`, `learning_suggestion` (sent by other modules). Each carries provenance: `source_txn_id`, `threshold_id`, `rule_version`, `simulated`, `created_at`.

**Errors:** `{"detail": {"code", "message"}}` with 401, 403, 404, 409 (idempotency conflict) or 422.

## Dimension 1: Access (USSD channel, access preferences)

Owner modules: `backend/ussd` (USSD, **simulated**: no telecom operator) and `backend/product-services/access`. Full details are in their READMEs.

| Method | Path | Status | Auth |
|---|---|---|---|
| POST | `/ussd` (form: `sessionId, serviceCode, phoneNumber, text`) → `text/plain` `CON …` / `END …` | **simulated** network; ledger **simulated** until `mifos-integration` exists | `X-USSD-Gateway-Token` (the caller is the aggregator; the user is the network-provided `phoneNumber`) |
| POST | `/ussd/enrollments` `{phone, display_name}` | functional (activation on the phone, simulated channel) | user |
| GET / DELETE | `/ussd/me` | functional | user (own link only) |
| PUT | `/ussd/me/transfers-block` `{blocked}` | functional | user |
| GET | `/ussd/receipts?limit=20&offset=0` | functional | user (sent or received only) |
| GET / PATCH / DELETE | `/access/preferences` | functional | user |
| GET | `/access/profile` (reads `Save-Data` and `ECT` request headers, never stores them) | functional | user |
| GET / POST | `/ussd-simulator`, `/ussd-simulator/phones`, `/ussd-simulator/send` (outside `/api/v1`) | **simulated**, dev only (404 elsewhere) | none (`FINFORALL_ENV=dev` only) |

**USSD menu:** `1` balance (PIN) · `2` send (recipient, amount, confirm, PIN) · `3` last 3 movements (PIN) · `4` today (PIN; the daily debrief once dimension 5 provides it) · `5` security (block transfers without PIN, unblock or change PIN with PIN) · `6` help · `0` language (fr/ar) · `00` back to the menu.
HTTP 200 for every user error (wrong PIN, limit, unknown number). 400 for a malformed request, 401 for a missing/wrong gateway token, 503 if `USSD_GATEWAY_TOKEN` is not set.
A screen is at most 182 characters in GSM-7, 80 when the text needs UCS-2 (Arabic).

**Enrollment response:** `{"phone_masked", "status": "pending", "activation_code": "NNNNNN", "expires_at", "service_code", "instructions": {"fr", "ar"}, "simulated": true}`. The code is shown once; the user dials the service code from that phone, types it and chooses a PIN.

**Receipt:** `{"reference": "FF-1001", "direction": "sent|received", "counterparty_label", "amount": "50.500", "currency": "TND", "created_at", "channel": "ussd", "ledger_txn_id", "ledger_kind": "simulated|fineract", "rule_version", "simulated"}`.

**Events:** each final transfer emits two dimension 4 `TransactionEvent`s (`event_id` `ussd-FF-1001-debit` / `-credit`, `source: "ussd_simulator"`), through `notifications.handle_transaction_event` once wired. Security events (PIN locked, transfers blocked/unblocked, PIN changed, activation) go to `notify_user(type="account_security")`, and a language chosen on USSD to `set_user_language(..., via="ussd")` (dimension 4 v4.2).

**Profile:** `{"interface_mode", "guided_help", "lite_mode", "text_size", "high_contrast", "reduce_motion", "screen_reader_hints", "language", "language_source", "ussd": {"suggested", "status", "service_code", "simulated"}, "reasons": [{"code", "fr", "ar"}], "hints_used": {"save_data", "ect", "stored": false}, "rule_version"}`.
