# FINFORALL Prototype: Implementation Plan

> Source of truth for scope and rules: [`../CLAUDE.md`](../CLAUDE.md). If this plan and CLAUDE.md disagree, CLAUDE.md wins.
> Status labels: **planned**, **implemented**, **simulated**, **mocked**. Every item below starts as **planned**.

---

## 0. Decisions to make before Day 1

| # | Decision | Blocks | Default if no answer |
|---|---|---|---|
| D1 | Mifos Pay: git submodule or clone | `mobile/` setup | Submodule pinned to a commit on `dev` |
| D2 | Fineract version, tenant, and deploy method | `infrastructure/docker-compose.yml`, adapter | Official Docker image, `default` tenant (check against the running API) |
| D3 | AI model and provider | Copilot, debrief | None. Build the deterministic layers first |
| D4 | Community feature | `product_services/circles` | **Decided 2026-12-05: Circles** (rotating pot or shared goal) |
| D5 | Which screens go in Mifos Pay and which go in a separate UI | Day 3 UI work | Insights screen in Mifos Pay |
| D6 | Branding (FINFORALL or FINALL) | Docs and demo | FINFORALL |

---

## 1. Folder map (what goes where)

```
prototype/
├── mobile/mifos-pay/              upstream wallet app (D1). Keep FINFORALL screens isolated
├── backend/
│   ├── api_gateway/app/           FastAPI app: routes, schemas, services, middleware (auth, errors, idempotency)
│   ├── mifos_integration/         ONLY place that calls Fineract (client, accounts, transactions, users)
│   ├── ussd/                      USSD simulator: session state machine and CON/END rendering
│   ├── product_services/          notifications, rewards, escrow, spending_tracker
│   └── ai_engine/                 categorization, copilot, prediction, anomaly, common (prompts, tool registry)
├── data/synthetic/                reproducible seed generator and persona fixtures
├── database/{migrations,schemas}  PostgreSQL: derived and app data only, never balances
├── infrastructure/                docker-compose (Fineract, Postgres, backend) and config
├── tests/{api,ai,product,integration}
└── docs/                          architecture, api-contracts, setup-guide
```

---

## 2. Phases and days

### Day 1: infrastructure and data (P0)
1. **Infra:** set up `docker-compose.yml` with Fineract and PostgreSQL, and write `.env.example` with keys only.
2. **Mifos Pay:** fetch it per D1. Check its branch, README, build steps and license, then run it against local Fineract.
3. **Seed data:** write a deterministic generator (fixed seed) in `data/synthetic/`. Use personas such as Baya (seasonal, Kairouan) and a small producer. Cover every edge case in CLAUDE.md §8. Load it through the Fineract REST API only.
4. **Backend skeleton:** set up the FastAPI app with `GET /health`, auth middleware, a standard error envelope, pagination, and the idempotency-key middleware.
5. **Fineract adapter:** write a read-only client in `mifos_integration/` for accounts and transactions. Check every endpoint against the running API and log the checks in `docs/api-contracts.md`.
6. **DB:** write the first migration, covering users and ownership mapping, derived categories with provenance fields, and the outbox table.

**Exit check:** the seeded wallet shows in Mifos Pay, and the backend returns that user's transactions.

### Day 2: insights, AI, USSD (P0, then P1)
7. **Categorization (rule-based):** use versioned rules, allow `uncategorized`, and let the user correct a category. Store provenance.
8. **Spending tracker and savings goals:** write deterministic weekly and monthly aggregates, keeping actual and estimate apart. Expose `/insights/spending`, `/insights/cashflow`, `/transactions/categories` and `/savings-goals`.
9. **Copilot:** use an allowlisted tool registry (user-scoped, validated args, read-only). Answers state period, currency (DT) and data limits, and say "insufficient data" when the data doesn't support an answer. Support French and Arabic.
10. **Daily debrief:** run it as a scheduled job built on the same aggregates. Expose `/daily-debrief`.
11. **USSD simulator:** support CON/END, ~182 chars per screen, at most 5 steps, a session TTL, a 3-attempt PIN check with no real PIN stored, low limits, and a receipt. It calls the same services as the app.
12. **P1, if time allows:**
    - **Event dispatcher:** an in-process dispatcher with the outbox table.
    - **Notifications and thresholds:** simulated SMS and push, idempotent, never blocking a payment.
    - **Rewards:** visible rules, idempotent, separate from the ledger.

