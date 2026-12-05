"""Wallet data seam: ``get_wallet_source()`` returns the configured source (synthetic only for now)."""
from __future__ import annotations

from .source import Txn, WalletSource

_override: WalletSource | None = None


def set_wallet_source(source: WalletSource | None) -> None:
    """Tests and demos can inject a source; ``None`` restores the configured one."""
    global _override
    _override = source


def get_wallet_source() -> WalletSource:
    if _override is not None:
        return _override
    from ..config import get_settings

    name = get_settings().wallet_source
    if name == "synthetic":
        from .synthetic import SyntheticWallet

        return SyntheticWallet()
    raise NotImplementedError(f"wallet source {name!r} is planned, not implemented")


__all__ = ["Txn", "WalletSource", "get_wallet_source", "set_wallet_source"]
