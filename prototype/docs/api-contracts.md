# FINFORALL API contracts

Base path `/api/v1`. Currency TND (shown as `DT`), amounts as decimal strings with 3 places. Datetimes are ISO 8601 with a timezone.
Status per endpoint: **functional**, **mocked**, **simulated** or **internal**.

Conventions shared by all modules: JSON, UTC ISO-8601 with `Z`, money as decimal strings with 3 places
(`"12.500"`) plus display text `12.500 DT`, errors `{"detail": {"code": str, "message": str}}`, user id
resolved by the backend (never from the client), `Idempotency-Key` header on retryable writes.

## Dimension 4: Quality & security (notifications, spending thresholds, security engine)

Owner module: `backend/product_services/notifications`. Full details are in its README.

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
- `notify_user(UserNotification) -> NotifyResult`. `type` is `learning_suggestion` (opt-in), or `escrow_update` / `reward_earned` / `payment_reminder` (dimension 2, not gated here), or `account_security` (dimension 1 USSD notices, not gated, ignores quiet hours); `title` ≤ 120 chars, `body` ≤ 500 chars, `dedupe_key`, `data`, `rule_version`, `simulated`. `status` is `created`, `duplicate`, `suppressed_by_preference` or `error`. It never raises.
- `get_user_language(user_id) -> "fr" | "ar" | None`. It never raises.
- `set_user_language(user_id, lang, via) -> bool` (`lang` `fr`/`ar`, `via` e.g. `ussd`). Audited as `preferences.updated` with `{fields: [language], via}`. It never raises.

**Risk assessment:** `{id, txn_id, risk_score, risk_level: none|low|medium|high, reasons: [{code, points, detail}], checks: [{code, result: triggered|passed|skipped, note}], explanation, recommended_action, provider_verification, rule_version, user_feedback, assessed_at, disclaimer}`.

**Fraud report body:** `{"reason": "not_me|suspicious_message|lost_phone|wrong_amount|other", "txn_id"?, "description"?, "request_freeze": false}`. The response carries `reference` (`FIN-XXXXXX`), `freeze: {requested, supported: false, message}`, `support_contact` and `next_steps`.

**Trusted contact body:** `{"display_name", "phone": "+216XXXXXXXX", "user_alias", "language", "events": ["security_alert_high", "fraud_report"]}`. Max 2. The phone is returned masked.

**Notification types:** `transaction_receipt`, `transaction_failed`, `transaction_reversed`, `threshold_warning`, `threshold_reached`, `security_alert`, `fraud_report_received`, plus `learning_suggestion`, `escrow_update`, `reward_earned`, `payment_reminder`, `account_security` (sent by other modules). Each carries provenance: `source_txn_id`, `threshold_id`, `rule_version`, `simulated`, `created_at`.

**Errors:** `{"detail": {"code", "message"}}` with 401, 403, 404, 409 (idempotency conflict) or 422.


## Dimension 2: Usage (protected purchase, rewards, payment reminders)

Owner modules: `backend/product_services/escrow` and `backend/product_services/rewards`. Full details are in their READMEs.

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

## Dimension 1: Access (USSD channel, access preferences)

Owner modules: `backend/ussd` (USSD, **simulated**: no telecom operator) and `backend/product_services/access`. Full details are in their READMEs.

| Method | Path | Status | Auth |
|---|---|---|---|
| POST | `/ussd` (form: `sessionId, serviceCode, phoneNumber, text`) → `text/plain` `CON …` / `END …` | **simulated** network; ledger **simulated** until `mifos_integration` exists | `X-USSD-Gateway-Token` (the caller is the aggregator; the user is the network-provided `phoneNumber`) |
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

## Dimensions 5-6: AUTONOMY (financial education + autonomy)

Module `backend/product_services/autonomy`, prefix `/api/v1/autonomy`. All routes require auth (401
otherwise). Another user's resource id → **404 `not_found`**. Request bodies reject unknown fields (422).

