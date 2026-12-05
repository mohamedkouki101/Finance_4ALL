# AUTONOMY Complete Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver all 10 Education + Autonomy services inside `autonomy/`, with no teammate dependency, all testable in the demo app.

**Architecture:** Extend the existing module. A `wallet/` seam supplies synthetic, labelled transactions (never stored, never a balance). A `money/` package does rule-based categorization, summaries and the daily debrief. `goals.py`, `lab.py`, `nudges.py`, `report.py` and `journey.py` are new services. The mentor gains read-only tools for results, money and goals. The demo JS splits into ES modules per tab.

**Tech Stack:** Same as before. FastAPI, Pydantic 2, SQLAlchemy 2, LangGraph/Groq, vanilla JS. No new dependency.

**Spec:** `prototype/docs/autonomy-complete-design.md` (approved 2026-12-05) and `CLAUDE.md`.

## Global Constraints
- Every route sits under `/api/v1/autonomy`. The user id comes from auth only. Another user's resource → 404 `not_found`. Errors use the shape `{"detail":{"code","message"}}`.
- Money is integer millimes internally and `"12.500"` strings in the API. Never use float for money.
- Every `/money/*` route, and every mentor money tool, requires consent `aut.personalize.spending_summary`. Without it: HTTP 403 `consent_required`. A tool returns `{"error":"consent_required"}` instead.
- Spending data reaches the LLM only with both consents, and only as aggregates: no counterparty names, no transaction ids.
- All wallet data carries `simulated: true` and the label `"simulated"`. No table stores transactions or balances.
- Derived records store `rule_version`. New rule versions: `cat-v1`, `insights-v1`, `debrief-v1`, `goals-v1`, `nudges-v1`, `journey-v1`, `report-v1`, `engines-v2`.
- Retryable writes (goal create, goal entry, self-report) accept `Idempotency-Key`.
- Logs contain ids only.
- FR and AR text are required for all new content and every rendered text code. `tn` reads the `ar` content.
- Tests run with `prototype/.venv-autonomy/Scripts/python -m pytest tests/product/autonomy -q -p no:warnings`. They must never load real keys.

## Review Focus
1. **A user with no history (Nour), or one with too little.** Summaries, the debrief, goal suggestions and the journey must say "insufficient data", never show 0 or crash. Pinned in Tasks 3, 4, 5, 11.
2. **Pending, failed, refunded and reversed transactions.** Only completed transactions count as actual. Pending is shown apart. Failed is excluded. Refunds and reversals offset what they refund. Pinned in Task 3.
3. **Consent withdrawn mid-use.** `/money/*` returns 403. Money tools and money-based nudges and recommendations stop at once. Pinned in Tasks 2, 9, 10, 11.
4. **Lab on an independent challenge.** Preview and compare are refused (403 `independent_challenge`), so the answer can't be explored before the challenge. Pinned in Task 7.
5. **The mentor reading another user's attempt, or an open one.** 404, and no answers are leaked for open attempts. Pinned in Task 8.

---

### Task 1: Synthetic wallet source
**Files:** Create `autonomy/wallet/{__init__,source,synthetic}.py`. Modify `config.py` (`wallet_source: str = "synthetic"`, env `AUTONOMY_WALLET_SOURCE`) and `.env.example`. Test `tests/product/autonomy/test_wallet.py`.
**Interfaces (produces):**
- `@dataclass(frozen=True) Txn(id: str, user_id: str, booked_on: date, amount: int, kind: Literal["income","cash_in","cash_out","merchant","transfer_in","transfer_out","refund","reversal","fee"], counterparty: str, merchant_type: str | None, status: Literal["completed","pending","failed"], recurring: bool, refers_to: str | None, simulated: bool = True)`. `amount` is signed millimes: inflow > 0.
- `get_wallet_source() -> WalletSource`. It has `transactions(user_id: str, start: date, end: date) -> list[Txn]`, sorted by date then id. Setting `"fineract"` raises `NotImplementedError` (planned).
- `SyntheticWallet(today: date | None = None)`. It covers the 6 months up to `today`, uses `random.Random(user_id)`, and produces stable ids `f"syn-{user_id}-{n:04d}"`.
- Personas:
  - `baya`: seasonal farm income, with paid work in calendar months 6–8 and 11–1, and little otherwise. Cash-outs at an agent, food, transport, phone top-ups, a recurring family transfer, one spending spike month.
  - `amine`: small producer. Irregular market sales, agriculture inputs, one refund, one reversal, one failed and one pending payment, two duplicate-looking same-day payments.
  - `nour` and any unknown user: `[]`.

