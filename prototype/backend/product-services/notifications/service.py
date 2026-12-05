"""Core logic: transaction event -> receipts, thresholds, risk check -> notifications -> deliveries.

Guarantees (CLAUDE.md §3 dimension 4, §5; FinALL brief pillar 4):
* ``handle_transaction_event`` never raises: a notification or security-check
  failure can never fail a payment. Call it *after* the ledger operation is final.
* Idempotent: the same event (or the same transaction under a new event id)
  never creates duplicate alerts, assessments or double-counted spending.
* Retryable: failed events stay in the inbox and failed deliveries can be retried.
* Inform, never block: alerts and risk levels never block, delay or reverse anything.
* Privacy: device/region signals are hashed (or dropped without consent) before
  anything is stored. Push/SMS hide details on lock screens unless the user opts in.

Limitation (documented): in-process dispatcher + DB inbox, no broker.
"""
from __future__ import annotations

import logging
from datetime import datetime, time

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import channels, money, risk, security, templates
from .audit import audit
from .config import get_settings
from .db import session_scope
from .models import Delivery, InboxEvent, Notification, NotificationPreference, ObservedSpending, SpendingThreshold
from .periods import TUNIS, local_date_label, local_display, period_bounds, to_naive_utc, utcnow
from .schemas import EventResult, NotifyResult, TransactionEvent, UserNotification

log = logging.getLogger("finforall.notifications")

RULE_VERSION = "thresholds-v1"
SECURITY_TYPES = {"security_alert", "fraud_report_received", "account_security"}  # ignore quiet hours, always kept in-app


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
            lock_screen_details=False,
            quiet_hours_start=None,
            quiet_hours_end=None,
            security_signals_consent=False,
            learning_suggestions=False,
        )
    return prefs


def get_user_language(user_id: str, session: Session | None = None) -> str | None:
    """AUTONOMY contract C2: the user's app language, or None if never set. Never raises."""
    try:
        if session is None:
            with session_scope() as s:
                prefs = s.get(NotificationPreference, user_id)
                return prefs.language if prefs else None
        prefs = session.get(NotificationPreference, user_id)
        return prefs.language if prefs else None
    except Exception:  # noqa: BLE001
        log.exception("get_user_language failed")
        return None


def set_user_language(user_id: str, language: str, via: str, session: Session | None = None) -> bool:
    """Change the user's app language from another channel (e.g. the USSD menu), so the app,
    alerts and USSD stay in sync. Audited as a settings change. Returns False on bad input or
    error. Never raises.
    """
    if language not in ("fr", "ar") or not via.replace("_", "").isalnum() or len(via) > 20:
        return False
    try:
        if session is None:
            with session_scope() as s:
                return _set_language(s, user_id, language, via)
        return _set_language(session, user_id, language, via)
    except Exception:  # noqa: BLE001
        log.exception("set_user_language failed")
        return False


def _set_language(session: Session, user_id: str, language: str, via: str) -> bool:
    prefs = get_preferences(session, user_id)
    if prefs.language != language:
        prefs.language = language
        session.add(prefs)
        audit(session, user_id, "preferences.updated", "preferences", None,
              details={"fields": ["language"], "via": via})
        session.commit()
    return True


def in_quiet_hours(prefs: NotificationPreference, now: datetime | None = None) -> bool:
    if not prefs.quiet_hours_start or not prefs.quiet_hours_end:
        return False
    t = (now or utcnow()).astimezone(TUNIS).time()
    start, end = time.fromisoformat(prefs.quiet_hours_start), time.fromisoformat(prefs.quiet_hours_end)
    if start == end:
        return False
    return start <= t < end if start < end else (t >= start or t < end)


