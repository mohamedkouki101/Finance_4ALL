# AUTONOMY (Financial Education + Impact & Autonomy) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the AUTONOMY backend module (learning, simulations, evidence-based capability stages, recommendations, controlled mentor) plus a small web demo UI, without touching other teams' modules.

**Architecture:** One self-contained FastAPI module, `prototype/backend/product-services/autonomy/`, that copies the conventions of the dimension 4 notifications module. All numbers, scores and stages come from pure, deterministic Python. The mentor is a **real tool-calling agent**: a LangGraph `StateGraph` driving a Groq-hosted model through read-only, user-scoped tools. The tools wrap our deterministic services, including a what-if tool that reruns the simulation engine without saving. Pre- and post-guards (money-action refusal, Copilot handoff, independent-challenge lock, number grounding) sit outside the LLM. When Groq is down or no key is set, the mentor falls back to templates. Data owned by other teams is reached only through context adapters that fall back to labelled manual input.

**Tech Stack:** Python 3.14 (local) · FastAPI 0.135 · Pydantic 2.12 · SQLAlchemy 2.0 · **LangGraph + langchain-core + langchain-groq** (new, justified below) · Groq API · pytest 9 · SQLite for tests and dev · PostgreSQL via raw SQL migration · vanilla HTML/JS demo page.

**Why the new dependencies (CLAUDE.md §11.5):** the user asked for a real agentic system fed by Groq.
- `langgraph` provides the stateful agent loop: tool node, bounded tool rounds, conditional edges for guards, and a checkpointer for conversation memory.
- `langchain-groq` provides a `ChatGroq` model with tool binding.
- Hand-writing all of that is possible, but more code to test.
- **Fallback if Task 11 step 0 finds they don't install on Python 3.14:** use the official `groq` SDK with a ~100-line hand-written loop behind the same `run_mentor(...)` interface. Every other task is unaffected.

**Spec:** the approved AUTONOMY proposal and the teammate contracts doc: https://claude.ai/artifact/8RX5yPpuHyxstcsmVtSvGk (sections C1–C7, Failure handling, AUTONOMY implementation plan). Project rules are in `CLAUDE.md`.

---

## Context

The repo's `main` branch holds only docs and empty folders. The only code is on teammate branch `origin/feature/4-quality-security` (`backend/product-services/notifications/`). Our assignment is dimensions 5 and 6, reframed as AUTONOMY: help users become able to make financial decisions on their own. On 2026-12-05 the user confirmed that **another teammate** owns the spending tracker, savings goals, Copilot and daily debrief. AUTONOMY owns only learning and assessment records, and consumes everything else through proposed contracts C1–C7. None of those contracts exist yet, so every one has a fallback. The user chose **backend plus a small web demo UI**: the Mifos Pay screens are out of this plan. The user also asked for a **real working agent** powered by their Groq API key, which this plan builds with LangGraph. That settles decision D3 for AUTONOMY: Groq is the provider, and the model is set through an env var. The user also wants the mentor to **chat in Tunisian Derja**, written in Arabic script and labelled **experimental** per CLAUDE.md §3. The Hugging Face Derja chat models found ([linagora/Labess-7b-chat](https://huggingface.co/linagora/Labess-7b-chat), [TunCHAT-V0.2-GGUF](https://huggingface.co/Dali20266/TunCHAT-V0.2-GGUF)) don't support tool calling. So Groq stays the "brain" (tools and grounded numbers), and a **pluggable Derja renderer** turns the grounded answer into Derja. It starts with Groq prompting, which works on day one; Ollama/TunCHAT and HF/Labess backends can be switched in after a small Derja eval.

## System design summary

```
 web demo (autonomy/web/index.html) ──HTTP──▶ autonomy.router (/api/v1/autonomy/*)
                                                  │  user_id from auth.get_current_user_id (C1 pattern)
        ┌───────────────┬─────────────┬───────────┼──────────────┬────────────────┐
   content.py      learning.py   simulation/   assessment.py  recommendations.py  agent/
   (JSON, versioned)              engines (pure)  evidence.py                       (LangGraph + ChatGroq,
                                                progression.py                     read-only tools, guards)

 agent graph:  pre_guard ──▶ agent(ChatGroq.bind_tools) ⇄ tools(ToolNode, ≤4 rounds) ──▶ grounding_guard ──▶ finalize
                 │ refuse / handoff / locked                                   │ fail ×2 → template_fallback
                 └──────────────────────────────▶ finalize ◀──────────────────┘
        └───────────────┴──────── models.py (aut_* tables, own Base) ───────────────┘
   context.py ── C2/C3/C4 adapters ── raise ContextUnavailable → manual input (origin=user_entered)
```

- **Sync only.** No queue, cache or broker. The load is a hackathon demo, so single-process FastAPI is enough.
- **Trade-offs taken:**
  - Content lives in JSON files in git, not a CMS or the DB. This keeps versioning reviewable and adds no YAML dependency.
  - Stages are computed from append-only evidence, so stage history is reproducible.
  - The LLM orchestrates and explains, but every number it may say comes from a tool that runs deterministic code. If Groq is unavailable the mentor degrades to templates, so the demo never dies.
  - Conversation memory uses LangGraph's in-process `MemorySaver`, keyed by `thread_id = f"{user_id}:{conversation_id}"`. No raw chat is stored in the DB (privacy), and memory resets on restart, which is a documented limitation.
- **What to revisit at scale:** a content admin UI, moving stage computation from on-request to on-write caching, and replacing dev tokens with the gateway's middleware.

## Global Constraints

- Table prefix is `aut_`. The module uses its own `Base`/metadata and never imports or references `ntf_*` or Fineract tables.
- Routes go under `APIRouter(prefix="/api/v1/autonomy")`.
- The user id comes only from `get_current_user_id`, never from a body, query or path. Other users' resources return **404**.
- The error body is `{"detail": {"code": str, "message": str}}`. Status codes: 401, 403, 404, 409 (idempotency conflict), 422.
- Money is integer millimes (1 DT = 1000) in the DB and engines, decimal strings with 3 places (`"12.500"`) in the API, and `12.500 DT` in display text. Floats are never used for money.
- Timestamps are UTC, stored without a timezone (same as `ntf_001`). The API returns ISO 8601 with `Z`.
- Languages are `fr`, `ar` and `tn` (Tunisian Derja in Arabic script, **experimental**). Every content text is `{"fr": ..., "ar": ...}`. Lessons and scenarios have no Derja version; `tn` users see the `ar` content, while mentor replies and UI chrome are in Derja with an "تجريبي / expérimental" badge. The Arabic and Derja UI uses `dir="rtl"`.
- A missing upstream value is `null`, **never 0**. Every personalized input carries `origin` ∈ {`fictional`, `user_entered`, `platform`}, and `platform` also carries `source` and `as_of`.
- Finishing a lesson never creates evidence and never changes a stage.
- AI is read-only. The mentor never writes stages, scores, consents or anything financial, and never answers questions about the user's own spending (it hands those to the Copilot).
- Content must never shame, push credit, or treat a salary as the only valid income (CLAUDE.md §1). Scenario personas use seasonal and irregular income.
- Every feature carries a label of implemented, simulated or planned. Scenario data is shown as "Fictif".
- New env vars go in `prototype/.env.example` under `# --- Dimensions 5-6: AUTONOMY ---`: `AUTONOMY_DEV_TOKENS`, `AUTONOMY_ENABLE_CONTEXT_C3`, `AUTONOMY_ENABLE_CONTEXT_C4`, `GROQ_API_KEY=` (left empty), `AUTONOMY_LLM_MODEL=openai/gpt-oss-120b` (confirm it is active through `GET https://api.groq.com/openai/v1/models` in Task 11 step 0; `llama-3.3-70b-versatile` was retired in Aug 2026), `AUTONOMY_DERJA_RENDERER=groq` (`groq`|`ollama`|`hf`), `AUTONOMY_DERJA_GROQ_MODEL=` (empty means the same as the LLM model), `OLLAMA_BASE_URL=http://localhost:11434`, `AUTONOMY_DERJA_OLLAMA_MODEL=`, `HF_TOKEN=` (left empty), `AUTONOMY_DERJA_HF_MODEL=linagora/Labess-7b-chat`, `AUTONOMY_LLM_TIMEOUT_S=20`, `AUTONOMY_LLM_MAX_TOOL_ROUNDS=4`. No secrets are committed. **The user puts their Groq key in their own `.env`; Claude never types or prints it.** The module never logs answers, free text, prompts or amounts (ids only).
- Sending learning data to Groq, an external provider, requires the consent scope `aut.ai_mentor.external_llm`. Without it, the mentor runs in template mode. Groq only ever receives learning data, scenario numbers and the user's message, never wallet or transaction data.
- Run tests from `prototype/` with `python -m pytest tests/product/autonomy -q`.

