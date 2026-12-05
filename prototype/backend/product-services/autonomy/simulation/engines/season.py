"""Season (season-v1): a 12-month story where each month's decision carries forward. Pure and deterministic.

Recomputed from month 1 on every call, so there is no hidden state. Order inside month m:
1. cash = balance + income + income_change
2. pay fixed costs + essentials + instalments due + the option's cost_now (from the reserve first when the option
   says so, capped at the reserve)
   family debt is repaid only when the month brings income, at most the cash left, so it never causes a shortfall
3. if cash < 0: the reserve is drawn automatically
4. if still < 0: shortfall; it becomes an informal family debt (no interest) and cash = 0
5. set_aside moves from cash to the reserve, capped at the cash available
6. balance = cash
Mistake tags come from options (``always`` or ``shortfall_within_3``) and from engine flags. Family-support options
only ever carry conditional tags (checked in content). Amounts are integer millimes.
"""
from __future__ import annotations

from ._common import amount

ENGINE_ID = "season-v1"
LOOK_AHEAD = 3


def _options(month: dict) -> dict[str, dict]:
    return {o["id"]: o for o in month["event"]["options"]}


def _schedule(option: dict) -> list[tuple[int, int]]:
    out = []
    for item in option.get("schedule", []):
        offset = amount(item["month_offset"], "month_offset")
        if offset < 1:
            raise ValueError("month_offset must be at least 1")
        out.append((offset, amount(item["amount"], "schedule amount")))
    return out


def run(params: dict, decisions: dict) -> dict:
    months = params["months"]
    chosen = decisions.get("months", [])
    if len(chosen) > len(months):
        raise ValueError("more decisions than months in the season")
    balance = amount(params.get("opening_balance", 0), "opening_balance")
    reserve = amount(params.get("opening_reserve", 0), "opening_reserve")
    due = [0] * (len(months) + 1)  # 1-based instalments due
    family_debt = 0
    states: list[dict] = []
    for m, (month, decision) in enumerate(zip(months, chosen), start=1):
        options = _options(month)
        option = options.get(decision.get("option_id"))
        if option is None:
            raise ValueError("unknown option for this month")
        set_aside = amount(decision.get("set_aside", 0), "set_aside")
        income = amount(month["income"], "income") + int(option.get("income_change", 0))
        for offset, value in _schedule(option):
            if m + offset <= len(months):
                due[m + offset] += value
        reserve_at_start = reserve
        cash = balance + income
        cost_now = amount(option.get("cost_now", 0), "cost_now")
        drawn = 0
        if option.get("from_reserve"):
            drawn = min(cost_now, reserve)
            reserve -= drawn
            cost_now -= drawn
        cash -= amount(month["fixed_costs"], "fixed_costs") + amount(month["essentials"], "essentials") + due[m] + cost_now
        repaid = 0
        if income > 0 and family_debt:
            repaid = min(family_debt, max(0, cash))
            cash -= repaid
            family_debt -= repaid
        if cash < 0:
            draw = min(reserve, -cash)
            reserve -= draw
            cash += draw
            drawn += draw
        short_by = 0
        if cash < 0:
            short_by, cash = -cash, 0
            family_debt += short_by
        applied = min(set_aside, cash)
        cash -= applied
        reserve += applied
        balance = cash
        states.append({
            "month": m, "option_id": option["id"], "event_id": month["event"]["id"], "balance": balance,
            "reserve": reserve, "short_by": short_by, "essentials_covered": short_by == 0, "scheduled_due": due[m],
            "family_debt": family_debt, "family_repaid": repaid, "reserve_drawn": drawn,
            "set_aside_applied": applied, "flags": [], "tags": [],
            "_reserve_at_start": reserve_at_start, "_income": income, "_moment": bool(month["event"].get("moment")),
            "_option": option, "_assisted": bool(decision.get("assisted", False)),
        })
    return _finish(states)


def _shortfall_in(states: list[dict], start: int, end: int) -> bool:
    """Shortfall in months start..end (1-based, inclusive), among the months known."""
    return any(s["short_by"] > 0 for s in states[max(start, 1) - 1:end])


def _finish(states: list[dict]) -> dict:
    tag_months: dict[str, list[int]] = {}
    option_tags = 0
    for s in states:
        m = s["month"]
        for ref in s["_option"].get("mistake_tags", []):
            if ref["when"] == "always" or _shortfall_in(states, m, m + LOOK_AHEAD):
                s["tags"].append(ref["tag"])
                option_tags += 1
        # a "good month": income came in, essentials were covered and cash was left (after any family
        # repayment), yet nothing went to the reserve before a shortfall within 3 months
        if (s["_income"] > 0 and s["short_by"] == 0 and s["balance"] > 0 and s["set_aside_applied"] == 0
                and _shortfall_in(states, m + 1, m + LOOK_AHEAD)):
            s["flags"].append("good_month_illusion")
        if s["short_by"] > 0 and s["_reserve_at_start"] == 0:
            s["flags"].append("empty_reserve_at_event")
        if s["short_by"] > 0 and s["_moment"]:
            s["flags"].append("event_not_planned")
        s["tags"].extend(s["flags"])
        for tag in s["tags"]:
            tag_months.setdefault(tag, []).append(m)
    scam = any(s["_option"].get("scam") for s in states)
    unassisted = sum(1 for s in states if not s["_assisted"])
    for s in states:
        for key in [k for k in s if k.startswith("_")]:
            del s[key]
    lowest = min(states, key=lambda s: s["balance"]) if states else None
    summary = {
        "months_played": len(states),
        "lowest_balance": lowest["balance"] if lowest else None,
        "lowest_month": lowest["month"] if lowest else None,
        "shortfall_months": [s["month"] for s in states if s["short_by"] > 0],
        "events_absorbed": sum(1 for s in states if s["essentials_covered"]),
        "reserve_end": states[-1]["reserve"] if states else None,
        "months_unassisted": unassisted,
        "option_tag_count": option_tags,
        "scam_chosen": scam,
        "mistake_tags": [{"tag": t, "months": ms} for t, ms in tag_months.items()],
    }
    return {"months": states, "summary": summary, "engine_id": ENGINE_ID}


def passed(outputs: dict) -> bool:
    summary = outputs["summary"]
    return not summary["shortfall_months"] and (summary["reserve_end"] or 0) > 0
