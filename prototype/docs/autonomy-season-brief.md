# AUTONOMY "Season in the Lab": handoff + approved design (2026-12-05)

This single file has two parts. **Part 1** is the handoff: current state of the codebase and what to do. **Part 2** is the approved design: what to build. Part 2 is the source of truth.

---

# PART 1: HANDOFF

You are picking up the next piece of work on FINFORALL dimension 6 (Autonomy). The design is **approved** by the
product owner. Your job is to **write the implementation plan, then build it**. No code for this work exists
yet.

## 1. Read these first, in this order

1. `CLAUDE.md` at the repo root (project rules: deterministic maths, read-only AI, FR + AR, labels, no secrets,
   no credit push, idempotency, provenance).
2. **The approved design: Part 2 of this file.** It is the source of truth for what to build. Its §6 lists
   the calls that were approved with it; do not reopen them. (A copy also lives at
   `prototype/docs/superpowers/specs/2026-12-05-autonomy-season-lab-design.md` on branch
   `claude/autonomy-content-vision-0a5ac0`.)
3. The previous handoff for the existing module: `prototype/docs/autonomy-handoff.md` and
   `prototype/backend/product_services/autonomy/README.md`, both on branch
   `claude/financial-education-autonomy-786f26`.

## 2. Why this work exists (one paragraph)

The AUTONOMY system already works, but its content felt generic and did not answer the product vision's three
pillars: **A** learning through experiences, **B** an AI mentor that acts as a learning companion and recommends
lessons from evidence of what the learner struggles with, **C** progress measured as financial autonomy on five
dimensions, not engagement. Today every Lab exercise is a one-shot calculator, lessons are three abstract
bullets, characters are one-line names, 5 of 13 scenarios are credit maths, and confidence/independence is barely
measured. The approved answer: make the **Lab the centre** and add a **Season**, a 12-month story game where
each month's decisions carry forward. The mentor works beside it. Content is rewritten around Tunisian life
moments (Ramadan, Aïd, rentrée, harvest).

## 3. Current state of the codebase

### Branches and worktrees (all local, nothing for this work is pushed)

| Branch | Worktree | What it has |
|---|---|---|
| `main` | repo root | Base at `6be185e`. `origin/main` has since merged dimension 4 (`5786f53`) |
| `claude/financial-education-autonomy-786f26` | `.claude/worktrees/financial-education-autonomy-786f26` | **The full AUTONOMY module. Build here.** Head `67115b6`. Does not contain dimension 4 |
| `claude/financial-education-autonomy-3d36f1` | `.claude/worktrees/financial-education-autonomy-3d36f1` | Older copy of the same work (stops at `f8928f8`). Stale; has the only venv |
| `claude/autonomy-content-vision-0a5ac0` | `.claude/worktrees/autonomy-content-vision-0a5ac0` | Dimension-4 merge + the approved design doc + this handoff. No AUTONOMY code |

**First step:** on `786f26`, save this file as `prototype/docs/autonomy-season-brief.md` and commit it. Merging `main`/dimension 4 is a separate step; do not do
it unless the user asks.

### Health of `786f26`
- Offline test suite: **345 passed, 5 skipped** (the 5 are opt-in live Groq tests, `AUTONOMY_LIVE=1`).
- Run tests (from `prototype/`):
  `C:/Users/sahra/OneDrive/Bureau/FIN4ALL/Finance_4ALL/.claude/worktrees/financial-education-autonomy-3d36f1/prototype/.venv-autonomy/Scripts/python -m pytest tests/product/autonomy -q -p no:warnings`
  (the venv only exists in the `3d36f1` worktree; reuse it by absolute path or create one from
  `backend/product_services/autonomy/requirements.txt`).
- Demo: `.claude/launch.json` (untracked) in the `786f26` worktree runs `autonomy.dev_app:app` on **port 8006**
  with dev tokens `demo-baya:baya, demo-amine:amine, demo-nour:nour` and SQLite
  `prototype/autonomy_demo_complete.db`. Open `http://localhost:8006/autonomy-demo/`.
- `prototype/.env` (git-ignored) holds 7 Groq keys, but they belong to ~2 accounts: about one or two live mentor
  turns per minute, then labelled template fallbacks. Do not rely on the live mentor for tests.

### Module map (`prototype/backend/product_services/autonomy/`) and what this work touches

