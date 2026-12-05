# Merge guide: Dimension 2 (Usage): protected purchase, rewards, payment reminders

Branch: `feature/2-usage` (from `main` 6be185e) · Keep this file updated on every change to the branch.

## Changelog

| Date | Change |
|---|---|
| 2026-12-05 | v1.2: added section 9, a cleanup reminder to delete stand-ins (dev server, duplicated helpers, simulated adapters) once the real pieces exist. No code change. |
| 2026-12-05 | v1.1: re-checked against the new `main` (5786f53: pillar 4 v3 merged + Fineract Docker setup). `.gitignore` now conflicts because it was edited on `main` during the pillar 4 merge: keep `main`'s version. Merge order updated: pillar 4 commit `2b0486c` first, then this branch. Trial merge: 3 conflicts, 112 tests pass. No code change. |
| 2026-12-05 | v1: protected purchase (simulated escrow) with handshake, invite + handover codes, timeouts, disputes and a simulated mediator. Responsible rewards (points ledger, badges, levels, opt-in challenges). Smart payment reminders. 51 tests (1 is a post-merge check skipped alone). Trial merge with `feature/4-quality-security` verified: 112 tests pass together. |

## 0. The concept ("handshake")

The "handshake" is a **protected purchase** (escrow) for online shopping. A third party holds the buyer's money until the buyer gets the product, then releases it to the seller. This builds trust in e-commerce on both sides. The brief misread it as a payment-confirmation flow and wrongly mentioned "man in the middle", which is an attack. In the code it is called a **protected purchase / paiement protégé / escrow**, as in CLAUDE.md (dimension 2, "Escrow / protected transaction").

We kept the brief's useful security ideas inside the flow. The buyer **confirms the exact amount and reference** before funding (anti-tampering). The flow also has unique references, idempotency keys, append-only audit history, and single-use codes with attempt limits. **Everything is simulated: FinALL never holds money.**

## 1. What this branch adds

### New files (cannot conflict)
| Path | What |
|---|---|
| `prototype/backend/product_services/escrow/` | Protected purchase: `machine.py` (pure state machine + roles), `service.py`, `router.py`, `models.py` (`esc_*`), `schemas.py`, `texts.py` (FR/AR), `hooks.py` (listeners, notifier, language), `wallet.py` (simulated hold adapter), `auth.py`, `idempotency.py`, `db.py`, `config.py`, `util.py`, `dev_app.py` (escrow + rewards), `demo.py`, `README.md`, `requirements.txt` |
| `prototype/backend/product_services/rewards/` | Rewards + payment reminders: `rules.py` (visible rules, levels, challenges, FR/AR), `service.py` (engine), `reminders.py`, `router.py`, `models.py` (`rwd_*`), `schemas.py`, `hooks.py`, `auth.py`, `idempotency.py`, `db.py`, `config.py`, `util.py`, `README.md`, `requirements.txt` |
| `prototype/tests/product/usage/` | `conftest.py`, `test_esc_flow.py`, `test_esc_rules.py`, `test_rwd_engine.py`, `test_rwd_reminders.py`, `test_usage_integration.py` (runs only once dimension 4 is merged) |
| `prototype/database/migrations/esc_001_protected_purchase.sql` | 3 tables `esc_*` (generated from the models) |
| `prototype/database/migrations/rwd_001_rewards_reminders.sql` | 6 tables `rwd_*` (generated from the models) |
| `prototype/docs/merge-dimension-2.md` | This file |

### Shared files modified
| File | Change | If it conflicts |
|---|---|---|
| `.gitignore` (root, **new**) | Same lines as pillar 4's original `.gitignore` | **Conflicts with `main`** (verified): `main`'s copy was edited during the pillar 4 merge (it adds `.env.*` and a new comment). Keep **`main`'s version** (`git checkout --ours .gitignore`). It already contains every line of ours |
| `prototype/.env.example` | Same header + shared block as dimension 4, then a `Dimension 2` block | **Conflicts with `main`** (verified; `main` has the shared, Fineract and dimension 4 blocks). Keep both sides and one copy of the shared block |
| `prototype/docs/api-contracts.md` | Same header as dimension 4, then the section "Dimension 2" | **Conflicts with `main`** (verified). Keep both sections under one header |
| `prototype/backend/product_services/escrow/.gitkeep`, `rewards/.gitkeep` | Deleted (folders now have code) | If someone else also put code there, see decision 2 |

Nothing else changed: no `main.py`, no `mifos_integration/`, no `CLAUDE.md`, and no other team's folder.

## 2. Merge commands

