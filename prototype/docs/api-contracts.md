# FINFORALL API contracts

Base path `/api/v1`. Currency TND (shown as `DT`), amounts as decimal strings with 3 places. Datetimes are ISO 8601 with a timezone.
Status per endpoint: **functional**, **mocked**, **simulated** or **internal**.

## Dimension 4: Quality & safety (notifications + spending thresholds)

Owner module: `backend/product-services/notifications`. Full details are in its README.

| Method | Path | Status | Auth |
|---|---|---|---|
| GET | `/notifications?page=1&page_size=20&unread_only=false` | functional | user |
| POST | `/notifications/{id}/read` | functional | user (owner only, else 404) |
| GET | `/notifications/preferences` | functional | user |
| POST | `/notifications/preferences` | functional; push/SMS channels **simulated** | user |
| POST | `/spending-thresholds` (`Idempotency-Key` header supported) | functional | user |
| GET | `/spending-thresholds?include_inactive=false` | functional | user |
| GET | `/spending-thresholds/status` | functional (observed totals, indicative) | user |
| PATCH | `/spending-thresholds/{id}` | functional | user (owner only) |
| DELETE | `/spending-thresholds/{id}` | functional (soft delete) | user (owner only) |
| POST | `/internal/transaction-events` | internal | `X-Internal-Token` |
| POST | `/internal/notifications/retry` | internal | `X-Internal-Token` |

**Threshold body**

```json
{"kind": "period_total", "period": "week", "amount": "150.000",
 "category": "groceries", "warn_at_percent": 80, "label": "Courses"}
```
`kind` is `single_transaction` or `period_total`. `period` (`day`, `week` or `month`) is required for `period_total`. `warn_at_percent` is 50–95 and applies to `period_total` only.

**Transaction event** (emitted by the wallet integration after a Fineract operation is final)

```json
{"event_id": "fineract-txn-8812-completed", "txn_id": "8812", "user_id": "<backend-resolved>",
 "direction": "debit", "txn_type": "merchant_payment", "amount": "12.500", "currency": "TND",
 "status": "completed", "occurred_at": "2026-12-02T10:00:00+01:00", "category": "groceries",
 "counterparty_label": "Épicerie", "source": "fineract", "simulated": false}
```
The response is `202 {"event_id", "status": "processed|duplicate|failed|error", "notifications_created"}`. It never returns 5xx because of a notification problem.

**Notification types:** `transaction_receipt`, `transaction_failed`, `transaction_reversed`, `threshold_warning`, `threshold_reached`. Each carries provenance: `source_txn_id`, `threshold_id`, `rule_version` (`thresholds-v1`), `simulated`, `created_at`.

**Errors:** `{"detail": {"code", "message"}}` with 401, 403, 404, 409 (idempotency conflict) or 422.
