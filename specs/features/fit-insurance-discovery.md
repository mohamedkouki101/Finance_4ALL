# Feature spec — Fit: protection and services discovery

| | |
|---|---|
| Roadmap items | 4.2 Insurance discovery · 5.16 Suggestions from spending · 5.17 Cash-flow heads-up · (5.15, 5.18 adapted) |
| Dimension | **3 · Fit (diversité et adéquation)** |
| Barriers | Fit to real needs · Data visibility (informal income is invisible to insurers) · Trust (no hidden pushing) |
| Owning layer | `prototype/backend/product_services/insurance/` + routes in `api_gateway/app/routes/` + Mifos Pay screens |
| Status | **spec-ready** · every offer is **simulated** |
| Decided | 2026-12-05 — first feature the team builds |

---

## 1. Goal

Turn the e-wallet into a place where a user can **discover protection and services that fit their real life** (seasonal work, farming, small trade), understand them in plain French or Arabic, and decide for themselves. Information only: nothing is sold, priced or underwritten.

## 1b. In one sentence (pitch)

> **"If you agree, FinForAll looks at how you spend and tells you, in simple words, which kind of protection could help you — and why."**

### MVP for the demo (build this first)
1. 8 generic protection cards (F1). 2. Consent switch (F2). 3. Rules → max **3 suggestions**, each with **one plain sentence** saying why (F3 + F4). 4. One Mifos Pay screen (F6).
Comparison (F5) and cash-flow heads-up (F7) come after the demo works.

### Plain-language messages (examples, FR / AR)
- FR: « Ce mois-ci, tu as payé le transport 6 fois. Une **assurance accident** peut t'aider si tu te blesses sur la route. C'est une information, pas une offre. »
- AR: « هذا الشهر دفعت ثمن النقل 6 مرات. **تأمين الحوادث** يمكن أن يساعدك إذا تعرضت لحادث في الطريق. هذه معلومة فقط، وليست عرضاً. »
- Short history: « Pas encore assez d'opérations pour te conseiller. Voici les protections qui existent. »
Rules for every message: one idea, ≤ 25 words, what we saw + period + why it helps + "information, not an offer". No jargon (no "prime", "franchise", "souscription" without explaining it).

### Where the catalog comes from
- Cards are **written by the team in our own words**, describing **generic insurance types that exist in Tunisia** (agricultural, accident, travel, device, small business, education, health, home).
- Public insurer and regulator websites may be **read as references** to learn which types exist. We **do not scrape** them, copy their text, use insurer names or logos, or show their prices. Reasons: copyright and site terms, `CLAUDE.md` forbids pricing and implying a real partnership, and scraped data breaks during the demo.
- Each card has a `sources` field listing the public pages the team read, and `simulated: true`.
- **Customer data = synthetic personas only** (Baya, small producer). Real customer data is never used in the prototype.

## 2. Scope (brainstorm ideas, adapted to `CLAUDE.md`)

| Brainstorm idea | What we build | What we do **not** build |
|---|---|---|
| **A. Microinsurance marketplace** | A **simulated catalog** of microinsurance types: agricultural/crop, accident, travel, device, small business, education, health. Each card: what it covers, what it excludes, who it is designed for, "monthly or usage-based" as a description, how to ask a real provider | Real insurers, subscriptions, payments, premiums or prices |
| **B. Personalized recommendations** | **After explicit consent**, deterministic rules turn category totals into suggestions, each with "why you see this" | Any suggestion from **medical/health payments** (inferred sensitive trait). Eligibility decisions. Any penalty for a short history |
| **C. Financial emergency detection** | An **opt-in cash-flow heads-up**: neutral message when the balance trend is low or payments failed, with budgeting tips and links to the catalog / public programs | A "financial pressure" score or label on the person. Anything that blocks a payment |
| **D. Services marketplace** | A **comparison view** of catalog items (insurance types, savings product types, public assistance programs) with the same transparent fields side by side, never ranked by profit | **Microcredit** (never push credit). Real partners |

## 3. User stories

