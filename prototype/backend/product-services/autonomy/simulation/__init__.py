"""Deterministic simulation engines. Pure functions: same inputs, same outputs. No LLM."""
from __future__ import annotations

from collections.abc import Callable

from .engines import goal_projection, income_smoothing, loan_comparison, scam_spotting

ENGINE_VERSION = "engines-v1"

_MODULES = {
    "income_smoothing": income_smoothing,
    "loan_comparison": loan_comparison,
    "scam_spotting": scam_spotting,
    "goal_projection": goal_projection,
}

ENGINES: dict[str, Callable[[dict, dict], dict]] = {name: m.run for name, m in _MODULES.items()}
ENGINE_PASSED: dict[str, Callable[[dict], bool]] = {name: m.passed for name, m in _MODULES.items()}
