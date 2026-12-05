# AUTONOMY "Season in the Lab": handoff (2026-12-05)

Brief and approved design: `docs/autonomy-season-brief.md` · Plan: `docs/autonomy-season-plan.md` (12 tasks).
Status: **all 12 tasks done and committed** on `claude/financial-education-autonomy-786f26`
(worktree `.claude/worktrees/financial-education-autonomy-786f26`). Nothing pushed, no PR, `main` /
dimension 4 not merged (still a separate step).

## Commits

| Task | Commit | What |
|---|---|---|
| – | `fee19fa`, `b35d023` | brief, plan |
| 1 | `9667764` | `season` engine (`season-v1`), registered (`engines-v3`), Lab metric `lowest_balance` |
| 2 | `b708c4e` | content models (Season, months, options, checkpoints, mistakes), load-time validation, Baya season |
| 3 | `daf5601` | five vision dimensions, `aut_003_season.sql`, `prediction` evidence layer, `progression-v2` |
| 4 | `793bcf8` | season runs API (start, play in order, hint, completion evidence per dimension) |
| 5 | `1177651` | predict-then-run: season checkpoints + scenario predictions on submit |
| 6 | `0c6c81b` | Lab season replay (two timelines, nothing saved) |
| 7 | `af41e72` | mistake tags (options, engine flags, scenario reasons) + `reco-v3` |
| 8 | `7bd6845` | mentor tools `get_season_run`, `get_my_mistake_patterns`, `what_if` on seasons; prompt rules |
| 9 | `e39b288` | growth story, confidence self-check, season block in the journey |
| 10 | `718c526` | 9 golden rules, rewritten scenarios (credit 5 → 2, 3 new), Amine + Mabrouka seasons, weekly tasks reworded |
| 11 | `f920668` | demo UI: season mode, checkpoint question, debrief, replay, golden-rule cards, "Mon parcours", self-check |
| 12 | `6bb92fa` | contracts, README, isolation + deletion tests, this handoff |

## Behaviour (what you can test)

- **Season** (`GET /seasons`, `POST /seasons/{id}/runs`, `GET /season-runs/{id}`, `POST …/months/{m}`,
  `…/hint`): 12 month cards, income, costs, carried balance and reserve, one event with 2–4 options, a
  set-aside amount. The engine recomputes from month 1 on every call. A shortfall becomes an informal family
  debt (no interest), repaid only from income months. Months are played in order, a played month is final,
  `Idempotency-Key` per month, completed runs are read-only, content version changes give `season_updated`.
- **Evidence at month 12**: one row per dimension with its own pass rule (planning, risk_awareness,
  decision_making, knowledge only with ≥ 2 predictions, confidence_independence); `application`, or
  `transfer` for Mabrouka's independent season; `hints_used = ceil(hints / 4)`.
