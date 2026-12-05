"""Period boundaries in Tunisia local time.

Tunisia is UTC+1 all year (no DST since 2009), so a fixed offset is correct
and avoids depending on the tz database (missing by default on Windows).
Datetimes are stored in the DB as *naive UTC*; these helpers convert.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

TUNIS = timezone(timedelta(hours=1), name="Africa/Tunis")
PERIODS = ("day", "week", "month")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def to_naive_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def from_naive_utc(dt: datetime | None) -> datetime | None:
    return None if dt is None else dt.replace(tzinfo=timezone.utc)


def period_bounds(moment: datetime, period: str) -> tuple[datetime, datetime]:
    """Return ``(start, end)`` as aware UTC datetimes for the local period containing ``moment``.

    Weeks start on Monday. ``end`` is exclusive.
    """
    local = moment.astimezone(TUNIS)
    day_start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "day":
        start, end = day_start, day_start + timedelta(days=1)
    elif period == "week":
        start = day_start - timedelta(days=local.weekday())
        end = start + timedelta(days=7)
    elif period == "month":
        start = day_start.replace(day=1)
        end = (start + timedelta(days=32)).replace(day=1)
    else:
        raise ValueError(f"unknown period: {period}")
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def local_date_label(moment: datetime) -> str:
    """``YYYY-MM-DD`` of the local (Tunis) date, used in dedupe keys."""
    return moment.astimezone(TUNIS).date().isoformat()


def local_display(moment: datetime) -> str:
    return moment.astimezone(TUNIS).strftime("%d/%m/%Y %H:%M")
