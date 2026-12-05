"""Money and time helpers. TND as integer millimes (no floats); DB datetimes are naive UTC."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

TUNIS = timezone(timedelta(hours=1), name="Africa/Tunis")  # UTC+1 all year, no DST
_Q = Decimal("0.001")


def to_millimes(amount: Decimal) -> int:
    q = amount.quantize(_Q)
    if q != amount:
        raise ValueError("TND amounts have at most 3 decimal places")
    return int(q * 1000)


def amount_str(millimes: int) -> str:
    return str((Decimal(millimes) / 1000).quantize(_Q))


def display(millimes: int) -> str:
    return f"{amount_str(millimes)} DT"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def naive_utcnow() -> datetime:
    return utcnow().replace(tzinfo=None)


def to_naive(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def aware(dt: datetime | None) -> datetime | None:
    return None if dt is None else dt.replace(tzinfo=timezone.utc)


def local_date(dt: datetime) -> str:
    """``dd/mm/YYYY`` in Tunis time, for messages."""
    return aware(dt).astimezone(TUNIS).strftime("%d/%m/%Y")


def local_day(dt: datetime):
    """Local (Tunis) calendar date of an aware datetime."""
    return dt.astimezone(TUNIS).date()


def week_key(dt: datetime) -> str:
    """ISO week of the local date, e.g. ``2026-W49`` (weeks start Monday)."""
    y, w, _ = local_day(dt).isocalendar()
    return f"{y}-W{w:02d}"
