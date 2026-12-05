"""Optional outbound hooks so this module runs alone.

- ``set_notifier(fn)``: ``fn(user_id, ntype, title, body, dedupe_key, data)`` with ntype
  ``reward_earned`` or ``payment_reminder``.
- ``set_language_provider(fn)``: ``fn(user_id) -> "fr" | "ar" | None``.

``wire_notifications()`` plugs in dimension 4 when the ``notifications`` package is importable.
A failing hook is logged, never raised.
"""
from __future__ import annotations

import logging
from collections.abc import Callable

log = logging.getLogger(__name__)

_notifier: Callable[[str, str, str, str, str, dict], None] | None = None
_language: Callable[[str], str | None] | None = None


def set_notifier(fn) -> None:
    global _notifier
    _notifier = fn


def set_language_provider(fn) -> None:
    global _language
    _language = fn


def reset() -> None:
    set_notifier(None)
    set_language_provider(None)


def language_of(user_id: str) -> str:
    try:
        lang = _language(user_id) if _language else None
    except Exception:  # noqa: BLE001
        log.exception("language provider failed")
        lang = None
    return lang if lang in ("fr", "ar") else "fr"


def notify(user_id: str, ntype: str, title: str, body: str, dedupe_key: str, data: dict) -> bool:
    if _notifier is None:
        return False
    try:
        _notifier(user_id, ntype, title, body, dedupe_key, data)
        return True
    except Exception:  # noqa: BLE001
        log.exception("rewards notifier failed key=%s", dedupe_key)
        return False


def wire_notifications() -> bool:
    try:
        from notifications import UserNotification, get_user_language, notify_user
    except ImportError:
        return False

    def _send(user_id, ntype, title, body, dedupe_key, data):
        notify_user(UserNotification(user_id=user_id, type=ntype, title=title[:120], body=body[:500],
                                     dedupe_key=dedupe_key, data=data, rule_version="rewards-rules-v1",
                                     simulated=False))

    set_notifier(_send)
    set_language_provider(get_user_language)
    return True
