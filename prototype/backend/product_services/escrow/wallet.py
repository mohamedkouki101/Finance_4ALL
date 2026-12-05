"""Wallet adapter for holds. SIMULATED: FinALL never holds or moves money.

A real implementation would live in ``backend/mifos_integration/`` and only if the
wallet provider exposes a hold/escrow capability (never invent Fineract endpoints).
Swap it with ``set_wallet(adapter)``; the adapter returns opaque references kept for
provenance.
"""
from __future__ import annotations

import secrets
from typing import Protocol


class WalletAdapter(Protocol):
    def hold(self, order_id: str, buyer_id: str, amount_millimes: int) -> str: ...
    def release(self, order_id: str, seller_id: str, amount_millimes: int) -> str: ...
    def refund(self, order_id: str, buyer_id: str, amount_millimes: int) -> str: ...


class SimulatedWallet:
    simulated = True

    def hold(self, order_id: str, buyer_id: str, amount_millimes: int) -> str:
        return f"SIM-HOLD-{secrets.token_hex(4).upper()}"

    def release(self, order_id: str, seller_id: str, amount_millimes: int) -> str:
        return f"SIM-RELEASE-{secrets.token_hex(4).upper()}"

    def refund(self, order_id: str, buyer_id: str, amount_millimes: int) -> str:
        return f"SIM-REFUND-{secrets.token_hex(4).upper()}"


_wallet: WalletAdapter = SimulatedWallet()


def get_wallet() -> WalletAdapter:
    return _wallet


def set_wallet(adapter: WalletAdapter) -> None:
    global _wallet
    _wallet = adapter
