"""TND amounts. Stored as integer millimes (1 DT = 1000 millimes): no floats."""
from __future__ import annotations

from decimal import Decimal

MILLIMES_PER_DT = 1000
_Q = Decimal("0.001")


def to_millimes(amount: Decimal) -> int:
    quantized = amount.quantize(_Q)
    if quantized != amount:
        raise ValueError("TND amounts have at most 3 decimal places")
    return int(quantized * MILLIMES_PER_DT)


def from_millimes(millimes: int) -> Decimal:
    return (Decimal(millimes) / MILLIMES_PER_DT).quantize(_Q)


def amount_str(millimes: int) -> str:
    """Machine-readable amount, e.g. ``"12.500"``."""
    return str(from_millimes(millimes))


def display(millimes: int) -> str:
    """Human-readable amount, e.g. ``"12.500 DT"``."""
    return f"{from_millimes(millimes)} DT"