1. As Baya, I can browse protection types without sharing any data, and read each one in French or Arabic.
2. As a small producer, I can turn on "personalized suggestions", see *why* agricultural insurance is shown (e.g. "4 purchases of seeds and fertilizer in the last 90 days"), and turn it off again.
3. As any user with a short history, I get the general catalog and the message "not enough data for personal suggestions" — never a worse result.
4. As a user, I can compare 2–3 items side by side on the same fields.
5. As a user who opted in, I get a calm heads-up when my balance trends low, with tips — not a judgement.

## 4. Data

| Data | Source | Stored where |
|---|---|---|
| Catalog items | Synthetic seed file `data/synthetic/insurance_catalog.json`, written by hand (no scraping, no insurer names or prices), every item `simulated: true`, FR + AR text, `sources` field **Stays a JSON file**, loaded and validated at startup (static content: a table adds nothing) |
| Categorized activity | `spending_tracker` gives each categorized transaction reduced to **(category, amount, date)** only — no merchant, description, counterparty or balance | not stored again |
| Consent | User action | `consents` (purpose `insurance_personalization`, `cashflow_headsup`) with granted_at / withdrawn_at |
| Suggestions shown | Rules engine | `insurance_suggestions`: user id, product id, rule id + **rule version**, input summary (category, count, period), timestamp, `simulated: true` |
| Feedback ("Useful" / "Not for me") | User tap on a suggestion | `insurance_feedback` |
| Balance trend (5.17) | Fineract via `mifos_integration/` (read live, **never stored**) | only the heads-up event in `notifications` |

**Withdrawing consent** deletes that user's `insurance_suggestions` **and** `insurance_feedback` rows and stops new ones.

### 4b. Tables (PostgreSQL, migration in 0.6; in-memory first — stage A1)

```
consents
  id            uuid  PK
  user_id       text  NOT NULL            -- from auth, never from the client
  purpose       text  NOT NULL            -- 'insurance_personalization' | 'cashflow_headsup'
  granted_at    timestamptz NOT NULL
  withdrawn_at  timestamptz NULL          -- NULL = active
  UNIQUE (user_id, purpose) WHERE withdrawn_at IS NULL

insurance_suggestions                      -- provenance of every suggestion shown
  id            uuid  PK
  user_id       text  NOT NULL
  product_type  text  NOT NULL            -- catalog id
  rule_id       text  NOT NULL
  rule_version  text  NOT NULL            -- e.g. fit-rules-v1+56cf16fe
  signal_count  int   NOT NULL            -- e.g. 5 transport payments
  period_days   int   NOT NULL            -- e.g. 60
  source_txn_ids text[] NOT NULL          -- Fineract txn ids behind the count (empty for personas)
  created_at    timestamptz NOT NULL
  simulated     bool  NOT NULL DEFAULT true

insurance_feedback
  user_id       text  NOT NULL
  product_type  text  NOT NULL
  value         text  NOT NULL            -- 'useful' | 'not_for_me'
  created_at    timestamptz NOT NULL
  PRIMARY KEY (user_id, product_type)     -- one current answer per card; a new tap replaces it
```

No balances, no merchant names, no descriptions, no amounts per transaction are stored by this feature.

### 4c. Synthetic personas (stage A2, `data/synthetic/personas/*.json`)

Personas are **test scenarios, not stereotypes**. Each file holds ~60–120 transactions over 3–6 months as `(category, amount, date)` plus a stable fake txn id, generated with a fixed seed.

| Persona | Story | Data pattern | Expected result |
|---|---|---|---|
| **Baya** (seasonal farm worker, Kairouan) | Works harvests, takes the louage to farms | Income in bursts (olive / harvest seasons), transport ~2×/week in season, 2–3 pharmacy payments, some uncategorized cash-outs | Accident & travel first. Pharmacy **ignored**. Uncategorized counted |
| **Small producer** (olives + a few sheep) | Buys inputs, sells at the souk | Fertilizer/seed purchases each season, vet/feed costs, merchant receipts around market days | Agricultural, small business (and livestock once a feed/vet rule exists) |
| **Shopkeeper** (small épicerie) | Many small customer payments | 15–30 incoming payments/month, one phone ≥ 300 DT | Small business, device |
| **New user** | Opened the wallet 2 weeks ago | 6 transactions in 14 days | `insufficient_data` → general catalog, same 8 cards as everyone |
| **Parent** | Pays school fees in September and January | 2 school payments, otherwise food | Education |

