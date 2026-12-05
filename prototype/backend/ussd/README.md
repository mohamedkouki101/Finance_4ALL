# Dimension 1 (Access): USSD channel

**Status: SIMULATED channel, implemented module.** No telecom operator: the network is simulated (browser phone or any HTTP client acting as the aggregator). Money goes through a ledger port. Until `backend/mifos-integration/` provides the Fineract adapter, a `SimulatedLedger` with synthetic, in-memory accounts stands in, and every screen and receipt says "simulation".

| | |
|---|---|
| **Barrier** | Control and autonomy: a basic phone, no data plan or low digital literacy. USSD works on any phone without internet |
| **Dimension** | 1, Access |
| **Layer** | `backend/ussd/` (FastAPI router + pure menu state machine). Money only through the ledger port; alerts through dimension 4. No UI code, no LLM |
| **Data** | Balance and history come from the ledger only. This module stores channel state: phone links, PIN hash, sessions, step verdicts, receipts with provenance, audit. **No balance, no clear PIN, no raw `text`** |
| **Spec** | Built from `IMPLEMENTATION_SPEC.md` (the teammate's handoff) and the brief's pillar 1. Deviations are listed below |

## Run it alone

```bash
cd prototype/backend
FINFORALL_DEV_TOKENS=tok-baya:baya,tok-sami:sami USSD_GATEWAY_TOKEN=dev-gateway \
    uvicorn ussd.dev_app:app --port 8001
# phone simulator: http://localhost:8001/ussd-simulator   (synthetic personas, demo PIN 1357)
```

Without the browser (`--data-urlencode` keeps the `+` of the phone number):

```bash
U="curl -s -X POST localhost:8001/api/v1/ussd -H X-USSD-Gateway-Token:dev-gateway -d sessionId=s1 \
   --data-urlencode serviceCode=*123# --data-urlencode phoneNumber=+21698123456"
$U --data-urlencode "text="                        # main menu
$U --data-urlencode "text=2*50111222*25*1*1357"    # send 25 DT to Sami
```

Synthetic personas (`seed.py`): Baya `+21698123456`, Sami `+21650111222`, Amine `+21622333444`.

## Menu (at most 5 inputs per flow)

```
*123#  CON FINFORALL (SIMULATION)
       1 Solde · 2 Envoyer · 3 Derniers mouvements · 4 Bilan du jour · 5 Sécurité · 6 Aide · 0 Langue
 1 → PIN → END Solde: 412.500 DT (données simulées)
 2 → recipient (8 digits) → amount (≤ 200 DT, daily ≤ 500 DT) → "Envoyer 50.000 DT à Sami (50 *** 222)? 1 Oui 2 Non"
     → PIN → END Envoyé ... Réf. FF-1001 ... (simulation)
 3 → PIN → last 3 movements from the ledger
 4 → PIN → the daily debrief (dimension 5) when wired, else today's in/out totals from the ledger
 5 → 1 block my transfers (no PIN: protective) / unblock (PIN) · 2 change PIN (old, new, confirm; weak PINs refused)
 6 → help (never share your PIN; lost phone → block from the app; 00 = menu)
 0 → 1 Français / 2 العربية
 00 anywhere → back to the main menu
```

A phone that is not linked gets `END Numéro non inscrit.` in French and Arabic, and nothing else.

## Getting a phone on USSD (enrollment)

1. In the app (authenticated): `POST /api/v1/ussd/enrollments {"phone": "+216...", "display_name": "Nour"}` returns a 6-digit code, shown once, valid 15 min.
2. From that phone, dial the service code: the menu asks for the code (3 tries), then a new PIN twice. The phone number comes from the network, so this proves the person holds the phone.
3. Re-enrolling the same phone is the "forgot my PIN" path. `DELETE /api/v1/ussd/me` unlinks it.

## Safety rules

| Rule | How |
|---|---|
| No clear PIN | `scrypt(pin, per-row salt + USSD_PIN_PEPPER)`. The app refuses to start outside dev without a pepper |
| 3 tries, then 15 min lock | Counted per phone in the DB, so a new session doesn't reset it. Each entry is judged once per (session, position), so aggregator retries never count twice |
| Weak PINs refused | Repeated digit (1111) or straight sequence (1234, 9876) |
| Never log PIN digits | `text` is never logged; logs carry a session prefix, the masked phone, the depth and CON/END. A test checks `caplog` |
| Low limits | 200 DT per transfer, 500 DT per Tunis day (config) |
| PIN after the confirmation | Amount and recipient's first name are confirmed before the PIN. Balance is checked only after the PIN |
| Idempotent transfer | Key = sha256(session, phone, PIN-step position, recipient, amount). **The PIN is not in the key**, so a leaked key can't be brute-forced into a PIN. A retry gets the same receipt and no second transfer |
| Self-block | Menu 5 or `PUT /ussd/me/transfers-block`. Blocking needs no PIN; unblocking does |
| Security notices | PIN locked, transfers blocked/unblocked, PIN changed, USSD activated, activation cancelled → a FR/AR notice through dimension 4 (`account_security`, v4.2), sent only after the commit, once even on retries. No amount, PIN or full phone number |
| Alerts never fail a transfer | Two `TransactionEvent`s (debit, credit, `source="ussd_simulator"`) after the commit; hook errors are logged only |
| Caller auth | `X-USSD-Gateway-Token` (compare in constant time). App routes use the user id from auth, never from the body |
| Screen length | 182 chars when GSM-7, 80 when UCS-2 (Arabic). Tests render every text and every flow in both languages |
| Session TTL | 180 s from the first request; after that, old inputs are ignored and the menu starts again |

## Wiring at merge time

```python
import ussd
ussd.configure(engine); ussd.init_db()
app.include_router(ussd.router)
app.include_router(ussd.simulator_router)          # dev-only browser phone (404 outside dev)
ussd.hooks.wire_notifications()                    # dimension 4: receipt alerts, app language (read + write), security notices
ussd.hooks.set_daily_summary_provider(fn)          # dimension 5 debrief, when it exists (must answer fast)
ussd.set_ledger(FineractLedger(...))               # when mifos-integration provides it (see ledger.py Protocol)
if settings.env == "dev": ussd.seed_demo(session)  # synthetic personas only
```

The ledger adapter implements `account_for_user`, `get_balance`, `recent`, `transfer(from, to, millimes, idem_key, note)` with `kind = "fineract"`. Check the Fineract endpoints against the running API; never invent them.

## Deviations from `IMPLEMENTATION_SPEC.md`

- Brand: `USSD_BRAND_NAME`, default **FINFORALL** (IMPLEMENTATION_PLAN D6), not "IncluMe": branding is still an open decision.
- `USSD_PIN_PEPPER` instead of `USSD_PIN_SALT`: a single env secret is a pepper; each row has its own random salt.
- Idempotency key without the PIN (the spec's `sha256(sessionId + text)` would contain it).
- Demo PIN `1357`: `1234` is now refused as too weak for real users.
- Language: with dimension 4 v4.2, a language chosen on USSD becomes the app language (`set_user_language`, via `ussd`), so app, alerts and USSD share it. With an older dimension 4 it is kept on the phone link only.
- "Bilan du jour" shows today's totals from the ledger until dimension 5 provides the debrief (instead of "bientôt disponible").
- Real push through ntfy.sh (spike) is not ported: it sends amounts and names to a public third-party server. Alerts go through dimension 4's simulated channels.

## Limitations

- Simulated network and simulated ledger (in memory, reset on restart; receipts stay in the DB).
- Concurrent identical retries hitting the same step at the same instant: one wins, the other gets "service indisponible" and the next retry answers normally.
- Recipients must have an active USSD link (the phone → account mapping lives here until the wallet integration offers a lookup).
- No real SMS: a telecom/aggregator contract is needed.
