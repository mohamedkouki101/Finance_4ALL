"""Outbound hooks, all optional so this module runs alone.

- ``subscribe(fn)``: called with an ``EscrowChange`` after each committed transition
  (e.g. the rewards module grants "first protected purchase").
- ``set_notifier(fn)``: ``fn(user_id, title, body, dedupe_key, data)`` sends a user notification.
- ``set_language_provider(fn)``: ``fn(user_id) -> "fr" | "ar" | None``.

``wire_notifications()`` plugs in dimension 4 (``notifications.notify_user`` /
``get_user_language``) when that package is importable, i.e. after the merge.
A failing hook is logged and never breaks the transition.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class EscrowChange:
    order_id: str
    reference: str
    action: str
    from_state: str | None
    to_state: str
    actor_role: str
    buyer_id: str | None
    seller_id: str | None
    occurred_at: datetime  # aware UTC
    rule_version: str
    simulated: bool = True


Notifier = Callable[[str, str, str, str, dict], None]

_listeners: list[Callable[[EscrowChange], None]] = []
_notifier: Notifier | None = None
_language: Callable[[str], str | None] | None = None


def subscribe(fn: Callable[[EscrowChange], None]) -> None:
    if fn not in _listeners:
        _listeners.append(fn)


def set_notifier(fn: Notifier | None) -> None:
    global _notifier
    _notifier = fn


def set_language_provider(fn: Callable[[str], str | None] | None) -> None:
    global _language
    _language = fn


def reset() -> None:
    """Tests only."""
    _listeners.clear()
    set_notifier(None)
    set_language_provider(None)


def language_of(user_id: str) -> str:
    try:
        lang = _language(user_id) if _language else None
    except Exception:  # noqa: BLE001
        log.exception("language provider failed")
        lang = None
    return lang if lang in ("fr", "ar") else "fr"


def notify(user_id: str, title: str, body: str, dedupe_key: str, data: dict) -> None:
    if _notifier is None:
        return
    try:
        _notifier(user_id, title, body, dedupe_key, data)
    except Exception:  # noqa: BLE001
        log.exception("escrow notifier failed key=%s", dedupe_key)


def emit(changes: list[EscrowChange]) -> None:
    for change in changes:
        for fn in list(_listeners):
            try:
                fn(change)
            except Exception:  # noqa: BLE001
                log.exception("escrow listener failed order=%s", change.order_id)


def wire_notifications() -> bool:
    """Use dimension 4's notifications when available. Returns True if wired."""
    try:
        from notifications import UserNotification, get_user_language, notify_user
    except ImportError:
        return False

    def _send(user_id: str, title: str, body: str, dedupe_key: str, data: dict) -> None:
        notify_user(UserNotification(user_id=user_id, type="escrow_update", title=title[:120], body=body[:500],
                                     dedupe_key=dedupe_key, data=data, rule_version="escrow-v1", simulated=True))

    set_notifier(_send)
    set_language_provider(get_user_language)
    return True
