# Merge guide: Dimensions 5-6 (AUTONOMY: education + autonomy)

Branch: `claude/financial-education-autonomy-786f26` (continues `claude/financial-education-autonomy-3d36f1`;
same history plus Tasks 10-13) · Feature: lessons, lab and simulations, progression, recommendations, spending
insights and daily debrief on simulated wallet data, savings goals, report, journey, nudges, Groq mentor
(FR/AR, Derja experimental), web demo with six tabs.
Status: see `backend/product-services/autonomy/README.md` (implemented / simulated / experimental / planned).

## 1. What this branch adds

### New files (cannot conflict)
| Path | What |
|---|---|
| `prototype/backend/product-services/autonomy/` | the whole module (router, services, engines, content JSON, agent, Derja, web demo, README) |
| `prototype/tests/product/autonomy/` | offline tests + 5 opt-in live tests |
| `prototype/database/migrations/aut_001_autonomy.sql`, `aut_002_autonomy_complete.sql` | PostgreSQL tables, all prefixed `aut_` (run in order) |
| `prototype/docs/merge-dimensions-5-6.md`, `autonomy-plan.md`, `autonomy-complete-design.md`, `autonomy-complete-plan.md`, `autonomy-handoff.md`, `derja-eval-groq.md` | docs |

### Shared files modified (possible conflicts, all easy)
| File | Change | If it conflicts |
|---|---|---|
| `.gitignore` (repo root, new) | `.env`, `!.env.example`, caches, venvs, `*.db`, `.superpowers/` | union of both sides |
| `prototype/.env.example` | shared block + `# --- Dimensions 5-6: AUTONOMY ---` block; keys left empty | keep both; one copy of `FINFORALL_ENV` / `DATABASE_URL` |
| `prototype/docs/api-contracts.md` | header + section "Dimensions 5-6: AUTONOMY" | keep one header, then each dimension's section |

Nothing else was touched: no `main.py`, no `mifos-integration/`, no other product service.

### Overlap with teammates' services 2, 6 and 7 (decided with the product owner)
The daily debrief (2), spending insights (6) and savings goals (7) were first assigned to a teammate. AUTONOMY
built its own versions so the education flow works end to end. They are self-contained under
`/api/v1/autonomy/money/*` and `/api/v1/autonomy/goals*` and read wallet data only through
`autonomy/wallet` (synthetic today). At merge, pick one owner per service:
- **Keep the teammate's service**: implement `WalletSource` (or a C3 provider) on top of it, point the mentor
  money tools and the goal suggestion at it, and drop or hide our `/money/*` routes and tabs.
- **Keep ours**: the teammate's UI calls our routes; nothing else changes.
Either way there is one source of truth for categories and goals; never run both against the same user.
`/api/v1/insights/spending`, `/api/v1/daily-debrief` and `/api/v1/savings-goals` from CLAUDE.md §6 are **not**
implemented by this branch, so no route clashes.

## 2. Merge

```bash
git fetch origin && git checkout main && git pull origin main
git merge --no-ff claude/financial-education-autonomy-786f26
# conflicts only in the 3 shared files above
cd prototype && python -m pytest tests/product -q
```

## 3. Wiring after merge

**Gateway** (`backend/api-gateway/app/main.py`):
```python
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "product-services"))
import autonomy
autonomy.configure()                 # DATABASE_URL or the shared engine
app.include_router(autonomy.router)  # owns /api/v1/autonomy/*
```
- Auth: gateway middleware sets `request.state.user_id` (C1). Dev tokens are ignored outside `FINFORALL_ENV=dev`.
- The mentor needs `langgraph`, `langchain-core`, `langchain-groq` (pinned in the module's `requirements.txt`); the router imports them lazily, so the rest of the module works without them.
- Demo page: mount `autonomy/web` (see `dev_app.py`) or keep using `dev_app` on port 8005.

**Database**: PostgreSQL → run `aut_001_autonomy.sql` then `aut_002_autonomy_complete.sql` once. SQLite/dev → `autonomy.init_db()`.

**Providers** (when the owners ship them): `autonomy.context.set_provider("c4", savings_goals.list_savings_goals)`
and set `AUTONOMY_ENABLE_CONTEXT_C4=true` (same for C2/C3). See `docs/api-contracts.md`.

## 4. Env vars

`AUTONOMY_DEV_TOKENS` (dev default: `demo-baya`, `demo-amine`, `demo-nour`), `AUTONOMY_WALLET_SOURCE` (`synthetic`), `AUTONOMY_ENABLE_CONTEXT_C3/C4`, `GROQ_API_KEY` / `GROQ_API_KEYS` (secrets, only in
`prototype/.env`), `AUTONOMY_LLM_MODEL` (default `openai/gpt-oss-120b`), `AUTONOMY_LLM_TIMEOUT_S`,
`AUTONOMY_LLM_MAX_TOOL_ROUNDS`, `AUTONOMY_DERJA_RENDERER` (`groq`|`ollama`|`hf`), `AUTONOMY_DERJA_*`,
`OLLAMA_BASE_URL`, `HF_TOKEN`.

## 5. Post-merge checklist

- [ ] `pytest tests/product/autonomy -q` green on the merge machine
- [ ] `/api/v1/autonomy/me` returns 401 without auth and the gateway user with auth
- [ ] `aut_*` tables exist; no `aut_` name clashes
- [ ] `GET /mentor/status` shows `llm_configured` as expected; no key in any response or log
- [ ] A Tunisian teammate has rated `docs/derja-eval-groq.md`
- [ ] One owner chosen for services 2, 6 and 7 (see the overlap note above)