| File | Today | Change for Season |
|---|---|---|
| `content.py` | Pydantic models `Lesson`, `Item`, `Scenario`, `Reason`, `Event`, `DecisionField`; `Text` requires `fr` and `ar` | Add `Season` model (+ month, event, option, effects, checkpoint), `Lesson.rule/story/try_scenario_id`, `Reason.mistake_tag`, `Scenario.prediction`, mistakes catalogue; load `seasons.json`, `mistakes.json` |
| `content/*.json` | 9 lessons, 13 scenarios, items, 2 assessment forms | Rewrite lessons as 9 Règles d'or, rewrite scenarios, cut credit to 2, add 3 seasons (Baya, Amine, Mabrouka independent), mistakes catalogue |
| `simulation/__init__.py` | `ENGINES`, `ENGINE_PASSED` registry, `ENGINE_VERSION = "engines-v2"` | Register `season` engine |
| `simulation/engines/` | 6 pure engines on integer millimes | New `season.py` (pure, recompute from month 1, Part 2 §4.2) |
| `simulation/service.py` | start / hint / submit simulation, rubric, evidence write in one transaction | Predictions on scenarios; mistake tags on results |
| `lab.py` | preview / compare / events, `METRICS` per engine; independent challenges refused | `season` metric; season replay from month N (not saved) |
| `models.py` | `DIMENSIONS = (awareness, decision_making, planning, risk_management, independent_judgment)` | Rename to `knowledge, decision_making, planning, risk_awareness, confidence_independence`; `aut_season_runs`, predictions, self-checks |
| `evidence.py`, `progression.py` | evidence layers knowledge / application / transfer; `progression-v1` | Layer `prediction`; `progression-v2` (prediction route to DISCOVER) |
| `recommendations.py` | `reco-v2`, incl. `repeated_mistake` (quiz concepts) and wallet `no_buffer` | `reco-v3`: mistake-tag rule (≥ 2 of last 10 Lab attempts) |
| `report.py`, `journey.py` | `report-v1` with 4 evidence classes; `journey-v1` | Growth story (then vs now), confidence self-check, seasons in the journey |
| `agent/prompts.py`, `agent/tools.py` | 5 mentor modes; allowlisted, user-scoped tools incl. `what_if` | `get_season_run`, `get_my_mistake_patterns`, `what_if` on `season`; prompt: start from the pattern, never call a choice bad |
| `router.py` | `APIRouter(prefix="/api/v1/autonomy")` | Season endpoints, Part 2 §4.7 |
| `web/js/lab.js` (+ `core.js`, `journey.js`, `profile.js`, `learn.js`) | ES-module demo, six tabs + mentor panel | Season month card, checkpoint prediction, debrief, two-timeline replay, growth story, golden-rule cards |
| `prototype/database/migrations/` | `aut_001`, `aut_002` | `aut_003`: season runs, predictions, self-checks, dimension rename |
| `prototype/docs/api-contracts.md`, module README, `.env.example` | | Update with new contracts and labels |
| `prototype/tests/product/autonomy/` | 345 tests | New tests per Part 2 §7; update tests hit by the dimension rename and content changes |

## 4. Next steps for you

1. Save this file onto `786f26` and commit (above).
2. **Write the implementation plan** from Part 2 (if you have the superpowers `writing-plans` skill, use it).
   Save it as `prototype/docs/autonomy-season-plan.md` on `786f26`. Small, testable tasks; test-first for engine,
   API and rules.
3. Suggested task order (adjust in the plan):
   1. `season` engine + tests (incl. "every demo season has a no-shortfall path").
   2. Content models + loaders + validation tests (fr/ar, tag catalogue, family options carry no `always` tag).
   3. Dimension rename + `aut_003` + `progression-v2` + prediction evidence.
   4. Season runs API (start, play month in order, checkpoint prediction, hint, complete → per-dimension
      evidence), idempotency and ownership tests.
   5. Lab season replay + metric.
   6. Mistake tags on scenarios and seasons + `reco-v3`.
   7. Mentor tools and prompt.
   8. Report growth story + confidence self-check + journey.
   9. Content rewrite: 9 golden rules, scenarios, 3 seasons (FR + AR).
   10. Demo UI.
   11. Docs, `.env.example`, isolation and deletion tests, full suite.
