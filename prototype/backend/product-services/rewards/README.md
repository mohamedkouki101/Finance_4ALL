# Rewards + payment reminders: dimension 2, Usage

**Status: implemented** (points ledger, badges, levels, challenges, reminders). Points have **no cash value**.
Partner vouchers or discounts are **planned** (they need partners). Recurring payments are **not built**: they need
wallet rails, so FinALL only reminds.

## Feature card
| | |
|---|---|
| Barrier / dimension | Low and occasional use of digital payments. Dimension 2 (Usage): encourage meaningful, responsible use. |
| Principle | Reward healthy habits, **never spending more**. No rule depends on an amount, payment rules fire once, weekly caps apply, and giving consent to data sharing is never rewarded. |
| Owning layer | `backend/product-services/rewards` (tables `rwd_*`), separate from the wallet ledger |
| Data | Verified events only: final wallet transactions (same JSON as dimension 4) and behavior events from other modules |
| Correctness | Append-only ledger. One grant per `(user, rule, source)` (unique constraint). A reversed transaction adds a compensating negative row. Events are deduplicated by id. The engine never raises into the caller. |
| Tests | `prototype/tests/product/usage/test_rwd_*.py` |

## Rules `rewards-rules-v1` (also served by `GET /api/v1/rewards/rules`, FR/AR)
| Code | Points | Habit family | Limit | Trigger |
|---|---|---|---|---|
| `first_digital_payment` | 50 | payments | once | first completed debit `merchant_payment`/`transfer`/`bill_payment`/`qr_payment` |
| `first_bill_payment` | 30 | payments | once | first completed `bill_payment` |
| `first_protected_sale` | 40 | payments | once | escrow released, as seller |
| `first_protected_purchase` | 40 | safety | once | escrow released, as buyer |
| `security_feature` | 20 | safety | once per feature | `lock_screen_privacy`, `trusted_contact`, `quiet_hours`, `spending_threshold` (**not** `security_signals_consent`) |
| `savings_week` | 15 | saving | 1 per week | behavior `savings_contribution` or txn `savings_deposit` |
| `budget_week_kept` | 20 | budgeting | 1 per week | behavior `budget_week_kept` |
| `learning_completed` | 10 | learning | once per lesson, 3 per week | behavior `learning_completed` with `ref` = lesson id |

**Levels** (optional, `show_level`) count the distinct habit families achieved, not points or wealth:
Beginner (0–1), Explorer (2), Smart user (3–4) and Independent (5). The summary says which families are missing.

**Challenges** (opt-in): `save_3_weeks` (+30), `budget_2_weeks` (+30) and `learn_3` (+20). Progress counts from the moment
the user joins. Each bonus is paid once per user, so leaving and re-joining can't farm it.

**Payment reminders**: monthly (day 1–31, clamped to the month's last day), weekly or one-off, with 0–7 days' notice.
A daily job sends one reminder per due date. "Mark paid" is self-reported: no money moves and no points are given.

## API
| Method | Path | Auth |
|---|---|---|
| GET | `/api/v1/rewards?lang=` (points, level, badges, challenges, disclaimer) | user |
| GET | `/api/v1/rewards/history?page=&page_size=` (ledger with explanation + provenance) | user |
| GET | `/api/v1/rewards/rules` | user |
| GET / POST | `/api/v1/rewards/preferences` (`enabled`, `show_level`) | user |
| GET | `/api/v1/rewards/challenges` · POST `/api/v1/rewards/challenges/{code}/join\|leave` | user |
| POST | `/api/v1/rewards/evaluate` (wallet transaction event) | `X-Internal-Token` |
| POST | `/api/v1/internal/rewards/behaviors` | `X-Internal-Token` |
| POST / GET | `/api/v1/payment-reminders` (`Idempotency-Key` on POST) | user |
| GET | `/api/v1/payment-reminders/upcoming?days=14` | user |
| PATCH / DELETE | `/api/v1/payment-reminders/{id}` (delete = soft) | owner |
| POST | `/api/v1/payment-reminders/{id}/paid` | owner |
| POST | `/api/v1/internal/payment-reminders/run` | `X-Internal-Token` |

## In-process functions (no HTTP)
```python
rewards.evaluate_transaction(TransactionEvent(...)) -> EvaluationResult   # wallet integration, after each FINAL txn
rewards.record_behavior(BehaviorEvent(event_id, user_id, kind, ref, occurred_at, source_module)) -> EvaluationResult
rewards.on_escrow_change                       # escrow.hooks.subscribe(rewards.on_escrow_change)
rewards.run_due_reminders(session)             # daily scheduler
```
`BehaviorEvent.kind` is one of `savings_contribution`, `budget_week_kept`, `learning_completed`, `security_feature_enabled`,
`protected_purchase_completed` or `protected_sale_completed`. `EvaluationResult.status` is `processed`, `duplicate`,
`not_eligible`, `disabled` or `error`.