## Review Focus

1. **Cross-user access**: user B fetching user A's simulation, attempt or recommendation id gets 404, never 200 or 403. Pinned in Task 12, `test_isolation.py`.
2. **Retried submissions**: the same `Idempotency-Key` on a simulation submit or assessment submit creates one attempt and one set of evidence. A different body with the same key gets 409. Pinned in Tasks 7 and 8.
3. **Missing or invalid personal numbers**: `null` or a missing saved amount, a monthly contribution of 0, or a saved amount ≥ target. The result is "insufficient data" or 0 months, never a crash or a fake 0. Pinned in Tasks 6 and 7.
4. **Mentor used during an independent challenge**: chat or a hint request on a `transfer` session returns 403 `independent_challenge`, and the session stays independent. Pinned in Task 11.
5. **LLM misbehaves**: Groq times out, returns 429, invents a number, calls a tool with another user's id, or loops on tools. The user still gets a correct answer (template fallback), tools ignore any `user_id` argument, and the loop stops after 4 rounds. Pinned in Task 11.
6. **Arabic text and RTL**: every content file has non-empty `fr` and `ar` for every text field, and the demo page switches `dir`. Pinned in Tasks 3 and 13.

---

## File Structure

```
prototype/backend/product-services/autonomy/
  __init__.py          public surface: router, configure, init_db
  config.py            Settings from env (same shape as notifications/config.py)
  db.py                Base, configure(), init_db(), session_scope(), get_session()
  auth.py              get_current_user_id (request.state → dev tokens), errors
  errors.py            api_error(status, code, message) helper
  money.py             to_millimes / amount_str / display
  models.py            aut_* ORM tables
  schemas.py           Pydantic request/response models
  content.py           load + validate JSON content, get_* lookups
  content/lessons/*.json   content/items/*.json   content/scenarios/*.json
  content/assessments/{baseline_a,baseline_b}.json
  consent.py  learning.py  assessment.py  evidence.py  progression.py
  recommendations.py  context.py
  agent/{__init__,state,tools,guards,prompts,templates,graph,service,evals}.py
  simulation/__init__.py  simulation/service.py
  simulation/engines/{income_smoothing,loan_comparison,scam_spotting,goal_projection}.py
  router.py            all endpoints (thin: validate → service → schema)
  dev_app.py           standalone app + /health + serves web/
  web/index.html  web/app.js  web/styles.css
  requirements.txt  README.md
prototype/database/migrations/aut_001_autonomy.sql
prototype/tests/product/autonomy/{conftest.py,test_*.py}
prototype/docs/api-contracts.md            (append "Dimensions 5-6: AUTONOMY" section)
prototype/docs/merge-dimensions-5-6.md
prototype/docs/autonomy-plan.md            (copy of this plan, done in Task 1)
prototype/.env.example                     (append AUTONOMY block)
```

---

### Task 1: Module foundation (config, db, auth, errors, money, test harness)

**Files:**
- Create: `autonomy/{__init__,config,db,auth,errors,money}.py`, `autonomy/requirements.txt` (same pins as `notifications/requirements.txt`), `autonomy/dev_app.py` (health only for now)
- Create: `prototype/tests/product/autonomy/conftest.py`, `test_foundation.py`
- Create: `prototype/docs/autonomy-plan.md` (this plan); modify `prototype/.env.example` (append the AUTONOMY block)

**Interfaces:**
- Produces:
  - `configure(url_or_engine: str | Engine | None = None) -> Engine`
  - `init_db() -> None`
  - `session_scope() -> ContextManager[Session]`
  - `get_session()` (FastAPI dependency)
  - `get_current_user_id(request: Request) -> str`
  - `api_error(status: int, code: str, message: str) -> HTTPException`
  - `to_millimes(Decimal) -> int`, `amount_str(int) -> str`, `display(int) -> str`
  - Settings fields: `env`, `database_url`, `dev_tokens: dict[str, str]`, `enable_context_c3: bool`, `enable_context_c4: bool`
- Pattern source: copy the shape of `notifications/{config,db,auth,money}.py` on `origin/feature/4-quality-security` (`git show origin/feature/4-quality-security:prototype/backend/product-services/notifications/auth.py`). Copy it, don't import it, because that branch isn't merged.
- `conftest.py`: adds `backend/product-services` to `sys.path`, sets `FINFORALL_ENV=dev` and `AUTONOMY_DEV_TOKENS=tok-baya:baya,tok-amine:amine`, uses a SQLite tmp DB, and provides fixtures `client` (FastAPI app with `autonomy.router`), `session`, `baya_headers`, `amine_headers`.

- [ ] **Step 1: Write the failing tests** in `test_foundation.py`:
  - `test_no_token_is_401`: `GET /api/v1/autonomy/me` without a header → 401, `detail.code == "unauthorized"`.
  - `test_dev_token_resolves_user`: with `baya_headers` → 200 and `user_id == "baya"`. The `/me` stub returns `{"user_id": ...}` for now.
  - `test_dev_tokens_ignored_outside_dev`: `FINFORALL_ENV=prod` → 401.
  - `test_request_state_wins`: middleware sets `request.state.user_id="gw-user"` → `user_id == "gw-user"`.
  - `test_money_roundtrip`: `to_millimes(Decimal("12.5")) == 12500`, `amount_str(12500) == "12.500"`, `display(12500) == "12.500 DT"`, and `to_millimes(Decimal("1.0001"))` raises `ValueError`.
- [ ] **Step 2:** Run `python -m pytest tests/product/autonomy/test_foundation.py -q`. Expected: FAIL (module not found).
- [ ] **Step 3:** Implement the files above, plus a minimal `router.py` with `GET /me` returning `{"user_id": uid}`.
- [ ] **Step 4:** Run the same command. Expected: 5 passed.
- [ ] **Step 5: Commit** `feat(autonomy): module foundation, auth, money, test harness`

