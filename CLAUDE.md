# FINFORALL — CLAUDE.md

Hackathon prototype for financial inclusion: an enhanced **e-wallet** plus an inclusion-services and AI layer. Runs locally, uses synthetic data, and moves **no real money**. This is not a production or regulated financial system.

> If the code, branch, or API spec differs from this file, **trust the evidence, report the discrepancy, then ask** before changing the design.

---

## 1. Vision (keep it in mind for every change)

- **Principle: change the system, not the person.** Exclusion comes from how systems record and assess people's lives, not only from low income.
- **Barriers:** Trust · Data visibility (informal, seasonal, or cash income) · Control and autonomy.
- **Never:** shame users, push credit, treat formal employment as the only valid income, or treat a short history as proof of unreliability.
- Every feature must name the **barrier** it addresses and its **inclusion dimension**. "It uses AI" is not a justification.

## 2. Stack and boundaries

| Layer | Tech | Owns |
|---|---|---|
| Mobile | **Mifos Pay** (Kotlin Multiplatform / Compose) | Wallet UI. Follow upstream conventions and keep changes isolated |
| Ledger | **Apache Fineract** (REST only) | **Source of truth**: accounts, balances, transactions |
| Backend | **FastAPI** | FINFORALL workflows, Fineract adapter, USSD, events |
| AI | Separate module in backend | Categorization, Copilot, debrief, forecasting |
| DB | **PostgreSQL** | Derived and app data only |

Hard rules:
- Never read or write Fineract's DB directly. Never duplicate the ledger. Never store a second authoritative balance.
- All Fineract calls from FINFORALL backend code go through `backend/mifos_integration/`. **Only exception:** Mifos Pay keeps its native upstream Fineract calls for core wallet screens (login, balance, transfers, history). Never invent Fineract endpoints, fields, or config; verify them against the running API or official spec.
- Don't couple AI to Kotlin UI code.
- Don't use Redis, Qdrant, Kafka, or RabbitMQ unless a demonstrated need is explained first.
- Backend folders use underscores (`api_gateway`, `ai_engine`, `mifos_integration`, `product_services`) because they are Python packages of **one** FastAPI service.
- External services: a USSD aggregator **sandbox** is accepted for testing (the web simulator page stays the default). Push services (e.g. ntfy) are **not** accepted: alerts are in-app only (`GET /notifications`), labelled simulated.
- Derived records store provenance: source txn/event IDs, rule/model + version, timestamp, confidence, and `simulated` flag.
- Don't name, integrate with, or copy the branding of any commercial wallet provider. Use generic terms: e-wallet, digital wallet, user, merchant.

## 3. Features (6 dimensions, fixed unless the product owner approves a change)

| # | Dimension | Feature | Key constraints |
|---|---|---|---|
| 1 | Access | **USSD simulator** | Label as **simulated** (no telecom). ~182 chars/screen, ≤4–5 steps, session TTL. `CON`/`END` responses; fields `sessionId, phoneNumber, serviceCode, text` (e.g. `2*98123456*50`). PIN check with no real PIN stored, max 3 attempts, low limits, receipt. Uses the same backend services as the app |
| 2 | Usage | **Rewards** | Visible rules, idempotent issuance, tracked separately from the ledger, never implied to be cash |
| 2 | Usage | **Escrow / protected transaction** | Simulated state machine only; no real custody, and never call it "man in the middle". `CREATED→FUNDED→DELIVERED→CONFIRMED→RELEASED`; `FUNDED→DISPUTE→REFUNDED`; timeouts. Explicit transition validation, actor permissions, idempotency, audit history. Define roles (creator, funder, delivery, confirm, dispute, release) before building |
| 3 | Fit | **Insurance discovery** | Informational only, explicit consent before personalization, explain why each option is shown. No pricing or underwriting, no inferred sensitive traits, no penalty for sparse history. Label offers as simulated |
| 4 | Quality/safety | **Notifications + spending thresholds** | User sets the thresholds. Async side effect: a notification failure must never fail a payment. SMS/push labelled simulated |
| 5 | Education | **Assistant + daily debrief** | French and Arabic; Tunisian Derja is **experimental**. Non-judgmental. Says "insufficient data" instead of inventing a profile |
| 6 | Autonomy | **Spending tracker + savings goal** | Categories, weekly/monthly summaries, explainable and correctable categories, actual vs estimate clearly separated |