Wallet data (`/money/*`, debrief, goal suggestion, wallet-aware recommendations, mentor money tools) comes from
`autonomy/wallet` (synthetic demo personas, every item `simulated: true`, never stored) and requires consent
`aut.personalize.spending_summary`; without it → **403 `consent_required`**. No route stores a balance or a
transaction. Rule versions are returned with every derived result.

| Method | Path | Purpose | Status |
|---|---|---|---|
| GET | `/me` | profile: language (`fr`/`ar`/`tn`), `language_experimental`, `nudges_enabled`, stages per dimension | functional |
| PATCH | `/me` | `{language?, nudges_enabled?}` (at least one) | functional |
| DELETE | `/me/data` | erase all AUTONOMY data of the user (every `aut_*` row incl. consents, goals, category corrections, self-reports, nudge dismissals, season runs, predictions, confidence self-checks, plus mentor memory) → `{deleted: {table: n}}` | functional |
| GET | `/consents` · POST `/consents` `{scope}` (201) · DELETE `/consents/{scope}` (204) | scopes `aut.personalize.spending_summary`, `aut.personalize.savings_goals`, `aut.ai_mentor.external_llm` | functional |
| GET | `/progress` | stages, stage history with evidence ids, baseline vs latest %, assisted/independent counts, disclaimer | functional |
| GET | `/lessons` · `/lessons/{id}` | the 9 golden rules: list (`title`, `rule`, `try_scenario_id`) / card with `story`, `rule`, `body` (≤ 2), check items (no answers), `try_scenario_id`. Reading records nothing | functional |
| POST | `/lessons/{id}/check` | `{answers: {item_id: answer}}` → per-item feedback, by-dimension %, knowledge evidence (idempotent) | functional |
| GET | `/assessments/next` | `{form: baseline_a\|baseline_b, kind: baseline\|reassessment}` | functional |
| POST | `/assessments` (201) · `/assessments/{id}/submit` | start form, submit answers (idempotent) | functional |
| GET | `/scenarios` | scenarios with `data_label` `fictional`/`personal`, `is_transfer` | simulated data |
| POST | `/simulations` (201) | `{scenario_id, inputs?, goal_id?}`; personal scenario without data → `inputs_required` + `context_status` | functional, simulated data |
| GET | `/simulations/{id}` | session view (no rubric weights), `events`, `explanation` | functional |
| POST | `/simulations/{id}/hint` | next hint (max 2); independent challenge → 403 `independent_challenge` | functional |
| POST | `/simulations/{id}/submit` | `{decisions, reason_ids, event_ids? ≤ 5, explanation? ≤ 600, prediction_answer?}` → engine outputs (`engines-v3`), pass/fail, reason feedback, `mistake_tags`, and `prediction {answer, expected, correct}` when answered (`engine_passed`: `yes`/`no`; `first_shortfall_month`: month or 0); bad answer → 422 `invalid_prediction` (idempotent). The view (`GET /simulations/{id}`) carries the `prediction` question | functional |
| POST | `/lab/preview` | `{scenario_id, decisions, event_ids?, simulation_id? (personal scenarios)}` → outputs, `engine_ok`, `saved: false`. Nothing stored, no evidence. Independent challenge → 403 | functional, simulated data |
| POST | `/lab/compare` | same plus `options` (2-3 decision sets) → previews + `highlights [{metric, goal, best_index, values}]` | functional, simulated data |
| GET | `/recommendations` · POST `/recommendations/{id}` `{action: dismiss\|snooze\|done, snooze_days?}` | next steps with plain-language reason (`reco-v3`; `mistake_pattern`: a tag in ≥ 2 distinct Lab attempts among the last 10 → the golden rule, then the replay scenario, with `detail{fr,ar}` naming the months observed; wallet rules `spending_spike`, `no_buffer`, `goal_off_track` only with spending consent) | functional |
| GET | `/nudges` | ≤ 3 deterministic suggestions `{key, kind, text{fr,ar}, action, rule_version: nudges-v1}`: `explain_mistakes`, `milestone`, `ready_challenge`, `debrief_ready` (needs spending consent). `[]` when `nudges_enabled` is false | functional |
| POST | `/nudges/{key}/dismiss` | never shown again for this user (idempotent); unknown kind → 422 `unknown_nudge` | functional |
| GET | `/money/transactions` | `?period=week\|month&offset=0..24&page&size≤100` → categorized items (`cat-v1`, source `rule`/`user`, confidence), `categories`, `data_label: simulated` | functional, **simulated data** |
| POST | `/money/transactions/{txn_id}/category` | `{category, apply_to_counterparty?}` → corrected item; unknown txn → 404, unknown category → 422 | functional, simulated data |
| GET | `/money/summary` | `?period&offset` → `actual` (completed only; refunds offset their category; `null` with no history), `pending`, `failed_count`, `change_vs_previous`, `estimate` (pace, current month after 7 days), `coverage.insufficient_data`, labels (`insights-v1`) | functional, simulated data |
| GET | `/money/debrief` | `?date=YYYY-MM-DD` (default yesterday) → facts, estimates, missing, one learning link, optional non-judgmental suggestion, `texts{fr,ar}` (`debrief-v1`) | functional, simulated data |
| GET · POST (201) | `/goals` | list / create `{label ≤ 60, target, target_date?}` (idempotent) | functional |
| GET · PATCH | `/goals/{id}` | view (`?monthly_plan=60.000` adds a projection) / `{label?, target?, target_date?, status?: active\|archived}` | functional |
| POST | `/goals/{id}/entries` | `{amount (negative = taken back), entered_on?}` self-reported set-aside, never a money movement (idempotent); total < 0 → 422 `negative_total`. View: milestones 25/50/75/100, projection, `suggestion` (estimate from wallet, needs consent and ≥ 3 months) (`goals-v1`) | functional |
| GET | `/report` | learned, skills + timeline, challenges, decision quality per domain, needs work (≤ 2), next steps, and **four evidence classes kept apart**: `learning`, `simulated`, `self_reported`, `platform` (label `simulated`, only with consent); `insufficient_data` instead of zeros; `growth_story` (`growth-v1`): then vs now per season played twice, stage timeline, patterns no longer seen, confidence self-checks apart (label `self_reported_not_validated`), weekly tasks, platform with consent; no engagement counters (`report-v2`) | functional |
| GET | `/journey` | ≤ 2 focus dimensions with steps `lesson → practice → explain → challenge` and status `done\|current\|available\|locked`; challenge locked until stage `apply`; `season {season_id, status: not_started\|in_progress\|completed, run_id}` = next guided season, the independent one after all guided seasons and planning ≥ apply (`journey-v2`) | functional |
| GET · POST | `/self-reports` | weekly check-in `{tracked_spending, kept_budget, set_aside, checked_offer, week_of?}`, upserted per ISO week; future week → 422 `future_week` | functional (self-reported, not verified) |
| POST | `/mentor/chat` | `{message ≤ 2000, mode: explain\|teach\|challenge\|reflect\|hint, simulation_id?, season_run_id? (marks the open month assisted; independent season → 403), lesson_id?, attempt_id?, conversation_id? (`[A-Za-z0-9_-]{1,64}`)}` → `{text, outcome: answer\|refused\|consent_needed\|fallback, used_llm, tools_called, suggested_actions, data_labels, language_rendered, experimental, derja_status, fallback_reason: null\|no_consent\|no_llm\|llm_busy\|llm_error\|grounding\|tool_budget, retry_after_s}`; a busy/error fallback starts with a sentence saying the AI is not answering. Tools are read-only: results item by item (submitted attempts only), spending summary / debrief / goals as aggregates (no counterparty, no transaction id) | functional with Groq keys + consent; template mode otherwise; Derja experimental (rendering also needs the consent, else Arabic) |
| GET | `/seasons` | fictional seasons `{id, version, title, persona, place, months: 12, independent, data_label: fictional}` | functional, fictional data |
| POST | `/seasons/{id}/runs` (201; 200 on replay) | start a run (`Idempotency-Key`); creates an attempt `kind=season` | functional |
| GET | `/season-runs/{run_id}` | `status in_progress\|completed`, `current_month`, `current_card` (income, costs, carried balance/reserve/family debt, instalments due, event + options, checkpoint question, `hints_available`, `mentor_allowed`), `past` (engine state, why, options), `assisted_months`, `predictions`, `debrief` when completed, `season_updated` | functional |
| POST | `/season-runs/{run_id}/months/{m}` | `{option_id, set_aside: "50.000"}` → `{run, state, why, completed, debrief?}` (`season-v1`, recomputed from month 1). Month ≠ next → 409 `month_out_of_order`; already played → 409 `month_already_played`; completed → 409 `run_completed`; content version changed → 409 `season_updated`; decision differs from the checkpoint answer → 409 `decision_locked`. `Idempotency-Key` per month. Month 12 records one evidence row per dimension (own pass rule each) | functional |
| POST | `/season-runs/{run_id}/predictions` | `{month, option_id, set_aside, answer: yes\|no}` for the open checkpoint month → `{month, correct, expected, locked}`; records `prediction` evidence on the season's dimensions + `knowledge`; locks the decision. Not a checkpoint → 422 `not_a_checkpoint`; second answer → 409 `prediction_locked` | functional |
| POST | `/season-runs/{run_id}/hint` | official hint for the open month (marks it assisted); independent → 403; none left → 409 `no_more_hints` | functional |
| POST | `/lab/season-replay` | `{run_id, from_month (played), decisions[]}` → `original` and `replay` timelines + `highlight` (lowest balance), `saved: false`; nothing stored; independent run → 403; unplayed month → 422 `invalid_month` | functional, fictional data |
| GET · POST (201) | `/self-checks` | confidence self-check: `{due, label, statements, note, entries}` / `{answers: {plan_big_expense, new_decision_alone, unexpected_expense: 1..5}}`; due at the first season, then every 14 days, else 409 `too_soon`. Never evidence, never a stage | functional (self-reported, not a validated scale) |
| GET | `/mentor/status` | `{llm_configured, model, keys_configured, keys_available, keys_resting, keys_disabled, next_key_in_s, consent, derja_renderer, provider}` (counts only, never a key) | functional |

