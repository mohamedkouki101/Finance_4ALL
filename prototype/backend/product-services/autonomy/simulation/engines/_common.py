"""Input validation shared by the engines. Amounts are integer millimes."""
from __future__ import annotations


def amount(value, name: str, *, allow_none: bool = False) -> int | None:
    if value is None and allow_none:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer amount in millimes")
    if value < 0:
        raise ValueError(f"{name} must not be negative")
    return value
