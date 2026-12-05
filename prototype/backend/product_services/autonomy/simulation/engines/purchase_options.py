"""Buying something: pay cash now, pay in instalments, or save first (keeping a safety buffer).

cash: total = price, buffer = cash_available - price.
installments: total = months*monthly + fee; buffer = cash_available - fee - max(0, monthly - monthly_free)*months.
save_first: months = ceil((price + min_buffer - cash_available) / monthly_free), at least 0;
            buffer = cash_available + months*monthly_free - price.
Passing = the chosen option is the cheapest among the options that keep buffer >= min_buffer.
"""
from __future__ import annotations

import math

from ._common import amount

CHOICES = ("cash", "installments", "save_first")


def run(params: dict, decisions: dict) -> dict:
    price = amount(params["price"], "price")
    cash = amount(params["cash_available"], "cash_available")
    free = amount(params["monthly_free"], "monthly_free")
    min_buffer = amount(params.get("min_buffer", 0), "min_buffer")
    inst = params["installment"]
    months, monthly, fee = (amount(inst["months"], "months"), amount(inst["monthly"], "monthly"),
                            amount(inst.get("fee", 0), "fee"))
    choice = decisions.get("choice")
    if choice not in CHOICES:
        raise ValueError("choice must be cash, installments or save_first")
    wait = max(0, math.ceil((price + min_buffer - cash) / free)) if free else None
    options = {
        "cash": {"total_paid": price, "months_until_owned": 0, "buffer_left": cash - price},
        "installments": {"total_paid": months * monthly + fee, "months_until_owned": 0,
                         "buffer_left": cash - fee - max(0, monthly - free) * months},
        "save_first": {"total_paid": price, "months_until_owned": wait,
                       "buffer_left": cash + (wait or 0) * free - price if wait is not None else cash - price},
    }
    safe = [c for c in CHOICES if options[c]["buffer_left"] >= min_buffer and options[c]["months_until_owned"] is not None]
    cheapest = min(safe, key=lambda c: (options[c]["total_paid"], options[c]["months_until_owned"]), default=None)
    return {"options": options, "chosen": choice, "cheapest_safe": cheapest, "min_buffer": min_buffer}


def passed(outputs: dict) -> bool:
    return outputs["chosen"] == outputs["cheapest_safe"]
