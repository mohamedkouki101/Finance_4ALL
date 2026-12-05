# AUTONOMY: Financial education + Impact & autonomy (dimensions 5-6)

Helps a user become **able to make money decisions on their own**: short lessons, practice simulations
with real (deterministic) consequences, independent challenges, evidence-based progress, and a grounded
AI mentor in French, Arabic and Tunisian Derja (experimental). Synthetic, local, no real money.

## Feature card (CLAUDE.md §11.3)

| | |
|---|---|
| **Barrier** | Control and autonomy; trust (people must see *why* a result happens, not be told what to do) |
| **Dimension** | 5 Education + 6 Autonomy |
| **Owning layer** | Backend module `product-services/autonomy` (FastAPI router), web demo at `/autonomy-demo` |
| **Data** | Own `aut_*` tables only: learning records, consents, evidence, stage history, recommendations, mentor audit (no message text). No ledger data. Personal numbers only via contracts C3/C4 *with consent*, else typed by the user and labelled `user_entered` |
| **API** | `/api/v1/autonomy/*`; see `docs/api-contracts.md` → "Dimensions 5-6: AUTONOMY" |
| **Security** | user id only from auth (`request.state.user_id`, dev tokens in dev); other users' ids → 404; request bodies forbid extra fields (a body can never carry `user_id`); idempotency keys on submits; `DELETE /me/data` erases everything incl. mentor memory; keys never logged or returned |
| **AI** | Read-only. Tools are user-scoped and allowlisted; numbers come only from tools (deterministic engines); money actions refused; own-spending questions handed to the Copilot; templates when the LLM is off |
| **Failure handling** | Groq down / 429 / bad answer → next key or deterministic template, HTTP 200. Upstream contracts missing → `ContextUnavailable(reason)` → manual input. Derja render fails → Arabic answer + note |
| **Tests** | `tests/product/autonomy` (186 offline). Live Groq: `AUTONOMY_LIVE=1` (5 tests) + evals |

## Status labels

| Part | Label |
|---|---|
| Lessons, quizzes, baseline/reassessment, simulations, progression-v1, recommendations reco-v1, deletion | **implemented** |
| AI mentor (LangGraph + Groq, `openai/gpt-oss-120b`) | **implemented** (needs keys + consent; otherwise template mode) |
| Tunisian Derja replies | **experimental** (Groq rewrite; Ollama local backend implemented; HF backend **planned**) |
| Scenario data (Baya, harvest, loan offers, SMS) | **simulated** (fictional, labelled "Fictif") |
| Personal goal from savings goals (C4), spending summary (C3), language (C2) | **planned**: seams + fallbacks exist, providers belong to other teams |

## Run it

```bash
cd prototype
python -m venv .venv-autonomy
.venv-autonomy/Scripts/pip install -r backend/product-services/autonomy/requirements.txt   # Windows path
# put keys in prototype/.env (git-ignored):  GROQ_API_KEYS=key1,key2   (never commit them)
cd backend/product-services
FINFORALL_ENV=dev AUTONOMY_DEV_TOKENS=demo-baya:baya ../../.venv-autonomy/Scripts/python -m uvicorn autonomy.dev_app:app --port 8005
# open http://localhost:8005/autonomy-demo/
```

Tests: `cd prototype && .venv-autonomy/Scripts/python -m pytest tests/product/autonomy -q`
Live: `AUTONOMY_LIVE=1 ... pytest tests/product/autonomy/test_agent_live.py -s`
Evals: `python -m autonomy.agent.evals --live` (target ≥ 18/20; measured 20/20 and 19/20) and
`python -m autonomy.agent.derja.evals --renderer groq` (numbers kept 15/15; rating sheet `docs/derja-eval-groq.md`).

## How it decides

- **Engines** (`simulation/engines`, `engines-v1`): income smoothing, loan comparison (annuity, Decimal, half-up), scam spotting, goal projection. Integer millimes, pure functions.
- **Progression** (`progression-v1`): DISCOVER = a passed knowledge check; APPLY = ≥ 2 different practice scenarios passed with ≤ 1 hint each; MASTER = an independent challenge passed without any help. Stages never go down; each change stores its evidence ids. Assessments measure performance in exercises, not proof of real-life change (shown as a disclaimer).
- **Recommendations** (`reco-v1`): baseline first, then repeated mistakes, then the weakest dimension's next step; max 3 open; dismiss = 7 days; snooze 1-14 days; done automatically.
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