4. Commit per task. **Do not push or open a PR** unless the user asks.
5. Finish with a handoff like `prototype/docs/autonomy-handoff.md`: files changed, behaviour, tests run (with
   counts), limitations, what was verified in the browser, next steps.

## 5. Rules and pitfalls

- All money is integer **millimes**; display `260.000 DT`. No arithmetic in the LLM; the mentor quotes engine
  numbers only.
- Every content text needs `fr` and `ar` (Derja users see `ar`). Arabic must be reviewed by a native speaker
  before the pitch; note it, don't block on it.
- Seasons are labelled **fictional**; wallet data is labelled **simulated**.
- Never tag support to family, food or health as a mistake (Part 2 §2 anti-goals, §4.2 conditional tags).
- No XP, badges, streaks, leaderboards; engagement counts stay out of the growth story.
- Self-reports and the confidence self-check never change a stage.
- No new infrastructure or dependencies without explaining the need first. Circles/community: do not touch.
- `dev_app` registers `.js` as `text/javascript` on purpose (Windows MIME issue); keep it.
- The wallet histories are regenerated relative to today, so demo numbers shift day to day.
- If the code differs from this handoff or the design, trust the code, report the difference, and ask before
  changing the design.

---

# PART 2: APPROVED DESIGN

## AUTONOMY: Season in the Lab (design)

Date: 2026-12-05 · Dimension 6 (Autonomy) · Status: **approved by the product owner on 2026-12-05**, including the calls listed in §6
Builds on: branch `claude/financial-education-autonomy-786f26` (the AUTONOMY module, 345 offline tests passing).
This doc was written on `claude/autonomy-content-vision-0a5ac0`. **Build on `786f26`** (see Part 1); migration `aut_003` and doc updates go on that branch. Merging `main` (dimension 4) stays a separate
step, as in the existing handoff.

### 1. Intent and why

The AUTONOMY system works (engines, evidence, progression, mentor, consent, report), but its **content** reads
generic and does not answer the agreed vision:

- every Lab exercise is a one-shot calculator: enter a number, get a score, nothing carries forward;
- lessons are three abstract bullets (the "library of articles" the vision rejects);
- characters are one-line names, not stories; 5 of 13 scenarios are loan/purchase-on-credit maths;
- "challenges" are harder quizzes, not practical tasks; confidence and independence are barely measured.

The vision (three pillars) asks for: **A** learning through experiences (micro-lessons, simulations, challenges,
quizzes, scenario games with consequences, real-life cases), **B** a mentor that is a learning companion and
recommends lessons from evidence of what the learner struggles with, **C** progress measured as financial
autonomy along five dimensions, not engagement.

**Decision (product owner, 2026-12-05):** make the **Lab the centre**, with the mentor beside it, and add a
**Season**: a 12-month story game where each month's decisions carry forward, so consequences become visible.

Barrier addressed: *Control and autonomy* (and *Data visibility*: seasonal/irregular income is the default case,
never the exception). Inclusion dimension: **6 Autonomy** (with 5 Education via the mentor).

### 2. Goals, non-goals, anti-goals

Goals
- G1 A Season mode in the Lab: month-by-month play, carried balance and reserve, calendar events, end-of-season
  debrief, replay from any month.
- G2 Every vision format lives in or opens into the Lab (table in §4.1).
- G3 Mentor recommends rules and replays from **observed mistake patterns** in Lab play (contextual learning).
- G4 Progress uses the vision's five dimensions and a before/after **growth story** built from Lab behaviour.
- G5 Rewritten FR + AR content rooted in Tunisian life moments; credit content cut to the minimum.

Non-goals
- No real money, no wallet writes, no personalization of seasons from wallet data (seasons are fictional;
  the existing personal goal scenario stays as it is).
- No XP, levels, badges, streaks or leaderboards. No runtime LLM-generated content.
- No new infrastructure (no Redis/queues). No Mifos Pay / Kotlin screens (the existing web demo is the UI).
- Community feature (Circles etc.) untouched: still an open decision.

Anti-goals (a failure even if it works)
- Shaming language ("you failed", "bad choice"), or consequences framed morally.
- Treating support to family, food or health as a mistake. Giving to family is a legitimate choice; only
  *unplanned outcomes* (essentials left uncovered) can be tagged.
- A season whose "best" path is to refuse all help or always buy on instalments.
- Measuring success by time spent, lessons read or completion counts.
- The mentor stating a number not produced by an engine.

