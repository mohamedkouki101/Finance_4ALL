"""Core logic: transaction event -> receipts + threshold alerts -> channel deliveries.

Guarantees (CLAUDE.md §3 dimension 4, §5):
* ``handle_transaction_event`` never raises: a notification failure can never
  fail a payment. Call it *after* the ledger operation is final.
* Idempotent: the same event (or the same transaction under a new event id)
  never creates duplicate alerts or double-counts spending.
* Retryable: failed events stay in the inbox and failed deliveries can be
  retried (``process_pending_events``, ``retry_failed_deliveries``).
* Alerts only inform. Nothing here blocks, delays or reverses a transaction.

Limitation (documented): in-process dispatcher + DB inbox, no broker. Events
lost before ``enqueue_event`` commits are not recovered.
"""
from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import channels, money, templates
from .config import get_settings
from .db import session_scope
from .models import Delivery, InboxEvent, Notification, NotificationPreference, ObservedSpending, SpendingThreshold
from .periods import local_date_label, local_display, period_bounds, to_naive_utc, utcnow
from .schemas import EventResult, TransactionEvent

log = logging.getLogger("finforall.notifications")

RULE_VERSION = "thresholds-v1"


# ---------------------------------------------------------------- preferences
def get_preferences(session: Session, user_id: str) -> NotificationPreference:
    prefs = session.get(NotificationPreference, user_id)
    if prefs is None:
        prefs = NotificationPreference(
            user_id=user_id,
            language="fr",
            transaction_receipts=True,
            threshold_alerts=True,
            push_simulated=True,
            sms_simulated=False,
        )
    return prefs


# -------------------------------------------------------------- spending math
def observed_total(
    session: Session, user_id: str, start: datetime, end: datetime, category: str | None = None
) -> int:
    """Sum (millimes) of non-reversed observed debits in ``[start, end)``. Deterministic SQL sum."""
    stmt = select(func.coalesce(func.sum(ObservedSpending.amount_millimes), 0)).where(
        ObservedSpending.user_id == user_id,
        ObservedSpending.reversed.is_(False),
        ObservedSpending.occurred_at >= to_naive_utc(start),
        ObservedSpending.occurred_at < to_naive_utc(end),
    )
    if category:
        stmt = stmt.where(ObservedSpending.category == category)
    return int(session.scalar(stmt) or 0)


def percent(part: int, whole: int) -> int:
    return (part * 100) // whole if whole else 0


# --------------------------------------------------------------- notification
def _create_notification(
    session: Session,
    *,
    user_id: str,
    prefs: NotificationPreference,
    ntype: str,
    template_key: str,
    params: dict[str, str],
    data: dict,
    dedupe_key: str,
    event: TransactionEvent,
    threshold_id: str | None = None,
) -> Notification | None:
    """Create the in-app notification + channel deliveries, unless ``dedupe_key`` was already used."""
    exists = session.scalar(
        select(Notification.id).where(Notification.user_id == user_id, Notification.dedupe_key == dedupe_key)
    )
    if exists:
        return None
    title, body = templates.render(prefs.language, template_key, **params)
    notification = Notification(
        user_id=user_id,
        type=ntype,
        title=title,
        body=body,
        language=prefs.language,
        data=data,
        dedupe_key=dedupe_key,
        source_event_id=event.event_id,
        source_txn_id=event.txn_id,
        threshold_id=threshold_id,
        rule_version=RULE_VERSION,
        simulated=event.simulated,
    )
    now = to_naive_utc(utcnow())
    notification.deliveries.append(Delivery(channel="in_app", status="sent", simulated=False, sent_at=now))
    if prefs.push_simulated:
        notification.deliveries.append(Delivery(channel="push_simulated", status="pending", simulated=True))
    if prefs.sms_simulated:
        notification.deliveries.append(Delivery(channel="sms_simulated", status="pending", simulated=True))
    session.add(notification)
    session.flush()
    return notification


def _txn_params(lang: str, event: TransactionEvent) -> dict[str, str]:
    return {
        "amount": money.display(money.to_millimes(event.amount)),
        "date": local_display(event.occurred_at),
        "counterparty": templates.counterparty_part(lang, event.direction, event.counterparty_label),
    }


def _txn_data(event: TransactionEvent) -> dict:
    return {
        "amount": str(event.amount),
        "currency": "TND",
        "direction": event.direction,
        "txn_type": event.txn_type,
        "status": event.status,
        "occurred_at": event.occurred_at.isoformat(),
        "category": event.category,
    }