Edge cases inside the files: duplicate-looking payments, a refund, a reversed transaction, an empty month.

## 4d. Feedback ("Useful" / "Not for me")

Borrowed from recommender systems, but **visible and controlled by the user**:
- Each suggestion has two buttons: 👍 *Utile / مفيد* and ✋ *Pas pour moi / لا يناسبني*.
- **Not for me** → that card is not suggested again for **90 days** (it stays browsable in the catalog). The user can undo it in Settings.
- **Useful** → no ranking change in v1; it is only counted, to tell the team which suggestions help (aggregated, never per person in reports).
- Feedback is never used for anything else (no scoring of the person, no sharing).

## 5. Suggestion rules v1 (deterministic, versioned `fit-rules-v1`)

| Rule id | Signal (from category totals) | Suggests |
|---|---|---|
| `transport` | ≥ 4 transport payments in 60 days | Accident / travel protection |
| `agri` | ≥ 2 agricultural-input purchases in 90 days | Agricultural / crop insurance |
| `business` | ≥ 10 merchant receipts in 30 days | Small-business protection |
| `school` | ≥ 2 school-related payments in 90 days | Education protection |
| `device` | ≥ 1 phone/electronics purchase ≥ 300 DT in 180 days | Device protection |
| — | **health / medical categories** | **Never used as a signal** (health cards are browsable only) |

- Minimum data: < 30 days of history or < 10 categorized transactions → `insufficient_data: true`, return the general catalog.
- `uncategorized` transactions are ignored, and the answer says how many were ignored.
- Thresholds live in one config file; changing them bumps the rule version.
- No gender, age, location or any inferred trait is an input.
- Cards the user marked **Not for me** in the last 90 days are skipped before taking the top 3.

## 6. Cash-flow heads-up rules v1 (`headsup-rules-v1`, opt-in only)

- Live balance < user's low-balance threshold (shared with alert 2.2), **or** ≥ 2 failed outgoing payments in 7 days, **or** spending in the last 14 days > income in the same period by more than 30% (from `/insights/cashflow`).
- Message is neutral: what was observed, the period, in DT, plus 2–3 tips and a link to the catalog. Never words like "risk", "struggling" or "poor".
- At most one heads-up per 7 days (idempotent per user and week).

## 7. API contract (all under `/api/v1`, auth required except where noted)

| Method · Path | Purpose | Status |
|---|---|---|
| `GET /insurance/products?type=&lang=fr\|ar` | List catalog cards (no personal data, works without consent) | functional · data **simulated** |
| `GET /insurance/products/{id}` | One card: covers, excludes, designed_for, how_to_ask, `simulated` | functional · simulated |
| `GET /insurance/compare?ids=a,b,c` | 2–3 items, same fields side by side; 422 if < 2 or > 3 | functional · simulated |
| `GET /consents` · `POST /consents` | List / grant / withdraw (`{purpose, granted}`), idempotency key | functional |
| `GET /insurance/suggestions?lang=` | Without consent → `200 {consent_required: true}`. With consent → `{suggestions: [{product_id, reason, rule_id, rule_version, period}], insufficient_data, ignored_uncategorized}` | functional · simulated |
| `POST /insurance/feedback` | `{product_type, value: useful\|not_for_me\|reset}`, Idempotency-Key; 403-style `consent_required` if personalization is off | functional |
| `GET /insights/cashflow-headsup` | Latest heads-up if opted in | functional (P3 part) |

Errors use the standard error envelope. The user id always comes from the auth token, never from the request.

## 8. Screen design (Mifos Pay, isolated FINFORALL module)

