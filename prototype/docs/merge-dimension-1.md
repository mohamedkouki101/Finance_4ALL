# Merge guide: Dimension 1 (Access)

Branch: `feature/1-access-ussd` · Owner: point 1 · Keep this file updated on every change to the branch.

## Changelog

| Date | Change |
|---|---|
| 2026-12-05 | v1.2: USSD side of decision 5 done: `wire_notifications()` also wires dimension 4 v4.2 `set_user_language` (a language chosen on USSD becomes the app language) and `account_security` notices (PIN locked, transfers blocked/unblocked, PIN changed, activated, activation cancelled; FR/AR, after commit, once on retries). Detected at runtime, so an older dimension 4 still works. 54 tests. |
| 2026-12-05 | v1.1: decision 5 provided by dimension 4 v4.2; the USSD side of that wiring is still to do (see §3.5). |
| 2026-12-05 | v1: the real USSD module (`backend/ussd/`), replacing the spike: aggregator endpoint, FR/AR menu, PIN hash + persistent lockout, limits, idempotent transfers with receipts, alerts through dimension 4, enrollment by activation code, self-block, browser phone simulator. Plus `product-services/access` (access preferences + context-aware profile). 45 tests, 6 tables. |
| 2026-12-05 | v0 (point 1 owner): `IMPLEMENTATION_SPEC.md` + `spike/` (throwaway standard-library server). |

## 0. What was on the branch before v1, checked against the code

The previous summary said the USSD and SMS part was done. The branch actually held **a spec and a throwaway spike**, no module:

| Claimed / expected | What the code really did |
|---|---|
| USSD done | `spike/ussd_spike.py`: a standard-library server, in-memory accounts, **no FastAPI module, no tests, no DB, no Fineract adapter** |
| SMS done | No SMS. Push notifications through the public **ntfy.sh** server (amounts, names and balances sent to a third party). Twilio trial failed for Tunisian numbers |
| PIN, 3 tries | Clear PIN `1234` in the code, compared directly. The 3-try counter lived in one session's `text`, so **a new session reset it** (unlimited guesses) |
| Arabic | French only ("spike: menus en francais seulement") |
| Daily summary | **Hard-coded fake figures** ("Depense 23.000 DT… Objectif epargne 40%") |
| Safety | `float` money, no gateway auth, `GET /receipts` listed every account and balance without auth, server bound to `0.0.0.0` |
| Idempotency, session TTL, receipts with provenance | None |

The spec itself was a good handoff; v1 implements it (see `backend/ussd/README.md` § "Deviations" for the few changes).

## 1. What this branch adds

### New files (cannot conflict)
| Path | What |
|---|---|
| `prototype/backend/ussd/` (module files) | `router.py` (POST `/api/v1/ussd` + app routes), `menu.py` (pure state machine), `texts.py` (FR/AR + screen-length rules), `service.py`, `pin.py`, `ledger.py` (port + `SimulatedLedger`), `hooks.py`, `models.py`, `schemas.py`, `auth.py`, `db.py`, `config.py`, `util.py`, `seed.py`, `simulator.py` + `simulator_phone.html`, `dev_app.py`, `__init__.py`, `README.md`, `requirements.txt` |
| `prototype/backend/product-services/access/` | Access preferences + `/access/profile` |
| `prototype/tests/product/access/` | 54 tests: `conftest.py`, `test_ussd_flows.py`, `test_ussd_security.py`, `test_ussd_app.py`, `test_ussd_notices.py`, `test_ussd_integration.py` (needs `notifications`; the language/notice test needs v4.2), `test_acc_profile.py` |
| `prototype/database/migrations/ussd_001_ussd_channel.sql` | 5 tables `ussd_*` |
| `prototype/database/migrations/acc_001_access_preferences.sql` | 1 table `acc_preferences` |
| `prototype/docs/merge-dimension-1.md` | This file |

Already on the branch from v0 (point 1 owner): `backend/ussd/IMPLEMENTATION_SPEC.md` (status note added on top), `backend/ussd/spike/` (README points to the module now).

### Shared files modified
| File | Change | If it conflicts |
|---|---|---|
| `prototype/.env.example` | Block "Dimension 1" appended at the end (`USSD_*`) | Keep both sides: every dimension's block, one copy of the shared block |
| `prototype/docs/api-contracts.md` | Section "Dimension 1" appended at the end | Keep both sides, one header, then each dimension's section |

