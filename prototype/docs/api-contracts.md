# FINFORALL API contracts

Conventions shared by all modules: JSON, UTC ISO-8601 with `Z`, money as decimal strings with 3 places
(`"12.500"`) plus display text `12.500 DT`, errors `{"detail": {"code": str, "message": str}}`, user id
resolved by the backend (never from the client), `Idempotency-Key` header on retryable writes.

## Dimensions 5-6: AUTONOMY (financial education + autonomy)

Module `backend/product-services/autonomy`, prefix `/api/v1/autonomy`. All routes require auth (401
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
| Wallet | ledger owner (Fineract adapter) | a `WalletSource.transactions(user_id, start, end)` implementation through `backend/mifos-integration` | `AUTONOMY_WALLET_SOURCE=synthetic`; `fineract` raises `NotImplementedError` (**planned**) |
| C5, C6 | see contracts doc | not called by AUTONOMY code in this branch | n/a |
| C7 | shared LLM client | AUTONOMY ships its own (`agent/service.get_chat_model`, Groq, key pool); offered to the Copilot owner | n/a |