### Design principles
1. **One idea per screen**, short sentences, no insurance jargon (spec §1b).
2. **Icon + word** on every card (🌾 crops, 🐑 livestock, 🚌 accident & travel, 🏪 shop, 🎒 school, 📱 phone, ❤️ health, 🏠 home) for users who read with difficulty.
3. **Always honest**: a yellow "Simulé — information seulement" banner on every Protection screen, and "pas une offre" on every suggestion.
4. **Arabic is right-to-left**: layouts mirror (Compose handles RTL when the locale is Arabic). Language switch at the top.
5. **The user is in control**: the consent switch and "Pas pour moi" are always one tap away; nothing is personalized by default.
6. Large touch targets (≥ 48 dp), high contrast, works on small screens.

### Screens

```
① Protection (home)                 ② Card detail
┌──────────────────────────┐        ┌──────────────────────────┐
│ ⚠ Simulé — information    │        │ ← 🌾 Assurance agricole   │
│   seulement               │        │ ⚠ Simulé                  │
│ Protection        FR | ع  │        │ ✅ Couvre : la récolte    │
│ ┌──────────────────────┐ │        │   perdue (grêle, gel…)    │
│ │ Pour toi  [ off ○ ]  │ │        │ ❌ Ne couvre pas : …      │
│ │ Active pour voir des │ │        │ 👤 Pour qui : …           │
│ │ idées selon tes      │ │        │ 🔁 Comment : …            │
│ │ dépenses.            │ │        │ ❓ À qui demander : …     │
│ └──────────────────────┘ │        │ [☐ Comparer]              │
│ 🌾 Agricole   🐑 Bétail   │        └──────────────────────────┘
│ 🚌 Accident   🏪 Commerce │
│ 🎒 Études     📱 Appareil │        ③ Consent (when switch is turned on)
│ ❤️ Santé      🏠 Maison   │        ┌──────────────────────────┐
│ [Comparer (2)]           │        │ On regarde seulement :    │
└──────────────────────────┘        │ • le type de tes dépenses │
                                    │   (transport, école…)     │
④ For you (after consent)           │ • sur les 3 derniers mois │
┌──────────────────────────┐        │ On ne regarde jamais :    │
│ Pour toi                  │        │ • ta santé, ton solde,    │
│ 🚌 Assurance accident     │        │   à qui tu paies          │
│ « En 60 jours, tu as payé │        │ Tu peux arrêter à tout    │
│ le transport 5 fois… »    │        │ moment.                   │
│ Pourquoi ? ▸              │        │ [Non merci]  [J'accepte]  │
│ [👍 Utile] [✋ Pas pour moi]│        └──────────────────────────┘
│ ─────────────────────────│
│ 🌾 Assurance agricole …   │        ⑤ Compare (2–3 cards, same rows)
│ 2 opérations non classées │        ⑥ Settings: consent off · hidden
│ ignorées.                 │           cards (undo "Pas pour moi")
└──────────────────────────┘
```

- **Not enough data** state on ④: "Pas encore assez d'opérations pour te conseiller. Voici les protections qui existent." + the full catalog.
- **Service down** state on ④: "Les idées personnelles ne sont pas disponibles pour le moment." The catalog still shows.

## 9. Security, consent, failure handling

- Catalog works with zero personal data. Personalization only after explicit consent; withdrawal is one tap and deletes stored suggestions.
- The rules engine receives only `(category, amount, date)` per transaction — never merchant names, descriptions or balances.
- If the tracker or Fineract is down: catalog still works; suggestions return `503` with a clear message; heads-up is simply skipped (never retried into spam).
- No logs of category totals tied to a user beyond the suggestion provenance row.
- The AI Copilot may *explain* a suggestion using the stored reason, but never creates suggestions itself.

## 10. Tests (`prototype/tests/product/insurance/`)

- Each rule fires at its threshold and not one below (boundary tests).
- Health/medical spending never produces a suggestion, even at high volume.
- Short history → `insufficient_data: true` and the full general catalog (no fewer items than a long history).
- No consent → `consent_required`; withdraw → suggestions deleted and endpoint returns `consent_required` again.
- Changing a threshold changes `rule_version` in the provenance.
- Compare rejects 1 or 4 ids; returns identical field sets.
- User A can never read user B's suggestions or consents.
- Heads-up: not sent without opt-in; at most once per week; wording contains no forbidden words.
- Catalog seed: every item has `simulated: true` and both FR and AR text.
- Feedback: `not_for_me` hides that card from suggestions for 90 days, not from the catalog; `reset` brings it back; feedback without consent is refused; withdrawing consent deletes feedback.
- Every persona produces its expected result from §4c.