- **Predictions**: 3–4 checkpoint months per season ("Will essentials be covered?", "Will the reserve be
  used?"), asked after choosing and before the reveal; the answer locks the decision. Scenarios carry a
  prediction answered with the submit. Skip records nothing. Correct predictions open DISCOVER.
- **Replay** (`POST /lab/season-replay`): keeps months 1..N-1, changes N onward, returns both timelines.
- **Mistake patterns → rules** (`reco-v3`): a tag seen in ≥ 2 distinct Lab attempts among the last 10
  recommends its golden rule then its replay scenario; `detail` names the months ("septembre et février").
  Helping family is never tagged unless essentials were left uncovered within 3 months.
- **Mentor**: `season_run_id` on `/mentor/chat` marks the open month assisted (403 on Mabrouka); new tools;
  prompt starts from patterns and never calls a choice bad.
- **Growth story** (`GET /report` → `growth_story`): then vs now per season played twice, stage timeline,
  patterns no longer seen, confidence self-checks apart, weekly tasks apart, wallet only with consent.
- **Self-check** (`GET/POST /self-checks`): 3 statements, 1–5, due at the first season then every 14 days.
  Labelled self-reported, not a validated scale; never evidence, never a stage.
- **Content**: 9 golden rules (story → rule → Try it → 1–2 checks), 14 scenarios (2 credit), 3 seasons,
  8 mistake tags. All FR + AR.

## Tests

- Baseline before the work: **362 passed, 5 skipped** (the brief said 345; a later commit had added tests).
- After each task the full suite ran green (ledger in `.superpowers/sdd/autonomy-season-plan/progress.md`,
  git-ignored): 382 → 399 → 407 → 433 → 451 → 458 → 469 → 480 → 494 → 507 → 510 → 519.
- Final after the task plan (commit `6bb92fa`): **519 passed, 5 skipped**; after the review fixes (commit `cf02afd`): **527 passed, 5 skipped** (the 5 are the opt-in live Groq tests, `AUTONOMY_LIVE=1`).
- New test files: `test_season_engine.py`, `test_season_content.py`, `test_dimensions_v2.py`,
  `test_season_api.py`, `test_predictions.py`, `test_season_lab.py`, `test_mistakes_reco.py`,
  `test_agent_season.py`, `test_growth_story.py`, `test_content_v2.py`; season cases added to
  `test_isolation.py`, `test_delete_data.py`, `test_web_demo.py`, `test_lab.py`.

Run (from `prototype/`):
`C:/Users/sahra/OneDrive/Bureau/FIN4ALL/Finance_4ALL/.claude/worktrees/financial-education-autonomy-3d36f1/prototype/.venv-autonomy/Scripts/python -m pytest tests/product/autonomy -q -p no:warnings`

## Checked in the browser (built-in browser, `http://localhost:8006/autonomy-demo/`, fresh demo DB)

- Journey shows "Votre saison" → start Baya; the month card shows income, costs, balance, reserve, the
  event and options; month 1 outcome ("L'essentiel a été payé", 530.000 DT, "Pourquoi c'est important").
- Month 2 (Aïd) checkpoint question appears after choosing, before the reveal; "Oui" → "Bien vu".
- Learning path finished (months 3–12 via the API), then the debrief in the browser: timeline with red
  shortfall months, lowest month, months short, 2 neutral patterns with "Lire la règle d'or".
- "Rejouer depuis le mois 5" with a used phone instead of instalments: two timelines side by side.
- Golden-rule card in Arabic (RTL): story, rule, "جرّب في المختبر", checks.
- Profile in Arabic: growth section, self-check submitted ("does not change your progress"), then a
  second safe Baya run gave then vs now (6 shortfall months → 0) with the season title.
- Mabrouka at 375 px: no hint button, mentor input disabled, no horizontal scroll.
- No console errors. The old demo DB (pre-rename schema) was moved to
  `prototype/autonomy_demo_complete.db.pre-season.bak` (untracked); the new one is created on start.
- Not checked live: the Groq mentor on seasons (no keys used; tested with scripted models).

## Independent review (after task 12)

A fresh reviewer (most capable model) read the whole branch, ran the suite and probed the five review-focus
inputs. No Critical. Five Important, all fixed, each with a test that failed first
(`tests/product/autonomy/test_review_fixes.py`):

1. A completed run re-ran the engine on edited content (500 or a debrief contradicting the months) → the
   debrief is now read from what was stored at completion.
2. `good_month_illusion` fired on months that were short or whose cash all went to repaying family →
   it now needs income, no shortfall and cash left in the month.
3. A mentor question asked while a month's outcome was on screen marked the next, unseen month assisted →
   the client sends `season_month`; the server marks only the open month.
4. Scenario "predict, then run" had no UI → the Lab asks the question after the decision, keeps the preview
   hidden until the learner answers or skips, locks the answer and shows right/wrong in the result.
5. Old Postgres history pointing at removed/renamed content would 500 the report → report and mentor
   results skip unknown content; `aut_003` expires next steps to removed or renamed targets and documents
   the lesson id map.

Deferred minors (not fixed, for you to decide):
- Replay on an in-progress run can show months not played yet (raw API / mentor `what_if` only, not the UI).
- `set_aside` accepts `1E+2`, `1_000`, JSON `true`; rejects the decimal comma `50,5`.
- After a failed play following a checkpoint answer, the UI does not preselect the locked choice; server
  error messages show in English.
- `season_updated` shows a bare error with no "start a new run" button.
- Double click on "start season" creates two runs; double click on "hint" spends two hints.
- Provenance: season evidence still stamps `evidence-v1`; predictions do not store the engine id.
- `month_keys` stores a full run view per month (fine at demo scale).
- "Patterns no longer seen" counts runs of any season.

## Limitations

- **Arabic** (golden rules, scenarios, seasons, UI strings) needs a native speaker's review before the pitch.
- **One correct season prediction** opens DISCOVER on every season dimension (design rule §4.3: a prediction
  counts on the content's dimensions + knowledge). Generous; worth a product decision.
- **Replay highlight** uses the lowest balance, which floors at 0 on shortfall months, so two paths with
  shortfalls can tie; the shortfall cells tell the difference.
- **Report** `evidence.simulated` still counts simulations only, not seasons (seasons are in the growth story).
- **No list of runs**: the demo remembers run ids in `localStorage`; the journey gives the current one.
- `purchase_options` engine stays registered with no content using it.
- The `.claude/launch.json` of this session's original worktree could not be written (worktree hook); the
  demo server was started from the shell with the same settings as the existing `launch.json`.
- Content generators used to produce the JSON lived in the session scratchpad and are not committed; the
  JSON files are the source of truth.

## Next steps

1. Native-speaker review of all Arabic content; Derja stays experimental.
2. Product decision on the prediction → DISCOVER generosity (e.g. require `knowledge` only).
3. Merge `main` (dimension 4) into this branch (separate step, see `docs/merge-dimensions-5-6.md`).
4. Optional: a `GET /season-runs` list endpoint; count seasons in `evidence.simulated`; a shortfall-based
   replay highlight.
5. Live Groq walk-through of the mentor on a season (reflect mode on a debrief).
