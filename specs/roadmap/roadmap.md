# Roadmap — FINFORALL

> **Spec-Driven Development (SDD) constitution, file 3 of 3.**
> This file says **what** we build and **in which order**. Each item becomes one feature spec, one branch and one PR.
> Status: `planned` → `spec-ready` → `in-progress` → `in-review` → `done`. Feature labels: implemented / simulated / mocked.
> **Before starting an item: put your name in "Owner" and push that change first**, so two people never build the same thing.

---

## ▶ Current focus — Fit (dimension 3), first feature

Spec: [`specs/features/fit-insurance-discovery.md`](../features/fit-insurance-discovery.md). Covers 4.2, 5.16, 5.17 and the adapted 5.15 / 5.18.
Tasks F1–F7 and owners are in the spec. **Stage A + web screen done**: catalog, compare, consents, suggestions, feedback, and a FR/AR demo screen at `/demo/` (stand-in for Mifos Pay; screen location is open decision D5). **B1 PostgreSQL ✅ and B2 activity from Fineract ✅.** Next: C1 Mifos Pay screen (needs the submodule + JDK), D1 heads-up.

## Phase 0 — Foundation (Day 1) · P0

| # | Item | Depends on | Owner | Status |
|---|---|---|---|---|
| 0.1 | Docker Compose: Fineract + PostgreSQL + `.env.example` | — | | planned |
| 0.2 | Mifos Pay running against local Fineract | 0.1 | | planned |
| 0.3 | Synthetic seed generator (fixed seed, personas, edge cases) loaded via Fineract REST | 0.1 | | done (`generate_seed.py`, `mifos_integration/seed_loader.py`) |
| 0.4 | FastAPI skeleton: `/health`, auth (simulated demo tokens), error envelope, pagination, idempotency store — `backend/api_gateway/app/` | — | | in-review |
| 0.5 | Read-only Fineract adapter (accounts, transactions), endpoints verified | 0.1, 0.4 | | in progress (`client.py`, `transactions.py`: savings transactions done) |
| 0.6 | First DB migration: users/ownership, derived categories + provenance, outbox | 0.1 | | in progress (001 Fit tables, 002 user → account map; outbox pending) |

**Exit check:** seeded wallet visible in Mifos Pay, backend returns that user's transactions.

## Phase 1 — First vertical slice + core features (Day 2) · P0

| # | Item | Dimension | Depends on | Owner | Status |
|---|---|---|---|---|---|
| 1.1 | Rule-based categorization (versioned, `uncategorized`, user correction) | Autonomy | 0.5, 0.6 | | in progress (rules v1 done; user correction pending) |
| 1.2 | Spending tracker + savings goals: `/insights/spending`, `/insights/cashflow`, `/savings-goals` | Autonomy | 1.1 | | planned |
| 1.3 | Grounded Copilot (allowlisted read-only tools, FR + AR) | Education | 1.2 | | planned |
| 1.4 | Daily debrief (scheduled job) | Education | 1.2 | | planned |
| 1.5 | USSD simulator — **simulated**. Menu v1: **1 Check balance**, **2 Send money** (`2*phone*amount` → confirm → PIN → receipt), **0 Language** (FR/AR; Arabic screens ≈70 chars). CON/END, 182 chars, ≤5 steps, TTL, 3 PIN attempts, low limits | Access | 0.5 | | planned |

**Exit check:** correct totals per persona, Copilot answers grounded questions, USSD transfer ends with a receipt.

## Phase 2 — Engagement and safety (Day 2, if time) · P1

| # | Item | Dimension | Depends on | Owner | Status |
|---|---|---|---|---|---|
| 2.1 | Event dispatcher + outbox | — | 0.6 | | planned |
| 2.2 | Notifications + thresholds (**in-app only**, simulated; no push service). Alerts v1: **large single transaction > X DT**, **low balance < X DT** (balance read from Fineract, never stored) | Quality / safety | 2.1 | | planned |
| 2.3 | Rewards (visible rules, idempotent, not cash). Rule v1: points for **saving toward a goal** (deposit to goal, milestones) | Usage | 2.1 | | planned |

## Phase 3 — Integration and demo (Day 3)

| # | Item | Depends on | Owner | Status |
|---|---|---|---|---|
| 3.1 | Insights screen in Mifos Pay | 1.2 | | planned |
| 3.2 | Edge-case tests (empty/short history, pending/failed, duplicates, reversals) | 1.x | | planned |
| 3.3 | "Simulated" labels in UI and API docs | all | | planned |
| 3.4 | Docs: architecture, API contracts, setup guide, README | all | | planned |
| 3.5 | Demo rehearsal | all | | planned |

