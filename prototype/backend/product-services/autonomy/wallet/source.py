"""Wallet data seam. AUTONOMY never stores transactions or balances: it reads them from a source.

Only the synthetic source exists today (demo personas, labelled simulated). A Fineract-backed source is
planned and would implement the same ``transactions`` method through ``backend/mifos-integration``.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal, Protocol

Kind = Literal["income", "cash_in", "cash_out", "merchant", "transfer_in", "transfer_out", "refund", "reversal",
               "fee"]
Status = Literal["completed", "pending", "failed"]


@dataclass(frozen=True)
class Txn:
    id: str
    user_id: str
    booked_on: date
    amount: int  # signed millimes, inflow > 0
    kind: Kind
    counterparty: str
    merchant_type: str | None
    status: Status
    recurring: bool
    refers_to: str | None = None
    simulated: bool = True


class WalletSource(Protocol):
    def transactions(self, user_id: str, start: date, end: date) -> list[Txn]: ...
