"""The protected purchase state machine (pure, no I/O). Rule version ``escrow-v1``.

Roles (defined before building, per CLAUDE.md):
- **seller**: describes the item and delivers it; can refund the buyer at any time before release.
- **buyer**: funds the hold (simulated), confirms receipt or opens a dispute.
- **system**: release after confirmation, and timeouts (expiry, refund if never delivered,
  auto-confirm if the buyer stays silent after delivery).
- **mediator**: settles a dispute (simulated back office, internal token only).

Either buyer or seller can create the order; the other party joins with an invite code.

    CREATED --fund--> FUNDED --mark_delivered--> DELIVERED --confirm_receipt--> CONFIRMED --release--> RELEASED
    CREATED --cancel / expire--> CANCELLED / EXPIRED
    FUNDED, DELIVERED --open_dispute--> DISPUTE --resolve_refund / resolve_release--> REFUNDED / RELEASED
    FUNDED, DELIVERED, DISPUTE --refund (seller)--> REFUNDED
    FUNDED --timeout_refund--> REFUNDED            (seller never delivered)
    DELIVERED --auto_confirm / confirm_by_code--> CONFIRMED
"""
from __future__ import annotations

from dataclasses import dataclass

RULE_VERSION = "escrow-v1"

STATES = ("CREATED", "FUNDED", "DELIVERED", "CONFIRMED", "RELEASED", "DISPUTE", "REFUNDED", "CANCELLED", "EXPIRED")
TERMINAL = frozenset({"RELEASED", "REFUNDED", "CANCELLED", "EXPIRED"})
OPEN = frozenset(STATES) - TERMINAL


@dataclass(frozen=True)
class Transition:
    sources: frozenset[str]
    target: str
    actors: frozenset[str]


def _t(sources: str, target: str, actors: str) -> Transition:
    return Transition(frozenset(sources.split()), target, frozenset(actors.split()))


TRANSITIONS: dict[str, Transition] = {
    "fund": _t("CREATED", "FUNDED", "buyer"),
    "cancel": _t("CREATED", "CANCELLED", "buyer seller"),
    "mark_delivered": _t("FUNDED", "DELIVERED", "seller"),
    "confirm_receipt": _t("DELIVERED", "CONFIRMED", "buyer"),
    "confirm_by_code": _t("DELIVERED", "CONFIRMED", "seller"),  # buyer's handover code verified
    "open_dispute": _t("FUNDED DELIVERED", "DISPUTE", "buyer"),
    "refund": _t("FUNDED DELIVERED DISPUTE", "REFUNDED", "seller"),
    "release": _t("CONFIRMED", "RELEASED", "system"),
    "resolve_refund": _t("DISPUTE", "REFUNDED", "mediator"),
    "resolve_release": _t("DISPUTE", "RELEASED", "mediator"),
    "expire": _t("CREATED", "EXPIRED", "system"),
    "timeout_refund": _t("FUNDED", "REFUNDED", "system"),
    "auto_confirm": _t("DELIVERED", "CONFIRMED", "system"),
}

# Actions a user can request through the API (the rest are system / mediator / internal).
USER_ACTIONS = ("fund", "cancel", "mark_delivered", "confirm_receipt", "open_dispute", "refund")


class TransitionError(Exception):
    def __init__(self, code: str, message: str, status: int = 409):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def check(action: str, state: str, actor_role: str) -> str:
    """Return the target state, or raise ``TransitionError``."""
    t = TRANSITIONS.get(action)
    if t is None:
        raise TransitionError("unknown_action", f"Unknown action {action!r}", 422)
    if actor_role not in t.actors:
        raise TransitionError("forbidden_action", f"A {actor_role} cannot {action}", 403)
    if state not in t.sources:
        raise TransitionError("invalid_transition", f"Cannot {action} an order in state {state}")
    return t.target


def allowed_actions(state: str, role: str | None) -> list[str]:
    """What this user can do right now (drives the buttons in the app)."""
    if role is None:
        return []
    return [a for a in USER_ACTIONS if state in TRANSITIONS[a].sources and role in TRANSITIONS[a].actors]
