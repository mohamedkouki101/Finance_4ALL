"""Outbound hooks, all optional so this module runs alone.

- ``set_event_sink(fn)``: ``fn(event: dict)`` receives one transaction event per side of a final
  transfer (debit for the sender, credit for the recipient). ``wire_notifications()`` plugs in
  dimension 4 (``notifications.handle_transaction_event``), which sends the receipt alerts
  (simulated push / SMS), checks thresholds and runs the security rules.
- ``set_language_provider(fn)``: ``fn(user_id) -> "fr" | "ar" | None`` (the app language).
- ``set_daily_summary_provider(fn)``: ``fn(user_id, lang) -> str | None``, the daily debrief
  (dimension 5) once it exists. Must answer fast: USSD aggregators time out after a few seconds.
- ``subscribe(fn)``: called with a ``UssdTransfer`` after each committed transfer (e.g. rewards).

A failing hook is logged and never breaks the transfer.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class UssdTransfer:
    reference: str
    ledger_txn_id: str
    ledger_kind: str
    sender_user_id: str
    sender_account_ref: str
    sender_label: str
    recipient_user_id: str
    recipient_account_ref: str
    recipient_label: str
    amount_millimes: int
    occurred_at: datetime  # aware UTC
    simulated: bool


_listeners: list[Callable[[UssdTransfer], None]] = []
_sink: Callable[[dict], None] | None = None
_language: Callable[[str], str | None] | None = None
_summary: Callable[[str, str], str | None] | None = None


def subscribe(fn: Callable[[UssdTransfer], None]) -> None:
    if fn not in _listeners:
        _listeners.append(fn)


def set_event_sink(fn: Callable[[dict], None] | None) -> None:
    global _sink
    _sink = fn


def set_language_provider(fn: Callable[[str], str | None] | None) -> None:
    global _language
    _language = fn


def set_daily_summary_provider(fn: Callable[[str, str], str | None] | None) -> None:
    global _summary
    _summary = fn


def reset() -> None:
    """Tests only."""
    _listeners.clear()
    set_event_sink(None)
    set_language_provider(None)
    set_daily_summary_provider(None)


def app_language(user_id: str) -> str | None:
    try:
        lang = _language(user_id) if _language else None
    except Exception:  # noqa: BLE001
        log.exception("language provider failed")
        return None
    return lang if lang in ("fr", "ar") else None


def daily_summary(user_id: str, lang: str) -> str | None:
    if _summary is None:
        return None
    try:
        return _summary(user_id, lang)
    except Exception:  # noqa: BLE001
        log.exception("daily summary provider failed")
        return None


def transaction_events(t: UssdTransfer) -> list[dict]:
    """The two events of a final transfer, in the dimension 4 ``TransactionEvent`` shape."""
    amount = (Decimal(t.amount_millimes) / 1000).quantize(Decimal("0.001"))
    common = dict(txn_id=t.ledger_txn_id, txn_type="transfer", amount=amount, currency="TND",
                  status="completed", occurred_at=t.occurred_at, source="ussd_simulator", simulated=t.simulated)
    return [
        dict(common, event_id=f"ussd-{t.reference}-debit", user_id=t.sender_user_id,
             account_id=t.sender_account_ref, direction="debit", counterparty_label=t.recipient_label),
        dict(common, event_id=f"ussd-{t.reference}-credit", user_id=t.recipient_user_id,
             account_id=t.recipient_account_ref, direction="credit", counterparty_label=t.sender_label),
    ]


def emit_transfer(t: UssdTransfer) -> None:
    if _sink is not None:
        for event in transaction_events(t):
            try:
                _sink(event)
            except Exception:  # noqa: BLE001
                log.exception("ussd event sink failed event=%s", event["event_id"])
    for fn in list(_listeners):
        try:
            fn(t)
        except Exception:  # noqa: BLE001
            log.exception("ussd listener failed ref=%s", t.reference)


def wire_notifications() -> bool:
    """Use dimension 4's notifications when available (after the merge). Returns True if wired."""
    try:
        from notifications import TransactionEvent, get_user_language, handle_transaction_event
    except ImportError:
        return False

    def _send(event: dict) -> None:
        handle_transaction_event(TransactionEvent(**event))  # never raises by contract

    set_event_sink(_send)
    set_language_provider(get_user_language)
    return True
