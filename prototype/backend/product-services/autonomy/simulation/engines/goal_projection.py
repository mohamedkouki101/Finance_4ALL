"""Months needed to reach a savings goal. A missing value is never treated as zero."""
from __future__ import annotations

import math

from ._common import amount


def run(params: dict, decisions: dict) -> dict:
    target = amount(params.get("target"), "target", allow_none=True)
    saved = amount(params.get("saved"), "saved", allow_none=True)
    contribution = amount(decisions.get("monthly_contribution"), "monthly_contribution")
    if target is None or saved is None:
        return {"months_needed": None, "status": "insufficient_data", "remaining": None}
    remaining = max(0, target - saved)
    if remaining == 0:
        return {"months_needed": 0, "status": "reached", "remaining": 0}
    if contribution == 0:
        return {"months_needed": None, "status": "no_contribution", "remaining": remaining}
    return {"months_needed": math.ceil(remaining / contribution), "status": "on_track", "remaining": remaining}


def passed(outputs: dict) -> bool:
    return outputs["status"] in {"reached", "on_track"}