### Task 2: Data model and migration

**Files:**
- Create: `autonomy/models.py`, `prototype/database/migrations/aut_001_autonomy.sql`
- Test: `tests/product/autonomy/test_models.py`

**Interfaces:**
- Produces ORM classes (all ids `String(36)` uuid4, `user_id String(64)` indexed, `created_at`):
  - `LearnerProfile(user_id PK, language fr|ar, onboarding_state, updated_at)`
  - `Consent(id, user_id, scope, granted bool, granted_at, withdrawn_at)`, unique `(user_id, scope)`
  - `Attempt(id, user_id, kind lesson_check|assessment|simulation, content_id, content_version, assessment_form, started_at, submitted_at, status open|submitted, assisted bool, hints_used int, idempotency_key, request_hash)`, unique `(user_id, kind, idempotency_key)`
  - `AttemptResponse(id, attempt_id FK, item_id, answer JSON, correct bool|None, score float, rubric_version)`
  - `SimulationSession(id, attempt_id FK unique, scenario_id, is_transfer bool, inputs JSON, decisions JSON, outputs JSON, engine, engine_version)`. Each input in `inputs` is `{"value", "origin", "source", "as_of"}`.
  - `CapabilityEvidence(id, user_id, dimension, layer knowledge|application|transfer, passed bool, score float, independent bool, hints_used int, attempt_id FK, rule_version)`
  - `StageChange(id, user_id, dimension, from_stage, to_stage, rule_version, evidence_ids JSON, changed_at)`
  - `Recommendation(id, user_id, kind, target_id, reason_code, trigger_evidence_ids JSON, status open|dismissed|snoozed|done, snoozed_until, rule_version, updated_at)`
  - `MentorInteraction(id, user_id, mode, tool_calls JSON, simulation_id, created_at)`, with no message text stored
- Enums used everywhere: `DIMENSIONS = ("awareness","decision_making","planning","risk_management","independent_judgment")`, `STAGES = ("none","discover","apply","master")`

- [ ] **Step 1: Write the failing tests**:
  - `test_init_db_creates_only_aut_tables`: `inspect(engine).get_table_names()` all start with `aut_`, and there are exactly 9.
  - `test_attempt_idempotency_unique`: inserting two `Attempt`s with the same `(user_id, kind, idempotency_key)` raises `IntegrityError`.
  - `test_migration_matches_models`: parse `aut_001_autonomy.sql` for `CREATE TABLE IF NOT EXISTS (aut_\w+)`; the set equals `Base.metadata.tables`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement `models.py` and the SQL. The SQL header copies `ntf_001`'s style: owner module, "learning records only, no financial data", UTC without timezone.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5: Commit** `feat(autonomy): aut_* data model and migration`

### Task 3: Content model and loader (JSON, FR/AR, versioned)

**Files:**
- Create: `autonomy/content.py`, `autonomy/content/**.json` (initial set below)
- Test: `tests/product/autonomy/test_content.py`

**Interfaces:**
- Produces:
  - `load_content(path: Path | None = None) -> ContentBundle` (cached)
  - `get_lesson(id) -> Lesson`, `get_item(id) -> Item`, `get_scenario(id) -> Scenario`, `get_form(form: Literal["baseline_a","baseline_b"]) -> AssessmentForm`. Each raises `KeyError` on an unknown id.
  - `Text = dict[Literal["fr","ar"], str]`
  - `Lesson{id, version, domain, dimensions[], concept_ids[], title: Text, body: list[Text], check_item_ids[]}`
  - `Item{id, version, dimension, concept_id, type: single_choice|numeric, prompt: Text, options: list[{id, text: Text}], answer: str|number, tolerance_millimes?: int, explanation: Text}`
  - `Scenario{id, version, domain, engine, dimensions[], is_transfer, personal: bool, context: Text, params: dict, decision_schema: dict, reasons: list[{id, text: Text, weight: int}], pass_threshold: int, hints: list[Text], lesson_id?}`
  - `AssessmentForm{id, item_ids[]}`
- Initial content (the minimum the MVP needs):
  - 3 lessons: `budget_irregular_income`, `saving_goals`, `credit_cost_and_scams`.
  - 20 items: forms A and B have 10 each, 2 per dimension, with different items testing the same concepts. Each lesson check has 3 items drawn from those.
  - 8 scenarios, so that every dimension has an APPLY route (≥2 practice scenarios) and a MASTER route (≥1 transfer):
    - practice: `harvest_income` (income_smoothing, planning + awareness), `two_loan_offers` (loan_comparison, decision_making + risk_management + awareness), `suspicious_sms` (scam_spotting, risk_management + awareness + independent_judgment), `reach_my_goal` (goal_projection, planning + decision_making + independent_judgment, `personal: true`)
    - transfer (`is_transfer: true`): `olive_season_transfer` (income_smoothing, planning + independent_judgment), `phone_seller_offer_transfer` (loan_comparison, decision_making + independent_judgment), `fake_agent_call_transfer` (scam_spotting, risk_management), `price_vs_total_cost_transfer` (loan_comparison, awareness)

- [ ] **Step 1: Write the failing tests**:
  - `test_all_content_loads`: `load_content()` loads without error, with 3 lessons, 20 items and 8 scenarios.
  - `test_every_text_has_fr_and_ar`: walk every `Text` and require both keys non-empty.
  - `test_forms_cover_each_dimension_twice`: for A and B, `Counter(item.dimension) == {d: 2 for d in DIMENSIONS}`.
  - `test_forms_disjoint_but_same_concepts`: the item ids don't overlap, and the multisets of `concept_id` are equal.
  - `test_each_dimension_has_apply_and_master_paths`: for every dimension, ≥2 non-transfer scenarios and ≥1 transfer scenario list it.
  - `test_unknown_id_raises_keyerror`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement the Pydantic models and loader, and write the content. Personas use seasonal income (for example Baya, Kairouan). No content says "salary" as the default income.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5: Commit** `feat(autonomy): versioned FR/AR content and loader`

### Task 4: Learner profile and consent

**Files:**
- Create: `autonomy/consent.py`; modify `autonomy/router.py`, `schemas.py`
- Test: `tests/product/autonomy/test_profile_consent.py`

**Interfaces:**
- Produces:
  - `get_or_create_profile(session, user_id) -> LearnerProfile`, whose language default comes from `context.get_user_language` or else `"fr"`
  - `has_consent(session, user_id, scope) -> bool`
  - `CONSENT_SCOPES = ("aut.personalize.spending_summary", "aut.personalize.savings_goals", "aut.ai_mentor.external_llm")`
- Endpoints:
  - `GET /me` → `{user_id, language, onboarding_state, stages: {dim: stage}}`
  - `PATCH /me` with `{language}`
  - `GET /consents`
  - `POST /consents` with `{scope}` → 201
  - `DELETE /consents/{scope}` → 204, which sets `withdrawn_at` and `granted=false`

- [ ] **Step 1: Write the failing tests**:
  - `test_me_creates_profile_with_defaults`: `language == "fr"`, all stages `"none"`.
  - `test_patch_language_ar`.
  - `test_patch_language_tn_allowed`: `"tn"` → 200, and `GET /me` returns `language_experimental: true`.
  - `test_patch_language_invalid_is_422`: `"en"` → 422.
  - `test_grant_and_withdraw_consent`: after the DELETE, `has_consent` is False and the GET shows `granted: false` with `withdrawn_at` set.
  - `test_unknown_scope_is_422`.
