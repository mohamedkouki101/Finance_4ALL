"""Ledger port for the USSD channel. Fineract is the source of truth for money.

The real adapter belongs in ``backend/mifos_integration/`` (owned by the wallet-integration
teammate). Plug it in with ``set_ledger(adapter)``; its endpoints must be checked against the
running Fineract API, never invented. Until then ``SimulatedLedger`` stands in: synthetic
accounts **in memory only** (nothing is written to the database), clearly labelled simulated.
It is a stand-in to delete once the real adapter is wired (see merge-dimension-1.md §9).
"""
from __future__ import annotations

import secrets
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol

from .util import utcnow


class InsufficientFunds(Exception):
    pass


class LedgerUnavailable(Exception):
    pass


@dataclass(frozen=True)
class LedgerEntry:
    txn_id: str
    kind: str  # deposit | withdrawal | transfer_in | transfer_out | merchant_payment
    amount_millimes: int
    occurred_at: datetime  # aware UTC


class Ledger(Protocol):
    kind: str  # "simulated" | "fineract" (stored on each receipt as provenance)

    def account_for_user(self, user_id: str) -> str | None:
        """The user's wallet account reference (the backend resolves it, never the client)."""
        ...

    def get_balance(self, account_ref: str) -> int: ...
    def recent(self, account_ref: str, limit: int) -> list[LedgerEntry]: ...
    def transfer(self, from_ref: str, to_ref: str, amount_millimes: int, idem_key: str, note: str) -> str:
        """Moves money once per ``idem_key`` and returns the ledger transaction id."""
        ...


@dataclass
class _Account:
    balance: int
    history: list[LedgerEntry] = field(default_factory=list)


class SimulatedLedger:
    """SIMULATED. Synthetic accounts, in memory, reset on restart. Never a real balance."""

    kind = "simulated"

    def __init__(self, accounts: dict[str, int] | None = None) -> None:
        self._lock = threading.Lock()
        self._accounts: dict[str, _Account] = {}
        self._done: dict[str, str] = {}
        for ref, balance in (accounts or {}).items():
            self.open_account(ref, balance)

    def open_account(self, ref: str, balance: int, history: list[tuple[str, int, int]] | None = None) -> None:
        """``history``: (kind, amount_millimes, hours_ago) synthetic entries for the mini statement."""
        now = utcnow()
        entries = [LedgerEntry(f"SIM-SEED-{secrets.token_hex(3).upper()}", k, a, now - timedelta(hours=h))
                   for k, a, h in (history or [])]
        with self._lock:
            self._accounts[ref] = _Account(balance, sorted(entries, key=lambda e: e.occurred_at, reverse=True))

    def account_for_user(self, user_id: str) -> str:
        """Synthetic account ``SIM-ACC-<USER>``, opened empty on first use."""
        ref = f"SIM-ACC-{user_id.upper()}"[:64]
        with self._lock:
            self._accounts.setdefault(ref, _Account(0))
        return ref

    def _get(self, ref: str) -> _Account:
        acct = self._accounts.get(ref)
        if acct is None:
            raise LedgerUnavailable(f"unknown simulated account {ref}")
        return acct

    def get_balance(self, account_ref: str) -> int:
        with self._lock:
            return self._get(account_ref).balance

    def recent(self, account_ref: str, limit: int) -> list[LedgerEntry]:
        with self._lock:
            return list(self._get(account_ref).history[:limit])

    def transfer(self, from_ref: str, to_ref: str, amount_millimes: int, idem_key: str, note: str) -> str:
        with self._lock:
            if idem_key in self._done:
                return self._done[idem_key]
            src, dst = self._get(from_ref), self._get(to_ref)
            if src.balance < amount_millimes:
                raise InsufficientFunds
            txn_id = f"SIM-TXN-{secrets.token_hex(4).upper()}"
            now = utcnow()
            src.balance -= amount_millimes
            dst.balance += amount_millimes
            src.history.insert(0, LedgerEntry(txn_id, "transfer_out", amount_millimes, now))
            dst.history.insert(0, LedgerEntry(txn_id, "transfer_in", amount_millimes, now))
            self._done[idem_key] = txn_id
            return txn_id


_ledger: Ledger = SimulatedLedger()


def get_ledger() -> Ledger:
    return _ledger


def set_ledger(adapter: Ledger) -> None:
    global _ledger
    _ledger = adapter
