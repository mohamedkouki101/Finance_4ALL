# AUTONOMY: Financial education + Impact & autonomy (dimensions 5-6)

Helps a user become **able to make money decisions on their own**: LEARN → PRACTISE → UNDERSTAND → IMPROVE →
BECOME AUTONOMOUS. Short lessons, a lab with live deterministic consequences, independent challenges,
evidence-based progress, the user's own (simulated) spending, savings goals, a report and an adaptive journey,
and a grounded AI mentor in French, Arabic and Tunisian Derja (experimental). Synthetic, local, no real money.

## Feature card (CLAUDE.md §11.3)

| | |
|---|---|
| **Barrier** | Control and autonomy; trust (people must see *why* a result happens, not be told what to do) |
| **Dimension** | 5 Education + 6 Autonomy |
| **Owning layer** | Backend module `product-services/autonomy` (FastAPI router), web demo at `/autonomy-demo` |
| **Data** | Own `aut_*` tables only: learning records, consents, evidence, stage history, recommendations, mentor audit (no message text), savings goals and self-reported entries, category corrections, weekly self-reports, nudge dismissals. **Never transactions or balances**: wallet data is read on each request from `wallet/` (synthetic personas, labelled `simulated`) and only with the spending consent |
| **API** | `/api/v1/autonomy/*`; see `docs/api-contracts.md` → "Dimensions 5-6: AUTONOMY" |
| **Security** | user id only from auth (`request.state.user_id`, dev tokens in dev); other users' ids → 404; request bodies forbid extra fields (a body can never carry `user_id`); idempotency keys on submits; `DELETE /me/data` erases everything incl. mentor memory; keys never logged or returned |
| **AI** | Read-only. Tools are user-scoped and allowlisted; numbers come only from tools (deterministic engines, insights, goals); money actions refused; own-money questions need the spending consent and get aggregates only (no counterparty, no transaction id); templates when the LLM is off |
| **Failure handling** | Groq down / 429 / bad answer → next key or deterministic template, HTTP 200. Upstream contracts missing → `ContextUnavailable(reason)` → manual input. Derja render fails → Arabic answer + note |
| **Tests** | `tests/product/autonomy` (offline; 345 passed, 5 live skipped at the last run). Live Groq: `AUTONOMY_LIVE=1` (5 tests) + evals |

## Service catalog and status labels