- [ ] **Steps 2–4:** red → implement → green.
- [ ] **Step 5: Commit** `feat(autonomy): learner profile and consent`

### Task 5: Context adapters (C2/C3/C4) with labelled fallback

**Files:**
- Create: `autonomy/context.py`
- Test: `tests/product/autonomy/test_context.py`

**Interfaces:**
- Produces:
  - `class ContextUnavailable(Exception)`, with `reason: Literal["no_consent","not_implemented","unavailable","no_data","stale"]`
  - `ContextValue{value: int | str | None, origin: Literal["fictional","user_entered","platform"], source: str | None, as_of: datetime | None, stale: bool}`
  - `get_user_language(user_id) -> Literal["fr","ar"] | None`: returns `None` until C2 exists.
  - `get_goal_context(session, user_id, goal_id: str | None) -> dict[str, ContextValue]`: requires the `aut.personalize.savings_goals` consent and `settings.enable_context_c4`. It imports the provider lazily, and `ImportError` becomes `ContextUnavailable("not_implemented")`.
  - `get_spending_context(...)`: same pattern for C3, used later by "My month".
  - `user_entered(value) -> ContextValue` and `fictional(value) -> ContextValue` helpers.
  - Staleness: `as_of` older than 35 days (monthly) or 10 days (weekly) → `stale=True`, and the value is still returned.
- Providers are injectable for tests: `set_provider("c4", callable)`.

- [ ] **Step 1: Write the failing tests**:
  - `test_no_consent_raises_no_consent`.
  - `test_flag_off_raises_not_implemented`.
  - `test_provider_missing_raises_not_implemented`.
  - `test_provider_null_saved_amount_stays_none`: the provider returns `saved_amount=None` → `ContextValue.value is None`, never 0.
  - `test_stale_as_of_flagged`: `as_of` = now − 40 days → `stale is True`.
  - `test_provider_exception_becomes_unavailable`.
- [ ] **Steps 2–4:** red → implement → green.
- [ ] **Step 5: Commit** `feat(autonomy): context adapters with consent and fallback`

### Task 6: Deterministic simulation engines (pure functions)

**Files:**
- Create: `autonomy/simulation/engines/{income_smoothing,loan_comparison,scam_spotting,goal_projection}.py`, plus `ENGINES` and `ENGINE_VERSION = "engines-v1"` in `simulation/__init__.py`
- Test: `tests/product/autonomy/test_engines.py`

**Interfaces** (all amounts in millimes, all ints; each engine is `run(params: dict, decisions: dict) -> dict`):
- `income_smoothing.run({"income_by_month": list[int]}, {"monthly_spend": int})` → `{"balances": list[int], "first_shortfall_month": int | None (1-based), "end_balance": int, "min_balance": int}`. The rule is `balance_m = balance_{m-1} + income_m − spend`, with `balance_0 = 0`.
- `loan_comparison.run({"offers": [{"id","principal","monthly_rate_bp","months","fees"}]}, {"chosen_offer_id": str})` → `{"offers": [{"id","monthly_payment","total_repaid","total_cost"}], "cheapest_offer_id", "chosen_is_cheapest": bool}`.
  - Payment = `P·r / (1 − (1+r)^−n)` in `Decimal`, rounded half-up to the millime. When `r == 0`, payment = `ceil(P/n)`.
  - `total_repaid = payment·n + fees`.
  - `total_cost = total_repaid − P`.
- `scam_spotting.run({"red_flags": list[str], "decoys": list[str]}, {"selected": list[str]})` → `{"found": list, "missed": list, "false_alarms": list, "score_pct": int}`, where `score_pct = round(100·(found − false_alarms)/len(red_flags))` clamped to 0..100.
- `goal_projection.run({"target": int|None, "saved": int|None}, {"monthly_contribution": int})` → `{"months_needed": int | None, "status": "reached"|"on_track"|"insufficient_data"|"no_contribution"}`, where `months_needed = ceil((target−saved)/contribution)`.

- [ ] **Step 1: Write the failing tests** (exact values):
  - `test_harvest_shortfall_month_7`: `income_by_month=[600000,600000,600000]+[0]*9`, `monthly_spend=260000` → `first_shortfall_month == 7`, `end_balance == -1320000`.
  - `test_harvest_no_shortfall`: spend `150000` → `first_shortfall_month is None`, `end_balance == 0`.
  - `test_loan_1pct_12m`: `P=1000000`, `monthly_rate_bp=100`, `months=12`, `fees=0` → `monthly_payment == 88849`, `total_repaid == 1066188`, `total_cost == 66188`.
  - `test_loan_zero_rate_with_fee_is_cheaper`: offer B `rate=0`, `fees=50000`, `P=1000000`, `n=12` → `total_cost == 50008` (ceil rounding: 83334·12 = 1000008, plus 50000, minus 1000000). `cheapest_offer_id == "B"`.
  - `test_scam_scoring`: 3 red flags, 2 found, 1 false alarm → `score_pct == 33`.
  - `test_goal_eleven_months`: target 900000, saved 240000, contribution 60000 → `months_needed == 11`, `status == "on_track"`.
  - `test_goal_reached`: saved ≥ target → `months_needed == 0`, `"reached"`.
  - `test_goal_zero_contribution`: → `months_needed is None`, `"no_contribution"`.
  - `test_goal_missing_saved`: `saved=None` → `"insufficient_data"`.
  - `test_engines_are_deterministic`: run each engine twice on the same input → equal outputs.
- [ ] **Steps 2–4:** red → implement → green.
- [ ] **Step 5: Commit** `feat(autonomy): deterministic simulation engines`

### Task 7: Simulation sessions API, hints and reasoning rubric

**Files:**
- Create: `autonomy/simulation/service.py`; modify `router.py`, `schemas.py`
- Test: `tests/product/autonomy/test_simulations_api.py`

**Interfaces:**
- Consumes: `ENGINES` (Task 6), `get_scenario` (Task 3), the context helpers (Task 5), `record_evidence` (Task 9, which is executed before this task; see Execution notes).
- Produces:
  - `start_simulation(session, user_id, scenario_id, inputs: dict | None) -> SimulationSession`
  - `request_hint(session, user_id, simulation_id) -> Text`, with a maximum of `len(scenario.hints)` (at most 2). Transfer sessions return 403 `independent_challenge`.
  - `submit_simulation(session, user_id, simulation_id, decisions: dict, reason_ids: list[str], idempotency_key: str | None) -> SimulationResult`
  - `score_reasons(scenario, reason_ids) -> int` = the sum of the selected reasons' weights (weights may be negative). `passed = engine_ok and reasons_score >= scenario.pass_threshold`, where `engine_ok` is defined per engine (income_smoothing: `first_shortfall_month is None`; loan: `chosen_is_cheapest`; scam: `score_pct >= 67`; goal: `status in {reached, on_track}`).
- Endpoints:
  - `GET /scenarios`: id, title, domain, `personal`, `is_transfer`, and a `"Fictif"` label unless `personal`.
  - `POST /simulations {scenario_id, inputs?}` → 201 with context, params and input provenance. A personal scenario with no consent, or C4 unavailable, → `inputs_required: ["target","saved"]` and `context_status: <reason>`.
  - `POST /simulations/{id}/hint`
  - `POST /simulations/{id}/submit`, with the `Idempotency-Key` header supported.
  - `GET /simulations/{id}`