Error codes: `unauthorized` 401 · `consent_required`, `independent_challenge` 403 · `not_found` 404 ·
`idempotency_conflict`, `already_submitted`, `no_more_hints`, `not_submitted`, `month_out_of_order`, `month_already_played`, `run_completed`, `season_updated`, `decision_locked`, `prediction_locked`, `too_soon` 409 · `inputs_required`,
`invalid_amount`, `invalid_decision`, `missing_decision`, `unknown_reason`, `unknown_item`, `missing_answer`,
`unknown_scope`, `unknown_category`, `unknown_event`, `negative_total`, `future_week`, `unknown_nudge`, `invalid_prediction`, `not_a_checkpoint`, `invalid_month` 422.

### Contracts AUTONOMY needs from other teams (PROPOSED, not implemented by them yet)

Full text: the teammate contracts doc (C1–C7). AUTONOMY works without any of them (fallbacks below).

| # | Owner | What AUTONOMY calls | Fallback today |
|---|---|---|---|
| C1 | API gateway | middleware sets `request.state.user_id` (backend-resolved) | dev bearer tokens (`AUTONOMY_DEV_TOKENS`, dev only) |
| C2 | user profile | `profile.get_user_language(user_id) -> "fr"\|"ar"\|None` | `fr`, user picks in `/me` |
| C3 | spending tracker | `spending_tracker.get_spending_summary(user_id, period) -> dict` (aggregates only, `completeness`) behind consent + `AUTONOMY_ENABLE_CONTEXT_C3` | AUTONOMY now ships its own `/money/*` on the synthetic wallet source; C3 stays off |
| C4 | savings goals | `savings_goals.list_savings_goals(user_id) -> [{goal_id, target_amount, saved_amount, as_of, source}]` behind consent + `AUTONOMY_ENABLE_CONTEXT_C4` | served by AUTONOMY's own `/goals` (default provider `goals.context_provider`, on); null stays null, never 0; > 35 days → `stale` |
| Wallet | ledger owner (Fineract adapter) | a `WalletSource.transactions(user_id, start, end)` implementation through `backend/mifos_integration` | `AUTONOMY_WALLET_SOURCE=synthetic`; `fineract` raises `NotImplementedError` (**planned**) |
| C5, C6 | see contracts doc | not called by AUTONOMY code in this branch | n/a |
| C7 | shared LLM client | AUTONOMY ships its own (`agent/service.get_chat_model`, Groq, key pool); offered to the Copilot owner | n/a |

