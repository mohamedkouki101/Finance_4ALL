# Merge guide: Dimensions 5-6 (Education + Autonomy): AUTONOMY module

Branch: `feature/5-6-education-autonomy` (from `main` 6be185e) · Keep this file updated on every change to the branch.

## Changelog

| Date | Change |
|---|---|
| 2026-12-05 | v3: re-checked against the current `main` (5786f53, pillar 4 v3 merged) plus `feature/4-quality-security` (6557e5e, v4.2). Trial merge: **3 conflicts** (`.gitignore`, `prototype/.env.example`, `prototype/docs/api-contracts.md`), all resolved as in section 2. Tests run together after the merge: **591 passed, 5 skipped** (AUTONOMY 527 + dimension 4 64; the 5 skipped are opt-in live Groq tests). Branch renamed from `claude/financial-education-autonomy-786f26`. |
| 2026-12-05 | v2: "Season in the Lab": 12-month story game (3 seasons), predict-then-run, mistake patterns → golden rules (`reco-v3`), five vision dimensions (migration `aut_003`), growth story, confidence self-check, 9 golden rules, content rewrite FR/AR. Independent review: 5 important findings fixed. |
| 2026-12-05 | v1: lessons and checks, Lab (live preview, compare, events), simulations and independent challenges, progression, recommendations, spending insights and daily debrief on simulated wallet data, savings goals, report, journey, nudges, Groq mentor (FR/AR, Derja experimental), web demo with six tabs. |

## 0. The concept

Pillar 5 (education) and pillar 6 (autonomy) live in **one module**, `autonomy`, because they share the same
evidence: what the learner knows, what they decide in simulations, and how independently they decide.
- **The Lab is the centre.** Golden-rule cards (story → rule → "Try it" → check), scenarios with live preview,
  and **Seasons**: a fictional 12-month story where each month's choice carries forward (Ramadan, Aïd,
  rentrée, harvest). Predictions are asked before the result.
- **The mentor sits beside the Lab.** It is read-only and its numbers come only from the engines. It starts from the learner's
  repeated situations and suggests a golden rule. It never calls a choice bad, and helping family is never a mistake.
- **Progress is autonomy, not engagement.** There are five dimensions (knowledge, decision making, planning, risk
  awareness, confidence and independence) and a "then vs now" growth story. There are no XP, streaks or leaderboards.
- Everything is labelled: seasons and scenarios are **fictional**, wallet data is **simulated**, and
  self-checks are **self-reported**. No money moves, and nothing here is a credit or worth signal.

## 1. What this branch adds

### New files (cannot conflict)
| Path | What |
|---|---|
| `prototype/backend/product-services/autonomy/` | The whole module: `router.py` (all routes under `/api/v1/autonomy`), `seasons.py`, `predictions.py`, `mistakes.py`, `growth.py`, `lab.py`, `learning.py`, `assessment.py`, `progression.py`, `evidence.py`, `recommendations.py`, `journey.py`, `report.py`, `nudges.py`, `goals.py`, `consent.py`, `context.py` (provider seams C2/C3/C4), `privacy.py`, `simulation/` (7 pure engines incl. `season`), `spending/` (categories, insights, debrief), `wallet/` (synthetic source), `agent/` (LangGraph mentor, tools, guards, Derja), `content/*.json` (FR/AR), `web/` (demo UI), `dev_app.py`, `README.md`, `requirements.txt` |
| `prototype/tests/product/autonomy/` | 527 offline tests + 5 opt-in live Groq tests (`AUTONOMY_LIVE=1`) |
| `prototype/database/migrations/aut_001_autonomy.sql`, `aut_002_autonomy_complete.sql`, `aut_003_season.sql` | PostgreSQL tables, all prefixed `aut_`. **Run in order.** `aut_003` also renames stored dimension ids and expires next steps that point at removed content |
| `prototype/docs/merge-dimensions-5-6.md` (this file), `autonomy-*.md`, `derja-eval-groq.md` | Design, plans, handoffs (`autonomy-season-handoff.md` is the latest) |