`.gitignore`, `CLAUDE.md`, `main`'s Fineract files, `notifications/` and every other module are untouched.

## 2. Merge order and commands

Order used for the trial merge (all three together, see §6): `feature/4-quality-security` → `feature/2-usage` → `feature/1-access-ussd`. Dimension 1 can go in any position; it only appends to the two shared files.

```bash
git fetch origin
git checkout main && git pull origin main
git merge --no-ff origin/feature/4-quality-security      # see merge-dimension-4.md
git merge --no-ff origin/feature/2-usage                 # see merge-dimension-2.md
git merge --no-ff origin/feature/1-access-ussd
# conflicts only in .env.example / api-contracts.md (both sides appended): keep both blocks
git add prototype/.env.example prototype/docs/api-contracts.md && git commit
cd prototype && python -m pytest tests/product -q
```

## 3. Decisions for the team (nothing below is settled)

1. **Real or simulated transfer.** Recommended: a real transfer between synthetic Fineract savings accounts, through `mifos-integration/` (owner: wallet integration). Implement the `Ledger` protocol in `backend/ussd/ledger.py`, verify the endpoint (likely `POST /fineract-provider/api/v1/accounttransfers`) against the running API, then `ussd.set_ledger(adapter)`.
2. **Branding**: USSD shows `USSD_BRAND_NAME` (default FINFORALL). The spike/spec said "IncluMe". One env var changes it.
3. **Service code**: `*123#` is a placeholder (`USSD_SERVICE_CODE`).
4. **Personas with a USSD phone**: Baya, Sami, Amine (`seed.py`, demo PIN `1357`). Add more there.
5. **Dimension 4 additions**: **done** on both sides (`feature/4-quality-security` v4.2 + this branch v1.2): language sync and `account_security` notices. Only the third item below (real push) is still open. Original list:
   - a `set_user_language(user_id, lang)` so a language chosen on USSD also changes the app language (today USSD keeps its own choice, else reads the app language);
   - a `ussd_security` type in `notify_user`, to alert the user when their PIN gets locked or their USSD transfers are blocked (today: visible in `/ussd/me` activity only);
   - a real push channel (the spike's ntfy idea) only if the team accepts sending notification text to a third-party server; the topic name must never be committed.
6. **Daily debrief (points 5–6)**: plug it with `ussd.hooks.set_daily_summary_provider(fn(user_id, lang) -> str | None)`. It must answer in well under a second (aggregator timeout) and fit one screen.
7. **Rewards (dimension 2)**: a first USSD transfer could count as "first digital payment". Bridge `ussd.hooks.subscribe(...)` to `rewards` in the gateway, or let the Fineract event pipeline do it once transfers are real (better: one source of events).

## 4. Wiring in the api-gateway

```python
import access, ussd

ussd.configure(engine); ussd.init_db()
access.configure(engine); access.init_db()
app.include_router(ussd.router)              # /api/v1/ussd, /api/v1/ussd/*
app.include_router(access.router)            # /api/v1/access/*
if settings.env == "dev":
    app.include_router(ussd.simulator_router)    # /ussd-simulator (404 outside dev anyway)
    with ussd.session_scope() as s:
        ussd.seed_demo(s)                        # synthetic personas
ussd.hooks.wire_notifications()              # dimension 4: alerts, language read/write, security notices
access.hooks.wire()                          # language from dimension 4, USSD status from ussd
# gateway auth: app.dependency_overrides[ussd.auth.get_current_user_id] = gateway_user
#               app.dependency_overrides[access.auth.get_current_user_id] = gateway_user
```

`backend/ussd` sits outside `product-services/`: the gateway needs both `prototype/backend` and `prototype/backend/product-services` on `sys.path` (the tests' `conftest.py` does the same).

## 5. Environment variables (all in `.env.example`)

`USSD_GATEWAY_TOKEN` (required, else the endpoint answers 503), `USSD_PIN_PEPPER` (required outside dev), `USSD_BRAND_NAME`, `USSD_SERVICE_CODE`, `USSD_MAX_TRANSFER_DT`, `USSD_DAILY_LIMIT_DT`, `USSD_SESSION_TTL_SECONDS`, `USSD_MAX_PIN_ATTEMPTS`, `USSD_LOCKOUT_MINUTES`, `USSD_ACTIVATION_MINUTES`, `USSD_MAX_ACTIVATION_ATTEMPTS`, `USSD_SIMULATOR_ENABLED`. Shared: `FINFORALL_ENV`, `DATABASE_URL`, `FINFORALL_DEV_TOKENS`.

## 6. Checklist after the merge

- [ ] `python -m pytest tests/product -q` passes (169 tests in the trial merge, see below).
- [ ] Apply `ussd_001_*.sql` and `acc_001_*.sql` on PostgreSQL (or `init_db()` in dev).
- [ ] `USSD_GATEWAY_TOKEN` and `USSD_PIN_PEPPER` set in `.env` (random values), never committed.
- [ ] Demo: open `/ussd-simulator`, Baya sends 25 DT to Sami with PIN 1357, Sami gets the receipt notification in dimension 4.
- [ ] Every USSD screen still says SIMULATION while the network (and the ledger, until decision 1) is simulated.

Trial merge result (2026-12-05, v1.2: `main` 5786f53 + `feature/4` 6557e5e (v4.2) + `feature/2` 173fda9 + this branch, in that order, in a throwaway worktree deleted afterwards): merging this branch last gives **2 conflicts**, `prototype/.env.example` and `prototype/docs/api-contracts.md`, both because dimensions 2 and 1 append at the end. Keep both blocks (dimension 2 first, then dimension 1). Result: **169 tests pass, none skipped** (64 dimension 4, 51 dimension 2, 54 dimension 1), including the cross-dimension tests: USSD receipts, language sync and `account_security` notices through dimension 4.

## 7. Limitations

- Simulated network and simulated ledger (in memory, reset on restart).
- No real SMS (needs an operator/aggregator contract).
- Two identical retries racing on the same step: one wins, the other gets "service indisponible"; the next retry answers normally.
- Phone → account mapping lives in `ussd_phone_links` until the wallet integration offers a lookup.

## 8. Brief coverage (pillar 1 — Access)

| Brief feature | Status |
|---|---|
| USSD access | **implemented** (simulated network, simulated ledger until decision 1) |
| Language adaptation (Arabic, French) | **implemented** on USSD (fr/ar) and in the profile; Tunisian Derja: **planned** (experimental per CLAUDE.md) |
| Simplified / beginner mode | backend **implemented** (`interface_mode`, `guided_help`); screens in the wallet app **planned** |
| Accessibility mode | backend **implemented** (text size, contrast, motion, screen-reader hints); screens **planned** |
| Offline / lightweight mode | backend **implemented** (lite-mode decision from user choice or `Save-Data`/`ECT`); client cache and sync **planned** |
| Context-aware accessibility | **implemented** (`/access/profile`, explained rules, hints never stored) |
| Trusted assistance | **planned** (to agree with dimension 4, which owns trusted contacts) |
| Voice banking | **planned** |
| Extra: USSD enrollment by activation code, self-block, PIN change, mini statement, daily limit, help screen, browser phone simulator | **implemented** |

## 9. Cleanup reminder: delete the stand-ins once the real pieces exist

Do this right after the merge and again before the demo. A leftover stand-in shown as real is what cost us the last hackathon.

| Delete or replace | When |
|---|---|
| `prototype/backend/ussd/spike/` and `prototype/backend/ussd/IMPLEMENTATION_SPEC.md` | **As soon as the point 1 owner has checked the module** (the module replaces both; the spike's ntfy topic file is git-ignored, delete it locally too) |
| `prototype/backend/ussd/dev_app.py` | When the api-gateway mounts `ussd.router` |
| `SimulatedLedger` in `ussd/ledger.py` (and the `SIM-ACC-*` accounts in `seed.py`) | When `mifos-integration` provides the Fineract adapter (decision 1). Then remove "simulation" only from what became real; the network stays simulated |
| Duplicated helpers (`auth.py`, `db.py`, `config.py` dev-token parsing in `ussd/` and `access/`) | When the team agrees on a shared module in the gateway |
| `ussd.seed_demo` call | Keep only behind `FINFORALL_ENV=dev`, never in a real run |
| `/ussd-simulator` | Keep for the demo (it is the USSD simulator of CLAUDE.md), dev only, clearly labelled |
| Local files: `*.db`, `__pycache__/`, extra worktrees or copied folders | Before the demo: `git status --ignored` and `git worktree list` must be clean |
