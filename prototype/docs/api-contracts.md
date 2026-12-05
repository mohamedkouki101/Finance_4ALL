# FINFORALL API contracts

Base path `/api/v1`. Currency TND (shown as `DT`), amounts as decimal strings with 3 places. Datetimes are ISO 8601 with a timezone.
Status per endpoint: **functional**, **mocked**, **simulated** or **internal**.


## Dimension 2: Usage (protected purchase, rewards, payment reminders)

Owner modules: `backend/product-services/escrow` and `backend/product-services/rewards`. Full details are in their READMEs.

| Method | Path | Status | Auth |
|---|---|---|---|
| POST | `/escrow` (`Idempotency-Key` supported) | **simulated** (no money held) | user |
| GET | `/escrow?role=buyer\|seller&state=&page=1&page_size=20` | functional | user |
| POST | `/escrow/join` `{reference, invite_code}` | functional | user |
| GET | `/escrow/{id}?lang=fr\|ar` | functional | party only (else 404) |
| POST | `/escrow/{id}/transition` (`Idempotency-Key` supported) | **simulated** hold/release/refund | party, role-checked |
| POST | `/internal/escrow/{id}/resolve` `{outcome: refund_buyer\|release_to_seller}` | **simulated** back office | `X-Internal-Token` |
| POST | `/internal/escrow/process-timeouts` | internal job | `X-Internal-Token` |
| GET | `/rewards`, `/rewards/history`, `/rewards/rules`, `/rewards/challenges` | functional (points are not money) | user |
| GET / POST | `/rewards/preferences` | functional | user |
| POST | `/rewards/challenges/{code}/join\|leave` | functional | user |
| POST | `/rewards/evaluate` (same transaction event JSON as dimension 4) | internal | `X-Internal-Token` |
| POST | `/internal/rewards/behaviors` | internal | `X-Internal-Token` |
| POST / GET | `/payment-reminders` · GET `/payment-reminders/upcoming?days=14` | functional (reminds only, never pays) | user |
| PATCH / DELETE | `/payment-reminders/{id}` · POST `/payment-reminders/{id}/paid` | functional | owner |
| POST | `/internal/payment-reminders/run` | internal job | `X-Internal-Token` |

**Create order:** `{"creator_role": "seller|buyer", "title", "description"?, "amount": "320.000", "seller_label", "delivery_days"?}`.
The creator receives `invite_code` and `share_payload` (`finall://escrow/join?ref=ESC-XXXXXX&code=NNNNNN`, a simulated deep link / QR).

**Transition:** `{"action": "fund|cancel|mark_delivered|confirm_receipt|open_dispute|refund", ...}`.
- `fund` needs `confirm_amount` + `confirm_reference` (the handshake). A mismatch returns 409 `confirmation_mismatch`.
- `mark_delivered` accepts an optional `handover_code` (the buyer's 6 digits), which confirms receipt and releases at once.
- `open_dispute` needs `reason` (`not_received|not_as_described|damaged|wrong_item|other`) and an optional `note`.

**Order response:** `{id, reference, state, my_role, title, seller_label, amount, counterparty_joined, allowed_actions, next_step, deadlines{fund_by, deliver_by, confirm_by}, invite_code?, share_payload?, handover_code? (buyer only), hold_reference, settlement_reference, history[{action, from_state, to_state, actor_role, note, at}], rule_version, simulated: true, disclaimer}`.

**States:** `CREATED → FUNDED → DELIVERED → CONFIRMED → RELEASED`, `FUNDED|DELIVERED → DISPUTE → REFUNDED|RELEASED`, `CREATED → CANCELLED|EXPIRED`, `FUNDED → REFUNDED` (seller refund or no delivery by the deadline), `DELIVERED → CONFIRMED` (buyer silent past `confirm_by`).

**Behavior event** (other modules → rewards, in-process `rewards.record_behavior` or internal HTTP):
`{"event_id", "user_id", "kind": "savings_contribution|budget_week_kept|learning_completed|security_feature_enabled|protected_purchase_completed|protected_sale_completed", "ref"?, "occurred_at", "source_module", "simulated"}`.
The response is `{event_id, status: processed|duplicate|not_eligible|disabled|error, granted[{rule_code, points, title}], points_total}`.

**Reminder body:** `{"label", "expected_amount"?, "schedule": "monthly|weekly|once", "day_of_month"|"weekday"|"due_date", "remind_days_before": 0-7}`.

**Notification types sent to dimension 4** (`notify_user`): `escrow_update`, `reward_earned`, `payment_reminder`.