### Shared files modified
| File | Change | If it conflicts |
|---|---|---|
| `.gitignore` (root, **new**) | `.env`, `!.env.example`, caches, `.venv*/`, `*.db`, `.superpowers/` | **Conflicts with `main`** (verified, add/add). Keep **`main`'s version** (`git checkout --ours .gitignore`) and append the two lines it lacks: `.venv*/` and `.superpowers/` |
| `prototype/.env.example` | Header + shared block + `# --- Dimensions 5-6: AUTONOMY ---` block | **Conflicts with `main`** (verified, 2 hunks). Hunk 1 (header): keep `main`'s. Hunk 2: keep **both** (`main`'s Fineract + dimension 4 blocks, then our AUTONOMY block). One copy of `FINFORALL_ENV` / `DATABASE_URL` |
| `prototype/docs/api-contracts.md` | Conventions paragraph + section "Dimensions 5-6: AUTONOMY" | **Conflicts with `main`** (verified, 1 hunk). Keep **both** sides: `main`'s conventions and dimension 4 section, then ours |

Nothing else changed: no `main.py`, no `mifos-integration/`, no `CLAUDE.md`, no other team's folder.

## 2. Merge commands

```bash
git fetch origin
git checkout main && git pull origin main            # main already has pillar 4 up to v3 (b53dc5a)
git merge --no-ff origin/feature/4-quality-security  # pillar 4 v4.2: no conflict (verified)
git merge --no-ff origin/feature/5-6-education-autonomy   # 3 conflicts (verified on main 5786f53):
git checkout --ours .gitignore
printf '\n.venv*/\n.superpowers/\n' >> .gitignore
# prototype/.env.example: keep main's header (hunk 1), keep BOTH sides in hunk 2
# prototype/docs/api-contracts.md: keep BOTH sides (delete the <<<<<<< ======= >>>>>>> lines)
git add .gitignore prototype/.env.example prototype/docs/api-contracts.md && git commit
cd prototype
python -m pytest tests/product/autonomy -q       # 527 passed, 5 skipped
python -m pytest tests/product -q                # with dimension 4: 591 passed, 5 skipped
```
If pillar 2 (`feature/2-usage`) or pillar 1 is merged first, the same three files conflict again: keep every
dimension's block or section, one shared header.

## 3. Decisions to settle at merge time

| # | Topic | Who | What to decide |
|---|---|---|---|
| 1 | **Shared dev tokens (C1)** | team | Dimension 4 reads `FINFORALL_DEV_TOKENS`. AUTONOMY still reads only `AUTONOMY_DEV_TOKENS`, so dev users must be listed in both until AUTONOMY also reads the shared name (a small change in `autonomy/config.py`, not done on this branch). In production both are ignored; the gateway sets `request.state.user_id`. |
| 2 | **Language owner (C2)** | team | Dimension 4 exposes `notifications.get_user_language(user_id)`. Plug it in with `autonomy.context.set_provider("c2", notifications.get_user_language)` (section 4). AUTONOMY also keeps its own `language` in `aut_learner_profiles` (`PATCH /me`). Pick one source of truth. |
| 3 | **Learning suggestions by notification (C5)** | product owner | Dimension 4 implemented `notify_user(type="learning_suggestion")`, opt-in and off by default. AUTONOMY's nudges are **in-app only** today and do not call it. Decide whether to send some nudges through it (caps 1/day, 3/week, none 21:00–08:00 stay on our side). |
| 4 | **Owner of debrief, spending insights, savings goals** | team | AUTONOMY built its own versions (`/api/v1/autonomy/money/*`, `/api/v1/autonomy/goals*`) so the learning flow works end to end. If a teammate owns these services, keep one: either implement `WalletSource` / a C3 provider on top of theirs and hide our routes, or their UI calls ours. Never run both for the same user. CLAUDE.md's `/api/v1/insights/spending`, `/api/v1/daily-debrief`, `/api/v1/savings-goals` are **not** used here, so no route clash. |
| 5 | **Category slugs** | spending-tracker owner + 4 + 6 | AUTONOMY categories (`cat-v1`: `food`, `transport`, `family_support`…) differ from dimension 4's demo slugs (`groceries`, `restaurants`, `family`…). Publish one list. |
| 6 | **One correct prediction opens DISCOVER** | product owner | As approved in the design, a correct season prediction counts on every season dimension, so one guess can move all five to "understands". Keep it, or count predictions on `knowledge` only (`progression.py`). |
| 7 | **Groq keys** | team | Only in `prototype/.env` (never committed). Use keys the team is entitled to use. Without keys or consent, the mentor answers with labelled templates and everything else works. |

## 4. Wiring after the merge

