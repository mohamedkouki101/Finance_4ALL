"""Weekly and monthly spending summaries (insights-v1). Deterministic, explainable, honest about gaps.

- actual: completed transactions only. Refunds and reversals reduce the outflow of their original category.
- pending payments are shown apart; failed ones are counted and excluded.
- estimate: month-end outflow at the current pace, only for the current month after 7 days. Labelled.
- coverage: no history -> ``actual`` is null (never a fake 0); under 14 days of history -> insufficient_data.
"""
from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date

from ..money import amount_str

RULE_VERSION = "insights-v1"
MIN_HISTORY_DAYS = 14
ESTIMATE_AFTER_DAYS = 7
OFFSETTING = ("refund", "reversal")


def _flows(rows: list) -> tuple[int, int, dict[str, int]]:
    inflow = outflow = 0
    by_cat: dict[str, int] = defaultdict(int)
    for txn, cat in rows:
        if txn.status != "completed":
            continue
        if txn.kind in OFFSETTING:
            outflow -= txn.amount
            by_cat[cat["category"]] -= txn.amount
        elif txn.amount < 0:
            outflow -= txn.amount
            by_cat[cat["category"]] -= txn.amount
        else:
            inflow += txn.amount
    return inflow, outflow, dict(by_cat)


def summarize(rows: list, start: date, end: date, today: date, previous: list, first_txn_on: date | None) -> dict:
    last_day = min(end, today)
    days_covered = 0 if first_txn_on is None else max(0, (last_day - max(start, first_txn_on)).days + 1)
    insufficient = first_txn_on is None or (last_day - first_txn_on).days < MIN_HISTORY_DAYS
    inflow, outflow, by_cat = _flows(rows)
    _, prev_out, prev_cat = _flows(previous)

    actual = None
    if first_txn_on is not None:
        actual = {"inflow": amount_str(inflow), "outflow": amount_str(outflow), "net": amount_str(inflow - outflow),
                  "by_category": [{"category": c, "outflow": amount_str(v)}
                                  for c, v in sorted(by_cat.items(), key=lambda kv: (-kv[1], kv[0])) if v]}
    change = None
    if first_txn_on is not None:
        deltas = {c: by_cat.get(c, 0) - prev_cat.get(c, 0) for c in set(by_cat) | set(prev_cat)}
        top = sorted(((c, d) for c, d in deltas.items() if d), key=lambda kv: (-abs(kv[1]), kv[0]))[:3]
        change = {"outflow_delta": amount_str(outflow - prev_out),
                  "outflow_pct": round(100 * (outflow - prev_out) / prev_out) if prev_out > 0 else None,
                  "top_changes": [{"category": c, "delta": amount_str(d)} for c, d in top]}

    month_end = None
    is_month = start.day == 1 and end.day == calendar.monthrange(end.year, end.month)[1] and start.month == end.month
    elapsed = (today - start).days + 1
    if is_month and start <= today <= end and elapsed >= ESTIMATE_AFTER_DAYS and not insufficient:
        month_end = amount_str(outflow * end.day // elapsed)

    pending = [txn for txn, _ in rows if txn.status == "pending"]
    return {
        "actual": actual,
        "pending": {"count": len(pending), "outflow": amount_str(sum(-x.amount for x in pending if x.amount < 0))},
        "failed_count": sum(1 for txn, _ in rows if txn.status == "failed"),
        "change_vs_previous": change,
        "estimate": {"month_end_outflow": month_end, "method": "pace"},
        "coverage": {"first_txn_on": first_txn_on.isoformat() if first_txn_on else None,
                     "days_covered": days_covered, "insufficient_data": insufficient},
        "labels": {"actual": "actual", "estimate": "estimate", "source": "simulated"},
        "rule_version": RULE_VERSION,
    }