## Dimension 3: Fit (insurance discovery) + API gateway

Owner modules: `backend/api_gateway` (the FastAPI app, `create_app`) and `backend/product_services/insurance` + `consents`. Full details: `docs/merge-dimension-3.md`.

> **To unify (merge decision):** the gateway's error envelope is `{"error": {code, message, details}}`, the other modules answer `{"detail": {code, message}}`. Pick one when every router is mounted in the gateway.

Base URL (local): `http://127.0.0.1:8000`. Interactive docs: `/docs`.
Status: **functional** (real logic) · **mocked** (fake response) · **simulated** (stands in for a real-world integration).

### Conventions of the API gateway
- Auth: `Authorization: Bearer <token>`. The user id comes only from the token; any user id in a query, header or body is ignored. Auth itself is **simulated** (demo tokens from `FINFORALL_DEMO_TOKENS`).
- Errors: `{"error": {"code", "message", "details"}}` with codes `unauthorized` (401), `not_found` (404), `conflict` (409), `validation_error` (422), `unavailable` (503).
- Lists: `limit` (1–50, default 20) and `offset`; response has `items`, `total`, `limit`, `offset`.
- Languages: `lang=fr|ar`. Currency TND, shown as DT. Dates ISO-8601.
- Retryable writes take an `Idempotency-Key` header (in-memory store until the DB exists).

