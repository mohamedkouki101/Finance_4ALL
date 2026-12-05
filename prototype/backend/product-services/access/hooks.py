"""Optional providers, so this module runs alone.

- ``set_language_provider(fn)``: ``fn(user_id) -> "fr" | "ar" | None`` (dimension 4 owns the language).
- ``set_ussd_status_provider(fn)``: ``fn(user_id) -> "active" | "pending" | None`` (the USSD channel).

``wire()`` plugs in whichever of ``notifications`` and ``ussd`` is importable. A failing provider
is logged and treated as "unknown".
"""
from __future__ import annotations

import logging
from collections.abc import Callable

log = logging.getLogger(__name__)

_language: Callable[[str], str | None] | None = None
_ussd: Callable[[str], str | None] | None = None


def set_language_provider(fn: Callable[[str], str | None] | None) -> None:
    global _language
    _language = fn


def set_ussd_status_provider(fn: Callable[[str], str | None] | None) -> None:
    global _ussd
    _ussd = fn


def reset() -> None:
    set_language_provider(None)
    set_ussd_status_provider(None)


def _call(fn, user_id: str, what: str) -> str | None:
    if fn is None:
        return None
    try:
        return fn(user_id)
    except Exception:  # noqa: BLE001
        log.exception("%s provider failed", what)
        return None


def language_of(user_id: str) -> str | None:
    lang = _call(_language, user_id, "language")
    return lang if lang in ("fr", "ar") else None


def ussd_status_of(user_id: str) -> str | None:
    return _call(_ussd, user_id, "ussd status")


def wire() -> dict[str, bool]:
    wired = {"notifications": False, "ussd": False}
    try:
        from notifications import get_user_language
    except ImportError:
        pass
    else:
        set_language_provider(get_user_language)
        wired["notifications"] = True
    try:
        from ussd import session_scope
        from ussd.service import link_of
    except ImportError:
        pass
    else:
        def _status(user_id: str) -> str | None:
            with session_scope() as s:
                link = link_of(s, user_id)
                return link.status if link else None

        set_ussd_status_provider(_status)
        wired["ussd"] = True
    return wired
