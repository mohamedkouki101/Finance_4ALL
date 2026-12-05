# Dimension 1 (Access): USSD module, implementation spec

> **Status (2026-12-05): implemented** on `feature/1-access-ussd`. The module is in this folder (see `README.md`), its tests are in `prototype/tests/product/access/`, and every item of §7 is covered. Deviations from this spec are listed in `README.md` § "Deviations". This spec and `spike/` are throwaway now. Delete them once the owner of point 1 has checked the module (see `prototype/docs/merge-dimension-1.md` §9).

This is the handoff for whoever builds the real USSD module in `prototype/backend/ussd/`. Read `CLAUDE.md` and `prototype/IMPLEMENTATION_PLAN.md` first. This spec does not replace them; it applies them to USSD.

- **Starting point:** `spike/`, a working throwaway prototype written with the standard library only. Run it to see the expected behavior: `cd spike && python ussd_spike.py`, then open http://localhost:8000.
- **Goal:** the same behavior, rebuilt as a proper FastAPI module. It uses the real ledger (Fineract, through `mifos-integration/`) and the alerts module already merged in dimension 4.

---

## 1. Feature card (CLAUDE.md §11.3)

| | |
|---|---|
| **Barrier** | Control and autonomy. Many users have a basic phone, no data plan, or low digital literacy. USSD works on any phone, with no internet. |
| **Dimension** | 1, Access |
| **Owning layer** | `backend/ussd/` (FastAPI router + pure menu logic). It calls `mifos-integration/` for money and `product-services/notifications` for alerts. No UI code and no LLM. |
| **Data** | Balance and transfers come from **Fineract only**. The module stores only USSD state: sessions, PIN attempts, receipts and phone-to-user links. **No balance is stored.** |
| **Status label** | **Simulated.** No telecom operator, synthetic accounts only, and alerts go through simulated channels. Every screen says so. |

## 2. What the user sees (menu, at most 5 steps)

```
*123#
└─ CON  IncluMe (SIMULATION)
        1 Solde · 2 Envoyer · 3 Bilan du jour · 0 Langue
   ├─ 1 → CON PIN ? → END Solde: 412,500 DT (données fictives)
   ├─ 2 → CON Numéro du destinataire ?
   │      → CON Montant (DT) ?
   │      → CON Envoyer 50,000 DT à Sami ? 1 Oui / 2 Non
   │      → CON PIN ?
   │      → END Envoyé. Reçu FF-1001. (simulation)
   ├─ 3 → END Aujourd'hui: entrées X DT, sorties Y DT. Catégorie principale: Z.
   └─ 0 → CON 1 Français / 2 العربية → END Langue enregistrée.
```

- The spike's texts are the reference wording. Replace "FinForAll" with **IncluMe**.
- Arabic must be supported (`fr` | `ar`). Read and write the language with `get_user_language()` from the notifications module, so the app and USSD stay in sync.
- "3 Bilan du jour" should call the daily debrief service once it exists. Until then, return `END Bientôt disponible.` and label it **planned**.
- Souk is out of scope for USSD for now.

## 3. API contract

`POST /api/v1/ussd`. This is the format USSD aggregators commonly send:

| Request (`application/x-www-form-urlencoded`) | Example |
|---|---|
| `sessionId` | `ATUid_abc123` |
| `serviceCode` | `*123#` |
| `phoneNumber` | `+21698123456` (E.164) |
| `text` | `2*50111222*50*1*1234`: every input so far, joined by `*`. Empty string on the first screen |

**Response:** `text/plain; charset=utf-8`, starting with `CON ` (wait for more input) or `END ` (close the session). HTTP 200 even for user errors such as a wrong PIN. Use 4xx only for a bad gateway token or a malformed request.

**Caller auth:** the endpoint is called by the (simulated) aggregator, not by the user's app. Require a shared secret header `X-USSD-Gateway-Token`, set by a new `.env` key `USSD_GATEWAY_TOKEN`. The user is identified by `phoneNumber`, which is resolved to a `user_id` by the backend (see §5).

Add the endpoint to `docs/api-contracts.md` with the status **simulated**.

## 4. Suggested module layout

```
backend/ussd/
├── __init__.py        exports router, configure()
├── router.py          POST /api/v1/ussd: parse form, check gateway token, call menu, return text/plain
├── menu.py            PURE function: handle(user, text, lang) -> Screen(kind=CON|END, body). No I/O, easy to test
├── texts.py           FR/AR strings, plus a render() that enforces the length limit
├── pin.py             PIN check with no clear PIN stored (salted hash), attempts, lockout
├── sessions.py        session TTL, idempotency of the final step
├── ledger.py          Port: get_balance(account), transfer(from, to, amount, idem_key)
│                        → FineractLedger (through mifos-integration) and FakeLedger (tests/demo)
├── receipts.py        receipt numbers FF-xxxx, stored with provenance
├── config.py          env settings
├── dev_app.py         run alone: uvicorn ussd.dev_app:app --port 8001
└── spike/             the throwaway reference (keep it until the module replaces it)
tests/product/access/  test_menu.py, test_pin.py, test_api.py, test_integration_alerts.py
```

Mirror the conventions of `product-services/notifications/`: `configure()`, a router mounted by the gateway, `dev_app.py`, dev tokens from `FINFORALL_DEV_TOKENS`, and the error envelope `{"detail": {"code", "message"}}`.

