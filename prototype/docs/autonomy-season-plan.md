# AUTONOMY "Season in the Lab" Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the Lab the centre of dimension 6. Add a 12-month **Season** story game, predictions, mistake patterns that drive the mentor and recommendations, the vision's five dimensions and a growth story. Rewrite the FR/AR content around Tunisian life moments.

**Architecture:** A new pure engine, `season`, sits beside the six existing engines. It works in integer millimes and recomputes from month 1 on every call. A new service, `seasons.py`, owns runs (`aut_season_runs`), month play, hints, checkpoint predictions and end-of-season evidence. Predictions, mistake tags, reco-v3, mentor tools and the growth story are thin layers over existing modules (`evidence`, `progression`, `recommendations`, `report`, `agent/tools`). Content stays versioned JSON, validated by Pydantic at load.

**Tech Stack:** Python 3.14, FastAPI, Pydantic 2, SQLAlchemy 2 (SQLite in tests and the demo, Postgres DDL in `database/migrations`), LangGraph + Groq for the mentor (unchanged), and the vanilla ES-module web demo. **No new dependency.**

**Spec:** `prototype/docs/autonomy-season-brief.md`. Part 2 is the source of truth. Branch `claude/financial-education-autonomy-786f26`.

**Paths below** are relative to `prototype/`. `AUT` means `backend/product_services/autonomy`. Run tests from `prototype/`:
```
PY=C:/Users/sahra/OneDrive/Bureau/FIN4ALL/Finance_4ALL/.claude/worktrees/financial-education-autonomy-3d36f1/prototype/.venv-autonomy/Scripts/python
$PY -m pytest tests/product/autonomy -q -p no:warnings
```
Baseline measured on 2026-12-05 at `fee19fa`: **362 passed, 5 skipped**. The brief says 345 because the later live-mentor fix commit added tests. Each task ends with the full suite passing and one commit.

## Global Constraints

- All money is integer **millimes**, displayed as `260.000 DT`. API amount inputs are decimal DT strings, parsed by `money.to_millimes`.
- The LLM does no arithmetic. The mentor quotes engine numbers only.
- Every content text has `fr` and `ar` (the `Text` model). Derja (`tn`) shows `ar`. The handoff flags that a native speaker must review the Arabic before the pitch. This does not block the work.
- Seasons are labelled **fictional** (`data_label: "fictional"`). Wallet data stays **simulated**.
- Support to family, food or health is never tagged as a mistake. Family-support options carry only `shortfall_within_3` tags.
- No XP, badges, streaks or leaderboards, and no engagement counters in the growth story.
- Self-reports and the confidence self-check never create evidence and never change a stage.
- Evidence classes stay apart (learning / simulated / self_reported / platform). Every derived record keeps its rule or engine version.
- Retryable writes take an `Idempotency-Key`. Every run id is ownership-checked: another user's run returns 404.
- Wording stays neutral: never "bad choice" or "you failed". A shortfall reads like "il manquait 40.000 DT".
- No Circles or community work. No push, no PR. Keep `dev_app` serving `.js` as `text/javascript`.

## Decisions this plan makes (builder's calls, for your review)

1. **Engine signature.** `ENGINES` expects `(params: dict, decisions: dict) -> dict`. To fit it, season decisions are `{"months": [{"option_id", "set_aside", "assisted"}...]}`. Fewer than 12 entries means a partial run.
2. **Family repayment** uses the month's *effective* income (`income + income_change > 0`), so a dry month where the learner finds day work can still repay. The spec says "months with `income > 0`".
3. **Every month is an event month**, because the spec requires an event every month. So `events_absorbed` is the number of months with essentials covered.
4. **Predictions get their own table, `aut_predictions`**, instead of a JSON column on `aut_season_runs`. Scenario and season predictions then share one shape and are deleted with the learner's data. The run view still lists its predictions.
5. **Checkpoint flow:** `POST …/predictions` takes the month's chosen `option_id` and `set_aside` plus the answer. It scores the answer at once and *locks* that decision. Playing the month with a different decision returns 409 `decision_locked`.
6. **Scenario predictions** go in the existing submit body (`prediction_answer`), so they are scored together with the result. Lab previews never record predictions, so the Lab stays free.
7. **Season content version guard:** a run stores `season_version`. If the loaded content has a different version, play, hint and predict return 409 `season_updated` (start a new run). Completed runs stay readable.
8. **The reco "why" text names the observed months**, so it changes per learner. `aut_recommendations` therefore gains a nullable `detail` JSON column (`{"fr", "ar"}`).
9. **Three new scenarios** give every golden rule a "Try it" that is neither credit nor an independent challenge: `souk_tv_offer` (wait 48 h, `budget_plan`), `family_help_plan` (help safely, `budget_plan`, the learner picks the amount) and `double_debit_check` (check before acting, `scam_spotting`). Final count: 14 scenarios, 2 of them credit.
10. **Each season declares `check_paths`**: `safe` (no shortfall) and `learning` (at least one shortfall). Tests and the demo use them. The API does not return them.

## Review Focus

1. **Retry of a month play** (flaky network, double click). The same key and body return the same stored result. With no key, replaying a month already played returns 409 `month_already_played`. Of two concurrent plays, one wins (an atomic guard on `months_played`). Tested in Task 4.
2. **Unusual `set_aside` amounts** (`"50"`, `"50.5"`, `"-1"`, `"1.2345"`, more than the cash). Valid decimals parse. Negative amounts and 4 decimals return 422 `invalid_amount`. Amounts above the cash are capped and reported in `set_aside_applied`. Tested in Task 4.
3. **The learner predicts, then changes their mind.** Choosing a different option after a checkpoint prediction returns 409 `decision_locked`. A second prediction for the same month returns 409 `prediction_locked`. Tested in Task 5.
4. **Delete my data mid-season.** Runs, predictions and self-checks are deleted, and the old run id returns 404. Tested in Task 12.
5. **Content edited while a run is open** (version bump). Play returns 409 `season_updated` and the run stays readable. Tested in Task 4.

