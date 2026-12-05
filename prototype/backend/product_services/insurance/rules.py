"""Fit feature — deterministic suggestion rules (spec: specs/features/fit-insurance-discovery.md §5).

Pure functions: no database, no Fineract, no LLM. Input is the minimum the tracker can give
(category, amount, date per categorized transaction). Every suggestion is information only
and simulated; it is never an offer, price or eligibility decision.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .messages import render

RULES_NAME = "fit-rules-v1"
MAX_SUGGESTIONS = 3
MIN_HISTORY_DAYS = 30
MIN_CATEGORIZED = 10
UNCATEGORIZED = "uncategorized"
# Never used as a signal: health is an inferred sensitive trait (CLAUDE.md §9).
SENSITIVE_CATEGORIES = frozenset({"health", "pharmacy", "medical"})


@dataclass(frozen=True)
class Txn:
    category: str
    amount: Decimal
    day: date
    txn_id: str = ""  # Fineract txn id (or persona id) for provenance


@dataclass(frozen=True)
class Rule:
    rule_id: str
    category: str
    product_type: str
    min_count: int
    window_days: int
    min_amount: Decimal = Decimal("0")


DEFAULT_RULES: tuple[Rule, ...] = (
    Rule("transport", "transport", "accident_travel", min_count=4, window_days=60),
    Rule("agri", "agri_inputs", "agricultural", min_count=2, window_days=90),
    Rule("business", "business_income", "small_business", min_count=10, window_days=30),
    Rule("school", "school", "education", min_count=2, window_days=90),
    Rule("device", "electronics", "device", min_count=1, window_days=180, min_amount=Decimal("300")),
)


@dataclass(frozen=True)
class Suggestion:
    product_type: str
    rule_id: str
    rule_version: str
    count: int
    period_days: int
    message: dict[str, str]
    source_txn_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class SuggestionResult:
    suggestions: list[Suggestion]
    insufficient_data: bool
    ignored_uncategorized: int
    rule_version: str


def rules_version(rules: tuple[Rule, ...] = DEFAULT_RULES) -> str:
    """Changes automatically whenever a threshold changes, so provenance stays honest."""
    digest = hashlib.sha256(repr(rules).encode()).hexdigest()[:8]
    return f"{RULES_NAME}+{digest}"


def suggest(
    txns: list[Txn],
    today: date,
    rules: tuple[Rule, ...] = DEFAULT_RULES,
    hidden: frozenset[str] = frozenset(),
) -> SuggestionResult:
    """`hidden`: product types the user marked "Not for me" (skipped before taking the top 3)."""
    version = rules_version(rules)
    ignored = sum(1 for t in txns if t.category == UNCATEGORIZED)
    usable = [t for t in txns if t.category != UNCATEGORIZED and t.category not in SENSITIVE_CATEGORIES]

    if _insufficient(usable, today):
        return SuggestionResult([], True, ignored, version)

    scored = []
    for rule in rules:
        if rule.category in SENSITIVE_CATEGORIES or rule.product_type in hidden:
            continue
        matching = [
            t for t in usable
            if t.category == rule.category
            and 0 <= (today - t.day).days <= rule.window_days
            and t.amount >= rule.min_amount
        ]
        if len(matching) >= rule.min_count:
            scored.append((len(matching) / rule.min_count, rule, matching))

    scored.sort(key=lambda item: item[0], reverse=True)  # stable: ties keep rule order
    suggestions = [
        Suggestion(rule.product_type, rule.rule_id, version, len(matching), rule.window_days,
                   render(rule.product_type, count=len(matching), days=rule.window_days),
                   tuple(t.txn_id for t in matching if t.txn_id))
        for _, rule, matching in scored[:MAX_SUGGESTIONS]
    ]
    return SuggestionResult(suggestions, False, ignored, version)


def _insufficient(usable: list[Txn], today: date) -> bool:
    if len(usable) < MIN_CATEGORIZED:
        return True
    oldest = min(t.day for t in usable)
    return (today - oldest).days < MIN_HISTORY_DAYS