## Phase 4 — Later · P2 / P3

| # | Item | Dimension | Note |
|---|---|---|---|
| 4.1 | Escrow state machine (simulated) | Usage | Roles: **buyer** (create, fund, confirm, dispute), **seller** (mark delivered), **admin/mediator** (resolve dispute → REFUNDED or RELEASED); system handles timeouts |
| 4.2 | Insurance discovery — **spec-ready, current focus** | Fit | **Info-only simulated catalog** (e.g. crop, health, phone), shown only after consent, with "why you see this". No pricing/underwriting |
| 4.3 | **Circles** | Community | Creator picks mode: **rotating pot** (tontine) or **shared savings goal**. Voluntary, simulated, tracked outside the ledger, group history never used for credit/insurance |
| 4.4 | Forecasting, anomaly flags (flag only) | Autonomy / safety | P3 |
| 4.5 | Derja voice, real telecom/SMS/payment integrations | Access | P3 |

## Phase 5 — Feature backlog (team brainstorm, 2026-12-05)

Verdict: ✅ fits as is · ⚠️ adapted to respect `CLAUDE.md` rules · ❌ out of scope for the prototype.
Each item still needs a feature spec in `specs/features/` before code. Claim it with the Owner column like any other item.

### Access

| # | Idea | Verdict | How we build it | Prio | Owner |
|---|---|---|---|---|---|
| 5.1 | Voice banking | ⚠️ | Part of the Derja voice stretch goal; read-only actions first (balance, debrief) | P3 | |
| 5.2 | Offline mode | ⚠️ | Prepare a **draft** offline, confirm and send only when online (a queued payment risks double-spend). Needs Mifos Pay changes | P3 | |
| 5.3 | Beginner / simplified mode | ✅ | Mifos Pay screen showing only balance, send, history, goal | P2 | |
| 5.4 | Accessibility mode (large text, contrast, screen reader) | ✅ | Compose accessibility settings on FINFORALL screens | P2 | |
| 5.5 | Assisted access (trusted helper) | ⚠️ | Helper can **prepare**, the owner always confirms with their own PIN; consent, revocable, audited. No shared PIN | P3 | |
| 5.6 | Context-aware adaptive UI | ⚠️ | Later combination of 5.3 + 5.4 + USSD; no device tracking | P3 | |

### Usage

| # | Idea | Verdict | How we build it | Prio | Owner |
|---|---|---|---|---|---|
| 5.7 | Healthy-behaviour rewards | ⚠️ | **Points only** — no cashback, vouchers, fee cuts or partner discounts (rewards are never cash). New rules: first digital transaction, regular saving, budget respected, education challenge, security feature enabled. Never reward spending more | P2 | |
| 5.8 | Levels (Beginner → Explorer → Smart user → Independent) | ✅ | Based on behaviours, not amounts; no ranking between users, never shaming | P2 | |
| 5.9 | **Secure transaction handshake** | ✅ | For transfers our backend starts (USSD send, escrow, circles): unique reference → show recipient name + exact amount → user confirms with PIN → idempotency key → verify final status through the adapter. Complements wallet auth, never replaces it. Name: "secure handshake" — **never "man in the middle"** | **P1** | |
| 5.10 | Recurring payments with explicit authorization | ⚠️ | Simulated schedule, explicit revocable consent, never started by AI | P3 | |
| 5.11 | Payment reminders | ✅ | In-app notification from user-set reminders | P2 | |
| 5.12 | Shared payments between friends | ⚠️ | Overlaps Circles — fold into 4.3 | P3 | |
| 5.13 | QR payments for small merchants | ⚠️ | Check first whether Mifos Pay already supports QR upstream | P3 | |
| 5.14 | Failed / duplicate transaction detection | ✅ | Deterministic rules on adapter data, **flag only**; seed data already contains duplicates | **P1** | |

### Fit

