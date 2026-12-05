"""Irregular / seasonal income: month-by-month balance with a constant monthly spend.

balance_0 = opening_balance; balance_m = balance_{m-1} + income_m - spend - events_m.
Events (optional, ``params["events"]``) are one-off costs in a given month, e.g. a medical bill.
"""
from __future__ import annotations

from ._common import amount


def run(params: dict, decisions: dict) -> dict:
    incomes = [amount(v, "income_by_month") for v in params["income_by_month"]]
    events = [{"month": amount(e["month"], "month"), "amount": amount(e["amount"], "amount")}
              for e in params.get("events", [])]
    if any(not 1 <= e["month"] <= len(incomes) for e in events):
        raise ValueError("event month outside the simulation")
    for e in events:
        incomes[e["month"] - 1] -= e["amount"]  # net of one-off costs (may go below 0)
    balance = amount(params.get("opening_balance", 0), "opening_balance")
    spend = amount(decisions.get("monthly_spend"), "monthly_spend")
    balances: list[int] = []
    first_shortfall = None
    for month, income in enumerate(incomes, start=1):
        balance = balance + income - spend
        balances.append(balance)
        if balance < 0 and first_shortfall is None:
            first_shortfall = month
    # Largest constant spend that never goes negative: min over m of (opening + income_1..m) // m.
    opening = amount(params.get("opening_balance", 0), "opening_balance")
    cumulative, safe = opening, None
    for month, income in enumerate(incomes, start=1):
        cumulative += income
        candidate = cumulative // month
        safe = candidate if safe is None else min(safe, candidate)
    return {
        "max_safe_monthly_spend": safe if safe is not None else 0,
        "balances": balances,
        "first_shortfall_month": first_shortfall,
        "end_balance": balances[-1] if balances else balance,
        "min_balance": min(balances) if balances else balance,
        "monthly_spend": spend,
        "total_income": sum(incomes) + sum(e["amount"] for e in events)
        + amount(params.get("opening_balance", 0), "opening_balance"),
        "events_applied": events,
    }


def passed(outputs: dict) -> bool:
    return outputs["first_shortfall_month"] is None