- [ ] **Step 1: Failing tests**
  - `test_deterministic`: two `SyntheticWallet(date(2026,12,5))` calls return equal lists.
  - `test_unknown_and_nour_empty`.
  - `test_amounts_are_int_and_simulated`.
  - `test_covers_section8_cases`: across baya and amine, the kinds include `{"income","cash_out","merchant","transfer_out","refund","reversal"}`. Statuses include `{"pending","failed"}`. Some transactions are `recurring`. There is a same-day duplicate pair (same counterparty and amount).
  - `test_baya_income_is_seasonal`: baya has income transactions in months 6–8 or 11–1 only.
  - `test_range_filter`: `start` and `end` are inclusive.
- [ ] **Steps 2–4:** red → implement → green.
- [ ] **Step 5:** Commit `feat(autonomy): synthetic labelled wallet source`.

### Task 2: Categorization, corrections, transactions API
**Files:** Create `autonomy/money/{__init__,categorize,service}.py`. Modify `models.py` and migration `aut_002_autonomy_complete.sql` (new tables), plus `router.py` and `schemas.py`. Test `test_money_categorize.py`.
**Interfaces:**
- `CATEGORIES = ("food","transport","phone_internet","housing_utilities","health","education","family_support","work_inputs","savings","cash_withdrawal","fees","income","transfers_in","other","uncategorized")`.
- `categorize(txn: Txn, overrides: dict) -> dict{txn_id, category, source: "rule"|"user", rule_id, confidence: float, rule_version:"cat-v1"}`. A transaction-level override beats a counterparty override, which beats the rules. An unmatched merchant gets `uncategorized` with confidence 0.
- Table `aut_category_overrides(id, user_id, txn_id null, counterparty null, category, created_at)`, unique on `(user_id, txn_id)` and on `(user_id, counterparty)`.
- `require_money_consent(session, user_id)` raises 403 `consent_required`.
- `GET /money/transactions?period=month|week&offset=0&page=1&size=50` → `{items:[{id, booked_on, amount, direction, kind, counterparty, status, category, category_source, confidence, simulated}], page, size, total, period:{start,end}, data_label:"simulated"}`.
- `POST /money/transactions/{txn_id}/category {category, apply_to_counterparty: bool=false}`. An id outside the user's source → 404. A category not in the list → 422.
- [ ] **Step 1: Failing tests**
  - `test_money_requires_consent`: 403 `consent_required`.
  - `test_categories_have_provenance`.
  - `test_unknown_merchant_uncategorized`.
  - `test_correct_one_txn`.
  - `test_correct_counterparty_applies_to_all`.
  - `test_txn_override_beats_counterparty`.
  - `test_other_users_txn_404`.
  - `test_withdraw_consent_blocks_again`.
  - `test_pagination`.
- [ ] **Steps 2–5:** red → implement → green → commit `feat(autonomy): categorized wallet transactions with user corrections`.