**Exit check:** `/insights/spending` returns correct totals for every persona, the Copilot answers grounded questions, and a USSD transfer completes with a receipt.

### Day 3: integration and demo
13. Show the insights in Mifos Pay (per D5).
14. Test edge cases: empty and short histories, pending and failed events, duplicates and reversals.
15. Add a **simulated** label to every feature that needs one, in the UI and the API docs.
16. Finish the docs (architecture, API contracts with functional/mocked/simulated status, setup guide) and update `prototype/README.md`.
17. Rehearse the demo: wallet → history → tracker → Copilot → threshold alert → USSD receipt, then escrow if it's ready.

### Later
- **P2:** escrow state machine, insurance discovery (info-only, with consent), and the community feature once D4 is decided.
- **P3:** forecasting, anomaly flags (flag only), Derja voice, and real integrations.

---

## 3. Feature cards (CLAUDE.md §11.3)

| Feature | Barrier / dimension | Layer | Data source | Endpoints | Safety and failure | Tests |
|---|---|---|---|---|---|---|
| Spending tracker + savings goal | Control / Autonomy | product_services + api_gateway | Fineract txns via adapter, plus derived categories | `/insights/*`, `/savings-goals` | Ownership check, actual vs estimate separated | Aggregation per persona, empty history |
| Categorization | Data visibility / Autonomy | ai_engine (rules) | Fineract txns | `/transactions/categories` | `uncategorized` allowed, user correction, provenance | Rule coverage, correction overrides |
| Copilot + debrief | Trust / Education | ai_engine | Aggregates only (minimum data) | `/copilot/chat`, `/daily-debrief` | Read-only tools, no generated SQL, no invented figures | Grounding: every figure matches the deterministic output |
| USSD simulator | Access | ussd | Same services | `/ussd` | Simulated label, PIN attempts, TTL, low limits | Session flow, 182-char limit, lockout |
| Notifications + thresholds | Trust / Quality-safety | product_services (async) | Txn events | `/notifications*`, `/spending-thresholds` | Failure never fails payment, idempotent | Duplicate event gives one alert |
| Rewards | Trust / Usage | product_services | Txn events | `/rewards*` | Not cash, idempotent, visible rules | Replay gives no double issuance |
| Escrow (P2) | Trust / Usage | product_services | App DB state, simulated | `/escrow*` | Transition validation, roles, audit, timeouts | Every valid and invalid transition |
| Insurance discovery (P2) | Fit | product_services | Consented, minimal | TBD | Info-only, explains why, no inferred traits | Consent withdrawal |

---

## 4. Rules for every PR
- Fineract calls go only through `mifos_integration/`. Never read its DB, never store a balance.
- No new dependency or infrastructure without a written reason.
- No secrets in git. Don't log PINs or credentials.
- Write tests for meaningful behavior. Update `docs/api-contracts.md` and `.env.example` when contracts or config change.
- Write a summary after each piece of work: files changed, behavior, tests, limitations, next steps.

## 5. Definition of done (demo-ready)
- [ ] `docker compose up` brings up Fineract, Postgres and the backend from a clean clone, following `setup-guide.md`
- [ ] Seed data loads reproducibly
- [ ] The P0 features work end to end for at least two personas
- [ ] Every simulated feature is labelled in the UI and the docs
- [ ] The API contracts doc lists each endpoint as functional, mocked or simulated
- [ ] Tests pass under `tests/`
