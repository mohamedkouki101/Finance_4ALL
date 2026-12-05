"""Synthetic demo personas for the USSD simulator. SYNTHETIC DATA ONLY, dev/demo only.

Phones, names and balances are invented. The balances live only in the in-memory
``SimulatedLedger``; with a real ledger adapter, ``seed_demo`` links the phones to the accounts
the adapter resolves and opens nothing.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from . import pin
from .ledger import SimulatedLedger, get_ledger
from .models import PhoneLink

DEMO_PIN = "1357"  # synthetic personas only; real users choose their own PIN at activation

# phone, user_id, first name shown to senders, opening balance (millimes), history (kind, millimes, hours ago)
PERSONAS = [
    ("+21698123456", "baya", "Baya", 412_500,
     [("deposit", 150_000, 30), ("merchant_payment", 12_500, 20), ("transfer_in", 40_000, 3)]),
    ("+21650111222", "sami", "Sami", 1_280_000,
     [("deposit", 600_000, 50), ("withdrawal", 100_000, 26), ("merchant_payment", 35_200, 2)]),
    ("+21622333444", "amine", "Amine", 950_000,
     [("deposit", 300_000, 72), ("merchant_payment", 18_000, 5)]),
]


def seed_demo(session: Session) -> int:
    """Create the active synthetic links that don't exist yet. Returns how many were created."""
    ledger = get_ledger()
    created = 0
    for phone, user_id, name, balance, history in PERSONAS:
        if isinstance(ledger, SimulatedLedger):
            ref = f"SIM-ACC-{user_id.upper()}"
            ledger.open_account(ref, balance, history)
        else:
            ref = ledger.account_for_user(user_id)
            if not ref:
                continue
        if session.get(PhoneLink, phone) is not None:
            continue
        salt = pin.new_salt()
        session.add(PhoneLink(phone_e164=phone, user_id=user_id, account_ref=ref, display_name=name,
                              status="active", pin_salt=salt, pin_hash=pin.hash_pin(DEMO_PIN, salt),
                              synthetic=True))
        created += 1
    session.commit()
    return created
