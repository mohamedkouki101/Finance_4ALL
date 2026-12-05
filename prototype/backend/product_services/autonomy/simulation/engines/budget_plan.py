"""Monthly budget plan: does the plan fit the income, are fixed costs covered, is something saved?

monthly_income = income // months_covered (a seasonal payment can cover several months).
planned = fixed_costs + sum(allocations); left_over = monthly_income - planned.
"""
from __future__ import annotations

from ._common import amount

ALLOCATIONS = ("food", "transport", "savings", "other")


def run(params: dict, decisions: dict) -> dict:
    income = amount(params["income"], "income")
    months = amount(params.get("months_covered", 1), "months_covered")
    if months < 1:
        raise ValueError("months_covered must be at least 1")
    fixed = amount(params.get("fixed_costs", 0), "fixed_costs")
    parts = {name: amount(decisions.get(name), name) for name in ALLOCATIONS}
    monthly = income // months
    planned = fixed + sum(parts.values())
    return {
        "monthly_income": monthly, "fixed_costs": fixed, "planned": planned, "left_over": monthly - planned,
        "fixed_covered": monthly >= fixed,
        "savings_share_pct": round(100 * parts["savings"] / monthly) if monthly else 0,
        "over_budget_by": max(0, planned - monthly),
    }


def passed(outputs: dict) -> bool:
    return outputs["left_over"] >= 0 and outputs["savings_share_pct"] > 0