### Task 3: Spending insights (weekly and monthly)
**Files:** `money/insights.py`, router. Test `test_money_insights.py` (uses a fixed fake `WalletSource` via `set_wallet_source(src)` and `today` injection).
**Interfaces:**
- `summarize(categorized: list[tuple[Txn, dict]], start: date, end: date, today: date, previous: list) -> dict`, which returns:
  - `actual:{inflow, outflow, net, by_category:{cat: outflow}}`, using completed transactions only. A refund or reversal offsets the category of its `refers_to` transaction.
  - `pending:{count, outflow}`
  - `failed_count`
  - `change_vs_previous:{outflow_delta, outflow_pct|null, top_changes:[{category, delta}] ≤3}`
  - `estimate:{month_end_outflow|null, method:"pace"}`, only for the current partial month with ≥7 days elapsed
  - `coverage:{first_txn_on|null, days_covered, insufficient_data: bool}`, where `insufficient_data` means fewer than 14 days of history before `end`
  - `labels:{actual:"actual", estimate:"estimate", source:"simulated"}`
  - `rule_version:"insights-v1"`
- `GET /money/summary?period=week|month&offset=0` (0 = current period).
- [ ] **Step 1: Failing tests** (exact values from a fake of 6 transactions):
  - `test_only_completed_counted`.
  - `test_pending_separate_failed_excluded`.
  - `test_refund_offsets_category`.
  - `test_change_vs_previous_pct_null_when_prev_zero`.
  - `test_estimate_only_current_month_after_7_days`.
  - `test_nour_insufficient_data_not_zero`: `actual` is `null`, `coverage.insufficient_data` is true.
  - `test_week_boundaries_monday`.
- [ ] **Steps 2–5:** red → implement → green → commit `feat(autonomy): weekly/monthly spending insights`.

