# Prompt for the mobile UI agent: show every FINFORALL feature in the app

> Copy everything below the line into the coding agent working on the Android app (Mifos Pay, Android Studio).

---

You are working on the FINFORALL hackathon app: the **Mifos Pay** wallet (Kotlin Multiplatform / Compose, in `prototype/mobile/mifos-pay`) plus our FastAPI backend (`prototype/backend`). Most FINFORALL features already work in the backend but **don't appear in the app yet**. Your job: make every feature below **visible and demo-able in the app**, as fast as possible. It's a hackathon judged mainly on the idea, so speed beats perfection.

## How to work (for each feature, in this order)

1. **Check** whether the app already shows it. If yes, check it really calls the backend and works.
2. **If missing, wire it** to the backend endpoint listed below. Most are ready: one screen and one API call each.
3. **If wiring fails or would take too long, hardcode it**:
   - put all fake data in **one file** (e.g. `DemoData.kt`), so it's easy to replace later;
   - show a small visible **"Démo"** badge on that screen;
   - never pretend money really moved: keep "simulé" labels.

   Hardcoded but honest is fine. Hidden fake data is not.
4. Don't touch the upstream Mifos Pay wallet screens (login, balance, transfers, history). They talk to Fineract directly, and a teammate is fixing the data. Add FINFORALL screens beside them: for example a "FINFORALL" tab or a home menu with one tile per pillar.
5. All new text in **French and Arabic** (Arabic right-to-left). Tone: simple and non-judgmental. Money in **DT** with 3 decimals (`12.500 DT`).
6. At the end, give me a table: feature → **wired** / **hardcoded** / **missing**, plus what's left.

## Backend: run it and call it

```powershell
cd prototype\backend
$env:FINFORALL_ENV="dev"
$env:FINFORALL_DEMO_TOKENS="demo-baya:baya,demo-sami:sami,demo-amine:amine,demo-nour:nour"
$env:USSD_GATEWAY_TOKEN="dev-gw"
$env:FINFORALL_DEMO_ALERTS="1"   # synthetic alerts for baya, so the Alertes tab is not empty (dev only)
python -m uvicorn api_gateway.app.main:create_app --factory --host 127.0.0.1 --port 8000
```

- Interactive docs with every route: http://127.0.0.1:8000/docs. Full contracts: `prototype/docs/api-contracts.md`.
- From the **Android emulator**, the PC is `http://10.0.2.2:8000`.
  - For a physical phone: run with `--host 0.0.0.0` and use the PC's Wi-Fi IP (demo only).
  - Plain HTTP needs a cleartext exception in the debug build (`network_security_config` or `usesCleartextTraffic`).
- Every user call needs `Authorization: Bearer demo-baya`. **Use Baya as the demo user**: she has synthetic data in every module. The user id always comes from the token, never from the app.
- Errors look like `{"error": {"code", "message", "details"}}`.
- Some features need the user's **consent** first (see below). Without it the API answers `consent_required`, which is expected: show a consent screen.
- The full backend is on `main`: `git pull origin main` then `git submodule update --init` (Mifos Pay).

## The features, pillar by pillar

### Pillar 1: Access
| Feature | Screen idea | Endpoints | If you hardcode |
|---|---|---|---|
| USSD for basic phones (**simulated network**) | "USSD" card: link my phone, status, my USSD receipts, block my USSD transfers | `POST /api/v1/ussd/enrollments {phone, display_name}` (shows a 6-digit activation code once) · `GET /api/v1/ussd/me` · `PUT /api/v1/ussd/me/transfers-block {blocked}` · `GET /api/v1/ussd/receipts` | Status "Actif · +216 98 *** 456", 2 receipts |
| USSD phone demo | Open the browser simulator in the demo (not in the app) | `http://127.0.0.1:8000/ussd-simulator`, Baya, **PIN 1357**, dial `*123#` | — |
| Accessibility / simplified mode | Settings: simplified mode, text size, high contrast, reduce motion, low-data mode | `GET/PATCH /api/v1/access/preferences` | Local toggles only |
| Context-aware experience | Apply text size and contrast; show the "why" reasons | `GET /api/v1/access/profile` (send header `ECT: 2g` to demo low connectivity → lite mode + USSD suggested) | Fixed profile |
| Language FR / AR | Language switch, RTL layout | `POST /api/v1/notifications/preferences {"language": "ar"}` | Local switch |
| Planned (show as "Bientôt") | Voice guidance, trusted helper, offline mode | — | "Bientôt" tiles |