## 11. Task breakdown (one branch each: `feature/fit-<task>`)

| Task | Content | Depends on | Owner |
|---|---|---|---|
| F1 | Catalog seed JSON (FR + AR) + `insurance_products` migration + products endpoints — **catalog + loader done**: `data/synthetic/insurance_catalog.json` (8 cards), `backend/product_services/insurance/catalog.py`, 14 tests. **Endpoints done** (`/insurance/products`, `/products/{id}`). Migration still needs 0.6. `sources` lists are empty: fill them with the public pages the team reads | 0.4, 0.6 | |
| F2 | Consents table + `/consents` endpoints (shared by all features) — **done in memory** (`product_services/consents/`); table with 0.6 | 0.4, 0.6 | |
| F3 | Rules engine as a pure function (`(category, amount, date) list → suggestions`) + boundary tests — **done**: `backend/product_services/insurance/{rules,messages}.py`, 23 tests in `tests/product/insurance/` | — | |
| F4 | `/insurance/suggestions` + provenance — **done** with synthetic personas (`activity.py`, `service.py`); swap to the real tracker with 1.2 | F2, F3, 1.2 | |
| F5 | `/insurance/compare` — **done** | F1 | |
| F6 | Mifos Pay screens | F1, F4 | |
| F7 | Cash-flow heads-up (opt-in) | F2, 1.2, 2.2 | |

F3 can start immediately with no infrastructure; F1/F2 need the FastAPI skeleton (0.4) and the first migration (0.6).

## 12. Assumptions (low risk — change in a PR if wrong)

- Category names expected from categorization (1.1): `transport`, `agri_inputs`, `business_income`, `school`, `electronics`, `health` (flagged sensitive). 1.1 must provide these or a mapping.
- Thresholds in §5 are starting values for the demo, to be tuned against the synthetic personas.
- "Public assistance programs" in the comparison are generic, labelled examples, not real programs, unless the team verifies a real public source.

## 13. Delivery plan (proposed 2026-12-05)

| Stage | What | Needs infra? | Result |
|---|---|---|---|
| **A1** ✅ | Storage interfaces (`ConsentRepo`, `SuggestionRepo`) with in-memory versions | no | Same code later swaps to PostgreSQL |
| **A2** ✅ | Activity source interface + **synthetic personas** (`data/synthetic/personas/*.json`: Baya, small producer, short-history user) | no | Realistic input without Fineract |
| **A3** ✅ | F2 `GET/POST /consents` (Idempotency-Key, withdraw deletes suggestions) | no | Consent works end to end |
| **A4** ✅ | F4 `GET /insurance/suggestions` (consent check → activity → rules → provenance → answer; 503 if source down) | no | **Feature demo-able through `/docs`** |
| **A5** ✅ | Feedback: `POST /insurance/feedback` + 90-day hide rule in the engine | no | User controls what they see |
| **B1** ✅ | Docker Compose PostgreSQL + first migration; swap in-memory repos | yes (0.1, 0.6) | Data survives restarts |
| **B2** ✅ | Real activity source: `FineractActivitySource` reads the wallet history via `mifos_integration` (read-only service user), categorized by rules v1 (1.1). Switch: `FINFORALL_ACTIVITY_SOURCE=fineract` | yes (0.3, 0.5, 1.1) | Suggestions from ledger data |
| **C0** ✅ | Web demo screen at `/demo/` (`prototype/web-demo/`): catalog tiles, detail, compare, consent sheet, suggestions with why + feedback, settings undo, FR/AR with RTL. Stand-in, same API | no | **Feature usable end to end in a browser** |
| **C1** | Mifos Pay "Protection" screen calling the API (port the web demo screens) | Mifos Pay build | Demo in the wallet app |
| **D1** | F7 cash-flow heads-up (opt-in) | needs 1.2, 2.2 | P3 extra |
