"""Daily debrief (debrief-v1): what happened on a day, what is estimated, what is missing, one thing to learn.

Deterministic. Observations are facts from completed transactions; pending ones are named apart; the
estimate is labelled; a missing or unfinished day is said plainly. Suggestions are options, never orders.
"""
from __future__ import annotations

import calendar
from collections import Counter
from datetime import date, timedelta

from ..money import display
from .insights import OFFSETTING
from .texts import render

RULE_VERSION = "debrief-v1"
SPIKE_FACTOR = 2
SPIKE_MIN = 10_000  # 10 DT
INCOME_KINDS = ("income", "cash_in", "transfer_in")


def _outflow(rows: list) -> int:
    total = 0
    for txn, _ in rows:
        if txn.status == "completed" and (txn.amount < 0 or txn.kind in OFFSETTING):
            total -= txn.amount
    return total


def daily_debrief(rows: list, day: date, today: date) -> dict:
    facts: list[dict] = []
    estimates: list[dict] = []
    missing: list[dict] = []
    link = suggestion = None
    if not rows:
        missing.append({"code": "no_history"})
    else:
        on_day = [(t, c) for t, c in rows if t.booked_on == day]
        done = [(t, c) for t, c in on_day if t.status == "completed"]
        paid = [t for t, _ in done if t.amount < 0]
        spent = _outflow(on_day)
        week = [(t, c) for t, c in rows if day - timedelta(days=7) <= t.booked_on < day]
        average = _outflow(week) // 7
        income = sum(t.amount for t, _ in done if t.kind in INCOME_KINDS)
        refunds = sum(t.amount for t, _ in done if t.kind in OFFSETTING)
        pending = [t for t, _ in on_day if t.status == "pending"]
        dupes = [k for k, n in Counter((t.counterparty, t.amount) for t in paid).items() if n >= 2]

        if paid:
            facts.append({"code": "spent_today", "values": {"amount": display(spent), "count": len(paid)}})
        if income:
            facts.append({"code": "income_received", "values": {"amount": display(income)}})
        if refunds:
            facts.append({"code": "refund_received", "values": {"amount": display(refunds)}})
        if pending:
            facts.append({"code": "pending_payments", "values": {
                "count": len(pending), "amount": display(sum(-t.amount for t in pending if t.amount < 0))}})
        if dupes:
            facts.append({"code": "possible_duplicate", "values": {"amount": display(-dupes[0][1])}})
        spike = spent > SPIKE_MIN and spent > SPIKE_FACTOR * average
        if spike:
            facts.append({"code": "spike_vs_week", "values": {"amount": display(spent), "average": display(average)}})
        if not on_day:
            facts.append({"code": "no_activity", "values": {}})

        if dupes:
            link = {"kind": "lesson", "target_id": "protect_my_account", "reason_code": "possible_duplicate"}
            suggestion = {"code": "check_duplicate", "values": {}}
        elif spike:
            link = {"kind": "lesson", "target_id": "understanding_my_spending", "reason_code": "spending_spike"}
            suggestion = {"code": "review_category", "values": {}}
        elif income:
            link = {"kind": "scenario", "target_id": "first_harvest_income", "reason_code": "income_day"}
            suggestion = {"code": "set_aside_part", "values": {}}
        elif paid:
            suggestion = {"code": "note_plan", "values": {}}

        month_start = day.replace(day=1)
        elapsed = (day - month_start).days + 1
        if day.year == today.year and day.month == today.month and elapsed >= 7:
            month_rows = [(t, c) for t, c in rows if month_start <= t.booked_on <= day]
            days_in_month = calendar.monthrange(day.year, day.month)[1]
            estimates.append({"code": "month_end_outflow",
                              "values": {"amount": display(_outflow(month_rows) * days_in_month // elapsed)}})
    if day >= today:
        missing.append({"code": "day_not_closed"})

    ordered = facts + estimates + missing + ([suggestion] if suggestion else [])
    return {
        "date": day.isoformat(), "facts": facts, "estimates": estimates, "missing": missing,
        "learning_link": link, "suggestion": suggestion,
        "texts": {lang: [render(i["code"], i.get("values"), lang) for i in ordered] for lang in ("fr", "ar")},
        "rule_version": RULE_VERSION, "data_label": "simulated",
    }