### Pillar 2: Usage
| Feature | Screen idea | Endpoints | If you hardcode |
|---|---|---|---|
| **Protected purchase** (the money is held until the buyer gets the product; **simulated**, no real custody; never call it "man in the middle") | List · create (seller or buyer) · join with reference + code (or QR from `share_payload`) · detail with a state timeline and buttons from `allowed_actions` | `POST /api/v1/escrow` · `GET /api/v1/escrow` · `POST /api/v1/escrow/join` · `GET /api/v1/escrow/{id}` · `POST /api/v1/escrow/{id}/transition {action}` | One order walking CREATED → FUNDED → DELIVERED → CONFIRMED → RELEASED |
| Handshake before paying | On "fund", the buyer retypes the exact amount and the reference | `action: "fund"` + `confirm_amount`, `confirm_reference` (a mismatch returns `confirmation_mismatch`) | Local check |
| Handover code | Buyer shows a 6-digit code; seller types it to confirm delivery | `handover_code` in the order (buyer only) · `action: "mark_delivered", handover_code` | — |
| Dispute / refund | "Problème" button with a reason | `action: "open_dispute", reason` · `"refund"` | — |
| **Rewards** (points, **not money**) | Points, level, badges, visible rules, history, challenges to join | `GET /api/v1/rewards` · `/rewards/rules` · `/rewards/history` · `/rewards/challenges` · `POST /rewards/challenges/{code}/join` | 150 points, level "Explorateur", 3 rules |
| Payment reminders (reminds, never pays) | List, add (monthly / weekly / once), "payé" | `GET/POST /api/v1/payment-reminders` · `GET /payment-reminders/upcoming` · `POST /payment-reminders/{id}/paid` | Rent + electricity |

### Pillar 3: Fit (insurance, **information only, simulated catalog**)
| Feature | Screen idea | Endpoints | If you hardcode |
|---|---|---|---|
| Catalog + compare | "Protection" screen: cards, compare 2–3 | `GET /api/v1/insurance/products?lang=fr` · `/insurance/compare?ids=a,b` | 3 cards |
| Consent before personalizing | Toggle "Pour toi" with a plain explanation | `GET/POST /api/v1/consents {purpose: "insurance_personalization", granted: true}` | Local toggle |
| Suggestions with the reason | "Pourquoi on vous montre ceci" on each card | `GET /api/v1/insurance/suggestions?lang=fr` | 2 cards with reasons |
| Feedback | "Utile" / "Pas pour moi" | `POST /api/v1/insurance/feedback` | — |
| Reference | The web version of this screen exists at `/demo/`: copy its flow | — | — |

### Pillar 4: Quality and security
| Feature | Screen idea | Endpoints | If you hardcode |
|---|---|---|---|
| Notifications inbox | Bell icon + list, mark as read | `GET /api/v1/notifications` · `POST /notifications/{id}/read` | 4 notifications |
| Notification settings | Receipts, threshold alerts, quiet hours, hide details on the lock screen | `GET/POST /api/v1/notifications/preferences` | — |
| **Spending thresholds** (the user sets them) | Create a threshold (per transaction, or weekly/monthly per category), progress bars | `POST/GET /api/v1/spending-thresholds` · `GET /spending-thresholds/status` | "Courses: 120 / 150 DT" |
| Security alerts, explained | Alert with a plain explanation + "C'était vous ?" yes/no | `GET /api/v1/security/alerts` · `POST /security/alerts/{id}/feedback` | 1 alert "Montant inhabituel" |
| Fraud report + freeze request (**simulated**) | "Signaler" form | `POST /api/v1/security/reports` | — |
| Trusted contacts (max 2) | Add a person to warn | `POST/GET /api/v1/security/trusted-contacts` | — |
| Transaction explanation, activity log | "Pourquoi cette alerte", "Mon activité" | `GET /api/v1/security/transactions/{id}` · `GET /security/audit` | — |

