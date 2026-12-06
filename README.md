# IncluMe (FINFORALL)

**A digital wallet that fits the lives of people the financial system usually leaves out.**

IncluMe is our hackathon prototype for financial inclusion in Tunisia. It takes the open-source
**Mifos Pay** wallet and adds services for people with seasonal, informal or cash income. Our main
persona is **Baya**, a seasonal farm worker in Kairouan.

Our principle: **change the system, not the person.** Many people are excluded because of how systems
record and judge their lives, not only because their income is low.

> ⚠️ **Prototype.** Everything runs locally, uses **synthetic (fake) data**, and moves **no real money**.
> Simulated features are labelled **"Simulé"** in the app. It is not a regulated financial service.

---

## Contents

1. [What it does](#what-it-does)
2. [Tech stack](#tech-stack)
3. [How the pieces fit](#how-the-pieces-fit)
4. [Repository map](#repository-map)
5. [Run it locally](#run-it-locally)
6. [Demo path (5 minutes)](#demo-path-5-minutes)
7. [What is real and what is simulated](#what-is-real-and-what-is-simulated)
8. [Rules we follow](#rules-we-follow)
9. [Known limitations](#known-limitations)

---

## What it does

Three barriers keep people out: **trust**, **visibility of their income** (informal, seasonal or cash),
and **control** over their money. Each feature targets one of six inclusion dimensions.

| # | Dimension | What the user gets |
|---|---|---|
| 1 | **Access** | A **USSD menu** for basic phones (balance, send money, language), accessibility settings, French / Arabic |
| 2 | **Usage** | A **protected purchase** (money held until delivery is confirmed), **rewards** for saving, payment reminders |
| 3 | **Fit** | An **insurance guide**: information only, personal suggestions only after consent, always with the reason |
| 4 | **Safety** | **Notifications**, **spending limits** the user sets, security alerts ("C'était vous ?"), fraud report |
| 5 | **Education** | **Cluli**, a mentor that explains your own numbers, a **daily debrief**, 9 money rules, a lab and a season game |
| 6 | **Autonomy** | A **spending tracker** with categories you can correct, **savings goals**, weekly check-in |
| + | Community | **Circles**: a rotating pot (tontine) or a shared savings goal (demo data for now) |

Cluli, our mascot, never judges, never pushes credit, and says "données insuffisantes" (not enough data)
instead of guessing.

---

## Tech stack

| Layer | Technology | What it does for us |
|---|---|---|
| **Mobile app** | **Kotlin Multiplatform + Compose Multiplatform** ([Mifos Pay](https://github.com/openMF/mifos-pay)), Koin, Ktor, kotlinx.serialization | The wallet app (Android first). Our IncluMe design system and every FINFORALL screen are added next to the upstream wallet screens |
| **Ledger** | **Apache Fineract 1.16** (REST API, Docker) | The **source of truth** for accounts, balances and transactions. We never touch its database directly |
| **Backend** | **Python 3 + FastAPI** (Pydantic, Uvicorn) | One service for all FINFORALL features: insights, USSD, notifications, rewards, protected purchase, insurance, mentor |
| **Fineract adapter** | Python (`backend/mifos_integration/`) | The only backend code allowed to call Fineract |
| **AI / insights** | Python (`backend/ai_engine/` + autonomy module) | Rule-based categories, deterministic totals and forecasts, a **grounded** mentor. An LLM (when configured) only rewords; it never computes numbers or moves money |
| **Database** | **PostgreSQL** (psycopg 3) or SQLite in dev | App data only (consents, alerts, goals...). **Never** balances |
| **Infrastructure** | **Docker Compose** | Fineract, its database, the app Postgres, Mailpit (local email for sign-up codes) |
| **Web demo pages** | HTML / CSS / JS served by the backend | USSD phone simulator, protection demo, autonomy lab |
| **Tests** | **pytest** (backend), Kotlin tests, Spotless + Detekt (mobile) | Behaviour tests per layer, formatting and lint |
| **Design** | **Figma** + the IncluMe design system | Paper background, black outlines, Bebas Neue + Noto Sans, the mascot Cluli |

**Currency:** Tunisian dinar, shown as `DT` with 3 decimals (e.g. `412,500 DT`).
**Languages:** French and Arabic (right-to-left). Tunisian Derja is experimental.

---

## How the pieces fit

```
          ┌─────────────────────────────┐
          │  IncluMe app (Mifos Pay)    │   Android emulator
          │  Kotlin Multiplatform       │
          └───────┬───────────────┬─────┘
   wallet screens │               │ FINFORALL screens
 (login, balance, │               │ (Bearer token)
 transfers)       ▼               ▼
   ┌──────────────────┐   ┌────────────────────────────┐
   │ Apache Fineract  │◄──│ FastAPI backend            │
   │ ledger :8090     │   │ :8000  /api/v1/...         │
   │ (source of truth)│   │ insights · USSD · alerts   │
   └──────────────────┘   │ rewards · escrow · mentor  │
                          └──────────┬─────────────────┘
                                     ▼
                          ┌────────────────────────────┐
                          │ PostgreSQL / SQLite        │
                          │ app data only, no balances │
                          └────────────────────────────┘
```

- A Fineract transaction triggers backend handlers (notifications, rewards, tracker). These side effects
  are **idempotent** and can never make a payment fail.
- The **USSD simulator** (web page) calls the same backend services as the app.

---

## Repository map

```
FINFORALL/
├── README.md                 ← you are here
├── CLAUDE.md                 ← product + engineering rules (read before contributing)
├── specs/                    ← spec-driven development: mission, tech stack, roadmap, feature specs
├── presentation/             ← pitch material
├── demo-video/               ← demo video material
└── prototype/
    ├── mobile/mifos-pay/     ← the app (git submodule, branch feature/inclume-ui)
    ├── backend/              ← FastAPI service
    │   ├── api_gateway/      ← app entry point, routes, middleware
    │   ├── mifos_integration/← Fineract client (the only code that calls Fineract)
    │   ├── ussd/             ← USSD session state machine
    │   ├── product_services/ ← notifications, rewards, escrow, autonomy, insurance...
    │   └── ai_engine/        ← categorization, mentor, forecasting
    ├── infrastructure/       ← docker-compose.yml, Fineract build, demo seed script
    ├── data/                 ← synthetic personas and transaction history
    ├── web-demo/             ← browser demo pages
    ├── tests/                ← pytest suites
    └── docs/                 ← setup guide, API contracts, architecture, mobile feature status
```

---

## Run it locally

Full details: [`prototype/docs/setup-guide.md`](prototype/docs/setup-guide.md).

### What you need

| Tool | Version |
|---|---|
| Docker Desktop | recent |
| Python | 3.11+ |
| JDK | 17 (for the app) |
| Android Studio + an emulator | recent |

### 1. Get the code

```bash
git clone --recurse-submodules https://github.com/mohamedkouki101/Finance_4ALL.git
cd Finance_4ALL/prototype
cp .env.example .env          # fill in random values. Never commit .env
```

### 2. Start the ledger (Fineract)

```bash
docker compose -f infrastructure/docker-compose.yml --env-file .env up -d --build
# wait until http://localhost:8090 is healthy, then load the synthetic history:
cd data/synthetic && python3 -m finforall_seed.load && cd ../..
```

### 3. Start the backend

```bash
cd backend
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export FINFORALL_ENV=dev FINFORALL_DEMO_ALERTS=1 \
       FINFORALL_DEMO_TOKENS="demo-baya:baya"
python -m uvicorn api_gateway.app.main:create_app --factory --port 8000
```

Check: <http://127.0.0.1:8000/health> answers `{"status":"ok"}`, and the API docs are at <http://127.0.0.1:8000/docs>.

Optional: give Baya some demo data (goals, reminders, protected purchases...):

```bash
python ../infrastructure/demo/seed_app_demo.py --base http://127.0.0.1:8000
```

### 4. Run the app

From `prototype/mobile/mifos-pay` (on Windows use `gradlew.bat`):

```bash
./gradlew :cmp-android:installProdDebug
adb shell pm grant org.mifospay android.permission.ACCESS_LOCAL_NETWORK   # once per install
```

Or open `prototype/mobile/mifos-pay` in Android Studio and run `cmp-android`.
The emulator reaches your PC at `10.0.2.2`, so the app finds Fineract on `:8090` and the backend on `:8000`.

---

## Demo path (5 minutes)

1. **Log in** as `baya` (synthetic persona) and enter the passcode.
2. **Accueil**: the balance, then the **"Mes services IncluMe"** tiles. Every feature is 2 taps away.
3. **Dépenses**: spending by category. "Réel" (actual) and "Estimation" are always shown apart.
4. **Daily debrief** (card on Accueil): facts, an estimate, one tip.
5. **Cluli** tab: ask "Combien j'ai dépensé cette semaine ?". The answer is built from real totals.
6. **Alertes** tab: a spending-limit alert and a "C'était vous ?" security alert.
7. **USSD**: open <http://127.0.0.1:8000/ussd-simulator>, send money with `2*…`. The receipt then appears in the app.
8. **Usage** tile: a protected purchase, then **Rewards**.
9. **Protection** tile: turn on "Pour toi" to see suggestions with the reason for each.
10. **Circles** tile: a tontine and a shared goal.

---

## What is real and what is simulated

| Part | Status |
|---|---|
| Wallet login, balance, history (Fineract) | **Working** (local ledger, synthetic data) |
| Spending tracker, debrief, mentor, lessons, lab, season game | **Working** (backend, deterministic) |
| Notifications, limits, security alerts, trusted contacts | **Working** (in-app only; SMS/push are **simulated**) |
| Protected purchase | **Simulated** custody (a state machine; no money is held) |
| Rewards | **Working**. Points are **not** money |
| Insurance | **Information only**, simulated catalog, no price, no underwriting |
| USSD | **Simulated** (web phone, no telecom network) |
| Circles | **Demo data** in the app (no backend yet) |
| AI mentor with an LLM | Optional. Without a key, Cluli gives prepared answers built from your real figures, labelled "sans IA" |
| Voice guidance, trusted helper, offline mode | **Planned** (shown as "Bientôt") |

Feature-by-feature status of the app: [`prototype/docs/mobile-features-status.md`](prototype/docs/mobile-features-status.md).

---

## Rules we follow

- **Fineract is the only source of truth for money.** We never copy balances or write to its database.
- **AI is read-only.** It never moves money or changes an account. All arithmetic is plain code.
- **Consent first.** Nothing is personalized without explicit, revocable consent, and we explain what data is used.
- **No shame, no credit push.** A short history is never treated as unreliability, and informal income counts.
- **No sensitive traits.** No gender-based eligibility, nothing inferred about health or family.
- **No secrets in git.** Only `.env.example` is committed.
- **Honest labels.** Every simulated feature says so.

---

## Known limitations

- **Emulator only.** The app reaches the backend at `10.0.2.2` (the emulator's view of your PC). A real
  phone would need a LAN address in the build, and the backend and Fineract would have to listen on the network.
- **Demo auth.** The app uses a dev token (`demo-baya`). Real sign-in with short-lived backend tokens is planned.
- **No LLM key by default**, so the mentor uses prepared, grounded answers. Derja falls back to Arabic.
- The desktop build crashes after login (upstream bug). Use Android.
- In-app text is French/Arabic pairs in code, not yet moved to resource files.

---

<p align="center">Built for financial inclusion by the Enactus SUPCOM team · synthetic data only · no real money</p>
