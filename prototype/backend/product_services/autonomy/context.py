"""Adapters to data owned by OTHER modules (contracts C2, C3, C4 — all PROPOSED).

Rules: consent first; aggregates only; a missing value stays ``None`` (never 0); every value
carries its origin (fictional | user_entered | platform), source and as_of. When a contract is
not implemented or unavailable we raise ``ContextUnavailable`` and the caller falls back to
labelled manual input. We never call Fineract or read other modules' tables.
"""
from __future__ import annotations

import importlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

from sqlalchemy.orm import Session

from .config import get_settings
from .consent import has_consent
from .money import to_millimes

log = logging.getLogger("finforall.autonomy.context")

Reason = Literal["no_consent", "not_implemented", "unavailable", "no_data", "stale"]
Origin = Literal["fictional", "user_entered", "platform"]

MONTHLY_STALE_AFTER = timedelta(days=35)
WEEKLY_STALE_AFTER = timedelta(days=10)


class ContextUnavailable(Exception):
    def __init__(self, reason: Reason):
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class ContextValue:
    value: int | str | None
    origin: Origin
    source: str | None = None
    as_of: datetime | None = None
    stale: bool = False

    def as_dict(self) -> dict:
        return {"value": self.value, "origin": self.origin, "source": self.source,
                "as_of": self.as_of.isoformat() if self.as_of else None, "stale": self.stale}


def user_entered(value) -> ContextValue:
    return ContextValue(value=value, origin="user_entered")


def fictional(value) -> ContextValue:
    return ContextValue(value=value, origin="fictional")


# Provider seams. ``None`` = look up the owning module lazily (it does not exist yet).
_DEFAULT_IMPORTS = {
    "c2": ("profile", "get_user_language"),
    "c3": ("spending_tracker", "get_spending_summary"),
    "c4": ("autonomy.goals", "context_provider"),  # AUTONOMY's own savings goals
}
_providers: dict[str, Callable | None] = {"c2": None, "c3": None, "c4": None}


def set_provider(contract: str, provider: Callable | None) -> None:
    """Inject a provider (tests, or the gateway once a teammate's module exists)."""
    _providers[contract] = provider


def _provider(contract: str) -> Callable:
    if _providers.get(contract) is not None:
        return _providers[contract]
    module_name, attr = _DEFAULT_IMPORTS[contract]
    try:
        return getattr(importlib.import_module(module_name), attr)
    except (ImportError, AttributeError) as exc:
        raise ContextUnavailable("not_implemented") from exc


def _parse_as_of(raw) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        dt = raw
    else:
        try:
            dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        except ValueError as exc:
            raise ContextUnavailable("unavailable") from exc
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _amount_or_none(raw) -> int | None:
    """Provider amounts we cannot parse make the whole context unavailable (manual input instead)."""
    if raw is None:
        return None
    try:
        return to_millimes(raw)
    except ValueError as exc:
        raise ContextUnavailable("unavailable") from exc


def get_user_language(user_id: str) -> Literal["fr", "ar"] | None:
    """C2. Returns None until the profile owner exposes it."""
    try:
        lang = _provider("c2")(user_id)
    except Exception:  # noqa: BLE001 — any failure means "unknown", never an error for the learner
        return None
    return lang if lang in ("fr", "ar") else None


def get_goal_context(session: Session, user_id: str, goal_id: str | None) -> dict[str, ContextValue]:
    """C4 savings goals -> {"target", "saved"} as ContextValues (platform origin)."""
    if not has_consent(session, user_id, "aut.personalize.savings_goals"):
        raise ContextUnavailable("no_consent")
    if not get_settings().enable_context_c4:
        raise ContextUnavailable("not_implemented")
    provider = _provider("c4")
    try:
        goals = provider(user_id)
    except ContextUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001
        log.warning("c4 provider failed user=%s", user_id)
        raise ContextUnavailable("unavailable") from exc
    if not goals:
        raise ContextUnavailable("no_data")
    goal = next((g for g in goals if g.get("goal_id") == goal_id), goals[0]) if goal_id else goals[0]
    as_of = _parse_as_of(goal.get("as_of"))
    stale = as_of is None or datetime.now(timezone.utc) - as_of > MONTHLY_STALE_AFTER
    source = goal.get("source", "savings_goals")
    return {
        "target": ContextValue(_amount_or_none(goal.get("target_amount")), "platform", source, as_of, stale),
        "saved": ContextValue(_amount_or_none(goal.get("saved_amount")), "platform", source, as_of, stale),
    }


def get_spending_context(session: Session, user_id: str, period: str = "month") -> dict:
    """C3 spending summary (aggregates only). Reserved for the 'My month' scenario."""
    if not has_consent(session, user_id, "aut.personalize.spending_summary"):
        raise ContextUnavailable("no_consent")
    if not get_settings().enable_context_c3:
        raise ContextUnavailable("not_implemented")
    try:
        summary = _provider("c3")(user_id, period)
    except ContextUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ContextUnavailable("unavailable") from exc
    if not summary or summary.get("completeness") == "insufficient":
        raise ContextUnavailable("no_data")
    return summary