Notifications start empty. To fill them for real: do a USSD transfer in the simulator, or a protected purchase. Both create notifications for Baya.

### Pillar 5: Education
All under `/api/v1/autonomy`. The web version of these screens is at `/autonomy-demo/`: copy its flows.

| Feature | Screen idea | Endpoints | If you hardcode |
|---|---|---|---|
| Mentor / assistant (FR/AR, Derja experimental, read-only) | Chat | `POST /mentor/chat {message, mode: "explain"}` · `GET /mentor/status` (without a Groq key it answers with labelled templates, which is fine) | 3 canned answers |
| 9 golden rules (lessons + quick check) | Cards: story → rule → check | `GET /lessons` · `/lessons/{id}` · `POST /lessons/{id}/check` | 3 cards |
| Lab (try a decision, see the result) | Scenario, sliders, live result, compare 2 options | `GET /scenarios` · `POST /lab/preview` · `/lab/compare` · `POST /simulations` + `/submit` | 1 scenario |
| Season game (12 fictional months) | Month card, choose, see the effect | `GET /seasons` · `POST /seasons/{id}/runs` · `GET /season-runs/{id}` · `POST /season-runs/{id}/months/{m}` | 2 months |
| **Daily debrief** | "Hier" card: facts, estimate, one tip | `GET /money/debrief` (needs consent `aut.personalize.spending_summary`: `POST /consents {scope}`) | 1 debrief |
| Next steps, nudges, progress | Home cards + "Mon parcours" | `GET /recommendations` · `/nudges` · `/progress` · `/journey` · `/report` | — |

### Pillar 6: Autonomy
| Feature | Screen idea | Endpoints (under `/api/v1/autonomy`) | If you hardcode |
|---|---|---|---|
| **Spending tracker** with categories you can correct | Week/month list by category, "changer la catégorie" | `GET /money/transactions?period=week` · `POST /money/transactions/{id}/category` (needs the spending consent) | 6 transactions |
| Summary: actual vs estimate, kept apart | Totals + "estimation" clearly labelled | `GET /money/summary?period=month` | — |
| **Savings goal** | Goal, progress, milestones 25/50/75/100, projection, "j'ai mis de côté" | `GET/POST /goals` · `GET /goals/{id}?monthly_plan=60.000` · `POST /goals/{id}/entries` | "Rentrée scolaire 120 / 300 DT" |
| Weekly self check-in, confidence check | Short weekly form | `GET/POST /self-reports` · `GET/POST /self-checks` | — |

### Community: Circles (decided, **not built in the backend**: hardcode it)
Rotating pot (tontine style: one member receives the pot each round) or shared savings goal.
- Screen: create a circle (choose the mode), list members, round schedule, who receives next.
- Label it "simulé". Joining is voluntary. Never show other members' details without their permission, and never use group history as a credit signal.

## Demo story (the order judges will see)
Wallet (Mifos Pay) → spending tracker + daily debrief → mentor answer → threshold alert in notifications → USSD flow in the simulator, then the receipt notification in the app → protected purchase → rewards → insurance "Pour toi" → Circles.

## Done means
Every row above is reachable in **at most 2 taps from home**, shows real data or a "Démo" badge, works in FR and AR, and the table of wired / hardcoded / missing is written.