# ----------------------------------------------------------------- thresholds
def _evaluate_thresholds(
    session: Session, event: TransactionEvent, prefs: NotificationPreference
) -> list[Notification]:
    created: list[Notification] = []
    amount = money.to_millimes(event.amount)
    lang = prefs.language
    thresholds = session.scalars(
        select(SpendingThreshold).where(
            SpendingThreshold.user_id == event.user_id, SpendingThreshold.active.is_(True)
        )
    ).all()

    for thr in thresholds:
        if thr.category and thr.category != event.category:
            continue
        cat = templates.category_part(lang, thr.category)
        limit = money.display(thr.amount_millimes)

        if thr.kind == "single_transaction":
            if amount >= thr.amount_millimes:
                n = _create_notification(
                    session,
                    user_id=event.user_id,
                    prefs=prefs,
                    ntype="threshold_reached",
                    template_key="threshold_single",
                    params={"amount": money.display(amount), "limit": limit, "category": cat},
                    data={
                        "threshold_kind": thr.kind,
                        "limit": money.amount_str(thr.amount_millimes),
                        "amount": money.amount_str(amount),
                        "currency": "TND",
                        "category": thr.category,
                    },
                    dedupe_key=f"thr:{thr.id}:txn:{event.txn_id}",
                    event=event,
                    threshold_id=thr.id,
                )
                if n:
                    created.append(n)
            continue

        # period_total
        start, end = period_bounds(event.occurred_at, thr.period)
        spent = observed_total(session, event.user_id, start, end, thr.category)
        used = percent(spent, thr.amount_millimes)
        period_key = local_date_label(start)
        common = {
            "period": templates.PERIOD_LABELS[lang][thr.period],
            "category": cat,
            "spent": money.display(spent),
            "limit": limit,
        }
        data = {
            "threshold_kind": thr.kind,
            "period": thr.period,
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "spent": money.amount_str(spent),
            "limit": money.amount_str(thr.amount_millimes),
            "percent_used": used,
            "currency": "TND",
            "category": thr.category,
            "basis": "observed_transactions",
        }
        if spent >= thr.amount_millimes:
            n = _create_notification(
                session,
                user_id=event.user_id,
                prefs=prefs,
                ntype="threshold_reached",
                template_key="threshold_reached",
                params={**common, "start": local_display(start).split(" ")[0]},
                data=data,
                dedupe_key=f"thr:{thr.id}:{period_key}:reached",
                event=event,
                threshold_id=thr.id,
            )
        elif thr.warn_at_percent and used >= thr.warn_at_percent:
            n = _create_notification(
                session,
                user_id=event.user_id,
                prefs=prefs,
                ntype="threshold_warning",
                template_key="threshold_warning",
                params={**common, "percent": str(used)},
                data=data,
                dedupe_key=f"thr:{thr.id}:{period_key}:warning",
                event=event,
                threshold_id=thr.id,
            )
        else:
            n = None
        if n:
            created.append(n)
    return created


# --------------------------------------------------------------------- events
def _apply_event(session: Session, event: TransactionEvent) -> list[Notification]:
    prefs = get_preferences(session, event.user_id)
    lang = prefs.language
    created: list[Notification] = []

    def receipt(ntype: str, key: str, suffix: str) -> None:
        if not prefs.transaction_receipts:
            return
        n = _create_notification(
            session,
            user_id=event.user_id,
            prefs=prefs,
            ntype=ntype,
            template_key=key,
            params=_txn_params(lang, event),
            data=_txn_data(event),
            dedupe_key=f"txn:{event.txn_id}:{suffix}",
            event=event,
        )
        if n:
            created.append(n)

    if event.status == "pending":
        return created  # wait for the final status; no alert noise

    if event.status == "failed":
        receipt("transaction_failed", "transaction_failed", "failed")
        return created

    if event.status == "reversed":
        row = session.scalar(
            select(ObservedSpending).where(
                ObservedSpending.user_id == event.user_id, ObservedSpending.txn_id == event.txn_id
            )
        )
        if row and not row.reversed:
            row.reversed = True
            row.reversal_event_id = event.event_id
        receipt("transaction_reversed", "transaction_reversed", "reversed")
        return created

    # completed
    if event.direction == "debit":
        already = session.scalar(
            select(ObservedSpending.id).where(
                ObservedSpending.user_id == event.user_id, ObservedSpending.txn_id == event.txn_id
            )
        )
        if not already:
            session.add(
                ObservedSpending(
                    user_id=event.user_id,
                    txn_id=event.txn_id,
                    amount_millimes=money.to_millimes(event.amount),
                    category=event.category,
                    occurred_at=to_naive_utc(event.occurred_at),
                    source_event_id=event.event_id,
                    simulated=event.simulated,
                )
            )
            session.flush()

    receipt("transaction_receipt", f"transaction_receipt_{event.direction}", "completed")

    if event.direction == "debit" and prefs.threshold_alerts:
        created.extend(_evaluate_thresholds(session, event, prefs))
    return created


def enqueue_event(session: Session, event: TransactionEvent) -> tuple[InboxEvent, bool]:
    """Persist the event in the inbox. Returns ``(row, is_new)``."""
    row = session.get(InboxEvent, event.event_id)
    if row is not None:
        return row, False
    row = InboxEvent(event_id=event.event_id, user_id=event.user_id, payload=event.model_dump(mode="json"))
    session.add(row)
    try:
        session.commit()
    except IntegrityError:  # concurrent duplicate
        session.rollback()
        return session.get(InboxEvent, event.event_id), False
    return row, True