---

### Task 1: `season` engine

**Files:**
- Create: `AUT/simulation/engines/season.py`
- Modify: `AUT/simulation/__init__.py` (register `season`, set `ENGINE_VERSION = "engines-v3"`), `AUT/lab.py` (add `METRICS["season"] = ("lowest_balance", "max", lambda o: o["summary"]["lowest_balance"])`)
- Test: `tests/product/autonomy/test_season_engine.py`

**Interfaces:**
- Produces: `season.run(params: dict, decisions: dict) -> dict`, `season.passed(outputs: dict) -> bool`, `season.ENGINE_ID = "season-v1"`.
- `params`: `opening_balance`, `opening_reserve`, `months: [{income, fixed_costs, essentials, event: {id, moment, options: [{id, cost_now=0, income_change=0, from_reserve=False, schedule=[{month_offset, amount}], mistake_tags=[{tag, when}], scam=False, family_support=False}]}}]`.
- `decisions`: `{"months": [{"option_id": str, "set_aside": int, "assisted": bool=False}]}`, with len ≤ len(months).
- Output: `{"months": [state], "summary": {...}, "engine_id": "season-v1"}`.
  - State keys: `month, option_id, event_id, balance, reserve, short_by, essentials_covered, scheduled_due, family_debt, family_repaid, reserve_drawn, set_aside_applied, flags, tags`.
  - Summary keys: `months_played, lowest_balance, lowest_month, shortfall_months, events_absorbed, reserve_end, months_unassisted, option_tag_count, scam_chosen, mistake_tags: [{tag, months}]`.

Order inside month m (spec §4.2):
```
cash = balance + income + income_change
due  = fixed_costs + essentials + scheduled_due(m)
pay cost_now: if from_reserve, take min(cost_now, reserve) from reserve and the rest from cash; else from cash
cash -= due
if income + income_change > 0: repay = min(family_debt, max(0, cash)); cash -= repay; family_debt -= repay
if cash < 0: draw = min(reserve, -cash); reserve -= draw; cash += draw     (reserve_drawn = draw + the from_reserve part)
if cash < 0: short_by = -cash; cash = 0; family_debt += short_by
applied = min(set_aside, cash); cash -= applied; reserve += applied
balance = cash
```
- **Schedules** add `amount` to the `scheduled_due` of month `m + month_offset`. Amounts that fall after month 12 are ignored.
- **Tags** are computed after the loop, looking ahead over the months known so far:
  - An option tag with `when: always` tags month m.
  - An option tag with `when: shortfall_within_3` tags month m only if a shortfall happens in months m to m+3.
- **Flags** (flags are also tags):
  - `good_month_illusion`: income > 0, `set_aside_applied == 0`, and a shortfall in months m+1 to m+3.
  - `empty_reserve_at_event`: a shortfall in month m, and the reserve was 0 at the start of month m.
  - `event_not_planned`: the event is a `moment` and month m has a shortfall.
- `option_tag_count` counts only tags that come from options.
- `passed`: no shortfall month and `reserve_end > 0`.
- **Validation** uses `_common.amount`. An unknown `option_id`, too many decisions or `month_offset < 1` raises `ValueError`.

- [ ] **Step 1: Write the failing tests** in `test_season_engine.py`. Use a hand-built 4-month fixture (`P = {"opening_balance": 100_000, "opening_reserve": 0, "months": [...]}`):
  - `test_balance_and_reserve_carry_over`: months 1–2 with set_aside 20_000 give `states[1]["reserve"] == 40_000`, with exact balance arithmetic.
  - `test_reserve_drawn_before_shortfall`: a cost that exceeds cash by 30_000, with a reserve of 40_000, gives `short_by == 0`, `reserve == 10_000` and `essentials_covered is True`.
  - `test_shortfall_becomes_family_debt_and_is_repaid_only_from_income_months`: a shortfall of 40_000 in month 2, with no income in month 3, gives `family_debt == 40_000`. Month 4 has income, so `family_repaid == min(40_000, cash left)`, and repaying never creates a new shortfall.
  - `test_schedule_lands_on_right_months`: an option with `schedule=[{1: 30_000}, {2: 30_000}]` chosen in month 1 gives a `scheduled_due` of 30_000 in months 2 and 3, and 0 elsewhere.
  - `test_from_reserve_pays_from_reserve_first_capped`.
  - `test_set_aside_capped_at_cash`: `set_aside_applied == cash available`.
  - `test_flags_fire` and `test_flags_do_not_fire`, for each of the three flags.
  - `test_family_tag_only_with_shortfall_within_3`: the same option with two param sets carries the tag only when a shortfall follows.
  - `test_deterministic_replay`: the same inputs twice give equal outputs, and `run(P, first 2 decisions)["months"] == run(P, 4 decisions)["months"][:2]`, except for look-ahead tags.
  - `test_invalid_inputs_raise`: a negative set_aside, an unknown option, or 5 decisions for 4 months raises `ValueError`.
  - `test_registered`: `"season" in ENGINES and ENGINE_PASSED["season"](out)` and `"season" in lab.METRICS`.