- Submit sets `attempt.assisted = hints_used > 0 or mentor used` (Task 11 sets the mentor flag) and calls `record_evidence` once per scenario dimension, with `layer = "transfer" if is_transfer else "application"`.

- [ ] **Step 1: Write the failing tests**:
  - `test_start_fictional_labelled`: `harvest_income` → every input has `origin == "fictional"`.
  - `test_personal_without_consent_asks_for_inputs`: `reach_my_goal` → `inputs_required == ["target","saved"]`, `context_status == "no_consent"`.
  - `test_personal_with_user_inputs_labelled_user_entered`: `inputs={"target":"900.000","saved":"240.000"}` → `origin == "user_entered"`, and the submit result has `months_needed == 11` (contribution 60.000).
  - `test_submit_records_application_evidence`.
  - `test_hint_increments_and_caps`: the third hint → 409 `no_more_hints`.
  - `test_transfer_hint_forbidden`: 403 `independent_challenge`.
  - `test_submit_idempotent`: same key and body → same `attempt_id`, evidence count unchanged. Same key, different body → 409.
  - `test_submit_twice_without_key_is_409_already_submitted`.
  - `test_outputs_match_engine`: API outputs == the direct `ENGINES[...]` output.
- [ ] **Steps 2–4:** red → implement → green.
- [ ] **Step 5: Commit** `feat(autonomy): simulation sessions, hints, reasoning rubric`

### Task 8: Lessons, knowledge checks, baseline and reassessment

**Files:**
- Create: `autonomy/learning.py`, `autonomy/assessment.py`; modify `router.py`, `schemas.py`
- Test: `tests/product/autonomy/test_learning_assessment.py`

**Interfaces:**
- Produces:
  - `score_item(item, answer) -> bool`: single_choice is an exact option id match; numeric matches within `tolerance_millimes` (default 0).
  - `submit_lesson_check(session, user_id, lesson_id, answers: dict[item_id, answer], key) -> AttemptResult`
  - `start_assessment(session, user_id, form) -> Attempt`
  - `submit_assessment(session, user_id, attempt_id, answers, key) -> AssessmentResult{by_dimension: {dim: {"correct": int, "total": int, "pct": int}}}`
  - Rule: the first form a user takes is `baseline_a`. After that, `GET /assessments/next` returns `baseline_b` (the reassessment). Retaking the same form is allowed, but `/progress` uses the first `baseline_a` result as the baseline.
- Endpoints:
  - `GET /lessons`
  - `GET /lessons/{id}` (marks nothing)
  - `POST /lessons/{id}/check`
  - `GET /assessments/next`
  - `POST /assessments {form}` → 201
  - `POST /assessments/{id}/submit`
- Evidence: each lesson check and assessment calls `record_evidence(layer="knowledge", passed = pct >= 70, independent=True)` once per dimension it covers.

- [ ] **Step 1: Write the failing tests**:
  - `test_reading_lesson_creates_no_evidence`: `GET /lessons/{id}` → evidence count stays 0.
  - `test_lesson_check_scores_and_records_knowledge_evidence`.
  - `test_numeric_tolerance`.
  - `test_first_assessment_is_form_a_then_b`.
  - `test_assessment_by_dimension_pct`: 1 of 2 correct → `pct == 50`.
  - `test_unknown_item_answer_is_422`.
  - `test_assessment_submit_idempotent`.
- [ ] **Steps 2–4:** red → implement → green.
- [ ] **Step 5: Commit** `feat(autonomy): lessons, knowledge checks, baseline and reassessment`

### Task 9: Evidence, progression-v1, progress API

**Files:**
- Create: `autonomy/evidence.py`, `autonomy/progression.py`; modify `router.py`
- Test: `tests/product/autonomy/test_progression.py`

