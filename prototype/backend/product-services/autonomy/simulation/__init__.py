"""Deterministic simulation engines. Pure functions: same inputs, same outputs. No LLM."""
from __future__ import annotations

from collections.abc import Callable

from .engines import (budget_plan, goal_projection, income_smoothing, loan_comparison, purchase_options,
                      scam_spotting, season)

ENGINE_VERSION = "engines-v3"  # v3: + season (season-v1)

_MODULES = {
    "income_smoothing": income_smoothing,
    "loan_comparison": loan_comparison,
    "scam_spotting": scam_spotting,
    "goal_projection": goal_projection,
    "budget_plan": budget_plan,
    "purchase_options": purchase_options,
    "season": season,
}

ENGINES: dict[str, Callable[[dict, dict], dict]] = {name: m.run for name, m in _MODULES.items()}
ENGINE_PASSED: dict[str, Callable[[dict], bool]] = {name: m.passed for name, m in _MODULES.items()}
