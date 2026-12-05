"""My money: consent gate, period windows, categorized transactions and user corrections.

Transactions are read from the wallet source on every request and never stored here. Only the user's own
category corrections are stored (``aut_category_overrides``).
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..consent import has_consent
from ..errors import api_error
from ..models import CategoryOverride
from . import categorize as cat
from ..money import amount_str
from ..wallet import Txn, get_wallet_source

SPENDING_SCOPE = "aut.personalize.spending_summary"
HISTORY_START = date(2000, 1, 1)
Period = Literal["week", "month"]


def today() -> date:
    return date.today()


def require_money_consent(session: Session, user_id: str) -> None:
    if not has_consent(session, user_id, SPENDING_SCOPE):
        raise api_error(403, "consent_required", "Allow the use of your wallet data first")


def period_bounds(period: Period, offset: int, ref: date) -> tuple[date, date]:
    """Calendar month or ISO week (Monday start). ``offset`` 0 = current, 1 = previous, ..."""
    if period == "week":
        start = ref - timedelta(days=ref.weekday()) - timedelta(weeks=offset)
        return start, start + timedelta(days=6)
    y, m = ref.year, ref.month - offset
    while m <= 0:
        y, m = y - 1, m + 12
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def overrides_for(session: Session, user_id: str) -> dict:
    rows = session.scalars(select(CategoryOverride).where(CategoryOverride.user_id == user_id))
    out: dict = {"txn": {}, "counterparty": {}}
    for r in rows:
        if r.txn_id:
            out["txn"][r.txn_id] = r.category
        elif r.counterparty:
            out["counterparty"][r.counterparty] = r.category
    return out


def history(user_id: str, end: date) -> list[Txn]:
    return get_wallet_source().transactions(user_id, HISTORY_START, end)


def categorized(session: Session, user_id: str, txns: list[Txn], all_txns: list[Txn] | None = None) -> list:
    """[(txn, category result)]; ``all_txns`` resolves refunds whose original is outside the window."""
    by_id = {t.id: t for t in (all_txns if all_txns is not None else txns)}
    overrides = overrides_for(session, user_id)
    return [(t, cat.categorize(t, overrides, by_id)) for t in txns]


def txn_view(t: Txn, c: dict) -> dict:
    return {"id": t.id, "booked_on": t.booked_on.isoformat(), "amount": amount_str(t.amount),
            "direction": "in" if t.amount > 0 else "out", "kind": t.kind, "counterparty": t.counterparty,
            "status": t.status, "recurring": t.recurring, "category": c["category"],
            "category_source": c["source"], "rule_id": c["rule_id"], "confidence": c["confidence"],
            "rule_version": c["rule_version"], "simulated": t.simulated}


def list_transactions(session: Session, user_id: str, period: Period, offset: int, page: int, size: int) -> dict:
    require_money_consent(session, user_id)
    ref = today()
    start, end = period_bounds(period, offset, ref)
    every = history(user_id, ref)
    window = sorted((t for t in every if start <= t.booked_on <= end), key=lambda t: (t.booked_on, t.id),
                    reverse=True)
    rows = categorized(session, user_id, window, every)
    chunk = rows[(page - 1) * size: page * size]
    return {"items": [txn_view(t, c) for t, c in chunk], "page": page, "size": size, "total": len(rows),
            "period": {"kind": period, "start": start.isoformat(), "end": end.isoformat()},
            "categories": list(cat.CATEGORIES), "data_label": "simulated"}


def correct_category(session: Session, user_id: str, txn_id: str, category: str, apply_to_counterparty: bool) -> dict:
    require_money_consent(session, user_id)
    if category not in cat.CATEGORIES:
        raise api_error(422, "unknown_category", "Unknown category")
    every = history(user_id, today())
    txn = next((t for t in every if t.id == txn_id), None)
    if txn is None:
        raise api_error(404, "not_found", "Transaction not found")
    column = CategoryOverride.counterparty if apply_to_counterparty else CategoryOverride.txn_id
    value = txn.counterparty if apply_to_counterparty else txn.id
    row = session.scalar(select(CategoryOverride).where(CategoryOverride.user_id == user_id, column == value))
    if row is None:
        row = CategoryOverride(user_id=user_id, txn_id=None if apply_to_counterparty else txn.id,
                               counterparty=txn.counterparty if apply_to_counterparty else None)
        session.add(row)
    row.category = category
    session.commit()
    (t, c), = categorized(session, user_id, [txn], every)
    return txn_view(t, c)


def spending_summary(session: Session, user_id: str, period: Period, offset: int) -> dict:
    from .insights import summarize

    require_money_consent(session, user_id)
    ref = today()
    start, end = period_bounds(period, offset, ref)
    prev_start, prev_end = period_bounds(period, offset + 1, ref)
    every = history(user_id, ref)
    cur = categorized(session, user_id, [t for t in every if start <= t.booked_on <= end], every)
    prev = categorized(session, user_id, [t for t in every if prev_start <= t.booked_on <= prev_end], every)
    first = min((t.booked_on for t in every), default=None)
    out = summarize(cur, start, end, ref, prev, first)
    out["period"] = {"kind": period, "start": start.isoformat(), "end": end.isoformat(), "is_current": offset == 0}
    out["data_label"] = "simulated"
    return out


def debrief_for(session: Session, user_id: str, day: date | None) -> dict:
    from .debrief import daily_debrief

    require_money_consent(session, user_id)
    ref = today()
    day = day or ref - timedelta(days=1)
    every = history(user_id, ref)
    return daily_debrief(categorized(session, user_id, [t for t in every if t.booked_on <= day], every), day, ref)


def monthly_nets_from(txns: list[Txn], ref: date, months: int = 6) -> list[int]:
    """Net (completed inflow - outflow) of each of the last ``months`` full calendar months that have data."""

    out = []
    for offset in range(months, 0, -1):
        start, end = period_bounds("month", offset, ref)
        rows = [t for t in txns if start <= t.booked_on <= end and t.status == "completed"]
        if rows:
            out.append(sum(t.amount for t in rows))
    return out


def monthly_nets(session: Session, user_id: str, months: int = 6) -> list[int]:
    ref = today()
    return monthly_nets_from(history(user_id, ref), ref, months)


def monthly_flows(session: Session, user_id: str, months: int = 3) -> list[dict]:
    """Completed inflow/outflow/net of each of the last ``months`` full calendar months that have data, oldest
    first. Refunds and reversals offset outflow (same rule as the summaries). ``offset`` 1 = last full month."""
    from .insights import _flows

    ref = today()
    txns = history(user_id, ref)
    out = []
    for offset in range(months, 0, -1):
        start, end = period_bounds("month", offset, ref)
        rows = [(t, {"category": ""}) for t in txns if start <= t.booked_on <= end and t.status == "completed"]
        if rows:
            inflow, outflow, _ = _flows(rows)
            out.append({"offset": offset, "start": start, "inflow": inflow, "outflow": outflow,
                        "net": inflow - outflow})
    return out