**Interfaces:**
- Produces:
  - `record_evidence(session, *, user_id, attempt_id, dimension, layer, passed, score, independent, hints_used) -> CapabilityEvidence`. It then calls `update_stage`.
  - `RULE_VERSION = "progression-v1"`
  - `compute_stage(evidence: list[CapabilityEvidence]) -> str` (pure). Rules for one dimension:
    - `discover` if any `knowledge` evidence passed.
    - `apply` if discover and passed `application` evidence comes from **≥2 distinct scenarios** (via the attempt's `content_id`), each with `hints_used <= 1`.
    - `master` if apply and any `transfer` evidence passed with `independent=True`.
    - Otherwise `none`.
    - **Monotonic**: never lower than the last `StageChange.to_stage`.
  - `update_stage(session, user_id, dimension) -> StageChange | None`: writes a row only when the stage changes, with the `evidence_ids` that satisfied the rule.
  - `get_progress(session, user_id) -> Progress{stages, history: list[StageChange], baseline: {dim: pct} | None, latest: {dim: pct} | None, evidence_counts: {dim: {"assisted": int, "independent": int}}, engagement: {"lessons_opened"...}}`
- Endpoint: `GET /progress`. It includes the note `"assessment_disclaimer"`: performance in assessments, not proof of real-world change.

- [ ] **Step 1: Write the failing tests**:
  - `test_no_evidence_is_none`.
  - `test_knowledge_pass_gives_discover`.
  - `test_one_scenario_twice_is_not_apply`: same scenario passed twice → still discover.
  - `test_two_scenarios_gives_apply`.
  - `test_two_hints_do_not_count_for_apply`.
  - `test_transfer_assisted_not_master`.
  - `test_transfer_independent_gives_master`.
  - `test_stage_never_decreases`: a later failed knowledge check keeps `apply`.
  - `test_stage_change_stores_rule_and_evidence_ids`.
  - `test_progress_baseline_vs_latest`: form A at 50%, then form B at 100% for planning → `baseline.planning == 50`, `latest.planning == 100`.
- [ ] **Steps 2–4:** red → implement → green.
- [ ] **Step 5: Commit** `feat(autonomy): evidence, progression-v1, progress API`

### Task 10: Recommendations (reco-v1) with dismiss and snooze

**Files:**
- Create: `autonomy/recommendations.py`; modify `router.py`
- Test: `tests/product/autonomy/test_recommendations.py`

**Interfaces:**
- Produces:
  - `refresh_recommendations(session, user_id, now) -> list[Recommendation]`: deterministic, `RULE_VERSION = "reco-v1"`, applied in order, with at most 3 open recommendations:
    1. No submitted assessment → `take_baseline` (`reason_code="no_baseline"`).
    2. A concept missed ≥2 times across the last 10 responses → `lesson` for that concept's lesson (`"repeated_mistake"`, with the triggering response ids).
    3. For each dimension in ascending order of latest pct:
       - stage `none` → that dimension's lesson (`"knowledge_gap"`)
       - `discover` → an unpassed non-transfer scenario for that dimension (`"practice_next"`)
       - `apply` → its transfer scenario (`"ready_for_independent_challenge"`)
    4. Baseline older than 14 days and stage ≥ discover → `take_reassessment` (`"reassess"`).
  - Dedupe: one non-done recommendation per `(kind, target_id)`. A dismissed one is not recreated for 7 days. A snoozed one is hidden until `snoozed_until`. Recommendations become `done` automatically when their target is completed.
- Endpoints:
  - `GET /recommendations` (calls refresh): each item has `reason_code` and a `reason: Text` in plain language.
  - `POST /recommendations/{id}` with `{action: "dismiss" | "snooze" | "done", snooze_days?: 1..14}`

- [ ] **Step 1: Write the failing tests**:
  - `test_new_user_gets_take_baseline`.
  - `test_low_planning_recommends_lesson_with_reason`.
  - `test_repeated_mistake_triggers_concept_lesson`.
  - `test_apply_stage_recommends_transfer`.
  - `test_dismissed_not_recreated_within_7_days` (inject `now`).
  - `test_snooze_hides_until_date`.
  - `test_max_three_open`.
  - `test_other_users_recommendation_404`.
- [ ] **Steps 2–4:** red → implement → green.
- [ ] **Step 5: Commit** `feat(autonomy): rule-based recommendations with dismiss/snooze`

### Task 11: AUTONOMY Mentor, a real LangGraph agent on Groq

**Files:**
- Create: `autonomy/agent/{__init__,state,tools,guards,prompts,templates,graph,service,evals}.py`; modify `router.py`, `schemas.py`, `autonomy/requirements.txt` (add `langgraph`, `langchain-core`, `langchain-groq`, pinned to the versions that install in step 0)
- Test: `tests/product/autonomy/test_agent_tools.py`, `test_agent_guards.py`, `test_agent_graph.py`, `test_agent_live.py` (live, skipped by default)

**Interfaces:**
- Consumes the services from Tasks 4–10: `get_progress`, `get_scenario`, `get_lesson`, `ENGINES`, `refresh_recommendations`, `has_consent`, and simulation lookup scoped by `user_id`.
- Produces:
  - `agent/state.py`: `class MentorState(TypedDict)` with
    - `messages: Annotated[list[AnyMessage], add_messages]`
    - `user_id: str`
    - `language: Literal["fr","ar","tn"]`. The agent always reasons and answers in `fr` or `ar` (`tn` → `ar`); Task 11b renders Derja afterwards.
    - `mode: Literal["explain","teach","challenge","reflect","hint"]`
    - `simulation_id: str | None`
    - `lesson_id: str | None`
    - `tool_results: list[dict]`
    - `tool_rounds: int`
    - `guard_failures: int`
    - `outcome: Literal["answer","refused","handoff","locked","fallback"] | None`
    - `suggested_actions: list[dict]`
  - `agent/tools.py`: `build_tools(session, user_id) -> list[BaseTool]`. Each tool is a `@tool` with a Pydantic args schema, **closed over `user_id`** so the LLM can never choose a user. All are read-only:
    - `get_my_progress()`: stages, baseline/latest pct, assisted vs independent counts
    - `get_simulation_result(simulation_id: str)`: inputs with origin, decisions, outputs. Another user's id raises `ToolError("not_found")`.
    - `what_if(scenario_id: str, decisions: dict)`: runs `ENGINES[scenario.engine]` on the scenario params plus the new decisions, **saves nothing**, and returns the outputs. This answers "what if I spend 200 DT a month?" with real numbers.
    - `get_lesson(lesson_id: str)` / `search_lessons(concept: str)`
    - `list_my_recommendations()`: with reason codes
    - `explain_rubric(scenario_id: str)`: the criteria only. It never reveals which reasons score positively while that scenario is still open for this user.
    - `suggest_activity(kind: Literal["lesson","scenario","assessment"], target_id: str, why: str)`: validates that the target exists and appends to `suggested_actions`. **The user clicks to start it.** The agent never writes learning records.
    - `request_hint(simulation_id)`: uses Task 7's `request_hint`, which counts toward `hints_used` and returns 403 on transfer sessions. This is the only tool with a side effect, and the side effect only marks the user's own attempt as assisted.
  - `agent/guards.py`:
    - `pre_guard(message, state) -> Literal["ok","refuse_money_action","handoff_copilot","locked_transfer"]`. This is deterministic keyword and regex matching in FR, AR, and Derja in both Arabic script and Arabizi (for example `ab3ath`, `7awel`, `9adech sraft`, `صرفت`, `ابعث`): payment or transfer verbs → refuse; questions about the user's own spending or balance → Copilot handoff; an active transfer simulation → locked.
    - `grounding_ok(text, tool_results) -> bool`: every number in the reply must appear in tool results, with normalization: `12.500`, `12,5`, `12.5 DT` and millimes all count as the same value. The small integers 1–12 are allowed only when they appear in the tool results or the user's message.
  - `agent/prompts.py`: `system_prompt(language, mode) -> str`. Rules:
    - FR or AR only. Short sentences.
    - Never state a number that isn't from a tool. Call `what_if` to compute anything.
    - Say "données insuffisantes" instead of guessing.
    - Label fictional versus user-entered data.
    - Encourage the user to try first. In `hint` mode, ask a Socratic question and never give the answer.
    - No judgement of the user. No credit pushing. Never claim simulated success proves real-world success.
  - `agent/templates.py`: the deterministic FR/AR replies for fallback, refusal, handoff and locked.
  - `agent/graph.py`: `build_graph(llm: BaseChatModel, tools) -> CompiledGraph`, with nodes `pre_guard → agent → (tools ↺ agent, at most AUTONOMY_LLM_MAX_TOOL_ROUNDS) → grounding_guard → finalize`.
    - On a grounding failure, add a correction message and run `agent` once more.
    - On a second failure, or `LLMUnavailable`, timeout, 429 or any exception → `template_fallback`.
    - Uses `MemorySaver` as the checkpointer.
  - `agent/service.py`:
    - `get_chat_model() -> BaseChatModel | None` returns `ChatGroq(model=AUTONOMY_LLM_MODEL, temperature=0.2, max_tokens=600, timeout=AUTONOMY_LLM_TIMEOUT_S, max_retries=1)` if `GROQ_API_KEY` is set, else `None`.
    - `run_mentor(session, user_id, req: MentorRequest) -> MentorReply{text, outcome, used_llm, tools_called: list[str], suggested_actions, sources, data_labels: list[str]}`
    - Without the `aut.ai_mentor.external_llm` consent, or with no model → template mode (`used_llm=False`).
    - When linked to an open simulation, it sets `attempt.assisted=True`.
    - It logs a `MentorInteraction` row with mode, tool names and outcome only.
  - `agent/evals.py`: `python -m autonomy.agent.evals --live` runs 20 scripted FR/AR prompts against Groq and prints pass/fail for grounding, refusal, handoff, language and Socratic hints. It's a manual quality gate, not CI.
- Endpoints:
  - `POST /mentor/chat {message, mode, simulation_id?, lesson_id?, conversation_id?}` → `MentorReply`. A transfer simulation → 403 `independent_challenge`.
  - `GET /mentor/status` → `{llm_configured: bool, model: str|None, consent: bool}`, so the UI can show "Mentor IA (Groq)" or "Mentor (mode hors-ligne)".

- [ ] **Step 0: Dependency spike (go or no-go)**. In a fresh venv (`python -m venv .venv-autonomy`), run `pip install langgraph langchain-core langchain-groq`, then `python -c "import langgraph, langchain_groq"`. Check that the configured model is listed as tool-capable on Groq's models page. If either fails on 3.14, switch to the `groq` SDK fallback (Architecture section) and keep every interface below. Record the pinned versions in `requirements.txt`.
- [ ] **Step 1: Write the failing tests** with a fake model, `GenericFakeChatModel` or a small `BaseChatModel` stub that returns scripted `AIMessage`s, some with `tool_calls`:
  - `test_tools_are_user_scoped`: the tool list has no `user_id` parameter anywhere in its args schemas, and `get_simulation_result(<amine's id>)` called as baya → `ToolError("not_found")`.
  - `test_what_if_matches_engine_and_saves_nothing`: `what_if("harvest_income", {"monthly_spend": 200000})` == `ENGINES["income_smoothing"].run(...)`, and the attempt and evidence counts are unchanged.
  - `test_graph_tool_loop_then_answer`: the fake model calls `get_simulation_result`, then answers "L'argent manque au mois 7 avec 260.000 DT par mois." → `outcome == "answer"`, `used_llm is True`, `tools_called == ["get_simulation_result"]`.
  - `test_grounding_retry_then_fallback`: the fake model says "mois 9" twice → `outcome == "fallback"`, and the text is the template containing "7".
  - `test_grounding_retry_succeeds`: the first answer has "mois 9", the second has "mois 7" → `outcome == "answer"`.
  - `test_tool_round_limit`: the fake model calls tools forever → it stops after 4 rounds with `outcome == "fallback"`.
  - `test_llm_exception_falls_back`: the model raises `TimeoutError`, then a 429-style error → template, HTTP 200.
  - `test_no_consent_uses_templates`: `used_llm is False` even with a model configured.
  - `test_money_action_refused_without_llm_call`: "envoie 50 DT à Sami" or "حول 50 دينار" → `outcome == "refused"`, and the fake model is never invoked.
  - `test_spending_question_handoff`: "combien j'ai dépensé ce mois ?" → `outcome == "handoff"`, with text pointing to the Copilot.
  - `test_transfer_simulation_locked`: 403 `independent_challenge`.
  - `test_hint_mode_counts_hint`: `request_hint` through the agent → `hints_used == 1` and `assisted is True`.
  - `test_suggest_activity_validates_target`: an unknown `target_id` is rejected, and a valid one appears in `suggested_actions`.
  - `test_interaction_log_has_no_text`.
  - `test_agent_live.py::test_live_groq_smoke` (`@pytest.mark.skipif(not os.getenv("GROQ_API_KEY"))`): one real FR and one AR explain call, each with `outcome in {"answer","fallback"}`, and `grounding_ok` on the answer.
- [ ] **Step 2:** Run `python -m pytest tests/product/autonomy -k agent -q` → FAIL.
- [ ] **Step 3:** Implement `state`, `tools`, `guards`, `prompts`, `templates`, `graph`, `service` and the endpoints.
- [ ] **Step 4:** Run → PASS, with the live test skipped.
- [ ] **Step 5: Live check (user's key)**. The user adds `GROQ_API_KEY` to their own `prototype/.env`. Run `python -m pytest tests/product/autonomy/test_agent_live.py -q`, then `python -m autonomy.agent.evals --live`. Target: ≥ 18/20, with refusal and handoff at 100%. Tune only the prompts and guards, never the scoring.
- [ ] **Step 6: Commit** `feat(autonomy): LangGraph mentor agent on Groq with grounded tools and guards`

### Task 11b: Tunisian Derja renderer (experimental, pluggable)

**Files:**
- Create: `autonomy/agent/derja/{__init__,base,groq_renderer,ollama_renderer,hf_renderer,glossary,evals}.py`, `autonomy/agent/derja/glossary.json`; modify `agent/graph.py` (add a `derja_render` node after `grounding_guard` when `language == "tn"`), `agent/templates.py` (Derja versions of the refusal, handoff, locked and fallback texts, reviewed by a Tunisian teammate)
- Test: `tests/product/autonomy/test_derja.py`, `test_derja_live.py` (skipped without keys or a running Ollama)

**Interfaces:**
- Consumes: the grounded `fr` or `ar` answer from Task 11 (`MentorReply.text`) and `tool_results`.
- Produces:
  - `class DerjaRenderer(Protocol): name: str; def render(self, text: str, *, glossary: dict[str, str]) -> str`, which raises `DerjaUnavailable`
  - `get_derja_renderer() -> DerjaRenderer | None`, selected by `AUTONOMY_DERJA_RENDERER`:
    - `groq` (default): `ChatGroq` with a rewrite-only prompt: "Rewrite in Tunisian Derja, Arabic script. Keep every number, amount and 'DT' exactly. Add no facts. Use the glossary."
    - `ollama`: POST `{OLLAMA_BASE_URL}/api/chat` with `AUTONOMY_DERJA_OLLAMA_MODEL`, for example a TunCHAT GGUF the user pulls. Uses `httpx`, already a dev dependency; promote it to runtime.
    - `hf`: an HF Inference endpoint for `AUTONOMY_DERJA_HF_MODEL` with `HF_TOKEN`, via `huggingface_hub.InferenceClient`. This is a new dependency, added only if this backend is chosen after the eval.
  - `render_derja(answer: str, tool_results: list[dict]) -> tuple[str, Literal["derja","fallback_ar"]]`. It renders, then reruns `grounding_ok` and also checks that the **set of numbers is identical** to the source answer's. On any failure or `DerjaUnavailable`, it returns the Arabic answer with a note "ما نجمتش نجاوب بالتونسي توا" and `fallback_ar`.
  - `glossary.json`: fixed Derja terms for finance concepts, for example `budget → الميزانية`, `épargne → التوفير`, `crédit → الكريدي`, `arnaque → تحيل`, `intérêt → الفايدة`. It is passed to every renderer, so terms stay consistent.
  - `MentorReply` gains `language_rendered: Literal["fr","ar","tn"]` and `experimental: bool`.
  - `python -m autonomy.agent.derja.evals --renderer groq|ollama|hf` renders 15 fixed grounded answers and reports number preservation (must be 100%) and an output file for **human rating by a Tunisian teammate**. The renderer is chosen from those ratings.
- Input side: the agent model reads Derja and Arabizi directly. Task 11's `pre_guard` covers Derja keywords. No input translation step.
- License step: before enabling `ollama` or `hf`, read the model card license for TunCHAT or Labess (Labess is derived from Jais) and note it in `autonomy/README.md`. Don't redistribute weights in the repo.

- [ ] **Step 1: Write the failing tests** with fake renderers:
  - `test_tn_routes_through_renderer`: the fake renderer returns Derja text with the same numbers → `language_rendered == "tn"`, `experimental is True`.
  - `test_renderer_changing_number_falls_back`: the source has "7" and "260.000 DT"; the render has "8" → the Arabic answer is returned with `fallback_ar`.
  - `test_renderer_dropping_number_falls_back`.
  - `test_renderer_unavailable_falls_back`.
  - `test_refusal_and_handoff_have_derja_templates`: no renderer is called, and the fixed Derja text is returned.
  - `test_glossary_passed_to_renderer`.
  - `test_fr_and_ar_skip_renderer`.
  - `test_derja_live.py`: with `GROQ_API_KEY`, the `groq` renderer on 2 answers → numbers preserved. With a running Ollama and the model env set, the same check runs for `ollama`.
- [ ] **Step 2:** Run `python -m pytest tests/product/autonomy -k derja -q` → FAIL.
- [ ] **Step 3:** Implement `base`, `glossary`, `groq_renderer` and `ollama_renderer`, plus the graph node. Implement `hf_renderer` only if the user provides `HF_TOKEN` and picks it.
- [ ] **Step 4:** Run → PASS.
- [ ] **Step 5: Derja eval (needs a human)**: run the evals for `groq`, and for `ollama` if the user installs it. A Tunisian teammate rates naturalness from 1 to 5. Pick the default renderer and record the result in the README.
- [ ] **Step 6: Commit** `feat(autonomy): experimental Tunisian Derja rendering for the mentor`

### Task 12: Data deletion, isolation suite, docs and merge guide

**Files:**
- Modify: `router.py` (`DELETE /me/data`), `autonomy/README.md` (feature card per CLAUDE.md §11.3: barrier, dimension, layer, data, API, security, failure, tests, status labels, limitations), `prototype/docs/api-contracts.md` (append a "Dimensions 5-6: AUTONOMY" section: endpoint table with functional/simulated status, error codes, and contracts C1–C7 marked PROPOSED)
- Create: `prototype/docs/merge-dimensions-5-6.md` (new files, shared files touched, gateway wiring, env vars, post-merge checklist, mirroring `merge-dimension-4.md`)
- Test: `tests/product/autonomy/test_isolation.py`, `test_delete_data.py`

**Interfaces:**
- `delete_learning_data(session, user_id) -> dict[str, int]` deletes every `aut_*` row for the user (consents included) and returns per-table counts. The endpoint returns 200 with the counts.

- [ ] **Step 1: Write the failing tests**:
  - `test_isolation.py`, parametrized over each GET and POST route that takes an id (simulation, attempt, recommendation, mentor simulation_id): baya creates the resource, amine accesses it → 404 with `detail.code == "not_found"`.
  - `test_delete_data_removes_everything`: after the delete, `/progress` shows all stages `none` and amine's data is untouched.
  - `test_body_user_id_ignored`: posting `{"user_id": "amine", ...}` as baya → the resource belongs to baya. Extra fields are forbidden (422) via `model_config = ConfigDict(extra="forbid")`.
- [ ] **Steps 2–4:** red → implement → green. Write the docs.
- [ ] **Step 5: Commit** `feat(autonomy): data deletion, isolation tests, contracts docs, merge guide`

### Task 13: Web demo UI (vanilla, FR/AR, served by dev_app)

**Files:**
- Create: `autonomy/web/{index.html,app.js,styles.css}`; modify `autonomy/dev_app.py` (mount `StaticFiles(directory=web, html=True)` at `/autonomy-demo`, add `/health`, call `init_db()` on startup)
- Test: `tests/product/autonomy/test_web_demo.py`

**Interfaces:**
- Consumes the Task 4–11 endpoints only, using `fetch` with `Authorization: Bearer <dev token>` picked from a persona selector (`demo-baya`). No build step and no framework.
- Three tabs matching the proposal:
  - **Parcours**: recommendations with a "pourquoi" reason and dismiss/snooze buttons, plus 5 capability chips.
  - **Missions**: lesson → scenario form → result table (month-by-month balances) → reasons checklist → hint button with counter → submit. Transfer missions show "Défi en autonomie, mentor désactivé".
  - **Progrès**: per-dimension stage, baseline vs latest pct, assisted vs independent counts, and the disclaimer.
- A mentor drawer is available on every tab. It shows `GET /mentor/status` ("Mentor IA (Groq)" or "mode hors-ligne"), a consent toggle for `aut.ai_mentor.external_llm` with a one-line explanation of what is sent, mode buttons (Expliquer, Enseigner, Défier, Réfléchir, Indice), the names of tools called under each answer ("calculé par le simulateur"), and `suggested_actions` as buttons that start the activity through the normal API. A FR / AR / تونسي (expérimental) selector sets `<html lang dir>` and `PATCH /me {language}`. Derja replies carry the experimental badge, and a "fallback_ar" reply shows "réponse en arabe". Fictional data carries a visible "Fictif" badge, and user-entered values carry "saisi par vous".

- [ ] **Step 1: Write the failing tests**:
  - `test_demo_page_served`: `GET /autonomy-demo/` → 200 and contains `id="app"`.
  - `test_health`: `GET /health` → `{"status": "ok", "module": "autonomy"}`.
- [ ] **Steps 2–4:** red → implement → green.
- [ ] **Step 5: Manual check**: from `prototype/backend/product-services`, set `FINFORALL_ENV=dev` and `AUTONOMY_DEV_TOKENS=demo-baya:baya`, then run `python -m uvicorn autonomy.dev_app:app --port 8005`. Walk the 8-step demo journey in the in-app browser at `http://localhost:8005/autonomy-demo/`: baseline → recommendation → lesson → harvest scenario (month 7) → mentor explain → submit → transfer → Progrès. Switch to AR and confirm RTL.
- [ ] **Step 6: Commit** `feat(autonomy): web demo UI`

---

## Verification (end-to-end)

1. Run `cd prototype && python -m pytest tests/product/autonomy -q`. Everything should pass. Also run the whole `tests/` directory to confirm nothing outside our folder broke (today, nothing else exists on `main`).
2. Run `git diff --stat main...HEAD`. Only `autonomy/`, `tests/product/autonomy/`, `database/migrations/aut_001_autonomy.sql`, `docs/{api-contracts.md, merge-dimensions-5-6.md, autonomy-plan.md}` and `.env.example` should have changed. No other team's paths.
3. With the user's `GROQ_API_KEY` in `prototype/.env`, run `python -m autonomy.agent.evals --live` (target ≥ 18/20). In the demo, ask the mentor "et si je dépense 200 DT par mois ?": it should call `what_if` and answer with engine numbers. Then unset the key and confirm the same flow works in offline mode.
4. Run the manual demo in Task 13, Step 5, with `AUTONOMY_ENABLE_CONTEXT_C4=false` (fallback path), then with a test provider injected (`platform` origin shown).
5. Grep for forbidden patterns: no `float(` on money in `autonomy/`, no logging of `answer`, `message`, prompts or amounts, and no secrets in `.env.example` (in particular, `GROQ_API_KEY=` is empty).
6. Final whole-branch review with `superpowers:requesting-code-review` before proposing a merge.

## Execution notes

- Order: Tasks 1→2→3→4→5→6, then **9 (evidence and progression) before 7 and 8**, because they call `record_evidence`. Then 10→11→11b→12→13.
- Work stays on branch `claude/financial-education-autonomy-3d36f1`, with one commit per task. Nothing is pushed or merged without asking.
- Execution method: **Subagent-driven** is recommended. The 13 tasks share many interfaces, and an independent reviewer per task catches mismatches early (especially in the agent and isolation tasks).
- The Groq key is never handled by Claude. The user adds it to `prototype/.env`, which is git-ignored on the teammate branch; Task 1 must also add a root `.gitignore` containing `.env` if `main` still lacks one.
- Teammate-dependent items (C1 gateway, C2–C5 providers) stay as seams with fallbacks. C7 is now satisfied inside AUTONOMY by `agent/service.get_chat_model()`. Offer it to the Copilot owner as the shared client later. Wiring them in is a later plan, once the owners agree.