def process_inbox_event(session: Session, row: InboxEvent) -> EventResult:
    if row.status == "processed":
        return EventResult(event_id=row.event_id, status="duplicate")
    event_id = row.event_id
    try:
        event = TransactionEvent.model_validate(row.payload)
        created = _apply_event(session, event)
        row.status = "processed"
        row.attempts += 1
        row.last_error = None
        row.processed_at = to_naive_utc(utcnow())
        session.commit()
    except Exception as exc:  # noqa: BLE001 - isolate side-effect failures
        session.rollback()
        log.exception("notification event processing failed event=%s", event_id)
        row = session.get(InboxEvent, event_id)
        row.status = "failed"
        row.attempts += 1
        row.last_error = type(exc).__name__
        session.commit()
        return EventResult(event_id=event_id, status="failed")

    deliver_pending(session, [n.id for n in created])
    return EventResult(event_id=event_id, status="processed", notifications_created=len(created))


def handle_transaction_event(event: TransactionEvent, session: Session | None = None) -> EventResult:
    """Entry point for the wallet / USSD / adapter after a ledger operation is final.

    NEVER raises. The caller's payment result must not depend on this.
    """
    try:
        if session is None:
            with session_scope() as s:
                return _handle(s, event)
        return _handle(session, event)
    except Exception:  # noqa: BLE001
        log.exception("notification handler error event=%s", getattr(event, "event_id", "?"))
        return EventResult(event_id=getattr(event, "event_id", "?"), status="error")


def _handle(session: Session, event: TransactionEvent) -> EventResult:
    row, is_new = enqueue_event(session, event)
    if not is_new and row.status == "processed":
        return EventResult(event_id=event.event_id, status="duplicate")
    return process_inbox_event(session, row)


def process_pending_events(session: Session, limit: int = 100) -> list[EventResult]:
    """Retry inbox events that were received but not processed (or failed)."""
    max_attempts = get_settings().max_delivery_attempts
    rows = session.scalars(
        select(InboxEvent)
        .where(InboxEvent.status.in_(("received", "failed")), InboxEvent.attempts < max_attempts)
        .order_by(InboxEvent.received_at)
        .limit(limit)
    ).all()
    return [process_inbox_event(session, row) for row in rows]


# ------------------------------------------------------------------ delivery
def _attempt(session: Session, delivery: Delivery, notification: Notification) -> None:
    fn = channels.CHANNELS.get(delivery.channel)
    delivery.attempts += 1
    try:
        if fn is None:
            raise LookupError(f"unknown channel {delivery.channel}")
        fn(notification)
        delivery.status = "sent"
        delivery.last_error = None
        delivery.sent_at = to_naive_utc(utcnow())
    except Exception as exc:  # noqa: BLE001
        log.warning("delivery failed delivery=%s channel=%s error=%s", delivery.id, delivery.channel, type(exc).__name__)
        delivery.status = "failed"
        delivery.last_error = type(exc).__name__


def deliver_pending(session: Session, notification_ids: list[str]) -> None:
    if not notification_ids:
        return
    deliveries = session.scalars(
        select(Delivery).where(Delivery.notification_id.in_(notification_ids), Delivery.status == "pending")
    ).all()
    for d in deliveries:
        _attempt(session, d, d.notification)
    session.commit()


def retry_failed_deliveries(session: Session, limit: int = 100) -> dict[str, int]:
    max_attempts = get_settings().max_delivery_attempts
    deliveries = session.scalars(
        select(Delivery).where(Delivery.status == "failed", Delivery.attempts < max_attempts).limit(limit)
    ).all()
    for d in deliveries:
        _attempt(session, d, d.notification)
    session.commit()
    sent = sum(1 for d in deliveries if d.status == "sent")
    return {"retried": len(deliveries), "sent": sent, "still_failed": len(deliveries) - sent}


# ------------------------------------------------------------- status (read)
def threshold_progress(session: Session, thr: SpendingThreshold, at: datetime | None = None) -> dict:
    """Current-period progress for a period threshold, from observed transactions only."""
    if thr.kind != "period_total":
        return {"period_start": None, "period_end": None, "spent": None, "percent_used": None}
    start, end = period_bounds(at or utcnow(), thr.period)
    spent = observed_total(session, thr.user_id, start, end, thr.category)
    return {
        "period_start": start,
        "period_end": end,
        "spent": spent,
        "percent_used": percent(spent, thr.amount_millimes),
    }


__all__ = [
    "RULE_VERSION",
    "handle_transaction_event",
    "process_pending_events",
    "retry_failed_deliveries",
    "threshold_progress",
    "get_preferences",
]