| # | Service | Where | Label |
|---|---|---|---|
| 1 | Golden-rule cards (9 Règles d'or: story → rule → Try it → check, FR/AR) and baseline / reassessment | `learning.py`, `assessment.py`, `content/` | **implemented** |
| 2 | Daily debrief (facts, missing data, one learning link, non-judgmental suggestion) | `spending/debrief.py`, `GET /money/debrief` | **implemented** on **simulated** wallet data |
| 3 | Lab: live preview, compare up to 3 options, surprise events, own-words explanation | `lab.py`, `/lab/*` | **implemented** (fictional scenarios labelled "Fictif") |
| 4 | Scenarios and independent challenges (14, credit cut to 2, predictions; seven engines `engines-v3`) | `simulation/` | **implemented**, scenario data **simulated** |
| 4b | **Season in the Lab**: 12-month story (Baya, Amine; Mabrouka independent), checkpoint predictions, hints, debrief, replay from month N | `seasons.py`, `predictions.py`, `simulation/engines/season.py`, `/seasons`, `/season-runs/*`, `/lab/season-replay` | **implemented**, seasons **fictional** |
| 4c | Mistake patterns → golden rule + replay (reco-v3), mentor season tools | `mistakes.py`, `recommendations.py`, `agent/tools.py` | **implemented** |
| 4d | Growth story (then vs now) + confidence self-check | `growth.py`, `GET /report`, `/self-checks` | **implemented** (self-check is self-reported, not a validated scale) |
| 5 | AI mentor that sees results, explains mistakes, adapts to the stage, answers about the user's money | `agent/` | **implemented** (needs Groq keys + consent; otherwise template mode) |
| 6 | Spending insights: categories you can correct, weekly/monthly summaries, actual vs pending vs estimate | `spending/`, `/money/*` | **implemented** on **simulated** wallet data |
| 7 | Savings goals: self-reported set-asides, milestones, projection, estimate suggestion | `goals.py`, `/goals*` | **implemented** (never moves money) |
| 8 | Profile: five dimensions with stage timeline | `progression.py`, `GET /progress` | **implemented** |
| 9 | Report with four evidence classes kept apart, weekly self-report | `report.py`, `GET /report`, `/self-reports` | **implemented** (self-reports are not verified) |
| 10 | Adaptive journey + controlled nudges (≤ 3, dismissible, on/off) + wallet-aware recommendations | `journey.py`, `nudges.py`, `recommendations.py` | **implemented** |
| – | Tunisian Derja replies | `agent/derja/` | **experimental** (Groq rewrite; Ollama implemented; HF **planned**) |
| – | Real wallet data from Fineract | `wallet/source.py` (`AUTONOMY_WALLET_SOURCE=fineract`) | **planned** (raises `NotImplementedError`) |
| – | Language from the user profile (C2) | `context.py` | **planned**: seam + fallback exist |

Demo personas (synthetic): **Baya** (seasonal farm worker, Kairouan: paid work in months 6-8 and 11-1),
**Amine** (small producer: irregular sales, a refund, a reversal, failed and pending payments, look-alike
duplicates), **Nour** (new user, no history: every view says "insufficient data", never 0).

## Run it

```bash
cd prototype
python -m venv .venv-autonomy
.venv-autonomy/Scripts/pip install -r backend/product-services/autonomy/requirements.txt   # Windows path
# put keys in prototype/.env (git-ignored):  GROQ_API_KEYS=key1,key2   (never commit them)
cd backend/product-services
FINFORALL_ENV=dev ../../.venv-autonomy/Scripts/python -m uvicorn autonomy.dev_app:app --port 8005
# dev tokens default to demo-baya, demo-amine, demo-nour when AUTONOMY_DEV_TOKENS is unset
# open http://localhost:8005/autonomy-demo/  (tabs: Parcours, Apprendre, Labo, Mon argent, Objectifs, Profil)
```

Tests: `cd prototype && .venv-autonomy/Scripts/python -m pytest tests/product/autonomy -q`
Live: `AUTONOMY_LIVE=1 ... pytest tests/product/autonomy/test_agent_live.py -s`
Evals: `python -m autonomy.agent.evals --live` (target ≥ 18/20; measured 20/20 and 19/20) and
`python -m autonomy.agent.derja.evals --renderer groq` (numbers kept 15/15; rating sheet `docs/derja-eval-groq.md`).

## How it decides

- **Engines** (`simulation/engines`, `engines-v2`): income smoothing (with surprise events), loan comparison (annuity, Decimal, half-up), scam spotting, goal projection, budget plan, purchase options (cash / instalments / save first). Integer millimes, pure functions.
- **Money** (`cat-v1`, `insights-v1`, `debrief-v1`): rule-based categories (`uncategorized` allowed; a correction for one transaction beats one for a counterparty, which beats the rules); only completed transactions are actual; pending shown apart; failed excluded; refunds and reversals offset their original category; < 14 days of history → `insufficient_data`.
- **Goals** (`goals-v1`): saved = sum of self-reported entries; milestones 25/50/75/100; suggestion = 20 % of the median monthly net of ≥ 3 months, floored to 5 DT, labelled estimate.
- **Season** (`season-v1`): month order = cash in → pay fixed + essentials + instalments + option → repay family debt (income months only, never causing a shortfall) → reserve drawn → shortfall becomes informal family debt (no interest) → set-aside capped at cash. Tags: option tags (`always` or `shortfall_within_3`; family options only conditional) and flags `good_month_illusion`, `empty_reserve_at_event`, `event_not_planned`. Month 12 evidence: planning (no shortfall, reserve > 0), risk_awareness (≥ 75 % months covered, no scam), decision_making (≤ 1 option tag), knowledge (≥ 2 correct predictions, only if ≥ 2 answered), confidence_independence (≥ 9 unassisted months); hints_used = ceil(hints/4); one content id for APPLY.
- **Predictions**: checked at once against the engine; one `prediction` evidence row per dimension + `knowledge`; skip records nothing.
- **Progression** (`progression-v2`): DISCOVER = a passed knowledge check or a correct prediction on that dimension; APPLY = ≥ 2 different practice scenarios passed with ≤ 1 hint each; MASTER = an independent challenge passed without any help. Stages never go down; each change stores its evidence ids. Assessments measure performance in exercises, not proof of real-life change (shown as a disclaimer).
- **Recommendations** (`reco-v3`): baseline first, then repeated mistakes, then mistake patterns (≥ 2 of the last 10 Lab attempts → golden rule, then replay scenario), then (spending consent only) `spending_spike` (last month > 1.3× the one before), `no_buffer` (≥ 2 of the last 3 months negative), `goal_off_track` (pace misses the target date), then the weakest dimension's next step; max 3 open; dismiss = 7 days; snooze 1-14 days; done automatically; a rule that stops applying (e.g. consent withdrawn) expires its recommendation.
- **Nudges** (`nudges-v1`): explain mistakes (last 24 h) > milestone (last 7 days) > ready for a challenge > debrief ready; max 3; a dismissed key never returns; off switch in `PATCH /me`.
- **Journey** (`journey-v2`, + next season) and **report** (`report-v2`, + growth story `growth-v1`): see the module docstrings; both say `insufficient_data` instead of showing zeros.
- **Mentor graph**: `pre_guard → agent ⇄ tools (≤ 4 rounds) → final_answer → grounding (1 retry) → finalize`, fallback to templates. Conversation memory is in-process (`MemorySaver`) and resets on restart.

## Groq keys

`GROQ_API_KEYS` (comma-separated) or `GROQ_API_KEY`. Each request starts on the next key; a key answering
429 rests until `retry-after`; a key answering 401/403 is dropped. `GET /mentor/status` shows counts only.
Note: pooling keys from several accounts to raise quota may conflict with the provider's terms; use keys
your team is entitled to use.

## Known limitations

- Number grounding checks that every number exists in a tool result, not that the *relationship* stated
  is right (seen live once: a correct balance quoted as a monthly change). Mitigated by the prompt.
- Derja texts and glossary were written without a native reviewer: a Tunisian teammate must rate
  `docs/derja-eval-groq.md` before demoing Derja as more than experimental. Ollama/TunCHAT and
  HF/Labess: check the model card licence before enabling; never commit weights.
- Mentor memory is per process; with several workers a conversation may lose its history.
- Evidence and stages are recomputed on write per dimension; fine for a demo, cache for scale.
- Wallet histories are synthetic and regenerated on every request (seeded per user, relative to today); a
  real source must implement `WalletSource` through the Fineract adapter.
- `GET /report` and `GET /recommendations` refresh recommendations as a side effect (same as before).
- Self-reports accept an `Idempotency-Key` but do not store it: the per-week upsert is idempotent by itself.
- Season content (FR/AR) and the 9 golden rules were written without a native Arabic reviewer: review before the pitch.
- One correct season prediction opens DISCOVER on every season dimension (design rule); generous for a single guess.
- The replay highlight uses the lowest balance, which floors at 0 when a month runs short, so two paths with shortfalls can tie; compare the shortfall rows.
- Runs do not have a list endpoint; the demo remembers run ids in the browser and the journey gives the current one.