### Endpoints

| Method · Path | Auth | Status | Notes |
|---|---|---|---|
| `GET /health` | no | functional | `{"status": "ok"}` |
| `GET /api/v1/me` | yes | functional (auth simulated) | `{"user_id"}` |
| `GET /api/v1/insurance/products?lang&type&limit&offset` | no | functional · data **simulated** | Catalog cards, no personal data |
| `GET /api/v1/insurance/products/{id}?lang` | no | functional · data **simulated** | 404 if unknown |
| `GET /api/v1/insurance/compare?ids=a,b[,c]&lang` | no | functional · data **simulated** | 422 unless 2–3 ids, 404 if one is unknown |
| `GET /api/v1/consents` | yes | functional | Both purposes, `granted: false` by default |
| `POST /api/v1/consents` | yes | functional | `{purpose: insurance_personalization\|cashflow_headsup, granted}`. Optional `Idempotency-Key` (409 if reused with another body). Withdrawing personalization deletes stored suggestions and feedback |
| `GET /api/v1/insurance/suggestions?lang` | yes | functional · activity from **Fineract** (`FINFORALL_ACTIVITY_SOURCE=fineract`, synthetic history) or **simulated** personas (default) | No consent → `{consent_required: true}`. Else up to 3 `{product_type, title, reason, rule_id, rule_version, count, period_days}` + `insufficient_data`, `ignored_uncategorized`. 503 if the activity source is down |
| `POST /api/v1/insurance/feedback` | yes | functional | `{product_type, value: useful\|not_for_me\|reset}`. 403 `consent_required` without consent, 404 unknown card. `not_for_me` hides the card from suggestions for 90 days |
| `GET /api/v1/insurance/feedback` | yes | functional | The user's own answers (for Settings → undo "Not for me") |
| `GET /demo/` | no | demo | Protection web screen (stand-in for the Mifos Pay screen), calls the endpoints above |

Planned: `GET /api/v1/insights/cashflow-headsup` (F7).

### Demo users (synthetic personas)
`baya`, `producer`, `shopkeeper`, `parent`, `newuser` — data in `prototype/data/synthetic/personas/`. Example: `FINFORALL_DEMO_TOKENS=demo-baya:baya,demo-producer:producer,demo-shop:shopkeeper,demo-parent:parent,demo-new:newuser`
