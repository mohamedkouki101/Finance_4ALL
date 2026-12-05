# FINFORALL API contracts

Conventions shared by all modules: JSON, UTC ISO-8601 with `Z`, money as decimal strings with 3 places
(`"12.500"`) plus display text `12.500 DT`, errors `{"detail": {"code": str, "message": str}}`, user id
resolved by the backend (never from the client), `Idempotency-Key` header on retryable writes.

## Dimensions 5-6: AUTONOMY (financial education + autonomy)

Module `backend/product-services/autonomy`, prefix `/api/v1/autonomy`. All routes require auth (401
otherwise). Another user's resource id → **404 `not_found`**. Request bodies reject unknown fields (422).

| Method | Path | Purpose | Status |
|---|---|---|---|
| GET | `/me` | profile: language (`fr`/`ar`/`tn`), `language_experimental`, stages per dimension | functional |
| PATCH | `/me` | `{language}` | functional |
| DELETE | `/me/data` | erase all AUTONOMY data of the user (incl. consents, mentor memory) → `{deleted: {table: n}}` | functional |
| GET | `/consents` · POST `/consents` `{scope}` (201) · DELETE `/consents/{scope}` (204) | scopes `aut.personalize.spending_summary`, `aut.personalize.savings_goals`, `aut.ai_mentor.external_llm` | functional |
| GET | `/progress` | stages, stage history with evidence ids, baseline vs latest %, assisted/independent counts, disclaimer | functional |
| GET | `/lessons` · `/lessons/{id}` | lesson list / body + check items (no answers). Reading records nothing | functional |
| POST | `/lessons/{id}/check` | `{answers: {item_id: answer}}` → per-item feedback, by-dimension %, knowledge evidence | functional |
| GET | `/assessments/next` | `{form: baseline_a\|baseline_b, kind: baseline\|reassessment}` | functional |
| POST | `/assessments` (201) · `/assessments/{id}/submit` | start form, submit answers (idempotent) | functional |
| GET | `/scenarios` | scenarios with `data_label` `fictional`/`personal`, `is_transfer` | simulated data |
| POST | `/simulations` (201) | `{scenario_id, inputs?, goal_id?}`; personal scenario without data → `inputs_required` + `context_status` | functional, simulated data |
| GET | `/simulations/{id}` | session view (no rubric weights) | functional |
| POST | `/simulations/{id}/hint` | next hint (max 2); independent challenge → 403 `independent_challenge` | functional |
| POST | `/simulations/{id}/submit` | `{decisions, reason_ids}` → engine outputs, pass/fail, reason feedback (idempotent) | functional |
| GET | `/recommendations` · POST `/recommendations/{id}` `{action: dismiss\|snooze\|done, snooze_days?}` | next steps with plain-language reason | functional |
| POST | `/mentor/chat` | `{message ≤ 2000, mode: explain\|teach\|challenge\|reflect\|hint, simulation_id?, lesson_id?, conversation_id? (`[A-Za-z0-9_-]{1,64}`)}` → `{text, outcome: answer\|refused\|handoff\|fallback, used_llm, tools_called, suggested_actions, data_labels, language_rendered, experimental, derja_status}` | functional with Groq keys + consent; template mode otherwise; Derja experimental (rendering also needs the consent, else Arabic) |
| GET | `/mentor/status` | `{llm_configured, model, keys_configured, keys_available, consent, derja_renderer, provider}` | functional |

Error codes: `unauthorized` 401 · `independent_challenge` 403 · `not_found` 404 · `idempotency_conflict`,
`already_submitted`, `no_more_hints` 409 · `inputs_required`, `invalid_amount`, `invalid_decision`,
`missing_decision`, `unknown_reason`, `unknown_item`, `missing_answer`, `unknown_scope` 422.

### Contracts AUTONOMY needs from other teams (PROPOSED, not implemented by them yet)

Full text: the teammate contracts doc (C1–C7). AUTONOMY works without any of them (fallbacks below).

| # | Owner | What AUTONOMY calls | Fallback today |
|---|---|---|---|
| C1 | API gateway | middleware sets `request.state.user_id` (backend-resolved) | dev bearer tokens (`AUTONOMY_DEV_TOKENS`, dev only) |
| C2 | user profile | `profile.get_user_language(user_id) -> "fr"\|"ar"\|None` | `fr`, user picks in `/me` |
| C3 | spending tracker | `spending_tracker.get_spending_summary(user_id, period) -> dict` (aggregates only, `completeness`) behind consent + `AUTONOMY_ENABLE_CONTEXT_C3` | not used by any shipped scenario yet |
| C4 | savings goals | `savings_goals.list_savings_goals(user_id) -> [{goal_id, target_amount, saved_amount, as_of, source}]` behind consent + `AUTONOMY_ENABLE_CONTEXT_C4` | user types target/saved (`origin: user_entered`); null stays null, never 0; > 35 days → `stale` |
| C5, C6 | see contracts doc | not called by AUTONOMY code in this branch | n/a |
| C7 | shared LLM client | AUTONOMY ships its own (`agent/service.get_chat_model`, Groq, key pool); offered to the Copilot owner | n/a |
