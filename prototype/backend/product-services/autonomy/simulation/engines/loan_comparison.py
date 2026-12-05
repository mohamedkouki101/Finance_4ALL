"""Compare loan offers by total cost (fixed annuity), in Decimal, rounded half-up to the millime.

payment = P*r / (1 - (1+r)^-n); r = 0 -> ceil(P/n). total_repaid = payment*n + fees.
"""
from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal, getcontext

from ._common import amount

getcontext().prec = 28


def _payment(principal: int, rate_bp: int, months: int) -> int:
    if rate_bp == 0:
        return math.ceil(principal / months)
    r = Decimal(rate_bp) / Decimal(10000)
    p = Decimal(principal) * r / (1 - (1 + r) ** -months)
    return int(p.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def run(params: dict, decisions: dict) -> dict:
    results = []
    for offer in params["offers"]:
        principal = amount(offer["principal"], "principal")
        rate_bp = amount(offer["monthly_rate_bp"], "monthly_rate_bp")
        months = amount(offer["months"], "months")
        fees = amount(offer.get("fees", 0), "fees")
        if months < 1:
            raise ValueError("months must be at least 1")
        payment = _payment(principal, rate_bp, months)
        repaid = payment * months + fees
        results.append({
            "id": offer["id"], "principal": principal, "months": months, "fees": fees,
            "monthly_rate_bp": rate_bp, "monthly_payment": payment,
            "total_repaid": repaid, "total_cost": repaid - principal,
        })
    chosen = decisions.get("chosen_offer_id")
    ids = [o["id"] for o in results]
    if chosen not in ids:
        raise ValueError("chosen_offer_id must be one of the offers")
    cheapest = min(results, key=lambda o: (o["total_cost"], ids.index(o["id"])))["id"]
    return {"offers": results, "cheapest_offer_id": cheapest, "chosen_offer_id": chosen,
            "chosen_is_cheapest": chosen == cheapest}


def passed(outputs: dict) -> bool:
    return outputs["chosen_is_cheapest"]