### 3. Constraints (from CLAUDE.md and the existing code)

- All arithmetic in deterministic engines; integer millimes; currency TND shown `DT`.
- Content is versioned JSON with required `fr` and `ar` (`Text` model); Derja shows `ar`; attempts store
  `content_id` + `version`.
- Evidence classes stay apart (learning / simulated / self_reported / platform). Self-reports never change a stage.
- Mentor tools are allowlisted and user-scoped; AI is read-only.
- Idempotent writes with `Idempotency-Key`; every derived record keeps rule/engine version.
- Everything shown is labelled **fictional** (seasons) or **simulated** (wallet).

### 4. The design

#### 4.1 Pillar A: every format in the Lab

| Vision format | In the Lab |
|---|---|
| Micro-lesson (2–3 min) | **Règle d'or** card: 30-second story → one rule → "Try it" opens the rule's Lab scenario → 1–2 check items |
| Interactive simulation | Existing Lab (live preview, compare, events), content rewritten |
| Scenario game | **Season** (§4.2) |
| Quiz | **Predict, then run** (§4.3) on Lab scenarios and at season checkpoints; lesson check items stay |
| Real-life case | Season months and stand-alone scenarios built on real moments (Ramadan, Aïd, rentrée, harvest) |
| Financial challenge | Independent Lab challenge (exists: no mentor, no hints, no preview) + weekly real-life task (§4.6) |

#### 4.2 The Season

**Shape.** A season is a sequence of 12 month cards. Each card shows (all fictional, labelled):
income this month, fixed costs, current balance and reserve, and **one event** with 2–3 options. The learner
picks an option and an amount to put in the reserve, then sees the month's outcome. Months are played in order;
the run is saved after each month and can be resumed.

**Engine `season` (pure, deterministic, `season-v1`).**
`run(params, decisions) -> states` recomputes from month 1 on every call (no hidden state).
- `params`: `opening_balance`, `opening_reserve`, `months[]` each with `income`, `fixed_costs`, `essentials`
  (food and basic needs for the month), `event` (`id`, `text`, `moment: bool` = a known calendar moment such as
  Ramadan, Aïd, rentrée, `options[]`). An option has deterministic `effects`: `cost_now`, `income_change`
  (this month only), `from_reserve` (bool: the option pays its `cost_now` from the reserve on purpose),
  `schedule[]` (future `{month_offset, amount}` costs, e.g. instalments), and optional `mistake_tags[]`, each
  `{tag, when}` with `when` ∈ `always | shortfall_within_3` (the tag applies only if a shortfall happens in this
  month or the next 3).
- `decisions[m]`: `{option_id, set_aside}` for each played month.
- Order within a month m:
  1. `cash = balance + income + income_change`.
  2. Pay `fixed_costs + essentials + scheduled_due + family_repayment_due` and the option's `cost_now` (from the
     reserve first if `from_reserve`, capped at the reserve).
  3. If `cash < 0`: draw the reserve automatically until `cash = 0` or the reserve is empty.
  4. If still `cash < 0`: **shortfall**. `short_by = -cash`, `cash = 0`, and `short_by` becomes an informal
     family debt (no interest). Wording is neutral ("il manquait 40.000 DT").
  5. Move `set_aside` from cash to the reserve, capped at the cash available (`set_aside_applied` is reported).
  6. `balance = cash`.
- Family debt is repaid only in months with `income > 0`, at most the cash left after step 2 without the
  repayment, so repaying never creates a new shortfall by itself. The rest rolls over.
- **`essentials_covered`** for a month = no shortfall that month (fixed costs and essentials were fully paid,
  with or without the reserve).
- Outputs per month: `balance`, `reserve`, `short_by`, `essentials_covered`, `scheduled_due`, `family_debt`,
  `set_aside_applied`, `flags[]`, `tags[]`. Run summary: `lowest_balance`, `shortfall_months`,
  `events_absorbed` (event months with essentials covered), `reserve_end`, `months_unassisted`,
  `mistake_tags` (deduplicated, with month numbers).
- Engine flags (not tied to an option): `good_month_illusion` (an income month where `set_aside_applied == 0`
  and a shortfall follows within 3 months), `empty_reserve_at_event` (shortfall on an event month that started
  with reserve 0), `event_not_planned` (a `moment` event with a shortfall).
