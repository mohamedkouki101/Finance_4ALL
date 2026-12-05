# AUTONOMY complete feature: handoff (2026-12-05)

Plan: `docs/autonomy-complete-plan.md` (13 tasks) · Design: `docs/autonomy-complete-design.md`.
Status: **all 13 tasks done and committed.** Offline suite: **345 passed, 5 skipped** (the 5 are opt-in live
Groq tests). Nothing pushed, no PR opened.

## Where the work is

| | |
|---|---|
| Branch | `claude/financial-education-autonomy-786f26` (worktree `.claude/worktrees/financial-education-autonomy-786f26`) |
| History | Same commits as `claude/financial-education-autonomy-3d36f1` up to `f8928f8` (T1–T9, earlier session), then T10–T13 on top |
| Base | `main` at `6be185e` (the branch does **not** contain `origin/main`'s later dimension-4 merge `5786f53`) |

The earlier session worked in the `3d36f1` worktree and stopped after T9 (usage limit). This session moved the
`786f26` branch onto `f8928f8` (its only previous commit was `origin/main`, still on the remote) and continued
there. The `3d36f1` branch is now behind and can be deleted once you are happy with `786f26`.

| Task | Commit | What you can test |
|---|---|---|
| 1–9 | `0361371` … `f8928f8` | wallet personas, categories + corrections, summaries, debrief, goals, new engines and content, lab, mentor reading results, mentor money tools (earlier session) |
| 10 | `b35086f` | `GET /nudges` (≤ 3, priority explain mistakes > milestone > ready challenge > debrief), `POST /nudges/{key}/dismiss`, `PATCH /me {nudges_enabled}` |
| 11 | `58d2e7e` | `GET /report` (four evidence classes apart), `GET /journey`, `GET/POST /self-reports`, recommendations `reco-v2` with `spending_spike`, `no_buffer`, `goal_off_track` |
| 12 | `e92f468` | demo split into ES modules, six tabs + mentor panel, persona Nour; mentor offline money text now names categories |
| 13 | `5822d13` | isolation tests on the new id routes, deletion test on the new tables, contracts / README / merge guide / `.env.example` |

## Run and check it

```powershell
cd prototype/backend/product_services
$env:FINFORALL_ENV="dev"; ..\..\.venv-autonomy\Scripts\python -m uvicorn autonomy.dev_app:app --port 8005
# open http://localhost:8005/autonomy-demo/   personas: Baya, Amine, Nour (dev tokens default when unset)
```
The venv lives only in the `3d36f1` worktree (`prototype/.venv-autonomy`, git-ignored). Either reuse it by
absolute path or create one in this worktree from `backend/product_services/autonomy/requirements.txt`.
The local `.claude/launch.json` in this worktree (untracked) runs the demo on port **8006** with that venv and
a separate SQLite file `prototype/autonomy_demo_complete.db`.

Tests: `prototype/.venv-autonomy/Scripts/python -m pytest tests/product/autonomy -q -p no:warnings`

### Verified in the browser this session (port 8006)
- Lab: monthly budget live preview; compare of two options with the best highlighted; surprise event
  ("unexpected expense") moves the shortfall to month 4; submit with an explanation; "Explain my mistakes"
  answered by the offline template with simulator numbers; the explain-mistakes nudge appears and dismisses.
- My money: consent card → month summary (actual badges, change vs previous), category correction (source
  "vous", totals update), debrief for yesterday.
- Goals: create, set aside 240 of 900 → 26 %, milestone 25 % nudge, projection 11 months at 60 DT, estimate
  suggestion; "Explore in the lab" with the goals consent uses the goal's numbers.
- Profile: four evidence classes, wallet-aware `no_buffer` recommendation, weekly check-in saved.
- Arabic (RTL) and Derja chrome; Nour shows "insufficient data" everywhere, no zeros; independent challenge has
  no preview, no compare, no hints and the mentor is disabled; 375 px width has no horizontal page scroll; no
  console errors.

### Live Groq mentor (verified after the first handoff, same day)
The first walkthrough ran without keys, so every mentor answer was a template. With the 7 keys from the
`3d36f1` worktree's `prototype/.env` (copied here, git-ignored) and the AI consent ticked, the mentor answered
for real (`used_llm: true`): a French lesson question, "explain my mistakes" and "comment on my explanation"
on a failed lab exercise (tool `get_attempt_feedback`), "how much did I spend" with wallet consent (tool
`get_my_spending_summary`), and an Arabic teaching question. Payment requests are still refused without the AI.

Bugs found live and fixed (commit after `d547bef`):
- The model wrote **"1 800 000 DT"** (its own sum of 3 × 600.000 DT) and "260 000 DT" for 260.000 DT. Grounding
  read space-grouped thousands as separate small numbers; it now reads them as one number, the prompt says how
  amounts are written, and budget scenarios no longer pass `income` as raw millimes.
- "Comment on my explanation" ignored the learner's words; reflect mode now comments on them first.
- The money answer suggested cutting family support; the prompt now forbids telling the learner to cut a
  specific expense.
- A JSON field name (`max_safe_monthly_spend`) reached the learner; snake_case names now trigger a rewrite.
- When every key was resting the reply silently fell back to a template. Replies now carry
  `fallback_reason` / `retry_after_s`, busy fallbacks start with "Le mentor IA est très sollicité…", the UI
  labels them, and `/mentor/status` shows resting / dropped key counts.

**Quota finding (important for the demo).** All 7 keys are valid, but their rate-limit headers show they belong
to about **2 Groq accounts** (keys #0–3 and #6 share counters, #4–5 share another). The limit for
`openai/gpt-oss-120b` is 8,000 tokens per minute per account, and one mentor turn with tools uses about
6–8k (≈ 2.1k of prompt + tool schemas per model call, 2–3 calls). So only about **one or two AI turns per
minute** succeed; the rotation then rests keys for Groq's `retry-after` and answers with the labelled template.
Rotation works as designed (no key was dropped), but extra keys from the same account add no quota.

### Not verified
- `AUTONOMY_LIVE=1` tests and `python -m autonomy.agent.evals --live` were **not** rerun: at about one turn per
  minute the 20-question eval would mostly measure the rate limit. Run them after reducing tokens per turn or
  with keys from more accounts.
- Derja live: the one attempt hit the rate limit after the tool call and fell back to Arabic (labelled).
- PostgreSQL: `aut_002_autonomy_complete.sql` was only checked against the models by `test_models`; it was not
  run on a real PostgreSQL.

## Decisions taken in this session (low-risk, stated as assumptions)
- Recommendation provenance bumped to `reco-v2` because the rules changed.
- `debrief_ready` needs at least one observation other than `no_activity` (a "nothing happened" day is not
  worth a nudge).
- `goal_off_track` judges the pace as saved / months since the goal was created (at least 1); no entry yet →
  not judged. It follows the plan and needs the spending consent like the other wallet-aware rules, although
  goal data is self-reported; revisit if the product owner prefers the goals consent.
- Self-reports accept an `Idempotency-Key` but do not store it: the per-ISO-week upsert is already idempotent.
  The body field is `week_of` (any day of the week), not `week_start`.
- The demo entry module is `js/main.js` (the plan listed eight modules; a ninth entry module avoids import
  cycles). `dev_app` registers `.js` as `text/javascript` because some Windows registries serve it as text/plain,
  which browsers refuse for modules.
- `tok-nour:nour` added to the test fixtures' dev tokens.

## Known limitations
- Switching language or re-opening a tab while a simulation is open starts a new open attempt (the view is
  re-rendered from the scenario id). Harmless for evidence, but the form state is lost.
- Wallet histories are regenerated on each request relative to today, so demo numbers shift day to day.
- `GET /report` refreshes recommendations as a side effect (same behaviour as `GET /recommendations`).
- The `0 months of data` line in the report's platform evidence is a count, shown only with consent.
- Everything listed in the module README "Known limitations" still applies (mentor memory per process, Derja
  not reviewed by a native speaker, number grounding checks values not relationships).

## Next steps
0. Cut tokens per mentor turn (send only the tools relevant to the context, smaller `max_tokens`, shorter tool
   results) and/or use keys from more Groq accounts; then rerun the live tests and evals.
1. Review the branch (the plan's final whole-branch review was not run as a separate reviewer this session;
   a self-review of T10–T13 against the plan's review-focus list found no regressions).
2. Run the live mentor tests and evals with Groq keys.
3. Decide with the product owner who owns services 2, 6 and 7 at merge (see `docs/merge-dimensions-5-6.md`).
4. Merge `main` (including dimension 4) into this branch or open the PR, then follow the merge guide.