**Community feature: Circles** (decided 2026-12-05). The circle creator picks a mode: **rotating pot** (tontine-style, one member receives the pot each round) or **shared savings goal**. Simulated and tracked outside the ledger. Participation is voluntary, visibility rules are clear, and group history is never used as a credit or insurance signal.

**Feature decisions (2026-12-05):** USSD v1 menu = `1` balance · `2` send money · `0` language (FR/AR); the daily debrief is in the app only · Escrow roles = buyer, seller, admin/mediator · Rewards v1 = points for saving toward a goal · Alerts v1 = large single transaction, low balance · Insurance = info-only simulated catalog after consent. Full log: `specs/roadmap/roadmap.md`.

## 4. AI rules

- **Initial scope:** rule-based categorization (allow `uncategorized`), deterministic summaries, and a grounded Copilot that explains them. Forecasting and anomaly detection come next. Derja voice and fraud detection are stretch goals.
- The LLM never invents balances, transactions, totals, or dates. All arithmetic runs in deterministic code.
- Copilot uses **allowlisted, user-scoped tools with validated arguments**. No generated SQL and no arbitrary Fineract calls.
- Give the model only the minimum data it needs. Answers state the period, currency, and data limitations, and separate observations, estimates, and recommendations.
- AI is **read-only**. It never moves money or changes account state. Anomaly signals only flag; they never block or reverse.

## 5. Events

Fineract txn completed → FINFORALL handler → (notifications | rewards | tracker updates). Side effects are retryable and **idempotent** (no duplicate rewards or alerts). Payment success never depends on them. An in-process dispatcher plus a DB outbox table is enough; document that limitation. The daily debrief runs as a scheduled job.

## 6. API (proposed; document it in `docs/api-contracts.md`)

```
GET  /health
GET  /api/v1/insights/spending          GET  /api/v1/insights/cashflow
GET  /api/v1/transactions/categories    POST /api/v1/copilot/chat
GET  /api/v1/notifications              POST /api/v1/notifications/preferences
POST /api/v1/spending-thresholds        POST /api/v1/ussd
POST /api/v1/rewards/evaluate           GET  /api/v1/rewards
POST /api/v1/escrow                     GET  /api/v1/escrow/{id}
POST /api/v1/escrow/{id}/transition     GET  /api/v1/daily-debrief
POST /api/v1/savings-goals              GET  /api/v1/savings-goals
```
Requirements: schema validation, auth plus backend ownership checks (never trust a client-supplied user ID), consistent errors and status codes, pagination, consistent datetimes, currency **TND** (shown as `DT`), idempotency keys on retryable writes. Mark each endpoint as functional, mocked, or simulated. Add Circles endpoints only after the community feature is selected.

## 7. Layout (target; create folders only when needed)

```
prototype/
├── mobile/mifos-pay/        # upstream (github.com/openMF/mifos-pay); submodule vs clone = OPEN
├── backend/
│   ├── api_gateway/app/{main.py,routes,schemas,services,middleware}
│   ├── mifos_integration/{client,accounts,transactions,users}.py
│   ├── ussd/
│   ├── product_services/{notifications,rewards,escrow,spending_tracker,circles*}
│   └── ai_engine/{financial_copilot,transaction_categorization,spending_prediction,anomaly_detection,common}
├── data/{raw,processed,synthetic}   database/{migrations,schemas}
├── infrastructure/{docker-compose.yml,config}
├── tests/{api,ai,product,integration}
├── docs/{architecture,api-contracts,setup-guide}.md
└── .env.example
```
Don't commit the nested Mifos Pay repo as copied source. Verify its branch (initially `dev`), README, build steps, and license before relying on them.