- **Family-support options never carry `always` tags.** They may only carry `shortfall_within_3` tags, so giving
  to family is tagged only when essentials were later left uncovered.
- Season-level `passed` (used by the Lab metric and the debrief): no shortfall month **and** reserve at end > 0.
  Registered in `ENGINES`, `ENGINE_PASSED` and the Lab `METRICS` (metric `lowest_balance`, higher is better).
- Content must keep, for every season, at least one decision path with no shortfall (checked by a test).

**Runs and evidence.**
- New table `aut_season_runs` (id, user_id, season_id, season_version, attempt_id, decisions JSON, states
  JSON, status `in_progress|completed`, assisted months, hints used, predictions, created/completed_at).
- Starting a season creates an `Attempt(kind="season")`. Completing month 12 records evidence once per
  dimension, layer `application` (or `transfer` for an independent season), each with **its own pass rule**:

  | Dimension | Passed when |
  |---|---|
  | planning | no shortfall month and reserve at end > 0 |
  | risk_awareness | ≥ 75 % of event months with essentials covered and no scam option chosen |
  | decision_making | at most 1 mistake tag from option choices in the run |
  | knowledge | ≥ 2 of the run's predictions correct (if fewer than 2 answered: no knowledge evidence) |
  | confidence_independence | ≥ 9 of 12 months decided without hints or the mentor |

  `score` = the share behind each rule (0–1). `independent` = no month used hints or the mentor.
  `hints_used` stored on the evidence = `ceil(hints in run / 4)`, so up to 4 hints in a 12-month season still
  counts as "≤ 1 hint" for `progression`'s APPLY rule. A season counts as **one** `content_id` (one distinct
  scenario) for APPLY. Same idempotency as simulation submit.
