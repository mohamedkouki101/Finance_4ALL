"""Read-only access to a savings (wallet) account's transactions in Fineract.

Endpoint and fields verified on the running Fineract (OpenAPI /fineract-provider/fineract.json and a live response):
GET /savingsaccounts/{id}?associations=transactions → transactions[]: id, externalId, amount, reversed,
date [y, m, d], note, entryType (CREDIT/DEBIT), transactionType.deposit / .withdrawal.
Nothing here is stored: Fineract stays the source of truth (CLAUDE.md §2).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class WalletTxn:
    id: int
    external_id: str | None
    amount: Decimal
    day: date
    direction: str          # "credit" | "debit"
    note: str
    reversed: bool
    is_payment: bool        # deposit or withdrawal (not interest, fees, holds…)


def savings_transactions(client, savings_id: int) -> list[WalletTxn]:
    account = client.get(f"/savingsaccounts/{int(savings_id)}", params={"associations": "transactions"})
    rows = []
    for t in account.get("transactions", []):
        kind = t.get("transactionType") or {}
        y, m, d = t["date"]
        rows.append(WalletTxn(
            id=int(t["id"]),
            external_id=t.get("externalId") or None,
            amount=Decimal(str(t["amount"])),
            day=date(y, m, d),
            direction="credit" if t.get("entryType") == "CREDIT" else "debit",
            note=t.get("note") or "",
            reversed=bool(t.get("reversed")),
            is_payment=bool(kind.get("deposit") or kind.get("withdrawal")),
        ))
    return rows