```bash
git fetch origin
git checkout main && git pull origin main            # main already has pillar 4 up to v3 (b53dc5a)
git merge --no-ff origin/feature/4-quality-security  # brings pillar 4 v4 (2b0486c): no conflict (verified)
git merge --no-ff origin/feature/2-usage             # 3 conflicts (verified on main 5786f53):
git checkout --ours .gitignore                       #   .gitignore: keep main's version
# prototype/.env.example and prototype/docs/api-contracts.md: keep BOTH sides (delete the <<<<<<< ======= >>>>>>> lines)
git add .gitignore prototype/.env.example prototype/docs/api-contracts.md && git commit
python -m pytest prototype/tests/product/usage -q        # alone: 50 passed, 1 skipped; with dimension 4: 51 passed
python -m pytest prototype/tests/product -q              # with dimension 4: 112 passed
```
Dimension 4 must include commit **2b0486c** (v4: `notify_user` accepts `escrow_update`, `reward_earned`, `payment_reminder`). With an older version, notifications are dropped with a log line and nothing breaks.

## 3. Decisions to settle at merge time

| # | Topic | Who | What to decide |
|---|---|---|---|
| 1 | **Escrow roles and extra transitions** | product owner | CLAUDE.md asks to define the roles before building. They are defined in `escrow/machine.py` and the README: seller, buyer, system, mediator. We added transitions to CLAUDE.md's minimal list: `DELIVERED→DISPUTE` (wrong item after delivery), seller `refund`, `CREATED→CANCELLED/EXPIRED`, `FUNDED→REFUNDED` on delivery timeout, `DELIVERED→CONFIRMED` on buyer silence, and the handover code. Confirm or trim. |
| 2 | **Owner of pillar 2** | team | This branch fills `product_services/escrow` and `rewards`, which were empty on `main`. If the points 1–2 teammate also built rewards or escrow, keep one. The routes `/api/v1/escrow*`, `/api/v1/rewards*` and `/api/v1/payment-reminders*` would clash. The tables can't clash (`esc_`, `rwd_`). |
| 3 | **Point values, levels, challenges** | product owner | `rewards/rules.py`, version `rewards-rules-v1`. Changing values means bumping the version. Levels count habit families (2/3/5), not points. |
| 4 | **Real holds** | e-wallet integration | Does the wallet provider expose a hold/escrow capability? If yes, implement `WalletAdapter` in `mifos_integration/` and call `escrow.wallet.set_wallet(...)`. If not (the expected case), it stays **simulated**. Never invent Fineract endpoints. |
| 5 | **Failed/duplicate detection** | settled | No second detector: we reuse dimension 4 (`possible_duplicate` rule, `GET /security/transactions/{txn_id}`). Rewards ignore duplicate events by themselves. |
| 6 | **Payment reminders location** | team | Lives in the `rewards` package (pillar 2 "smart payment reminders"). Keep it there, or move it to a `payments` package later. The API paths don't change. |
| 7 | **Recurring payments, shared payments, QR** | product owner | Recurring payments are not built (they need wallet rails, so we remind only). Shared payments are not built. QR is covered by escrow's `share_payload` (a deep link for a QR, simulated). |

## 4. Wiring after the merge

### a) API gateway (`backend/api_gateway/app/main.py`)
```python
import escrow, rewards
escrow.configure(); rewards.configure()              # DATABASE_URL, or pass the shared SQLAlchemy engine
app.include_router(escrow.router)
app.include_router(rewards.router)
escrow.hooks.subscribe(rewards.on_escrow_change)     # completed protected purchase -> reward both sides
escrow.hooks.wire_notifications()                    # uses dimension 4 notify_user + get_user_language
rewards.hooks.wire_notifications()
```
The gateway auth middleware must set `request.state.user_id` (same as dimension 4). Outside dev, set `ESCROW_CODE_SECRET`, or `escrow.configure()` refuses to start.

### b) Database
Run `esc_001_protected_purchase.sql` and `rwd_001_rewards_reminders.sql` once on PostgreSQL. In dev, `init_db()` creates the tables. There are no foreign keys to other teams' tables.

### c) Wallet integration (Fineract adapter)
After each **final** transaction, send the same event you send to dimension 4 to `rewards.evaluate_transaction(TransactionEvent(...))` (or `POST /api/v1/rewards/evaluate` with `X-Internal-Token`). Extra fields are ignored. Send a reversal with the same `txn_id` and `status="reversed"`: points are taken back. It never raises.

### d) Other modules → `rewards.record_behavior(BehaviorEvent(...))`
| Module | When | `kind` / `ref` |
|---|---|---|
| Points 5–6 (savings goals) | a contribution to a goal | `savings_contribution` |
| Points 5–6 or 4 (thresholds) | a week ended under the user's limit | `budget_week_kept` |
| Point 5 (education) | lesson or quiz completed | `learning_completed`, `ref` = lesson id |
| Point 4 (security) | lock-screen privacy on, trusted contact added, quiet hours set, threshold created | `security_feature_enabled`, `ref` ∈ `lock_screen_privacy`, `trusted_contact`, `quiet_hours`, `spending_threshold` |

Never send data-sharing consent: it is refused on purpose, because consent must stay free.