- **Replay from month N** (Lab only): copies months 1..N-1 into a preview, lets the learner change month N onward,
  shows both timelines side by side. Nothing is saved, no evidence (same rule as today's Lab preview).
- A new full run of the same season later is a new attempt; it feeds the growth story (§4.5).

**End-of-season debrief.** Deterministic summary card: lowest month, shortfall months, events absorbed, reserve
at the end, up to 2 mistake patterns with their rule. Button "Discuss with the mentor" opens reflect mode on this
run; "Replay from month N" jumps to the weakest month.

**Seasons for the demo (content, fictional):**
1. **La saison de Baya** (Kairouan, seasonal farm worker; paid months follow the persona: summer harvest and
   olive season). Events: Ramadan food, Aïd sheep (buy from reserve / share with family / seller's 3 instalments
   with fee / skip this year), rentrée scolaire, a cousin asks for money, phone breaks, a medical bill, a
   "you won 500 DT, send your code" SMS, a dry month with no work.
2. **L'atelier d'Amine** (small producer): inputs to buy before selling, a buyer who pays late, mixing work and
   household money (rule *Deux poches*), a wedding in the family, a tool repair.
3. **La saison de Mabrouka** (olive picker), **independent**: no mentor, no hints, no preview → transfer evidence.

Each month card has 1–2 official hints (except the independent season) and a "why this matters" line shown
after the outcome.

#### 4.3 Predict, then run

A prediction is always about an outcome that is **fully determined at the moment it is asked**, so it can be
scored at once:
- **Scenarios** declare an optional `prediction` (single choice or month number), e.g. "with this plan, does the
  balance go negative? in which month?". It is asked after the learner sets the decision and before the
  preview/result is shown, and checked against the engine output for that decision.
- **Season checkpoints**: 3–4 months per season are marked `checkpoint` with a question about *this month's
  outcome given the option and set-aside just chosen* ("Will the reserve cover Aïd this month?"). It is asked
  after choosing and before the month is revealed, and checked against that month's engine state.

Evidence: one `prediction` record per answer on each of the scenario's dimensions **and** on `knowledge`,
passed if correct. It is written when the answer is checked (abandoned runs keep the predictions already
answered). `progression-v2` lets DISCOVER on a dimension be reached by passed `knowledge` **or** `prediction`
evidence on that dimension. Predictions are optional for the learner (can skip; skipping records nothing).

#### 4.4 Pillar B: mentor as learning companion

- Lives in the Lab panel with its five existing modes (explain, teach, challenge, reflect, hint), now also on
  season runs: tool `get_season_run(run_id)` (user-scoped) and `what_if` extended to the `season` engine
  (decisions for the remaining months). Using the mentor on an open month marks that month assisted.
- **Mistake catalogue** `content/mistakes.json`: `id`, `text` (fr/ar, neutral wording), `rule_lesson_id`,
  `replay_scenario_id`. Initial tags: `monthly_vs_total`, `good_month_illusion`, `empty_reserve_at_event`,
  `unplanned_big_purchase`, `shared_code`, `mixed_pockets`, `event_not_planned` (a known calendar moment hit with
  a shortfall). (`empty_reserve_at_event` is named so it does not clash with the wallet-based `no_buffer` reason
  in `recommendations.py`; the two stay separate because one is Lab play and the other is wallet data.)
- Tags come from option `mistake_tags`, engine flags, and negative-weight `reasons` in scenarios (new optional
  `mistake_tag` on `Reason`). They are stored on the attempt result.
- **Contextual learning rule** (extends `repeated_mistake` in `reco-v3`): a tag seen in ≥ 2 distinct attempts
  among the last 10 Lab attempts (a *Lab attempt* = a submitted simulation or a **completed** season run; one
  run is one attempt however many months carry the tag; in-progress runs and previews/replays do not count) →
  recommend the tag's golden rule, then its replay scenario. The "why" text
  names what was observed ("à Aïd et à la rentrée, la réserve était vide"), never a trait of the person.
- New mentor tool `get_my_mistake_patterns()` returns tags with counts and months; the prompt tells the mentor to
  start from the pattern, suggest the rule via `suggest_activity`, and never call a choice "bad".

#### 4.5 Pillar C: five dimensions and the growth story

**Dimensions renamed** to the vision's five (ids; labels fr/ar in content):

| Old id | New id | Measured from |
|---|---|---|
| awareness | knowledge | lesson checks, assessments, **prediction accuracy** |
| decision_making | decision_making | reasons quality, option choices in seasons |
| planning | planning | season held without shortfall, reserve kept, budget plans |
| risk_management | risk_awareness | events absorbed, reserve before known moments, scam choices |
| independent_judgment | confidence_independence | share of months/scenarios done without hints or mentor, independent challenges; **confidence self-check shown beside it, never mixed in** |

Migration `aut_003` rewrites stored dimension strings; content JSON uses new ids; `progression-v2` keeps the
stage rules (plus the prediction route to DISCOVER).

**Confidence self-check** (self-reported class): 3 statements on a 5-point scale, asked at the first season and
then at most every 14 days, e.g. "Je sais comment prévoir une dépense importante", "Je peux prendre une décision
d'argent nouvelle sans aide". Wording is ours, inspired by the CFPB financial skill items; labelled
*self-reported, not a validated scale*.

**Growth story** (report section + "Mon parcours" view):
- *Then vs now* for each season played twice or more: first vs latest run on lowest balance, shortfall months,
  events absorbed, months decided without help, prediction accuracy.
- Timeline of stage changes and mistake patterns that stopped appearing ("réserve vide aux grands moments: plus
  vu depuis 2 saisons").
- Confidence self-check trend, separate. Weekly real-life tasks, separate. Wallet signals only with consent.
- Engagement counters stay out of the growth story.

#### 4.6 Golden rules and real-life tasks (content)

Lessons are rewritten as **Règles d'or** (new fields on `Lesson`: `rule` (one line), `story` (≈ 30 s),
`try_scenario_id` replaces `exercise_scenario_id`; `body` shrinks to ≤ 2 lines). Initial set:

1. Paie-toi un salaire (season income ÷ months it must cover)
2. D'abord une petite réserve
3. Prévois les grands moments (Ramadan, Aïd, rentrée): un peu chaque mois avant
4. Deux poches: l'argent du travail et l'argent de la maison
5. Le total, pas la mensualité
6. Attends 48 heures avant un gros achat
7. Aider sans se mettre en danger: décide d'avance ce que tu peux donner (the learner decides the amount)
8. Personne de sérieux ne demande ton code
9. Vérifie avant d'agir (doublons, canal officiel)

Weekly real-life tasks reuse the existing self-report keys, reworded as tasks tied to rules
(`tracked_spending` → "note tes dépenses en espèces pendant 3 jours", `set_aside` → "mets de côté un petit montant
après chaque rentrée", `checked_offer` → "demande le prix total avant d'accepter", `kept_budget` → "nomme tes 3
charges fixes"). No new keys.

**Scenario clean-up:** loan/credit scenarios go from 5 to 2 (`two_loan_offers` reframed as "understand the
total cost", `price_vs_total_cost_transfer`); `purchase_phone` and `phone_seller_offer_transfer` are folded into
season events. Scam, budget, income-smoothing and goal scenarios are rewritten with real stories and predictions.

#### 4.7 API (additions; contracts go in `docs/api-contracts.md`)

```
GET  /api/v1/autonomy/seasons                         list (title, persona, length, independent)
POST /api/v1/autonomy/seasons/{id}/runs               start a run          (Idempotency-Key)
GET  /api/v1/autonomy/season-runs/{run_id}            state, current month, past outcomes
POST /api/v1/autonomy/season-runs/{run_id}/months/{m} play month m        (Idempotency-Key)
POST /api/v1/autonomy/season-runs/{run_id}/predictions answer a checkpoint (before the month is played)
POST /api/v1/autonomy/season-runs/{run_id}/hint       official hint for the current month
POST /api/v1/autonomy/lab/season-replay               replay from month N (preview, not saved)
POST /api/v1/autonomy/self-checks                     confidence self-check
GET  /api/v1/autonomy/report                          + growth_story section
```
All functional (simulated content). Ownership checks on every run id; months must be played in order (409
otherwise); a completed run is read-only.

#### 4.8 Failure handling, privacy

- Mentor unavailable → the season plays fully without it (hints and debrief are deterministic).
- Content validation at load: every month has an event with ≥ 2 options, every tag exists in the catalogue,
  every text has fr and ar; a bad file fails tests, not the demo.
- Deleting learner data includes season runs, predictions and self-checks.
- No personal data in seasons; mistake patterns are learning data, never a credit or worth signal.

### 5. Approaches considered

| Approach | Trade-off | Verdict |
|---|---|---|
| **Season in the Lab** (new chained engine + predictions + mistake tags + content rewrite) | More work; the only option that shows consequences over time and gives a real before/after | **Chosen** by the product owner |
| Lab upgrades only (predictions, tags, golden rules, rewrite, still one-shot) | Faster; exercises stay isolated, no "experience the consequences" | Rejected |
| Content-only rewrite | Cheapest; leaves the vision's scenario games and growth story unanswered | Rejected in the first round |

### 6. Decided vs left to the builder

Decided here (product owner): Season in the Lab as the centrepiece; mentor stays beside the Lab; five dimensions
from the vision; growth story over engagement metrics.

Calls made in this doc (approved together with the doc unless corrected): the `season` engine order of
operations and shortfall consequence (informal family debt, no interest, repaid only from income months);
`essentials_covered` = no shortfall; conditional tags and the rule that family-support options never carry
`always` tags; per-dimension pass rules for a season and the hint scaling; predictions only on outcomes known
when asked, recorded on the scenario's dimensions and on `knowledge`; three demo seasons and their personas;
dimension id rename with migration (the demo SQLite file can simply be recreated); confidence self-check wording
and 14-day cadence; mistake catalogue, the "Lab attempt" definition and the ≥ 2-in-last-10 rule; credit
scenarios cut to 2; weekly tasks reuse existing keys; build on `786f26`.

Left to the builder: exact event amounts and month layouts (must keep a path with no shortfall and a path that
learns from one); UI layout of the month card and the two-timeline replay; how `what_if` receives partial season
decisions; test split; AR translations (to be reviewed by a native speaker before the pitch).

### 7. Tests (minimum)

- Engine: carried balance and reserve, reserve drawn before shortfall, scheduled instalments land on the right
  months, flags fire and do not fire, deterministic replay, every demo season has a no-shortfall path.
- API: months in order, idempotent month play, ownership (other user's run → 404), independent season refuses
  hints/mentor, completed run read-only, evidence recorded once.
- Predictions: answer locked before outcome, correct/incorrect evidence, skip records nothing.
- Mistakes: tag catalogue integrity; reco fires at 2 distinct attempts, not at 1; family-support options carry no
  tag unless essentials were uncovered.
- Report: then-vs-now from two runs; self-check never changes a stage; engagement absent from growth story.
- Content: fr+ar everywhere, ≤ 2 credit scenarios, every lesson has a `rule`, `story`, `try_scenario_id`.