| # | Idea | Verdict | How we build it | Prio | Owner |
|---|---|---|---|---|---|
| 5.15 | Microinsurance marketplace with real insurers / subscriptions | ❌ | No real insurers, pricing or underwriting in the prototype. Covered by 4.2 (info-only simulated catalog) | — | |
| 5.16 | Insurance suggestions from transaction patterns — **in Fit spec** | ⚠️ | After explicit consent, only **non-sensitive** categories (transport, agriculture, small business, school). **Medical payments → health coverage is forbidden** (inferred sensitive trait). Always "why you see this" | P2 | |
| 5.17 | Financial emergency detection — **in Fit spec (F7)** | ⚠️ | No "financial pressure" profile. Instead an opt-in, neutral **cash-flow heads-up** from deterministic cashflow (balance trending low) with budgeting tips | P3 | |
| 5.18 | Financial services marketplace incl. microcredit | ❌ | Conflicts with "never push credit" and no real partners | — | |
| 5.18b | Bank partnership to propose loans (e.g. a named bank) | ❌ | No loan offers, no eligibility judgement, no bank names or branding, no automatic data sharing. Replaced by 5.25–5.28 | — | |
| 5.25 | **Financial passport** | ✅ | User-generated summary of **their own** history (monthly income incl. seasonal/cash-in, regular payments, savings progress, months of wallet use) as PDF / QR. **The user** decides to show it to any bank or microfinance institution; no automatic sharing, no score. Barrier: data visibility. Reuses consents + tracker | P2 | |
| 5.26 | Understand a loan before you sign | ✅ | Plain-language explainer + calculator ("X DT × N months = total paid back"), questions to ask the lender. Information only | P2 | |
| 5.27 | Save first | ✅ | Shows how the savings goal could cover a need ("20 DT/week → 300 DT in 15 weeks") | P2 | |
| 5.28 | Generic credit-type cards | ⚠️ | Microfinance, bank loan, savings circle compared on fees, conditions and risks — no brand names, no offers. Same pattern as the insurance catalog | P3 | |

### Quality and safety

| # | Idea | Verdict | How we build it | Prio | Owner |
|---|---|---|---|---|---|
| 5.19 | Notification on every transaction (amount, recipient, status, balance) | ✅ | User-enabled option in 2.2; balance read live from Fineract, never stored | P2 | |
| 5.20 | Daily / weekly / monthly / max-single thresholds | ✅ | Extends 2.2; **warn only, never block** | P2 | |
| 5.21 | Anomaly detection / risk score | ⚠️ | **Flag only — never block or hold a payment.** Explainable rules (amount, frequency); no device or location data (minimal data); no fake calibrated score | P3 | |
| 5.22 | Emergency freeze | ⚠️ | User-initiated, simulated: freezes transfers **our backend** starts (USSD, escrow). Freezing in Fineract only if its API supports it — verify, don't invent | P2 | |
| 5.23 | Trusted contact alert | ✅ | Opt-in, contact consents too, alert only, minimal details, no account access | P3 | |
| 5.24 | Human-readable transaction history | ✅ | Deterministic explanation per transaction (where, status, fees only if Fineract reports them); the Copilot may rephrase | **P1** | |

## Suggested split for 5 people

| Person | Area |
|---|---|
| 1 | Infra + Fineract + seed data (0.1, 0.3, 0.6) |
| 2 | Backend skeleton + adapter + API contracts (0.4, 0.5) |
| 3 | Categorization + tracker + savings (1.1, 1.2) |
| 4 | AI: Copilot + debrief (1.3, 1.4) |
| 5 | Mobile + USSD (0.2, 1.5, 3.1) |

P1 items (2.x) go to whoever finishes first. Adjust names in the tables above.

## Decisions log

| Date | Decision |
|---|---|
| 2026-12-05 | Community feature = **Circles**, both modes (rotating pot / shared goal), creator chooses |
| 2026-12-05 | USSD v1 menu = check balance + send money |
| 2026-12-05 | Escrow roles = buyer, seller, admin/mediator |
| 2026-12-05 | Rewards v1 = saving toward a goal only |
| 2026-12-05 | Alerts v1 = large single transaction, low balance |
| 2026-12-05 | Insurance = info-only simulated catalog with consent (P2) |
| 2026-12-05 | Architecture diagram adopted: `prototype/docs/architecture.drawio` |
| 2026-12-05 | Backend folders renamed to underscores — one FastAPI service |
| 2026-12-05 | Mifos Pay keeps native Fineract calls for wallet screens (only exception to the adapter rule) |
| 2026-12-05 | USSD v1 menu updated: balance, send, language (FR/AR). Debrief in app only |
| 2026-12-05 | External: USSD aggregator sandbox accepted; push service (ntfy) not accepted — alerts in-app |
| 2026-12-05 | **First feature = Fit (pillar 3)**: catalog, consent-based suggestions, comparison, cash-flow heads-up. Spec `specs/features/fit-insurance-discovery.md` |
| 2026-12-05 | Bank-loan proposal rejected ("never push credit"); replaced by financial passport (5.25), loan explainer (5.26), save first (5.27), credit-type cards (5.28). A real bank/MFI partnership is a post-hackathon step |
| 2026-12-05 | CI added: pytest runs on every pull request; `main` must be protected on GitHub |
| 2026-12-05 | Team brainstorm added as backlog (Phase 5) with verdicts; ❌ items out of prototype scope |
| — | AI provider: **still open** ("we will see"). Build deterministic layers + templates first |
