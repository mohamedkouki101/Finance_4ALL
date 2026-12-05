"""TND amounts. Stored as integer millimes (1 DT = 1000 millimes): no floats."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

MILLIMES_PER_DT = 1000
_Q = Decimal("0.001")
MAX_DT = Decimal("1000000000")  # 1 billion DT: far above any learning scenario, keeps quantize in range


def to_millimes(amount: Decimal | str | int) -> int:
    try:
        value = Decimal(str(amount))
    except InvalidOperation as exc:
        raise ValueError("Invalid amount") from exc
    if not value.is_finite() or abs(value) > MAX_DT:
        raise ValueError("Invalid amount")
    try:
        quantized = value.quantize(_Q)
    except InvalidOperation as exc:
        raise ValueError("Invalid amount") from exc
    if quantized != value:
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