# -------------------------------------------------------------- spending math
def observed_total(
    session: Session, user_id: str, start: datetime, end: datetime, category: str | None = None
) -> int:
    """Sum (millimes) of completed, non-reversed observed debits in ``[start, end)``."""
    stmt = select(func.coalesce(func.sum(ObservedSpending.amount_millimes), 0)).where(
        ObservedSpending.user_id == user_id,
        ObservedSpending.status == "completed",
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
def create_notification(
    session: Session,
    *,
    user_id: str,
    prefs: NotificationPreference,
    ntype: str,
    title: str,
    body: str,
    data: dict,
    dedupe_key: str,
    rule_version: str,
    source_event_id: str | None = None,
    source_txn_id: str | None = None,
    threshold_id: str | None = None,
    simulated: bool = True,
) -> Notification | None:
    """In-app notification + channel deliveries, unless ``dedupe_key`` was already used for this user."""
    exists = session.scalar(
        select(Notification.id).where(Notification.user_id == user_id, Notification.dedupe_key == dedupe_key)
    )
    if exists:
        return None
    notification = Notification(
        user_id=user_id,
        type=ntype,
        title=title,
        body=body,
        language=prefs.language,
        data=data,
        dedupe_key=dedupe_key,
        source_event_id=source_event_id,
        source_txn_id=source_txn_id,
        threshold_id=threshold_id,
        rule_version=rule_version,
        simulated=simulated,
    )
    now = to_naive_utc(utcnow())
    notification.deliveries.append(Delivery(channel="in_app", status="sent", simulated=False, sent_at=now))

    # Lock-screen privacy: full text only if the user opted in
    outside = templates.sms_text(title, body) if prefs.lock_screen_details else templates.LOCK_SCREEN[prefs.language]
    quiet = ntype not in SECURITY_TYPES and in_quiet_hours(prefs)
    for channel, enabled in (("push_simulated", prefs.push_simulated), ("sms_simulated", prefs.sms_simulated)):
        if enabled:
            notification.deliveries.append(
                Delivery(
                    channel=channel,
                    status="suppressed" if quiet else "pending",
                    last_error="quiet_hours" if quiet else None,
                    simulated=True,
                    rendered_text=outside[:400],
                )
            )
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
    data = {
        "amount": str(event.amount),
        "currency": "TND",
        "direction": event.direction,
        "txn_type": event.txn_type,
        "status": event.status,
        "occurred_at": event.occurred_at.isoformat(),
        "category": event.category,
    }
    if event.fee is not None:
        data["fee"] = str(event.fee)
    if event.balance_after is not None:
        data["balance_after"] = str(event.balance_after)
        data["balance_note"] = "Snapshot provided by the wallet at transaction time; not a live balance."
    return data


def _notify_txn(session, event, prefs, ntype, key, dedupe, data=None, threshold_id=None, params=None, rule=RULE_VERSION):
    title, body = templates.render(prefs.language, key, **(params or _txn_params(prefs.language, event)))
    return create_notification(
        session,
        user_id=event.user_id,
        prefs=prefs,
        ntype=ntype,
        title=title,
        body=body,
        data=data if data is not None else _txn_data(event),
        dedupe_key=dedupe,
        rule_version=rule,
        source_event_id=event.event_id,
        source_txn_id=event.txn_id,
        threshold_id=threshold_id,
        simulated=event.simulated,
    )


# ----------------------------------------------------------------- thresholds
def _evaluate_thresholds(session: Session, event: TransactionEvent, prefs: NotificationPreference) -> list:
    created = []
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
                created.append(
                    _notify_txn(
                        session, event, prefs, "threshold_reached", "threshold_single",
                        f"thr:{thr.id}:txn:{event.txn_id}",
                        data={
                            "threshold_kind": thr.kind,
                            "limit": money.amount_str(thr.amount_millimes),
                            "amount": money.amount_str(amount),
                            "currency": "TND",
                            "category": thr.category,
                        },
                        threshold_id=thr.id,
                        params={"amount": money.display(amount), "limit": limit, "category": cat},
                    )
                )
            continue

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
            created.append(
                _notify_txn(
                    session, event, prefs, "threshold_reached", "threshold_reached",
                    f"thr:{thr.id}:{period_key}:reached", data=data, threshold_id=thr.id,
                    params={**common, "start": local_display(start).split(" ")[0]},
                )
            )
        elif thr.warn_at_percent and used >= thr.warn_at_percent:
            created.append(
                _notify_txn(
                    session, event, prefs, "threshold_warning", "threshold_warning",
                    f"thr:{thr.id}:{period_key}:warning", data=data, threshold_id=thr.id,
                    params={**common, "percent": str(used)},
                )
            )
    return [n for n in created if n]


# ------------------------------------------------------------------- security
def _security_check(session: Session, event: TransactionEvent, prefs: NotificationPreference) -> list:
    assessment = risk.assess(session, event, prefs)
    if assessment is None or assessment.risk_level not in ("medium", "high"):
        return []
    lang = prefs.language
    title, body = templates.render_security(
        lang,
        "security_alert",
        **_txn_params(lang, event),
        level=templates.RISK_LEVELS[lang][assessment.risk_level],
        reasons=templates.join_reasons(lang, [r["detail"] for r in assessment.reasons]),
    )
    n = create_notification(
        session,
        user_id=event.user_id,
        prefs=prefs,
        ntype="security_alert",
        title=title,
        body=body,
        data={
            "assessment_id": assessment.id,
            "risk_level": assessment.risk_level,
            "risk_score": assessment.risk_score,
            "reasons": [r["code"] for r in assessment.reasons],
            "recommended_action": assessment.recommended_action,
            "provider_verification": risk.provider_verification(assessment.risk_level),
            "actions": ["confirm_it_was_me", "report_not_me"],
        },
        dedupe_key=f"risk:{assessment.id}",
        rule_version=risk.RISK_RULE_VERSION,
        source_event_id=event.event_id,
        source_txn_id=event.txn_id,
        simulated=event.simulated,
    )
    audit(
        session, event.user_id, "risk.flagged", "transaction", event.txn_id, actor="system",
        details={"level": assessment.risk_level, "reasons": [r["code"] for r in assessment.reasons]},
    )
    if assessment.risk_level == "high":
        sent = security.alert_trusted_contacts(
            session, event.user_id, "security_alert_high", f"risk:{assessment.id}"
        )
        if sent:
            audit(session, event.user_id, "trusted_contacts.alerted", "risk_assessment", assessment.id,
                  actor="system", details={"contacts": sent, "channel": "sms_simulated"})
    return [n] if n else []


# --------------------------------------------------------------------- events
def _record_debit(session: Session, event: TransactionEvent) -> None:
    row = session.scalar(
        select(ObservedSpending).where(
            ObservedSpending.user_id == event.user_id, ObservedSpending.txn_id == event.txn_id
        )
    )
    if row is None:
        session.add(
            ObservedSpending(
                user_id=event.user_id,
                txn_id=event.txn_id,
                amount_millimes=money.to_millimes(event.amount),
                category=event.category,
                counterparty_label=event.counterparty_label,
                status=event.status,
                occurred_at=to_naive_utc(event.occurred_at),
                source_event_id=event.event_id,
                simulated=event.simulated,
            )
        )
    elif row.status == "failed" and event.status == "completed":  # retried and then succeeded
        row.status = "completed"
    session.flush()


def _apply_event(session: Session, event: TransactionEvent) -> list[Notification]:
    prefs = get_preferences(session, event.user_id)
    created: list[Notification] = []

    def receipt(ntype: str, key: str, suffix: str) -> None:
        if prefs.transaction_receipts:
            n = _notify_txn(session, event, prefs, ntype, key, f"txn:{event.txn_id}:{suffix}")
            if n:
                created.append(n)

    if event.status == "pending":
        return created  # wait for the final status; no alert noise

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

    if event.direction == "debit":
        _record_debit(session, event)

    if event.status == "failed":
        receipt("transaction_failed", "transaction_failed", "failed")
    else:
        receipt("transaction_receipt", f"transaction_receipt_{event.direction}", "completed")
        if event.direction == "debit" and prefs.threshold_alerts:
            created.extend(_evaluate_thresholds(session, event, prefs))

    created.extend(_security_check(session, event, prefs))
    return created


def _minimize(event: TransactionEvent, consent: bool) -> dict:
    """Payload stored in the inbox: device/region hashed with consent, dropped without."""
    payload = event.model_dump(mode="json")
    for key in ("device_id", "location_region"):
        if payload.get(key):
            payload[key] = f"sha256:{risk.hash_signal(payload[key])}" if consent else None
    return payload


def enqueue_event(session: Session, event: TransactionEvent) -> tuple[InboxEvent, bool]:
    """Persist the event in the inbox. Returns ``(row, is_new)``."""
    row = session.get(InboxEvent, event.event_id)
    if row is not None:
        row.duplicate_count += 1
        session.commit()
        return row, False
    consent = get_preferences(session, event.user_id).security_signals_consent
    row = InboxEvent(
        event_id=event.event_id,
        user_id=event.user_id,
        txn_id=event.txn_id,
        payload=_minimize(event, consent),
    )
    session.add(row)
    try:
        session.commit()
    except IntegrityError:  # concurrent duplicate
        session.rollback()
        return session.get(InboxEvent, event.event_id), False
    return row, True


def process_inbox_event(session: Session, row: InboxEvent, event: TransactionEvent | None = None) -> EventResult:
    """``event`` = the original (un-minimized) event when processed inline; retries use the stored payload."""
    if row.status == "processed":
        return EventResult(event_id=row.event_id, status="duplicate")
    event_id = row.event_id
    try:
        event = event or TransactionEvent.model_validate(row.payload)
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
    return process_inbox_event(session, row, event)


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


# ------------------------------------------------ cross-module notifications
# type -> preference that must be ON (opt-in). AUTONOMY contract C5.
# type -> preference that gates it (None = always allowed: the sending module has its own user setting,
# e.g. the user created the reminder, joined the protected purchase or enabled rewards).
NOTIFY_TYPES = {
    "learning_suggestion": "learning_suggestions",
    "escrow_update": None,
    "reward_earned": None,
    "payment_reminder": None,
    # Security notices from other channels (USSD PIN locked, transfers blocked...): never gated,
    # and like security alerts they ignore quiet hours.
    "account_security": None,
}


def notify_user(req: UserNotification, session: Session | None = None) -> NotifyResult:
    """Public entry point for other modules. In-app notification (+ the user's simulated
    push/SMS switches, quiet hours, lock-screen privacy). Never raises.
    """
    try:
        if session is None:
            with session_scope() as s:
                return _notify(s, req)
        return _notify(session, req)
    except Exception:  # noqa: BLE001
        log.exception("notify_user failed type=%s", getattr(req, "type", "?"))
        return NotifyResult(status="error")


def _notify(session: Session, req: UserNotification) -> NotifyResult:
    prefs = get_preferences(session, req.user_id)
    gate = NOTIFY_TYPES[req.type]
    if gate and not getattr(prefs, gate):
        return NotifyResult(status="suppressed_by_preference")
    n = create_notification(
        session,
        user_id=req.user_id,
        prefs=prefs,
        ntype=req.type,
        title=req.title,
        body=req.body,
        data=req.data,
        dedupe_key=f"ext:{req.dedupe_key}",  # namespaced: can't collide with this module's keys
        rule_version=req.rule_version,
        simulated=req.simulated,
    )
    if n is None:
        return NotifyResult(status="duplicate")
    session.commit()
    deliver_pending(session, [n.id])
    return NotifyResult(status="created", notification_id=n.id)


# ------------------------------------------------------------------ delivery
def _attempt(delivery: Delivery, notification: Notification) -> None:
    fn = channels.CHANNELS.get(delivery.channel)
    delivery.attempts += 1
    try:
        if fn is None:
            raise LookupError(f"unknown channel {delivery.channel}")
        fn(notification, delivery)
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
        _attempt(d, d.notification)
    session.commit()


def retry_failed_deliveries(session: Session, limit: int = 100) -> dict[str, int]:
    max_attempts = get_settings().max_delivery_attempts
    deliveries = session.scalars(
        select(Delivery).where(Delivery.status == "failed", Delivery.attempts < max_attempts).limit(limit)
    ).all()
    for d in deliveries:
        _attempt(d, d.notification)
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