- [ ] **Step 2:** Run `$PY -m pytest tests/product/autonomy/test_season_engine.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3:** Implement `AUT/simulation/engines/season.py` and the two registrations.
- [ ] **Step 4:** Run the file (PASS), then the full suite. Update any test that asserts `"engines-v2"`.
- [ ] **Step 5:** Commit `feat(autonomy): season engine (season-v1)`.

### Task 2: Season and mistake content models, Baya season

**Files:**
- Modify: `AUT/content.py`
- Create: `AUT/content/seasons.json` (Baya only in this task), `AUT/content/mistakes.json`
- Test: `tests/product/autonomy/test_season_content.py`

**Interfaces:**
- New models in `content.py`:
  - `MistakeTagRef{tag: str, when: Literal["always","shortfall_within_3"]}`
  - `SeasonOption{id, text: Text, cost_now=0, income_change=0, from_reserve=False, schedule: list[{month_offset: int>=1, amount: int>0}]=[], mistake_tags: list[MistakeTagRef]=[], family_support=False, scam=False}`
  - `SeasonEvent{id, text: Text, moment: bool=False, options: list[SeasonOption] (min 2)}`
  - `Checkpoint{kind: Literal["essentials_covered","reserve_drawn"], question: Text}`
  - `SeasonMonth{month: int, income: int, fixed_costs: int, essentials: int, event: SeasonEvent, hints: list[Text] (max 2), why: Text, checkpoint: Checkpoint | None}`
  - `Season{id, version, title: Text, persona: Text, place: Text, independent: bool=False, dimensions: list[str], opening_balance: int, opening_reserve: int, months: list[SeasonMonth] (len 12), check_paths: dict[Literal["safe","learning"], list[dict]]}`
  - `Mistake{id, text: Text, observed: Text (contains "{months}"), rule_lesson_id: str, replay_scenario_id: str}`
  - New field `Reason.mistake_tag: str | None = None`.
- `ContentBundle` gains `seasons: dict[str, Season]` and `mistakes: dict[str, Mistake]`.
- New functions: `get_season(id) -> Season`, `get_mistake(id) -> Mistake`, and `season_params(season: Season) -> dict`, which builds engine params in the Task 1 shape.
- Load-time validation in `_load` raises `ValueError` for:
  - a family-support option with an `always` tag;
  - any `mistake_tags.tag` or `Reason.mistake_tag` that is not in `mistakes`;
  - an unknown `rule_lesson_id` or `replay_scenario_id`;
  - an independent season with hints.
- Model validators: `Season.months` are numbered 1 to 12. `Text` already requires fr and ar.
- The initial `mistakes.json` ids are `monthly_vs_total, good_month_illusion, empty_reserve_at_event, unplanned_big_purchase, shared_code, mixed_pockets, event_not_planned`. For now they point at existing lessons. Task 10 repoints them to the golden rules.
- Baya season (`baya_season`, Kairouan; her paid months follow the summer harvest and the olive season). Events:
  - Ramadan food.
  - Aïd sheep, with four options: `buy_from_reserve` (from_reserve), `share_with_family` (family_support), `seller_instalments` (3 instalments with a fee, tag `monthly_vs_total` always) and `skip_this_year`.
  - Rentrée scolaire.
  - A cousin asks for money (family_support, conditional tag only).
  - The phone breaks (`unplanned_big_purchase` on the instalment option).
  - A medical bill.
  - A "you won 500 DT, send your code" SMS (`send_code` is the scam option, tag `shared_code` always).
  - A dry month.

  3–4 months carry a `checkpoint`. Each month has 1–2 hints and a `why`.

- [ ] **Step 1: Write the failing tests:**
  - `test_seasons_and_mistakes_load`: `load_content().seasons["baya_season"]` has 12 months, and mistakes has the 7 ids.
  - `test_every_month_has_event_with_two_options_fr_ar`.
  - `test_every_tag_in_catalogue` (options and reasons).
  - `test_family_support_never_always` and `test_loader_rejects_family_always_tag`: write a bad copy to a tmp content dir and check that `load_content(tmp)` raises.
  - `test_every_season_has_a_no_shortfall_path`: `run(season_params(s), {"months": s.check_paths["safe"]})["summary"]["shortfall_months"] == []`, and the run passes. Also `test_learning_path_has_a_shortfall`.
  - `test_checkpoints_3_to_4_per_season`.
  - `test_independent_season_has_no_hints`. It passes trivially until Task 10 adds the independent season; keep it anyway.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement the models, loaders and JSON.
- [ ] **Step 4:** Run the file, then the full suite. Expected: all pass.
- [ ] **Step 5:** Commit `feat(autonomy): season and mistake content models, Baya season`.

### Task 3: Five dimensions, `aut_003`, prediction layer, `progression-v2`

**Files:**
- Modify:
  - `AUT/models.py`: `DIMENSIONS = ("knowledge", "decision_making", "planning", "risk_awareness", "confidence_independence")`, plus the new tables below.
  - `AUT/progression.py`.
  - `AUT/evidence.py`: docstring lists layers `knowledge | application | transfer | prediction`.
  - `AUT/content/{lessons,items,scenarios}.json`: id rename only.
  - `AUT/web/js/core.js`: label keys.
  - Tests that hard-code the old ids: `test_agent_results`, `test_concurrent_submit`, `test_learning_assessment`, `test_progression`, `test_report_journey`, `test_simulations_api`.
- Create: `database/migrations/aut_003_season.sql`
- Test: `tests/product/autonomy/test_dimensions_v2.py`

**Interfaces:**
- New tables, in SQLAlchemy and with the same DDL in `aut_003`:
  - `SeasonRun` (`aut_season_runs`): `id, attempt_id (FK aut_attempts, unique, cascade), user_id, season_id, season_version, independent, decisions JSON list, states JSON list, months_played int=0, status ("in_progress"|"completed"), assisted_months JSON list, hints_by_month JSON dict, month_keys JSON dict {m: {key, hash}}, engine_version, created_at, completed_at`.
  - `Prediction` (`aut_predictions`): `id, user_id, attempt_id (FK, cascade), run_id nullable, month nullable, content_id, kind, decision JSON, answer JSON, expected JSON, correct bool, created_at`, unique on `(attempt_id, month)`.
  - `SelfCheck` (`aut_self_checks`): `id, user_id, answers JSON, created_at`.
  - New column `Recommendation.detail` (JSON, nullable).
- `aut_003` also rewrites stored dimension strings:
  - `aut_capability_evidence.dimension`, `aut_capability_stage_history.dimension` and `aut_recommendations.dimension`, with `UPDATE … CASE`;
  - the `by_dimension` keys inside `aut_attempts.result`, with `replace(result::text, '"awareness"', '"knowledge"')::json` (and the same for the two other renamed ids).

  A comment in the file says the demo SQLite file is recreated instead.
- `progression.RULE_VERSION = "progression-v2"`. In `compute_stage`, DISCOVER is reached by any passed evidence with `layer in ("knowledge", "prediction")`. APPLY and MASTER are unchanged.

- [ ] **Step 1: Write the failing tests:**
  - `test_dimensions_are_the_vision_five`.
  - `test_content_uses_only_new_ids` (lessons, items, scenarios, seasons).
  - `test_prediction_evidence_reaches_discover`: one passed `prediction` record on `planning` gives stage `discover`, with history `rule_version == "progression-v2"`.
  - `test_failed_prediction_does_not_discover`.
  - `test_prediction_does_not_count_for_apply`.
  - `test_migration_003_mentions_every_new_table_and_rename`: string checks on the SQL file, like the existing migration tests.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement:
  - Rename the ids in code, content, UI labels and existing tests. The French labels are Connaissances, Prise de décision, Planification, Conscience des risques, Confiance et autonomie, with Arabic equivalents.
  - Add the tables and write `aut_003`.
  - Update `compute_stage`.
- [ ] **Step 4:** Run the full suite. Expected: all pass.
- [ ] **Step 5:** Commit `feat(autonomy): five vision dimensions, aut_003, prediction route to discover`.

### Task 4: Season runs API

**Files:**
- Create: `AUT/seasons.py`
- Modify: `AUT/schemas.py`, `AUT/router.py`
- Test: `tests/product/autonomy/test_season_api.py`

**Interfaces:**
- Consumes: `season.run`, `content.get_season` and `season_params`, `SeasonRun`, `record_evidence(commit=False)`, `idempotency.claim` and `request_hash`.
- Produces in `seasons.py`:
  - `list_seasons() -> list[dict]`: `id, title, persona, place, months: 12, independent, data_label: "fictional"`.
  - `start_run(session, user_id, season_id, key) -> tuple[SeasonRun, bool]`. The bool means "created"; the same key returns the same run with status 200. It creates `Attempt(kind="season", content_id=season.id, content_version=season.version)`.
  - `get_run(session, user_id, run_id) -> SeasonRun`: 404 `season_run` if the run is missing or belongs to another user.
  - `run_view(run, lang=None) -> dict`, with these keys:
    - `run_id`, `season_id`, `status`, `months_played`;
    - `current_month` (None when completed);
    - `current_card`: income, fixed_costs, essentials, the balance, reserve, scheduled_due and family_debt carried in, the event with its options, the checkpoint question, hints_available and `mentor_allowed`;
    - `past`: each played month's state plus its `why`;
    - `predictions`;
    - `debrief` (when completed);
    - `data_label: "fictional"`.
  - `play_month(session, user_id, run_id, month: int, option_id: str, set_aside: str, key) -> dict` returns `{run, state, why, completed, debrief?}`. Errors:
    - 409 `month_out_of_order` (month != months_played + 1);
    - 409 `run_completed`;
    - 409 `month_already_played` (replay without a key);
    - 409 `idempotency_conflict`;
    - 409 `season_updated`;
    - 409 `decision_locked` (Task 5);
    - 422 `invalid_amount` or `invalid_decision`.

    Atomic guard: `UPDATE aut_season_runs SET months_played = m WHERE id = :id AND months_played = m-1`. The losing request gets the stored result (same key and body) or a 409.
  - `request_hint(session, user_id, run_id) -> dict` returns `hint` and `hints_used`. Errors: 403 `independent_challenge`, 409 `no_more_hints`. It marks the current month as assisted.
  - `mark_month_assisted(session, user_id, run_id) -> None`, for the mentor. It returns 403 on an open independent run.
  - `debrief(run) -> dict`: `lowest_month, lowest_balance, shortfall_months, events_absorbed, reserve_end, patterns: [{tag, months, text, rule_lesson_id}] (max 2), weakest_month`. The weakest month is the first shortfall month, or else the lowest month.
  - `season_evidence(run, predictions) -> list[dict]` (pure) returns one row per dimension, using the pass rules from spec §4.2. `score` is the share behind each rule:

    | Dimension | Score |
    |---|---|
    | planning | months without a shortfall / 12 |
    | risk_awareness | events absorbed / 12, or 0 if the scam option was chosen |
    | decision_making | months without an option tag / 12 |
    | knowledge | correct / answered; no row if fewer than 2 were answered |
    | confidence_independence | unassisted months / 12 |

    Every row has `layer` = `transfer` for an independent season and `application` otherwise, `independent` = no assisted month, and `hints_used = ceil(total_hints / 4)`.
  - When month 12 is played, one commit does all of this: `claim` the attempt, set `attempt.result = {"season_id", "summary", "mistake_tags", "debrief", "engine_version"}`, write the evidence and set `status="completed"`.
- Routes (spec §4.7):
  - `GET /seasons`
  - `POST /seasons/{id}/runs` (201 or 200)
  - `GET /season-runs/{run_id}`
  - `POST /season-runs/{run_id}/months/{m}` with body `SeasonMonthIn{option_id: str, set_aside: str}`
  - `POST /season-runs/{run_id}/hint`

- [ ] **Step 1: Write the failing tests.** They use `baya_season` and its `check_paths`.
  - `test_list_seasons_labelled_fictional`.
  - `test_start_run_idempotent`: the same key returns the same `run_id` with status 200.
  - `test_play_full_safe_path_completes_with_debrief`.
  - `test_months_in_order`: playing month 2 first returns 409 `month_out_of_order`.
  - `test_month_play_idempotent`: the same key and body return the same body; the same key with another body returns 409; a replay with no key returns 409 `month_already_played`.
  - `test_concurrent_month_play_one_wins`: two sessions in threads, like `test_concurrent_submit.py`.
  - `test_set_aside_amounts`: `"50"` and `"50.5"` are accepted; `"-1"` and `"1.2345"` return 422; a very large amount is capped in `set_aside_applied`.
  - `test_other_user_run_is_404`, for GET, play and hint.
  - `test_completed_run_read_only`: play and hint return 409 `run_completed`.
  - `test_evidence_recorded_once_per_dimension`: the safe path records 5 rows with at least 2 predictions, or 4 rows without. A replayed final month writes nothing.
  - `test_pass_rules`, on the pure `season_evidence` with built states: 4 hints give `hints_used == 1`; 9 unassisted months pass confidence; 8 do not.
  - `test_hint_marks_month_assisted_and_independent_refuses`. Until Task 10 adds Mabrouka, it monkeypatches a copy of the season with `independent=True`.
  - `test_season_updated_conflict`: monkeypatch the loaded version to +1; play returns 409 `season_updated` and GET still returns 200.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the full suite. Expected: all pass.
- [ ] **Step 5:** Commit `feat(autonomy): season runs API with per-dimension evidence`.

### Task 5: Predict, then run

**Files:**
- Create: `AUT/predictions.py`
- Modify:
  - `AUT/content.py`: `ScenarioPrediction{question: Text, kind: Literal["engine_passed","first_shortfall_month"]}` and `Scenario.prediction: ScenarioPrediction | None`.
  - `AUT/seasons.py` and `AUT/simulation/service.py`.
  - `AUT/schemas.py`: `SimulationSubmit.prediction_answer: str | int | None` and `SeasonPredictionIn{month, option_id, set_aside, answer: Literal["yes","no"]}`.
  - `AUT/router.py`.
  - `AUT/content/scenarios.json`: add `prediction` to `harvest_income` and `unexpected_expense` now; Task 10 adds the rest.
- Test: `tests/product/autonomy/test_predictions.py`

**Interfaces:**
- `predictions.scenario_expected(scenario, outputs) -> str | int`:
  - `engine_passed`: `"yes"` or `"no"`, from `ENGINE_PASSED`;
  - `first_shortfall_month`: the month number, or `0` for none. It is allowed only on income_smoothing scenarios (validated at load).
- `predictions.checkpoint_expected(kind, state) -> str` returns `"yes"` or `"no"`:
  - `essentials_covered`: from `state["essentials_covered"]`;
  - `reserve_drawn`: whether `state["reserve_drawn"] > 0`.
- `predictions.record(session, *, user_id, attempt_id, content_id, dimensions, run_id, month, kind, decision, answer, expected, independent, hints_used) -> Prediction` writes the row. It also writes one `prediction` evidence row for each dimension in `set(dimensions) | {"knowledge"}`, with `passed = correct`, `score = 1.0` or `0.0`, and `commit=False`.
- `seasons.predict(session, user_id, run_id, body) -> dict` returns `{month, correct, expected, locked: true}`. Errors: 422 `not_a_checkpoint`, 409 `prediction_locked`, 409 `month_out_of_order`.
- `play_month` returns 409 `decision_locked` when the month already has a prediction with a different `option_id` or `set_aside`.
- `submit_simulation(..., prediction_answer=None)`: when the scenario has a prediction and the learner gives an answer, the prediction is recorded in the same transaction and `result["prediction"] = {answer, expected, correct}`. With no answer, nothing is recorded.
- Route: `POST /season-runs/{run_id}/predictions`.

- [ ] **Step 1: Write the failing tests:**
  - `test_checkpoint_correct_records_prediction_evidence_on_knowledge`
  - `test_checkpoint_incorrect_records_failed_evidence`
  - `test_prediction_locked_then_decision_locked`
  - `test_prediction_not_allowed_on_non_checkpoint`
  - `test_prediction_after_month_played_is_409`
  - `test_skip_records_nothing`: playing without predicting leaves 0 `Prediction` rows.
  - `test_scenario_prediction_on_submit`, for a correct and an incorrect answer.
  - `test_lab_preview_never_records_predictions`
  - `test_abandoned_run_keeps_answered_predictions`
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the full suite. Expected: all pass.
- [ ] **Step 5:** Commit `feat(autonomy): predict-then-run on checkpoints and scenarios`.

### Task 6: Lab season replay

**Files:**
- Modify: `AUT/lab.py`, `AUT/schemas.py` (`SeasonReplayIn{run_id, from_month: int>=1, decisions: list[{option_id, set_aside: str}] (1..12)}`), `AUT/router.py`
- Test: `tests/product/autonomy/test_season_lab.py`

**Interfaces:**
- `lab.season_replay(session, user_id, run_id, from_month, decisions) -> dict` returns `{"run_id", "from_month", "original": {"months", "summary"}, "replay": {"months", "summary"}, "highlight": {"metric": "lowest_balance", "goal": "max", "values": [orig, replay]}, "saved": False, "engine_version"}`.
  - `original` uses the run's stored decisions.
  - `replay` uses `decisions[:from_month-1]` followed by the new decisions.
  - Errors: 403 `independent_challenge` for an independent run, 422 `invalid_month` when `from_month > months_played`, 404 for another user's run.
- Route: `POST /lab/season-replay`.

- [ ] **Step 1: Write the failing tests:**
  - `test_replay_keeps_months_before_n`
  - `test_replay_saves_nothing`: run, attempt, evidence and prediction counts are unchanged.
  - `test_replay_refused_on_independent`
  - `test_replay_other_user_404`
  - `test_replay_from_unplayed_month_422`
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the full suite. Expected: all pass.
- [ ] **Step 5:** Commit `feat(autonomy): lab season replay`.

### Task 7: Mistake tags and `reco-v3`

**Files:**
- Create: `AUT/mistakes.py`
- Modify: `AUT/simulation/service.py` (`result["mistake_tags"]`), `AUT/recommendations.py`, `AUT/content/scenarios.json` (`mistake_tag` on the negative reasons that match a catalogue tag)
- Test: `tests/product/autonomy/test_mistakes_reco.py`

**Interfaces:**
- `mistakes.tags_from_reasons(scenario, reason_ids) -> list[dict]` returns `[{"tag", "months": []}]` for the chosen reasons that have `weight < 0` and a `mistake_tag`.
- `mistakes.lab_attempts(session, user_id, limit=10) -> list[Attempt]` returns submitted `simulation` and `season` attempts, newest first. Season attempts are submitted only when the run is completed.
- `mistakes.mistake_patterns(session, user_id) -> list[dict]` returns `[{"tag", "attempts": n, "months": [...], "attempt_ids": [...]}]` over `lab_attempts`, counting each attempt once.
- `mistakes.observed_text(tag, months) -> Text` fills the `{months}` placeholder of `Mistake.observed`, e.g. "mois 4 et 9" / "الشهر 4 و9". Only season attempts have months; simulations give the plain text.
- In `recommendations.py`:
  - `RULE_VERSION = "reco-v3"`.
  - A new reason code, `mistake_pattern`, with a generic REASONS text; `detail` holds `observed_text`.
  - After `repeated_mistake`, for each pattern with `attempts >= 2`: first `add("lesson", rule_lesson_id, "mistake_pattern", triggers=attempt_ids)`, then `add("scenario", replay_scenario_id, "mistake_pattern", …)`.
  - `recommendation_view` returns `detail`.

- [ ] **Step 1: Write the failing tests:**
  - `test_catalogue_integrity`: every tag has a rule and a replay scenario that exist.
  - `test_reco_fires_at_two_distinct_attempts`
  - `test_reco_not_at_one_attempt`
  - `test_one_run_counts_once_even_with_many_months`
  - `test_in_progress_runs_and_previews_do_not_count`
  - `test_only_last_10_lab_attempts`
  - `test_family_option_tagged_only_when_essentials_uncovered`: at API level, on Baya's cousin month.
  - `test_why_names_months_not_person`: the detail contains the months and no "vous êtes".
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the full suite. Expected: all pass.
- [ ] **Step 5:** Commit `feat(autonomy): mistake tags and reco-v3 contextual learning`.

### Task 8: Mentor on seasons

**Files:**
- Modify: `AUT/agent/tools.py`, `AUT/agent/prompts.py`, `AUT/agent/service.py`, `AUT/schemas.py` (`MentorChatIn.season_run_id: str | None`)
- Test: `tests/product/autonomy/test_agent_season.py` (uses `agent_fakes.py`)

**Interfaces:**
- New tool `get_season_run(run_id: str) -> dict` returns a humanized `run_view` with a "fictional" `data_note`. It never includes the hint text of unplayed months or the `check_paths`.
- New tool `get_my_mistake_patterns() -> dict` returns `{"patterns": [{tag, attempts, months, text, rule_lesson_id}]}`.
- `what_if` gains `season_run_id: str | None = None` and `from_month: int | None = None`. When they are given, `decisions = {"months": [{option_id, set_aside}]}` and the tool calls `lab.season_replay`, so independent runs are refused there.
- `MONEY_KEYS` gains `balance, reserve, short_by, scheduled_due, family_debt, family_repaid, reserve_drawn, set_aside_applied, set_aside, lowest_balance, reserve_end, cost_now, income_change, essentials, opening_reserve`.
- In `run_mentor`, when `season_run_id` is given:
  - call `seasons.mark_month_assisted` first (404 or 403);
  - add the prompt context "The learner is playing season run X; call get_season_run first."
- New prompt rules:
  - start from `get_my_mistake_patterns` when suggesting what to learn;
  - suggest the rule through `suggest_activity`;
  - never call a choice bad or good;
  - family support is a legitimate choice.

- [ ] **Step 1: Write the failing tests:**
  - `test_tools_allowlist_includes_season_tools`
  - `test_get_season_run_user_scoped`: another user's run returns `not_found`.
  - `test_what_if_season_matches_replay`
  - `test_mentor_marks_month_assisted`
  - `test_mentor_refused_on_independent_run_403`
  - `test_prompt_has_pattern_and_no_bad_choice_rules`
  - `test_season_plays_fully_without_mentor`: no keys set.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the full suite. Expected: all pass.
- [ ] **Step 5:** Commit `feat(autonomy): mentor tools for seasons and mistake patterns`.

### Task 9: Growth story, confidence self-check, seasons in the journey

**Files:**
- Create: `AUT/growth.py`
- Modify:
  - `AUT/report.py`: `RULE_VERSION = "report-v2"`, new `growth_story` section.
  - `AUT/journey.py`: `journey-v2`, new `season` block.
  - `AUT/schemas.py`: `SelfCheckIn{answers: dict[Literal["plan_big_expense","new_decision_alone","unexpected_expense"], int 1..5]}`.
  - `AUT/router.py`.
- Test: `tests/product/autonomy/test_growth_story.py`

**Interfaces:**
- `growth.SELF_CHECK_STATEMENTS: dict[str, Text]`, each with an Arabic version:
  - `plan_big_expense`: "Je sais comment prévoir une dépense importante"
  - `new_decision_alone`: "Je peux prendre une décision d'argent nouvelle sans aide"
  - `unexpected_expense`: "Je sais quoi faire si une dépense imprévue arrive"

  The label is `"self_reported_not_validated"`. The note reads "inspiré des items de compétence financière du CFPB, pas une échelle validée".
- `growth.self_check_due(session, user_id, now) -> bool` is true when the learner has started a season and has no self-check yet, or when the last one is at least 14 days old.
- `growth.save_self_check(session, user_id, answers, now) -> dict` returns 409 `too_soon` if a self-check is not due. It never writes evidence.
- `growth.growth_story(session, user_id) -> dict` returns:
  - `seasons`: `[{season_id, runs, first: M, latest: M}]`, only for seasons with at least 2 completed runs;
  - `stage_timeline`: the progress history;
  - `patterns_gone`: `[{tag, text, absent_for_runs}]`, the tags seen in an earlier completed run and absent from the last 2 or more completed runs;
  - `confidence`: `{label, statements, entries: [{date, answers}]}`;
  - `weekly_tasks`: `report._self_reported(...)`;
  - `platform`: `report._platform(...)`.

  `M` is `{lowest_balance, shortfall_months, events_absorbed, months_unassisted, prediction_accuracy}`. Accuracy is `None` when there is no prediction.
- Routes: `GET /self-checks` (returns `{due, statements, entries}`) and `POST /self-checks`. `GET /seasons` adds `self_check_due`.
- `journey.build_journey` adds `"season": {season_id, status: "not_started"|"in_progress"|"completed", run_id}`. It points at the first non-independent season without a completed run. Once all of those are completed and `planning` is at `apply` or above, it points at the independent season.

- [ ] **Step 1: Write the failing tests:**
  - `test_then_vs_now_from_two_runs`: the learning path, then the safe path, takes shortfall_months from at least 1 to 0.
  - `test_single_run_has_no_then_vs_now`
  - `test_self_check_never_changes_stage_or_evidence`
  - `test_self_check_cadence_14_days`, with a frozen `now`.
  - `test_engagement_absent_from_growth_story`: no `lesson_checks`, `simulations`, `assessments`, `time_spent` or `streak` key anywhere in the section.
  - `test_patterns_gone`
  - `test_platform_only_with_consent`
  - `test_journey_season_block`
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the full suite. Expected: all pass.
- [ ] **Step 5:** Commit `feat(autonomy): growth story, confidence self-check, seasons in journey`.

### Task 10: Content rewrite (FR + AR)

**Files:**
- Modify:
  - `AUT/content.py`: `Lesson.rule: Text`, `Lesson.story: Text`, and `Lesson.try_scenario_id: str`, which replaces `exercise_scenario_id`. `body` is limited to 2 entries.
  - `AUT/learning.py`, `AUT/journey.py`, `AUT/recommendations.py` (`_lesson_for_dimension` is unchanged).
  - `AUT/content/{lessons,items,assessments,scenarios,seasons,mistakes}.json`.
  - `AUT/web/js/core.js`: weekly task wording.
  - `AUT/web/js/learn.js`: the field rename only; the cards come in Task 11.
  - `tests/product/autonomy/test_content.py` and the tests that name removed ids.
- Test: `tests/product/autonomy/test_content_v2.py`

**Content:**
- 9 lessons. Each golden rule and its "Try it" scenario:

  | Lesson id | Try it |
  |---|---|
  | `rule_pay_yourself` | `harvest_income` |
  | `rule_small_reserve` | `unexpected_expense` |
  | `rule_plan_big_moments` | `monthly_budget` (the month before Aïd) |
  | `rule_two_pockets` | `first_harvest_income` (workshop money vs house money) |
  | `rule_total_not_monthly` | `two_loan_offers` |
  | `rule_wait_48h` | `souk_tv_offer` (new) |
  | `rule_help_safely` | `family_help_plan` (new; the learner sets the amount) |
  | `rule_never_share_code` | `suspicious_sms` |
  | `rule_check_before_acting` | `double_debit_check` (new) |

  Each lesson has 1–2 check items. Items keep their ids where the concept survives, and assessment forms only reference existing items.
- Scenarios:
  - Remove `purchase_phone` and `phone_seller_offer_transfer`; they are folded into Baya's phone month and the Aïd instalments.
  - The credit domain keeps `two_loan_offers` (reframed as "comprendre le coût total") and `price_vs_total_cost_transfer`.
  - Rewrite contexts as real stories.
  - Add a `prediction` to every non-personal scenario whose engine supports one.
- Seasons:
  - Add `amine_workshop`: inputs to buy before selling, a buyer who pays late, mixing work and household money (tag `mixed_pockets`), a wedding in the family, a tool repair.
  - Add `mabrouka_season`: an olive picker, independent, no hints.
  - Both have `check_paths` and 3–4 checkpoints.
- Mistakes are repointed to the golden rules and their replay scenarios.
- Weekly tasks reuse the existing keys only, with Arabic versions:
  - `tracked_spending`: "Note tes dépenses en espèces pendant 3 jours"
  - `set_aside`: "Mets de côté un petit montant après chaque rentrée"
  - `checked_offer`: "Demande le prix total avant d'accepter"
  - `kept_budget`: "Nomme tes 3 charges fixes"

- [ ] **Step 1: Write the failing tests** in `test_content_v2.py`. Task 2's season tests now also cover all three seasons.
  - `test_nine_golden_rules_with_rule_story_try`
  - `test_body_at_most_two_lines`
  - `test_try_scenarios_exist_and_are_practice`
  - `test_at_most_two_credit_scenarios`
  - `test_removed_scenarios_gone`
  - `test_three_seasons_one_independent`
  - `test_fr_ar_everywhere`: walk every `Text` in the bundle; both versions are non-empty and different.
  - `test_no_shaming_words`: "échec", "mauvais choix", "tu as raté" and their Arabic equivalents appear nowhere in the content.
  - `test_assessment_forms_reference_existing_items`
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Rewrite the content.
- [ ] **Step 4:** Run the full suite and fix the tests that referenced old lesson or scenario ids.
- [ ] **Step 5:** Commit `feat(autonomy): golden rules, rewritten scenarios, three seasons (fr/ar)`.

### Task 11: Demo UI

**Files:**
- Modify:
  - `AUT/web/js/lab.js`: Season mode.
  - `AUT/web/js/learn.js`: golden-rule cards (story → rule → Try it → check).
  - `AUT/web/js/profile.js`: "Mon parcours" with the growth story, the self-check card and the weekly tasks.
  - `AUT/web/js/journey.js`: the season block.
  - `AUT/web/js/mentor.js`: send `season_run_id`.
  - `AUT/web/js/core.js`: fr/ar strings.
  - `AUT/web/styles.css`.
- Test: `tests/product/autonomy/test_web_demo.py` (static checks, as today)

**UI** (the layout is the builder's call):
- A season picker with a "fictif" badge.
- A month card: income, costs, balance, reserve, the event and its options, and a set-aside field. The hint button is hidden in the independent season.
- The checkpoint question appears after the learner chooses and before the month is revealed, with a "passer" button.
- The outcome, with "pourquoi c'est important".
- A debrief card with "Discuter avec le mentor" (reflect mode on the run) and "Rejouer depuis le mois N" (the weakest month).
- A two-timeline replay: two columns of month rows, with the lowest balance highlighted.
- RTL for ar and tn.

- [ ] **Step 1: Write the failing tests:**
  - `test_demo_serves_season_ui`: the JS contains the season endpoints.
  - `test_js_still_text_javascript`
  - `test_ui_strings_fr_ar_for_season_keys`
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the full suite. Expected: all pass.
- [ ] **Step 5: Browser check.** Run the demo on port 8006 and recreate `prototype/autonomy_demo_complete.db`. Check:
  - Baya's learning path, played to a shortfall, with a checkpoint prediction, a hint, the debrief and a replay from the weakest month.
  - A second run on the safe path shows "then vs now" in the growth story.
  - The self-check.
  - A golden-rule card, then "Try it".
  - Mabrouka's season has no hints, no mentor and no preview.
  - Arabic RTL, a 375 px width, and no console errors.
- [ ] **Step 6:** Commit `feat(autonomy): season demo UI, golden-rule cards, growth story view`.

### Task 12: Docs, isolation, deletion, handoff

**Files:**
- Modify: `docs/api-contracts.md` (all §4.7 routes, marked functional with fictional content), `AUT/README.md`, `.env.example` (only if config changes; none is planned), `tests/product/autonomy/test_isolation.py`, `tests/product/autonomy/test_delete_data.py`
- Create: `docs/autonomy-season-handoff.md`

- [ ] **Step 1: Write the failing tests:**
  - Isolation: amine gets 404 on every new id route for baya's run (`GET` and `POST` on `season-runs/*`, `lab/season-replay`, mentor `season_run_id`).
  - Deletion removes the `aut_season_runs`, `aut_predictions` and `aut_self_checks` rows, and the run id then returns 404.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Fix.
- [ ] **Step 4:** Run the full suite and record the counts.
- [ ] **Step 5:** Write the handoff: files changed, behaviour, tests run with counts, browser checks, limitations (including the Arabic review and the Groq quota) and next steps (including merging `main` and dimension 4).
- [ ] **Step 6:** Commit `docs(autonomy): season contracts, isolation and deletion tests, handoff`.

---

## Spec coverage check

| Spec | Task |
|---|---|
| §4.1 formats in the Lab | 2, 5, 10, 11 |
| §4.2 engine, flags, conditional tags, passed, metric, no-shortfall path | 1, 2 |
| §4.2 runs, evidence rules, hint scaling, idempotency, replay, debrief, three seasons | 3, 4, 6, 10 |
| §4.3 predictions | 5 |
| §4.4 mentor, catalogue, tags, reco rule | 2, 7, 8 |
| §4.5 dimensions, self-check, growth story | 3, 9 |
| §4.6 golden rules, weekly tasks, scenario clean-up | 10 |
| §4.7 API | 4, 5, 6, 9, 12 |
| §4.8 failure, validation, deletion, privacy | 2, 8, 12 |
| §7 minimum tests | 1, 2, 4, 5, 7, 9, 10 |