## 8. Data

Use synthetic, labelled, reproducible seed data. Never mix it with real data. Cover: deposits and withdrawals, transfers, merchant payments, irregular and seasonal income, refunds and reversals, duplicate-looking transactions, empty or short histories, spending spikes, recurring payments, and failed or pending events.
Personas are test scenarios, not stereotypes: **Baya** (seasonal farm worker, Kairouan), a farmer or small producer, and circle members if Circles is chosen.
Research figures (e.g. World Bank Tunisia 2024 account ownership, 26.6% women vs 49.6% men) are **unverified leads**. Check the source before using them in a pitch.

## 9. Security, privacy, fairness (non-negotiable)

- No secrets in git: commit `.env.example`, never `.env`. Use least-privilege creds. Never expose Fineract admin creds to the app or the LLM. Never log PINs or credentials.
- Authenticate and authorize every user-specific endpoint.
- Get consent before personalization, explain what data is used, keep only what the feature needs, and let users withdraw consent.
- Group data is aggregated and anonymized with a minimum group size. Members never see each other's details without explicit permission.
- No gender-based eligibility and no inferred sensitive traits. Don't equate a payslip, collateral, or long history with worth. Explain recommendations in plain language.

## 10. Plan

**First vertical slice:** synthetic data in Fineract → Mifos Pay shows the wallet → backend fetches transactions → deterministic categorize and aggregate → `/insights/spending` → Mifos Pay shows insights. *Build the Copilot only after this works.*

- **P0:** Mifos Pay + Fineract running locally, seed data, FastAPI, tracker and summaries, grounded Copilot and debrief, USSD simulator
- **P1:** notifications, thresholds, categorization, simple rewards
- **P2:** escrow demo, community feature (once confirmed), insurance discovery
- **P3:** forecasting, anomaly detection, Derja voice, real telecom/SMS/payment integrations

**Days:** D1 infrastructure, seed data, auth, `/health`, read transactions · D2 aggregation, Copilot, debrief, USSD, then P1 · D3 UI integration, edge cases, simulated-feature labels, demo polish.
**Demo:** wallet → synthetic history → tracker summary → Copilot answer → threshold alert → USSD flow and receipt → (escrow or community feature if time allows).

## 11. Working rules

0. We use **spec-driven development**: read `specs/mission/`, `specs/techstack/` and `specs/roadmap/` first, and only implement a roadmap item that has a feature spec in `specs/features/` (see `specs/README.md`).
1. Read this file and the relevant README, then inspect the actual code, versions, and API spec before changing anything.
2. Don't add features, change the six dimensions, or pick the community feature without asking.
3. Before implementing a feature, state: barrier/dimension · owning layer · data and its source · API contract · security/consent/failure handling · tests.
4. Make small, testable changes and add tests for meaningful behavior. Choose the simplest working option.
5. Explain the need before adding any new dependency or piece of infrastructure.
6. Update the docs and `.env.example` whenever contracts or config change.
7. Label every feature **implemented / simulated / planned**. Never present a simulation as a real integration.
8. Ask about product-level ambiguity. For low-risk details, state an assumption and proceed.
9. After substantial work, summarize: files changed, behavior, tests run, limitations, next steps.

## 12. Open decisions (don't treat as settled)

Branding (FINFORALL vs FINALL) · Mifos Pay submodule vs clone · Fineract version, tenant, and deploy method · AI model/provider · Redis/Qdrant need · Derja text vs voice · which notifications are real vs simulated · how rewards and escrow are backed · insurance as info-only · which screens live in Mifos Pay vs a separate UI.

**Default stance:** local, synthetic, privacy-first · Mifos Pay + Fineract + FastAPI · read-only AI · deterministic insights · grounded Copilot · USSD simulator · no real money, underwriting, or telecom.
