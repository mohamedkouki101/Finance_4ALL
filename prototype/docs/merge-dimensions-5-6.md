# Merge guide: Dimensions 5-6 (AUTONOMY: education + autonomy)

Branch: `claude/financial-education-autonomy-3d36f1` · Feature: lessons, simulations, progression,
recommendations, Groq mentor (FR/AR, Derja experimental), web demo.
Status: see `backend/product-services/autonomy/README.md` (implemented / simulated / experimental / planned).

## 1. What this branch adds

### New files (cannot conflict)
| Path | What |
|---|---|
| `prototype/backend/product-services/autonomy/` | the whole module (router, services, engines, content JSON, agent, Derja, web demo, README) |
| `prototype/tests/product/autonomy/` | 186 offline tests + 5 opt-in live tests |
| `prototype/database/migrations/aut_001_autonomy.sql` | PostgreSQL tables, all prefixed `aut_` |
| `prototype/docs/merge-dimensions-5-6.md`, `autonomy-plan.md`, `derja-eval-groq.md` | docs |

### Shared files modified (possible conflicts, all easy)
| File | Change | If it conflicts |
|---|---|---|
| `.gitignore` (repo root, new) | `.env`, `!.env.example`, caches, venvs, `*.db`, `.superpowers/` | union of both sides |
| `prototype/.env.example` | shared block + `# --- Dimensions 5-6: AUTONOMY ---` block; keys left empty | keep both; one copy of `FINFORALL_ENV` / `DATABASE_URL` |
| `prototype/docs/api-contracts.md` | header + section "Dimensions 5-6: AUTONOMY" | keep one header, then each dimension's section |

Nothing else was touched: no `main.py`, no `mifos-integration/`, no other product service.

## 2. Merge

```bash
git fetch origin && git checkout main && git pull origin main
git merge --no-ff claude/financial-education-autonomy-3d36f1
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

**Database**: PostgreSQL → run `aut_001_autonomy.sql` once. SQLite/dev → `autonomy.init_db()`.

**Providers** (when the owners ship them): `autonomy.context.set_provider("c4", savings_goals.list_savings_goals)`
and set `AUTONOMY_ENABLE_CONTEXT_C4=true` (same for C2/C3). See `docs/api-contracts.md`.

## 4. Env vars

`AUTONOMY_DEV_TOKENS`, `AUTONOMY_ENABLE_CONTEXT_C3/C4`, `GROQ_API_KEY` / `GROQ_API_KEYS` (secrets, only in
`prototype/.env`), `AUTONOMY_LLM_MODEL` (default `openai/gpt-oss-120b`), `AUTONOMY_LLM_TIMEOUT_S`,
`AUTONOMY_LLM_MAX_TOOL_ROUNDS`, `AUTONOMY_DERJA_RENDERER` (`groq`|`ollama`|`hf`), `AUTONOMY_DERJA_*`,
`OLLAMA_BASE_URL`, `HF_TOKEN`.

## 5. Post-merge checklist

- [ ] `pytest tests/product/autonomy -q` green on the merge machine
- [ ] `/api/v1/autonomy/me` returns 401 without auth and the gateway user with auth
- [ ] `aut_*` tables exist; no `aut_` name clashes
- [ ] `GET /mentor/status` shows `llm_configured` as expected; no key in any response or log
- [ ] A Tunisian teammate has rated `docs/derja-eval-groq.md`