### Task 4: Daily debrief
**Files:** `money/debrief.py`, `money/texts.py` (FR/AR templates keyed by code), router. Test `test_money_debrief.py`.
**Interfaces:**
- `daily_debrief(categorized, day: date, today: date) -> dict`, which returns `{date, facts:[{code, values}], estimates:[{code, values}], missing:[{code}], learning_link:{kind, target_id, reason_code}|null, suggestion:{code, values}|null, texts:{fr:[...], ar:[...]}, rule_version:"debrief-v1", data_label:"simulated"}`.
- Fact codes: `spent_today`, `income_received`, `pending_payments`, `refund_received`, `possible_duplicate`, `spike_vs_week` (today's outflow > 2× the 7-day average and > 10 DT), `no_activity`.
- Missing codes: `no_history`, `day_not_closed` (for `day == today`).
- Learning links:
  - spike → lesson `understanding_my_spending`
  - income → scenario `first_harvest_income`
  - duplicate → lesson `protect_my_account`
- Suggestions are non-judgmental and phrased as an option ("vous pouvez…").
- `GET /money/debrief?date=YYYY-MM-DD` (default: yesterday).
- [ ] **Step 1: Failing tests**
  - `test_spike_fact_and_link`.
  - `test_income_day_links_scenario`.
  - `test_duplicate_flagged_neutrally`: the text contains no blame words from the set {"erreur de votre part","mauvais","gaspill"}.
  - `test_today_marked_not_closed`.
  - `test_no_history_missing_not_zero`.
  - `test_texts_fr_and_ar_present`.
- [ ] **Steps 2–5:** red → implement → green → commit `feat(autonomy): deterministic daily debrief`.

### Task 5: Savings goals
**Files:** `goals.py`, models (`aut_savings_goals(id,user_id,label,target,target_date null,status active|achieved|archived,created_at,updated_at, idempotency_key, request_hash)` and `aut_goal_entries(id, goal_id, user_id, amount signed, entered_on, created_at, idempotency_key)`), router, schemas, and `context.py`, whose default `c4` provider is now `goals.context_provider`. Test `test_goals.py`.
**Interfaces:**
- `create_goal(session, user_id, label ≤60, target, target_date, key)`
- `list_goals`, `get_goal` (404 for not-owner), `update_goal(label|target|target_date|status=archived)`
- `add_entry(session, user_id, goal_id, amount, entered_on, key)`. A self-reported set-aside amount, negative to take some back. A total below 0 → 422 `negative_total`.
- `goal_view(goal) -> {id,label,target,saved,remaining,progress_pct,milestones:[{pct:25|50|75|100, reached_on|null}], status, projection:{monthly_plan|null, months_needed|null, status}, suggestion:{monthly_amount|null, basis:"estimate", reason_code}, data_labels}`.
  - `saved` is the sum of entries (`origin:"user_entered"`).
  - `achieved` is set automatically at 100%.
  - The projection uses the `goal_projection` engine with `monthly_plan` from `GET /goals/{id}?monthly_plan=60.000`.
  - The suggestion needs spending consent and ≥3 months with data. It is 20% of the median monthly net when positive, floored to a multiple of 5 DT. Otherwise `null` with `insufficient_data`.
- Endpoints: `GET/POST /goals`, `GET/PATCH /goals/{id}`, `POST /goals/{id}/entries`.
- [ ] **Step 1: Failing tests**
  - `test_create_and_progress` (target 900, entries 240 → 26%, milestone 25 reached).
  - `test_achieved_at_100`.
  - `test_negative_total_422`.
  - `test_idempotent_entry`.
  - `test_projection_11_months`.
  - `test_suggestion_needs_consent_and_history`.
  - `test_other_user_goal_404`.
  - `test_reach_my_goal_uses_own_goal` (starting `reach_my_goal` with consent `aut.personalize.savings_goals` → inputs `origin:"platform"`, source `"savings_goals"`).
- [ ] **Steps 2–5:** red → implement → green → commit `feat(autonomy): savings goals with milestones and projection`.

### Task 6: New engines, events, expanded content
**Files:** `simulation/engines/{budget_plan,purchase_options}.py`, `income_smoothing.py` (events), `simulation/__init__.py` (`ENGINE_VERSION="engines-v2"`), `content.py` (`Scenario.events: list[Event{id, month, amount, text}]`, `Scenario.engine` literal extended, `Lesson.exercise_scenario_id: str|None`), `content/*.json`. Tests `test_engines.py`, `test_content.py`.
**Interfaces:**
- `budget_plan.run({"income": int, "fixed_costs": int, "months_covered": int=1}, {"food","transport","savings","other": int})` → `{monthly_income: income // months_covered, planned, left_over, fixed_covered: bool, savings_share_pct, over_budget_by}`. `passed`: `left_over >= 0 and savings > 0`.
- `purchase_options.run({"price","cash_available","monthly_free","min_buffer","installment":{"months","monthly","fee"}}, {"choice": "cash"|"installments"|"save_first"})` → `{options:{cash|installments|save_first:{total_paid, months_until_owned, buffer_left}}, chosen, cheapest, passed_buffer}`.
  - `save_first` months = `ceil((price − cash_available)/monthly_free)`.
  - `passed`: chosen is the cheapest among options with `buffer_left >= min_buffer`.
- `income_smoothing` accepts `params["events"]=[{"month","amount"}]`, subtracted in that month, and returns `events_applied`.
- New lessons (FR/AR, 3 check items each, not in assessment forms): `interest_basics`, `debt_management`, `emergency_fund`, `protect_my_account`, `financial_planning`, `understanding_my_spending`. Each existing lesson gets `exercise_scenario_id`.
- New scenarios: `monthly_budget` (budget_plan), `first_harvest_income` (budget_plan, `months_covered` 4), `unexpected_expense` (income_smoothing plus a `medical_bill` event), `purchase_phone` (purchase_options), and transfer `market_stall_budget_transfer` (budget_plan).
- [ ] **Step 1: Failing tests**
  - Engine exact values:
    - budget: income 600, fixed 250, food 200 / transport 50 / savings 50 / other 30 → `left_over` 20.000 DT = 20000 millimes.
    - purchase: price 900, cash 300, free 100, installment 12×85 + fee 20 → totals 900 / 1040 / 900, `save_first` 6 months.
    - income event: month-5 bill of 150 lowers balances from month 5 on.
  - Content: `test_all_content_loads` with 9 lessons, 38 items, 13 scenarios. `test_new_lesson_items_not_in_forms`. `test_every_lesson_has_exercise`. `test_events_fr_ar`. The existing coverage and dimension tests still pass.
- [ ] **Steps 2–5:** red → implement → green → commit `feat(autonomy): budget and purchase engines, events, expanded FR/AR content`.

### Task 7: Lab (preview, compare, events, own-words explanation)
**Files:** `lab.py`. `simulation/service.py` gains `explanation` (≤600 chars) and `event_ids` on submit, plus a column `SimulationSession.explanation`. `agent/tools.py`'s `what_if` now calls `lab.preview`. Router and schemas. Test `test_lab.py`.
**Interfaces:**
- `preview(session, user_id, scenario_id, decisions: dict, event_ids: list[str] = [], simulation_id: str|None = None) -> {scenario_id, decisions, outputs, events_applied, saved: False, engine_version}`
- `compare(session, user_id, scenario_id, options: list[dict] (2..3), event_ids) -> {results:[preview...], highlights:[{metric, best_index}]}`. The metrics per engine are fixed:
  - income: `min_balance` max
  - loan: `total_cost` min
  - budget: `left_over` max
  - purchase: `total_paid` min
  - goal: `months_needed` min
- A transfer scenario → 403 `independent_challenge`. A personal scenario needs `simulation_id`.
- Endpoints `POST /lab/preview`, `POST /lab/compare`. The submit body gains `explanation?` and `event_ids?`. `GET /simulations/{id}` returns `explanation`.
- [ ] **Step 1: Failing tests**
  - `test_preview_matches_engine_and_saves_nothing`.
  - `test_compare_highlights`.
  - `test_event_changes_outputs`.
  - `test_transfer_preview_403`.
  - `test_unknown_event_422`.
  - `test_submit_stores_explanation`.
  - `test_explanation_too_long_422`.
  - `test_what_if_tool_uses_preview`.
- [ ] **Steps 2–5:** red → implement → green → commit `feat(autonomy): interactive lab with compare, events and explanations`.

### Task 8: Mentor sees results and adapts
**Files:** `agent/tools.py` (new tools), `agent/prompts.py` (levels), `agent/service.py` (`attempt_id` context, levels from `current_stages`), `agent/templates.py` (`mistakes_text`), `schemas.py` (`MentorChatIn.attempt_id`). Test `test_agent_results.py`.
**Interfaces:**
- Tool `get_my_recent_results(kind: Literal["any","lesson_check","assessment","simulation"]="any", limit: int = 3 (≤5))`. Submitted attempts only. Items carry `{prompt, your_answer, correct, expected, explanation}` (text in the user's language). Simulations carry `{scenario_id, outputs, passed, reason_feedback, explanation}`.
- Tool `get_attempt_feedback(attempt_id)`: not owned → `not_found`; open → `not_submitted`.
- `system_prompt(language, mode, simulation_id, lesson_id, attempt_id=None, levels: dict[str,str] | None = None)`. Per-stage guidance: none → everyday words and one example; discover → short definitions; apply → compare options; master → ask a challenge question.
- `run_mentor` with `attempt_id`: checks ownership (404). Fallback text = `templates.mistakes_text(lang, result)`, which lists the explanation of each wrong item, or a "everything is correct" text.
- [ ] **Step 1: Failing tests**
  - `test_recent_results_item_level`.
  - `test_open_attempt_not_exposed`.
  - `test_other_user_attempt_not_found`.
  - `test_attempt_id_chat_fallback_lists_mistakes` (no consent → explanations of the wrong items appear).
  - `test_levels_in_prompt`.
  - `test_attempt_id_other_user_404`.
- [ ] **Steps 2–5:** red → implement → green → commit `feat(autonomy): mentor reads results, explains mistakes, adapts to level`.

### Task 9: Mentor money tools (replaces the Copilot handoff)
**Files:** `agent/guards.py` (`OWN_SPENDING` verdict renamed `"own_money"`), `agent/graph.py` (`own_money` → agent when allowed, else `consent_needed` template), `agent/tools.py` (`get_my_spending_summary(period, offset)`, `get_my_debrief(date?)`, `get_my_goals()`), `agent/templates.py` (`NEED_SPENDING_CONSENT` fr/ar/tn), `service.py`. Update `test_agent_graph.py` / `test_derja.py` handoff tests. Test `test_agent_money.py`.
**Interfaces:**
- Outcome literal: `answer|refused|consent_needed|fallback`.
- The money tools return aggregates only: by-category totals, change, coverage, labels. Counterparties are never returned.
- [ ] **Step 1: Failing tests**
  - `test_own_spending_without_consent_asks_consent` (model never invoked).
  - `test_own_spending_with_consents_uses_summary_tool`.
  - `test_money_tool_has_no_counterparty`.
  - `test_money_action_still_refused`.
  - `test_goals_tool`.
- [ ] **Steps 2–5:** red → implement → green → commit `feat(autonomy): mentor money tools grounded on insights, debrief and goals`.

### Task 10: Proactive nudges with preference
**Files:** `nudges.py`, models (`LearnerProfile.nudges_enabled bool default True`, `aut_nudge_dismissals(user_id, nudge_key, dismissed_at)` unique), router (`GET /nudges`, `POST /nudges/{key}/dismiss`, `PATCH /me {nudges_enabled}`). Test `test_nudges.py`.
**Interfaces:** `list_nudges(session, user_id, now) -> list[{key, kind, text: Text, action:{type:"mentor"|"open", ...}}]`, at most 3, in this priority:
- `explain_mistakes:{attempt_id}`: a submitted attempt in the last 24 h with a wrong item or a failed simulation.
- `milestone:{goal_id}:{pct}`: reached in the last 7 days.
- `ready_challenge:{dimension}`: stage `apply` and the transfer not passed.
- `debrief_ready:{date}`: spending consent, and yesterday's debrief has ≥1 fact.

Returns `[]` when disabled. Dismissed keys never return.
- [ ] **Step 1: Failing tests**
  - `test_failed_sim_creates_explain_nudge`.
  - `test_dismissed_not_returned`.
  - `test_disabled_returns_empty`.
  - `test_debrief_nudge_needs_consent`.
  - `test_max_three`.
- [ ] **Steps 2–5:** red → implement → green → commit `feat(autonomy): controlled proactive nudges`.

### Task 11: Report, timeline, self-reports, journey, wallet-aware recommendations
**Files:** `report.py`, `journey.py`, models (`aut_self_reports(id,user_id,week_start,answers JSON, created_at)` unique `(user_id, week_start)`), `recommendations.py` (wallet rules), router (`GET /report`, `GET /journey`, `GET/POST /self-reports`). Tests `test_report_journey.py`.
**Interfaces:**
- `build_report(session, user_id, now) -> {learned:[{lesson_id, passed_on}], skills:{stages, timeline:[history]}, challenges:[{scenario_id, passed_on}], decision_quality:{domain:{first_score, latest_score, attempts}}, needs_work:[dimension]≤2, next:[recommendations], evidence:{learning, simulated, self_reported:{weeks, yes_counts}, platform:{label:"simulated", months_with_positive_net|null}}, rule_version:"report-v1"}`
- `build_journey(session, user_id) -> {focus:[{dimension, stage, steps:[{kind:"lesson"|"practice"|"explain"|"challenge", target_id, status:"done"|"current"|"available"|"locked"}]}], rule_version:"journey-v1"}`. Focus is ≤2 dimensions: lowest stage first, then lowest latest pct. The challenge stays locked until stage `apply`.
- Self-report answers: `{tracked_spending, kept_budget, set_aside, checked_offer: bool}`. Upserted per ISO week.
- New recommendation rules (only with spending consent):
  - `spending_spike` (last full month outflow > 1.3× the previous one) → scenario `monthly_budget`
  - `no_buffer` (≥2 of the last 3 months with negative net) → `unexpected_expense`
  - `goal_off_track` (an active goal's projection exceeds its `target_date`) → lesson `saving_goals`

  Each gets FR/AR reason texts.
- [ ] **Step 1: Failing tests**
  - `test_report_separates_evidence_classes`.
  - `test_report_nour_empty_not_zero`.
  - `test_journey_challenge_locked_until_apply`.
  - `test_journey_marks_done_steps`.
  - `test_self_report_upsert_week`.
  - `test_spike_reco_needs_consent`.
  - `test_no_buffer_reco`.
- [ ] **Steps 2–5:** red → implement → green → commit `feat(autonomy): progress report, adaptive journey, self-reports, wallet-aware recommendations`.

### Task 12: Demo app, all services reachable
**Files:**
- `web/index.html`: tabs journey, learn, lab, money, goals, profile; persona Nour.
- `web/js/{core,journey,learn,lab,money,goals,profile,mentor}.js` replace `app.js`.
- `web/styles.css`.
- `dev_app.py`: default dev token for Nour.
- `.claude/launch.json` (local, untracked): add `demo-nour:nour`.
- Test `test_web_demo.py`.

**Behaviour:**
- **Journey:** focus steps, recommendations, nudges.
- **Learn:** lessons with check and "Practise in the lab", plus assessments.
- **Lab:** sliders/inputs with live preview (debounced 250 ms); the season strip and tables update; compare up to 3; surprise event button; explanation box; submit; after submit, "Explain my mistakes" (mentor with `simulation_id`) and "Comment on my explanation".
- **My money:** consent card → week/month summary with actual / pending / estimate badges, category list with a correction select, daily debrief with date picker.
- **Goals:** create/edit, set-aside entry, milestones bar, projection with plan input, "Explore in the lab".
- **Profile:** five stages with timeline, report sections with evidence-class badges, weekly self-report form.
- **Mentor panel:** nudges with dismiss, a nudges on/off toggle, and `attempt_id` actions.
- Every submit reuses one idempotency key per form.

- [ ] **Step 1: Failing tests**
  - `test_demo_page_has_all_tabs`.
  - `test_js_modules_served` (each module 200, `application/javascript` or `text/javascript`).
  - `test_no_inline_random_idempotency_keys` (in all modules).
- [ ] **Steps 2–4:** red → implement → green.
- [ ] **Step 5: Browser walkthrough** at `localhost:8005/autonomy-demo/`, as Baya in FR, AR and tn, and as Nour. Cover every tab, one lab compare plus an event, one goal entry, one category correction, a debrief, the mentor explaining mistakes, a money question with both consents, and the mobile width.
- [ ] **Step 6:** Commit `feat(autonomy): demo app covering all services`.

### Task 13: Privacy, isolation, docs
**Files:** `privacy.py` (covers the new tables automatically; also clears category overrides), `test_isolation.py` (adds goals, goal entries, transactions category, attempt feedback via mentor, nudges dismiss), `test_delete_data.py`, `docs/api-contracts.md` (new endpoints, each marked functional or simulated), `README.md` (service catalog with implemented/simulated/planned), `docs/merge-dimensions-5-6.md` (overlap note for services 2/6/7), `.env.example`.
- [ ] **Step 1: Failing tests**
  - Isolation parametrized over the new id routes → 404.
  - `test_delete_removes_goals_overrides_selfreports`.
- [ ] **Steps 2–5:** red → implement → green → docs → commit `feat(autonomy): isolation, deletion and docs for complete feature`.

## Verification
- Full suite green. Live: `AUTONOMY_LIVE=1` live tests plus `python -m autonomy.agent.evals --live`, with 2 money questions added to the evals.
- `git diff --stat main...HEAD` touches only `autonomy/`, its tests, `aut_*` migrations, `prototype/docs/*` and `.env.example`.
- Grep: no `float(` on money, and no logging of text or amounts.
- Final whole-branch review, one fix pass.