### a) API gateway (`backend/api-gateway/app/main.py`)
```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "product-services"))

import autonomy, notifications
autonomy.configure()                       # DATABASE_URL, or pass the shared SQLAlchemy engine
app.include_router(autonomy.router)        # owns /api/v1/autonomy/*
autonomy.context.set_provider("c2", notifications.get_user_language)   # decision 2 (optional)
```
- Auth: the gateway middleware sets `request.state.user_id` (same as dimension 4). Dev tokens only work with `FINFORALL_ENV=dev`.
- The mentor needs `langgraph`, `langchain-core`, `langchain-groq` (pinned in `autonomy/requirements.txt`). They are imported lazily, so the rest of the module works without them.
- Demo page: mount `autonomy/web` as in `dev_app.py`, or run `python -m uvicorn autonomy.dev_app:app --port 8006` from `prototype/backend/product-services`. Keep `.js` served as `text/javascript` (a Windows MIME issue is handled in `dev_app`).

### b) Database
PostgreSQL: run `aut_001_autonomy.sql`, then `aut_002_autonomy_complete.sql`, then `aut_003_season.sql`, once.
SQLite or dev: `autonomy.init_db()` creates every table. An old demo `.db` made before `aut_003` must be
recreated (old dimension ids).

### c) Hooks with other dimensions
- Dimension 4: language (C2) above; `notify_user` (C5) only after decision 3.
- The mentor can explain dimension 4's security alerts through `GET /api/v1/security/alerts` (not wired: a later step).
- Wallet data: `autonomy/wallet` is synthetic (`AUTONOMY_WALLET_SOURCE=synthetic`). A real source implements `WalletSource` through `mifos-integration/` (the Fineract adapter). Never read Fineract's DB.

## 5. Env vars (`prototype/.env.example`, AUTONOMY block)

`AUTONOMY_DEV_TOKENS` (dev default `demo-baya:baya,demo-amine:amine,demo-nour:nour`), `AUTONOMY_WALLET_SOURCE`
(`synthetic`), `AUTONOMY_ENABLE_CONTEXT_C3` / `_C4`, `GROQ_API_KEY` or `GROQ_API_KEYS` (secrets, only in
`prototype/.env`), `AUTONOMY_LLM_MODEL` (`openai/gpt-oss-120b`), `AUTONOMY_LLM_TIMEOUT_S`,
`AUTONOMY_LLM_MAX_TOOL_ROUNDS`, `AUTONOMY_DERJA_RENDERER` (`groq` | `ollama` | `hf`), `AUTONOMY_DERJA_*`,
`OLLAMA_BASE_URL`, `HF_TOKEN`.

## 6. Post-merge checklist

- [ ] `pytest tests/product/autonomy -q`: 527 passed, 5 skipped; `pytest tests/product -q` green
- [ ] `GET /api/v1/autonomy/me` returns 401 without auth and the gateway user with auth
- [ ] `aut_*` tables exist after `aut_001` → `aut_003`; no name clash with `ntf_`, `esc_`, `rwd_`
- [ ] Demo: Lab → start "La saison de Baya", answer a checkpoint, finish a month, see "Pourquoi c'est important"
- [ ] Mabrouka's season shows no hint and the mentor is off
- [ ] `GET /mentor/status` shows `llm_configured` as expected; no key in any response or log
- [ ] "Fictif" / "simulé" / "déclaré par vous" labels visible in the UI
- [ ] Decisions 1–7 above are answered
- [ ] A native Arabic speaker has reviewed the golden rules, scenarios and seasons; a Tunisian teammate has rated `docs/derja-eval-groq.md`

## 7. Known limitations

- Seasons, scenarios and wallet histories are fictional or synthetic; wallet histories are regenerated relative to today.
- Arabic content was written without a native reviewer; Derja is experimental.
- The replay highlight (lowest balance) can tie at 0 when both paths run short.
- Runs have no list endpoint; the demo remembers run ids in the browser.
- Mentor memory is per process. The live Groq quota allows about 1–2 mentor turns per minute; then labelled templates answer.
- Deferred minor review items are listed in `docs/autonomy-season-handoff.md`.

## 8. Cleanup reminder: delete the stand-ins once the real pieces exist

- `autonomy/dev_app.py` and the dev-token fallback, once the gateway serves the module and sets the user.
- `autonomy/wallet/synthetic.py` as the default source, once a Fineract-backed `WalletSource` exists.
- AUTONOMY's own debrief, insights or goals, if decision 4 gives them to a teammate.
- The separate `language` in `aut_learner_profiles`, if decision 2 makes another module the owner.