### e) Scheduler (the daily-debrief job runner, or cron)
- `escrow.process_timeouts(session)` every 15 min (or `POST /api/v1/internal/escrow/process-timeouts`)
- `rewards.run_due_reminders(session)` daily at 08:00 Tunis (or `POST /api/v1/internal/payment-reminders/run`)

### f) Mobile (Mifos Pay)
Screens:
- protected purchase: create; share (QR from `share_payload`); join; detail with the `allowed_actions` buttons, `next_step` and the history; the buyer's handover code; dispute form
- rewards: points, level, badges, challenges, history, rules
- reminders list

Show **"Simulé"** on every hold, release and refund, and "les points ne sont pas de l'argent" on rewards.

## 5. Environment variables
```
ESCROW_INTERNAL_TOKEN=<random>      REWARDS_INTERNAL_TOKEN=<random>
ESCROW_CODE_SECRET=<random>         # required outside dev
ESCROW_MAX_AMOUNT=2000.000  ESCROW_FUND_HOURS=48  ESCROW_DEFAULT_DELIVERY_DAYS=7  ESCROW_MAX_DELIVERY_DAYS=30
ESCROW_CONFIRM_DAYS=3  ESCROW_MAX_OPEN_PER_USER=20  ESCROW_MAX_CODE_ATTEMPTS=5  REWARDS_MAX_REMINDERS_PER_USER=20
```
Shared with every module: `FINFORALL_ENV`, `DATABASE_URL`, `FINFORALL_DEV_TOKENS`. There are no new Python dependencies (same as dimension 4).

## 6. Post-merge checklist
- [ ] `python -m pytest prototype/tests/product -q`: everything passes (112 with dimensions 2 + 4)
- [ ] `test_usage_integration.py` ran (not skipped): protected purchase notifications show up in `/api/v1/notifications`
- [ ] `python -m escrow.demo` (from `backend/product_services`) prints the full story
- [ ] Gateway `/docs` lists the escrow, rewards and payment-reminders routes, with no duplicate paths
- [ ] The scheduler runs `process_timeouts` and `run_due_reminders`
- [ ] Decisions 1–7 are answered
- [ ] "Simulé" labels show on escrow screens, and "not money" shows on rewards

## 7. Known limitations
- Holds, releases, refunds and the mediator are **simulated**. There are no fees, no shipping integration and no real dispute team.
- The rewards catalogue is static (v1). No partner vouchers or redemption yet (**planned**).
- "Mark paid" on reminders is self-reported, so it never earns points (only verified events do).
- Challenge progress uses rewards earned after joining. A reversal after a challenge is completed doesn't take back the bonus.
- In-process hooks, no broker. A hook failure is logged and never undoes a transition.

## 8. Brief coverage (pillar 2 catalogue)
| Brief feature | Status here |
|---|---|
| Financial behavioral rewards (first payment, bill, saving, budget, education, security) | **implemented** (`rewards`) |
| Progressive financial independence (Beginner → Independent) | **implemented**, optional, based on habits not wealth |
| Smart payment reminders | **implemented** (reminders only) |
| Secure transaction handshake (clarified: protected purchase) | **implemented, simulated** (`escrow`) |
| QR payments | **simulated**: `share_payload` for a QR to join a protected purchase |
| Failed/duplicate transaction detection | reused from dimension 4 (decision 5) |
| Recurring payments, shared payments | **planned**: need wallet rails or a product decision |

## 9. Cleanup reminder: delete the stand-ins once the real pieces exist

Never leave a stand-in next to the real thing. Duplicate files or a second backend look fake in a demo.
Do this right after the merge and again before the demo.

| When this exists on `main` | Delete / replace |
|---|---|
| The real API gateway (`backend/api_gateway/app/main.py`) includes the routers | Delete `escrow/dev_app.py` (and `notifications/dev_app.py` from dimension 4). Remove the `uvicorn escrow.dev_app:app` line from `escrow/README.md` |
| The gateway auth middleware sets `request.state.user_id` | Don't use `FINFORALL_DEV_TOKENS` in the demo (it only works with `FINFORALL_ENV=dev`), or replace `get_current_user_id` with the gateway's dependency |
| A shared DB engine / settings in the gateway | Call `escrow.configure(engine)` / `rewards.configure(engine)` with it. Delete any local `finforall_usage_dev.db` |
| A shared helper module agreed by the team (auth, db, config, idempotency) | Delete the per-package copies (`auth.py`, `db.py`, `config.py`, `util.py`, `idempotency.py` in `escrow/` and `rewards/`) and import the shared one |
| A real hold capability from the wallet provider (through `mifos_integration/`) | Replace `SimulatedWallet` with `escrow.wallet.set_wallet(real_adapter)`. Remove the "simulated" label only from what became real |
| Seed data in Fineract + the adapter sending real events | Keep `escrow/demo.py` only as a labelled synthetic demo, or delete it if the real demo flow replaces it |

Before the demo, check:
- `git status --ignored` shows nothing (no `*.db`, no `__pycache__`).
- `git worktree list` shows one checkout.
- There are no duplicate folders or copied repos.
