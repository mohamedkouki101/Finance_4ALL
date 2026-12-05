"""Money, time and phone helpers. TND as integer millimes (no floats); DB datetimes are naive UTC."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

TUNIS = timezone(timedelta(hours=1), name="Africa/Tunis")  # UTC+1 all year, no DST
_Q = Decimal("0.001")
_AMOUNT = re.compile(r"^\d{1,7}([.,]\d{1,3})?$")
E164 = re.compile(r"^\+[1-9]\d{7,14}$")


def parse_amount(raw: str) -> int | None:
    """Keypad amount ("50", "12.5", "12,500") -> millimes, or None if not a positive TND amount."""
    raw = raw.strip()
    if not _AMOUNT.match(raw):
        return None
    try:
        value = Decimal(raw.replace(",", "."))
    except InvalidOperation:
        return None
    millimes = int(value.quantize(_Q) * 1000)
    return millimes if millimes > 0 else None


def amount_str(millimes: int) -> str:
    return str((Decimal(millimes) / 1000).quantize(_Q))


def display(millimes: int) -> str:
    return f"{amount_str(millimes)} DT"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def naive(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def aware(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt


def tunis_day(dt: datetime) -> date:
    return aware(dt).astimezone(TUNIS).date()


def tunis_day_bounds_utc(day: date) -> tuple[datetime, datetime]:
    """Naive UTC [start, end) of a Tunis calendar day."""
    start = datetime(day.year, day.month, day.day, tzinfo=TUNIS)
    return naive(start), naive(start + timedelta(days=1))


def normalize_phone(raw: str) -> str | None:
    raw = raw.strip().replace(" ", "")
    return raw if E164.match(raw) else None


def local_to_e164(digits: str, country_prefix: str = "+216") -> str | None:
    """Recipient typed on the keypad: 8 local digits (Tunisia), or a full number starting with 216."""
    if not digits.isdigit():
        return None
    if len(digits) == 8:
        return country_prefix + digits
    if len(digits) == 11 and digits.startswith("216"):
        return "+" + digits
    return None


def mask_phone(phone: str) -> str:
    """+21698123456 -> +216 98 *** 456 (never the full number in logs or on screen)."""
    return f"{phone[:4]} {phone[4:6]} *** {phone[-3:]}" if len(phone) >= 10 else "***"
