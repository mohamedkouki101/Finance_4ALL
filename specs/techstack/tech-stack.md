# Tech Stack — FINFORALL

> **Spec-Driven Development (SDD) constitution, file 2 of 3.**
> This file says **how** we build: the tools, the boundaries between layers and the rules every PR must respect.
> Adding a dependency or a piece of infrastructure = open a PR on this file first, with a written reason.

---

## 1. Layers and ownership

| Layer | Tech | Folder | Owns |
|---|---|---|---|
| Mobile | **Mifos Pay** (Kotlin Multiplatform / Compose) | `prototype/mobile/mifos-pay/` (submodule, branch `dev`) | Wallet UI. Follow upstream conventions, keep FINFORALL screens isolated |
| Ledger | **Apache Fineract** (REST only) | runs in Docker | **Source of truth**: accounts, balances, transactions |
| Backend | **FastAPI** (Python) | `prototype/backend/api_gateway/` | FINFORALL workflows, auth, errors, idempotency |
| Fineract adapter | Python | `prototype/backend/mifos_integration/` | **The only code allowed to call Fineract** |
| USSD | Python | `prototype/backend/ussd/` | Simulated USSD session state machine (`CON`/`END`) |
| Product services | Python | `prototype/backend/product_services/` | notifications, rewards, escrow, spending_tracker, circles |
| AI | Python module | `prototype/backend/ai_engine/` | categorization, copilot, prediction, anomaly, common |
| Database | **PostgreSQL** | `prototype/database/` | Derived and app data only — **never balances** |
| DB driver | **psycopg 3** (`psycopg[binary]`) | `backend/storage/` | Reason: plain SQL + migrations, no ORM needed for a few tables (added 2026-12-05) |
| Ledger runtime | **Apache Fineract 1.16.1**, built from the Apache release binary (pinned, SHA-512 checked) + its own postgres | `infrastructure/docker-compose.yml`, `infrastructure/fineract/` | Tenant `default`, plain HTTP on 127.0.0.1:8090 (local only), HTTP Basic, header `Fineract-Platform-TenantId`. Kept from `main` at the integration merge (2026-12-05), replacing the Docker Hub dev image |
| Infra | Docker Compose | `prototype/infrastructure/` | Fineract + Postgres + backend |
| Tests | pytest | `prototype/tests/{api,ai,product,integration}` | Behaviour tests per layer |

## 2. Hard boundaries (breaking these = PR rejected)

1. Never read or write Fineract's DB directly. Never duplicate the ledger or store a second authoritative balance.
2. All Fineract calls from our backend go through `mifos_integration/` (exception: Mifos Pay's native wallet calls to Fineract). Never invent Fineract endpoints or fields — verify against the running API or official spec.
3. AI is not coupled to Kotlin UI code. AI is **read-only**: it never moves money.
4. LLM never computes numbers — all arithmetic is deterministic code. Copilot uses allowlisted, user-scoped tools with validated args. No generated SQL.
5. No Redis, Qdrant, Kafka or RabbitMQ unless a demonstrated need is written down first.
6. Derived records store provenance: source txn/event IDs, rule/model + version, timestamp, confidence, `simulated` flag.

## 2b. External services

| Service | Status | Why |
|---|---|---|
| USSD aggregator sandbox | Accepted (testing only) | Test the real USSD protocol from a phone emulator; web simulator page is the default |
| Push service (ntfy or similar) | **Not accepted** | Alerts are in-app only via `GET /notifications`, labelled simulated |
| SMS (operator / 4G dongle) | P3 | Real telecom is out of scope |
| LLM provider | Open | See section 6 |

## 3. API conventions

- Base path `/api/v1`, plus `GET /health`. Full list and status (functional / mocked / simulated) in `prototype/docs/api-contracts.md`.
- Schema validation (Pydantic) on every request and response.
- Auth on every user-specific endpoint; ownership checked in the backend — never trust a client-supplied user ID.
- One error envelope and consistent status codes; pagination on lists; ISO-8601 datetimes.
- Currency **TND**, displayed as `DT`.
- Idempotency keys on retryable writes.

## 4. Events

Fineract txn completed → FINFORALL handler → notifications | rewards | tracker. In-process dispatcher + DB **outbox** table. Side effects are retryable and idempotent; payment success never depends on them. Daily debrief is a scheduled job.

## 5. Security and privacy

- No secrets in git: commit `.env.example`, never `.env`. Never log PINs or credentials.
- Fineract admin credentials never reach the app or the LLM.
- Consent before personalization; users can withdraw it. Keep only the data a feature needs.

## 6. Open technical decisions (do not treat as settled)

| Decision | Current default |
|---|---|
| Fineract version, tenant, deploy method | Official Docker image, `default` tenant |
| AI model / provider | Undecided ("we will see") — build deterministic layers and FR/AR templates first, keep the LLM behind one interface in `ai_engine/common/` |
| Mifos Pay submodule vs clone | Submodule pinned on `dev` |
| Screens in Mifos Pay vs separate UI | Insights screen in Mifos Pay |
| Derja: text vs voice | Text, experimental |

## 7. Git workflow (5-person team)

- `main` is always runnable. **Nobody pushes directly to `main`.**
- One branch per feature spec: `feature/<spec-name>` (e.g. `feature/ussd-simulator`).
- A PR must link its feature spec, pass tests, and be reviewed by at least one teammate.
- Update `prototype/docs/api-contracts.md` and `.env.example` in the same PR when contracts or config change.
- Rebase on `main` before opening the PR; keep PRs small.
