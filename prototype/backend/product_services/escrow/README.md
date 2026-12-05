# Protected purchase (escrow): dimension 2, Usage

**Status: simulated.** FinALL never holds, blocks or moves money. Every hold, release and refund is a
simulated reference (`SIM-HOLD-…`, `SIM-RELEASE-…`, `SIM-REFUND-…`) from `wallet.SimulatedWallet`.

## Feature card (CLAUDE.md §11.3)
| | |
|---|---|
| Barrier / dimension | **Trust** in online shopping: people don't pay first because they fear not receiving the item, and sellers don't ship first. Dimension 2 (Usage): it encourages e-commerce with digital payments. |
| Concept | A third party holds the buyer's payment until the buyer confirms they received the product, then releases it to the seller. It refunds the buyer if the item is never delivered or a dispute is settled in the buyer's favour. Never called "man in the middle": that is an attack, not this feature. |
| Owning layer | `backend/product_services/escrow` (FastAPI router + SQLAlchemy, tables `esc_*`) |
| Data | Order terms typed by the users, states, deadlines, audit history. No balance. No card or wallet data. |
| Security | Authenticated parties only (others get 404), roles per action, a handshake (exact amount + reference), single-use derived codes with attempt limits, optimistic locking, `Idempotency-Key`, append-only history, internal token for the mediator and scheduler. |
| Failure handling | Notification and reward hooks run after commit. A failing hook is logged and never undoes a transition. |
| Tests | `prototype/tests/product/usage/test_esc_*.py` |

## Roles and states
| Role | Can |
|---|---|
| seller | create, `mark_delivered` (optionally with the buyer's handover code), `refund` (any time before release), `cancel` before funding |
| buyer | create, `fund` (handshake), `confirm_receipt`, `open_dispute`, `cancel` before funding |
| system | `release` after confirmation, `expire`, `timeout_refund`, `auto_confirm` |
| mediator (simulated back office) | `resolve_refund` / `resolve_release` a dispute (internal token) |

```
CREATED --fund--> FUNDED --mark_delivered--> DELIVERED --confirm_receipt--> CONFIRMED --release--> RELEASED
CREATED --cancel/expire--> CANCELLED/EXPIRED            FUNDED --no delivery by deadline--> REFUNDED
FUNDED|DELIVERED --open_dispute--> DISPUTE --mediator--> REFUNDED | RELEASED
FUNDED|DELIVERED|DISPUTE --refund (seller)--> REFUNDED   DELIVERED --buyer silent N days--> CONFIRMED --> RELEASED
```
Deadlines (env): pay within `ESCROW_FUND_HOURS` (48 h), deliver within the order's `delivery_days` (default 7, max 30),
buyer answers within `ESCROW_CONFIRM_DAYS` (3) after delivery. `process_timeouts()` runs them (scheduler, idempotent).

## How it works for users
1. The seller (or the buyer) creates the order, which gets a reference `ESC-XXXXXX` and a 6-digit **invite code**.
   `share_payload` is a deep link / QR (`finall://escrow/join?ref=…&code=…`, simulated) to send to the other party.
2. The other party joins with the reference and code. Wrong codes give the same 404 as an unknown reference, and the order locks after 5 wrong codes.
3. **Handshake**: to fund, the buyer re-types the exact amount and reference. Any difference returns `409 confirmation_mismatch`. The terms can't change after creation.
4. The buyer sees a 6-digit **handover code**. At the door, the buyer gives it to the seller or courier only if the item is fine.
   The seller enters it with `mark_delivered`, which records delivery and confirmation and releases the payment in one step. After 5 wrong codes, the buyer must confirm in the app.
5. Without the code, the buyer taps "confirm receipt" or "report a problem". Staying silent releases the payment after the confirmation window.

Each response includes `allowed_actions` (the buttons to show), `next_step` (FR/AR plain text with the deadline), `deadlines`, `history` (roles only: the other party's id is never shown) and a `disclaimer`.

## API
| Method | Path | Auth | Status |
|---|---|---|---|
| POST | `/api/v1/escrow` (`Idempotency-Key`) | user | simulated |
| GET | `/api/v1/escrow?role=buyer\|seller&state=&page=&page_size=` | user | functional |
| POST | `/api/v1/escrow/join` | user | functional |
| GET | `/api/v1/escrow/{id}?lang=fr\|ar` | party only (else 404) | functional |
| POST | `/api/v1/escrow/{id}/transition` (`Idempotency-Key`) | party, role-checked | simulated |
| POST | `/api/v1/internal/escrow/{id}/resolve` | `X-Internal-Token` | simulated back office |
| POST | `/api/v1/internal/escrow/process-timeouts` | `X-Internal-Token` | internal job |

Errors: `{"detail": {"code", "message"}}`. The codes are `invalid_transition` (409), `forbidden_action` (403), `confirmation_mismatch` (409),
`counterparty_missing` (409), `wrong_handover_code` (422), `handover_locked`/`invite_locked` (423), `invalid_invite` (404),
`concurrent_update` (409), `amount_too_high` (422) and `idempotency_conflict` (409).

## Hooks (in-process, optional)
- `escrow.hooks.subscribe(fn)`: `fn(EscrowChange)` after each committed transition. The rewards module uses it.
- `escrow.hooks.wire_notifications()`: sends `escrow_update` notifications through dimension 4 when it's merged.
- `escrow.wallet.set_wallet(adapter)`: a real hold, only if the wallet provider supports it, through `mifos_integration/`.

## Limits (prototype)
Max `ESCROW_MAX_AMOUNT` (2000 DT) per order and `ESCROW_MAX_OPEN_PER_USER` (20) open orders. No fees. No real
mediation team. No shipping integration. Codes are derived with `HMAC(ESCROW_CODE_SECRET, purpose:id)` and never stored,
and the module refuses to start outside dev without a secret.

## Run
```bash
cd prototype/backend/product_services
python -m escrow.demo [--lang ar]                 # story: protected purchase, auto refund, rewards
uvicorn escrow.dev_app:app --reload               # dev server (escrow + rewards), needs FINFORALL_DEV_TOKENS
cd ../.. && python -m pytest tests/product/usage -q
```
