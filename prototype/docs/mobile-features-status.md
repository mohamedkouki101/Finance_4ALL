# Mobile app: FINFORALL features status (IncluMe on Mifos Pay)

Status of every row of the mobile feature prompt (`mobile-ui-feature-prompt.md`), as of 2026-12-06.
Mifos Pay branch `feature/inclume-ui` (submodule commits cc0aac38, 03b35f83, 31e862a0).

**How to reach a feature:** Accueil → "Mes services IncluMe" (one tile per pillar) → pillar menu → screen.
That is two taps from home for everything. The Cluli tab is the mentor and the Alertes tab is the backend inbox.

**Labels in the app:**
- "Données du serveur": the data comes from the FastAPI backend.
- "Simulé": no real money, network or provider behind it.
- "Démo": hard-coded data.
- "Bientôt": planned.

The UI is French by default and Arabic (RTL) when the app language is Arabic.

## Run the demo

```bash
# backend (dev mode, demo tokens), see the prompt for the full command
# then fill Baya's modules with synthetic data through the public API (idempotent):
~/.venvs/finforall/bin/python infrastructure/demo/seed_app_demo.py --base http://127.0.0.1:8000
```

The seed adds the spending consent, two thresholds, two payment reminders, the goal "Rentrée scolaire", one trusted contact,
two protected purchases (one finished, one waiting for delivery) and one USSD transfer (receipt + notification).
`FINFORALL_DEMO_ALERTS=1` on the backend adds synthetic alerts (teammate's dev seed).
The app reaches the backend at `http://10.0.2.2:8000/` (emulator) as `Bearer demo-baya` (debug/demo only, set once in
`core/network/.../fork/finforall/FinforallHttp.kt`).

## Table

| Pillar | Feature | Status | Notes |
|---|---|---|---|
| 1 Access | USSD card: link phone, status, limits, block transfers, receipts | **wired** | Network labelled simulated. The phone demo stays in the browser simulator (`/ussd-simulator`) |
| 1 | Accessibility / simplified mode, text size, contrast, motion, low data | **wired** | `PATCH /access/preferences` |
| 1 | Context-aware profile with the reasons | **wired** | "Simuler une connexion lente" sends `ECT: 2g` |
| 1 | Language FR / AR | **wired** | Sets the app locale (saved like Settings) and the notification language |
| 1 | Voice guidance, trusted helper, offline mode | planned | "Bientôt" rows |
| 2 Usage | Protected purchase: list, create (buyer/seller), join (reference + code), timeline, actions from `allowed_actions` | **wired** | Simulated custody, disclaimer shown |
| 2 | Handshake before paying (retype amount + reference) | **wired** | `confirmation_mismatch` shown in plain words |
| 2 | Handover code (buyer shows it, seller types it) | **wired** | |
| 2 | Dispute / refund / cancel | **wired** | |
| 2 | Rewards: points, level, badges, rules, history, challenges | **wired** | "Les points ne sont pas de l'argent" |
| 2 | Payment reminders: list, add (monthly / weekly / once), "Payé" | **wired** | Reminds, never pays |
| 3 Fit | Catalog + compare (2–3) | **wired** | Info only, simulated catalog |
| 3 | Consent before personalizing | **wired** | Toggle with a plain explanation, can be withdrawn |
| 3 | Suggestions with "Pourquoi on vous montre ceci" | **wired** | "Données insuffisantes" without penalty |
| 3 | Feedback "Utile" / "Pas pour moi" | **wired** | |
| 4 Quality | Notifications inbox, mark as read | **wired** | Also the Alertes tab |
| 4 | Notification settings, quiet hours | **wired** | Push/SMS labelled simulated |
| 4 | Spending thresholds (create, delete, progress) | **wired** | Alerts inform, never block |
| 4 | Security alerts explained + "C'était vous ?" | **wired** | "Non" = simulated freeze request |
| 4 | Fraud report + freeze request | **wired** | Simulated |
| 4 | Trusted contacts (max 2) | **wired** | |
| 4 | Activity log | **wired** | `GET /security/audit` |
| 5 Education | Cluli mentor (FR / AR / Derja experimental), read-only | **wired** | Without an LLM key it answers with the backend's grounded, labelled fallback |
| 5 | 9 golden rules + quick check | **wired** | |
| 5 | Lab: live result, compare A/B | **wired** | Amount scenarios; other scenario types say "sur le web pour l'instant" |
| 5 | Season game (12 fictional months) | **wired** | |
| 5 | Daily debrief: facts, estimate, tip | **wired** | Needs the spending consent; also opened from the Accueil card |
| 5 | Journey, recommendations | **wired** | Nudges/progress/report not shown separately |
| 6 Autonomy | Spending tracker week/month, correct a category | **wired** | Needs the spending consent |
| 6 | Summary: actual ("Réel") vs estimate ("Estimation") | **wired** | |
| 6 | Savings goal: progress, milestones, "j'ai mis de côté" | **wired** | Suggestion labelled estimate |
| 6 | Weekly self check-in, confidence check | **wired** | Self-reported, not validated |
| Community | Circles: create (rotating pot / shared goal), members, rounds, next receiver | **hardcoded** | `feature/circles/.../demo/DemoData.kt`, "Démo" + "Simulé"; no backend yet |

## Left to do

- **Older restyled screens are still simulated:** the Dépenses tab (`SimulatedSpending`), the text of the Accueil
  debrief card and the Accueil threshold banner. The wired versions are in the pillar menus.
- **Translations:** text is in-code French/Arabic pairs (`tr(fr, ar)` in `core/designsystem/.../inclume/finforall`),
  not compose resources. Moving them to `values/` + `values-ar/` is mechanical.
- **Not verified on the device yet:** the emulator opens on the user's passcode, so screens were compiled and
  installed but not walked through. Desktop can't be used either (upstream crash after login).
- **Auth:** the backend token is the dev demo token. The real session (backend auth option A) is still open.