## 5. Rules the module must follow

**Identity and ownership**
- Map `phoneNumber` to `user_id` and a Fineract account through a backend table, for example `ussd_phone_links(phone_e164, user_id, fineract_account_id)`, seeded with the synthetic personas.
- Never trust a user ID sent in the request.
- If the number is unknown, return `END Numéro non inscrit.`. Do not reveal whether an account exists.

**PIN (CLAUDE.md: "no real PIN stored")**
- Store only a salted hash of the demo PIN, for example `hashlib.scrypt` from the standard library, so no new dependency is needed.
- After 3 wrong attempts, lock out for 15 minutes, counted per phone number. The lock survives across sessions.
- **Never log PIN digits.** `text` contains the PIN, so never log `text` as is. The spike logs only the depth of the menu path.
- Note: in the spike the 3-try counter lives inside one session (it reads the attempts from `text`), so the lock does not persist across sessions yet. The real module must store it.

**Money**
- Low limits: 200 DT per transfer in the spike. Put the limit in config.
- Amounts are TND with 3 decimals, handled as `Decimal`, never `float`.
- Confirm the amount and the recipient name before asking for the PIN.
- Transfers go **only** through `mifos-integration/`. Never call Fineract's DB.
- **Idempotency:** aggregators retry. The same `sessionId` plus the same final `text` must never transfer twice. Use `sha256(sessionId + text)` as the idempotency key and return the same receipt on a retry.

**Screens and sessions**
- At most 182 characters per screen. Arabic uses UCS-2 encoding on real networks (about 70 characters per SMS segment), so keep Arabic screens short. Add a test that renders every screen in both languages and checks its length.
- At most 5 inputs per flow.
- Session TTL of 180 s. Reply fast: aggregators time out after a few seconds, so no LLM call and no slow call in this path.

**Alerts (dimension 4 is already merged; do not build a new alert system)**

After a **final** transfer, emit one event for the sender and one for the recipient:

```python
from notifications import TransactionEvent, handle_transaction_event
handle_transaction_event(TransactionEvent(
    event_id=f"ussd-{receipt}-debit", txn_id=fineract_txn_id, user_id=sender_id,
    direction="debit", txn_type="transfer", amount=amount, currency="TND",
    status="completed", occurred_at=now_utc, counterparty_label="Sami",
    source="ussd_simulator", simulated=True,
))   # never raises: an alert failure can never fail the transfer
```

The notifications module then handles the receipt alerts, thresholds, risk rules, quiet hours and lock-screen privacy.

**Optional: real push for the demo**
- The spike sends real push notifications through [ntfy](https://ntfy.sh), and that works on an iPhone. The notifications module only has *simulated* push and SMS channels.
- To keep real phone alerts for the demo, add a `push_ntfy` channel in `notifications/channels.py`. Enable it only when `NTFY_TOPIC_BASE` is set; the topic name works like a password, so never commit it.
- **Agree with the dimension 4 owner first**, because that module is theirs.

## 6. Open decisions (ask the team; don't decide alone)

1. **Real or simulated transfer.** Recommended: a real transfer between synthetic Fineract savings accounts, which is still simulated money.
   - Check the exact Fineract endpoint against the running API before using it. The likely candidate is the account transfers API, `POST /fineract-provider/api/v1/accounttransfers`; **verify it, don't assume it**.
   - Until `mifos-integration/` has the client, use `FakeLedger`.
2. **Which personas get a USSD phone link:** at least Baya and Sami, as in the spike.
3. **The service code to display** (`*123#` is a placeholder).

## 7. Tests (definition of done)

- [ ] Menu: every path in §2, in FR and AR, gives the expected `CON`/`END` text.
- [ ] Every rendered screen is at most 182 characters.
- [ ] PIN: a wrong PIN shows the attempts left; the 3rd wrong PIN locks the number; the lock persists across new sessions; no PIN digit appears in the logs (use the `caplog` fixture).
- [ ] An amount over the limit is refused, and so is a zero, negative or non-numeric amount.
- [ ] An unknown phone number gets `END Numéro non inscrit.`
- [ ] A missing or wrong gateway token gets 401.
- [ ] Idempotency: the same `sessionId` and final `text` posted twice → one transfer and the same receipt.
- [ ] Alerts: one transfer → exactly 2 `TransactionEvent`s (debit and credit) with `source="ussd_simulator"`. If notifications fails or raises, the transfer still succeeds.
- [ ] Session older than the TTL → it starts again from the main menu.
- [ ] `docs/api-contracts.md` and `.env.example` updated (`USSD_GATEWAY_TOKEN`, `USSD_MAX_TRANSFER_DT`, `USSD_PIN_SALT`).

## 8. Out of scope

- Real telecom integration, which needs an operator or aggregator contract.
- Real SMS.
- Souk over USSD.
- Voice.

---

### Prompt to start with Claude Code (optional)

> Read `CLAUDE.md`, `prototype/IMPLEMENTATION_PLAN.md`, `prototype/backend/ussd/IMPLEMENTATION_SPEC.md`, the spike in `prototype/backend/ussd/spike/` and the integration contract in `prototype/backend/product-services/notifications/README.md`. Then implement the USSD module described in the spec, following the conventions of the notifications module. Start with `menu.py` and its tests, using `FakeLedger`, before any Fineract call. Ask me before deciding anything listed under "Open decisions".
