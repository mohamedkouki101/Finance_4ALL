"""HTTP routes for dimension 4 (Quality & safety): notifications + spending thresholds.

Mount in the api_gateway with ``app.include_router(notifications.router)``.
Every user route derives the user from auth and filters by it (ownership check).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import idempotency, money, service
from .audit import audit
from .auth import get_current_user_id, require_internal_token, verify_event_signature
from .config import get_settings
from .db import get_session
from .models import Notification, SecurityBaseline, SpendingThreshold
from .periods import from_naive_utc, to_naive_utc, utcnow
from .schemas import (
    DeliveryOut,
    EventResult,
    NotificationOut,
    NotificationPage,
    PreferencesIn,
    PreferencesOut,
    ThresholdCreate,
    ThresholdOut,
    ThresholdStatus,
    ThresholdUpdate,
    TransactionEvent,
)

router = APIRouter(prefix="/api/v1")

DATA_NOTE = (
    "Observed spending: completed debits received by FINFORALL since tracking started, reversals excluded. "
    "Indicative only; the Fineract ledger remains the source of truth."
)


def _error(code: int, err: str, message: str) -> HTTPException:
    return HTTPException(status_code=code, detail={"code": err, "message": message})


# ---------------------------------------------------------------- serializers
def _threshold_out(t: SpendingThreshold) -> ThresholdOut:
    return ThresholdOut(
        id=t.id,
        kind=t.kind,
        period=t.period,
        amount=money.amount_str(t.amount_millimes),
        amount_display=money.display(t.amount_millimes),
        category=t.category,
        warn_at_percent=t.warn_at_percent,
        label=t.label,
        active=t.active,
        created_at=from_naive_utc(t.created_at),
    )


def _notification_out(n: Notification) -> NotificationOut:
    return NotificationOut(
        id=n.id,
        type=n.type,
        title=n.title,
        body=n.body,
        language=n.language,
        data=n.data or {},
        source_txn_id=n.source_txn_id,
        threshold_id=n.threshold_id,
        rule_version=n.rule_version,
        simulated=n.simulated,
        created_at=from_naive_utc(n.created_at),
        read_at=from_naive_utc(n.read_at),
        deliveries=[
            DeliveryOut(channel=d.channel, status=d.status, simulated=d.simulated, rendered_text=d.rendered_text)
            for d in n.deliveries
        ],
    )


def _prefs_out(p) -> PreferencesOut:
    return PreferencesOut(
        language=p.language,
        transaction_receipts=p.transaction_receipts,
        threshold_alerts=p.threshold_alerts,
        push_simulated=p.push_simulated,
        sms_simulated=p.sms_simulated,
        lock_screen_details=bool(p.lock_screen_details),
        quiet_hours_start=p.quiet_hours_start,
        quiet_hours_end=p.quiet_hours_end,
        security_signals_consent=bool(p.security_signals_consent),
        learning_suggestions=bool(p.learning_suggestions),
    )


def _owned_threshold(session: Session, user_id: str, threshold_id: str) -> SpendingThreshold:
    t = session.get(SpendingThreshold, threshold_id)
    if t is None or t.user_id != user_id:  # same 404 for "missing" and "not yours"
        raise _error(404, "not_found", "Threshold not found")
    return t


# -------------------------------------------------------------- notifications
@router.get("/notifications", response_model=NotificationPage, tags=["notifications"])
def list_notifications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    unread_only: bool = False,
    user_id: str = Depends(get_current_user_id),
    session: Session = Depends(get_session),
) -> NotificationPage:
    base = select(Notification).where(Notification.user_id == user_id)
    if unread_only:
        base = base.where(Notification.read_at.is_(None))
    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
    unread = session.scalar(
        select(func.count()).where(Notification.user_id == user_id, Notification.read_at.is_(None))
    ) or 0
    rows = session.scalars(
        base.order_by(Notification.created_at.desc(), Notification.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return NotificationPage(
        items=[_notification_out(n) for n in rows], page=page, page_size=page_size, total=total, unread=unread
    )


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut, tags=["notifications"])
def mark_read(
    notification_id: str,
    user_id: str = Depends(get_current_user_id),
    session: Session = Depends(get_session),
) -> NotificationOut:
    n = session.get(Notification, notification_id)
    if n is None or n.user_id != user_id:
        raise _error(404, "not_found", "Notification not found")
    if n.read_at is None:  # idempotent
        n.read_at = to_naive_utc(utcnow())
        session.commit()
    return _notification_out(n)


@router.get("/notifications/preferences", response_model=PreferencesOut, tags=["notifications"])
def get_preferences(
    user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)
) -> PreferencesOut:
    return _prefs_out(service.get_preferences(session, user_id))


@router.post("/notifications/preferences", response_model=PreferencesOut, tags=["notifications"])
def set_preferences(
    body: PreferencesIn,
    user_id: str = Depends(get_current_user_id),
    session: Session = Depends(get_session),
) -> PreferencesOut:
    prefs = service.get_preferences(session, user_id)
    had_consent = bool(prefs.security_signals_consent)
    changed = []
    for field, value in body.model_dump(exclude_unset=True).items():
        if value is None and field not in ("quiet_hours_start", "quiet_hours_end"):
            continue  # booleans/language can't be cleared; quiet hours can (null = off)
        if getattr(prefs, field) != value:
            changed.append(field)
        setattr(prefs, field, value)
    session.add(prefs)
    if had_consent and not prefs.security_signals_consent:
        # Withdrawal = erasure of the stored device/region hashes
        erased = session.execute(delete(SecurityBaseline).where(SecurityBaseline.user_id == user_id)).rowcount
        audit(session, user_id, "consent.security_signals.withdrawn", "consent", None,
              details={"baseline_hashes_deleted": erased or 0})
    elif not had_consent and prefs.security_signals_consent:
        audit(session, user_id, "consent.security_signals.granted", "consent", None)
    other = [f for f in changed if f != "security_signals_consent"]
    if other:
        audit(session, user_id, "preferences.updated", "preferences", None, details={"fields": sorted(other)})
    session.commit()
    return _prefs_out(prefs)


# ---------------------------------------------------------- spending thresholds
@router.post(
    "/spending-thresholds", response_model=ThresholdOut, status_code=status.HTTP_201_CREATED, tags=["thresholds"]
)
def create_threshold(
    body: ThresholdCreate,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
    user_id: str = Depends(get_current_user_id),
    session: Session = Depends(get_session),
) -> ThresholdOut:
    scope = "spending-thresholds:create"
    prior = idempotency.replay(session, user_id, scope, idempotency_key, body)
    if prior is not None:
        response.headers["Idempotent-Replayed"] = "true"
        return ThresholdOut.model_validate(prior)

    active = session.scalar(
        select(func.count()).where(SpendingThreshold.user_id == user_id, SpendingThreshold.active.is_(True))
    )
    if active >= get_settings().max_thresholds_per_user:
        raise _error(422, "too_many_thresholds", "Maximum number of active thresholds reached")

    t = SpendingThreshold(
        user_id=user_id,
        kind=body.kind,
        period=body.period,
        amount_millimes=money.to_millimes(body.amount),
        category=body.category,
        warn_at_percent=body.warn_at_percent,
        label=body.label,
        active=True,
    )
    session.add(t)
    session.flush()
    audit(session, user_id, "threshold.created", "threshold", t.id, details={"kind": t.kind, "period": t.period})
    out = _threshold_out(t)
    idempotency.remember(session, user_id, scope, idempotency_key, body, out.model_dump(mode="json"))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise _error(409, "idempotency_conflict", "Concurrent request with the same Idempotency-Key")
    return out


@router.get("/spending-thresholds", response_model=list[ThresholdOut], tags=["thresholds"])
def list_thresholds(
    include_inactive: bool = False,
    user_id: str = Depends(get_current_user_id),
    session: Session = Depends(get_session),
) -> list[ThresholdOut]:
    stmt = select(SpendingThreshold).where(SpendingThreshold.user_id == user_id)
    if not include_inactive:
        stmt = stmt.where(SpendingThreshold.active.is_(True))
    return [_threshold_out(t) for t in session.scalars(stmt.order_by(SpendingThreshold.created_at)).all()]


@router.get("/spending-thresholds/status", response_model=list[ThresholdStatus], tags=["thresholds"])
def thresholds_status(
    user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)
) -> list[ThresholdStatus]:
    out = []
    thresholds = session.scalars(
        select(SpendingThreshold)
        .where(SpendingThreshold.user_id == user_id, SpendingThreshold.active.is_(True))
        .order_by(SpendingThreshold.created_at)
    ).all()
    for t in thresholds:
        p = service.threshold_progress(session, t)
        spent = p["spent"]
        out.append(
            ThresholdStatus(
                threshold=_threshold_out(t),
                period_start=p["period_start"],
                period_end=p["period_end"],
                observed_spent=None if spent is None else money.amount_str(spent),
                observed_spent_display=None if spent is None else money.display(spent),
                percent_used=p["percent_used"],
                data_note=DATA_NOTE
                if t.kind == "period_total"
                else "Per-transaction limit: checked on each new debit.",
            )
        )
    return out


@router.patch("/spending-thresholds/{threshold_id}", response_model=ThresholdOut, tags=["thresholds"])
def update_threshold(
    threshold_id: str,
    body: ThresholdUpdate,
    user_id: str = Depends(get_current_user_id),
    session: Session = Depends(get_session),
) -> ThresholdOut:
    t = _owned_threshold(session, user_id, threshold_id)
    changes = body.model_dump(exclude_unset=True)
    if "warn_at_percent" in changes and changes["warn_at_percent"] is not None and t.kind != "period_total":
        raise _error(422, "invalid_field", "warn_at_percent only applies to period_total thresholds")
    if "amount" in changes:
        if changes["amount"] is None:
            raise _error(422, "invalid_field", "amount cannot be null")
        t.amount_millimes = money.to_millimes(changes.pop("amount"))
    if changes.get("active") is None:
        changes.pop("active", None)
    for field, value in changes.items():
        setattr(t, field, value)
    audit(session, user_id, "threshold.updated", "threshold", t.id, details={"fields": sorted(body.model_dump(exclude_unset=True))})
    session.commit()
    return _threshold_out(t)


@router.delete("/spending-thresholds/{threshold_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["thresholds"])
def delete_threshold(
    threshold_id: str,
    user_id: str = Depends(get_current_user_id),
    session: Session = Depends(get_session),
) -> Response:
    t = _owned_threshold(session, user_id, threshold_id)
    t.active = False  # soft delete keeps past alerts' provenance valid
    audit(session, user_id, "threshold.deleted", "threshold", t.id)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------- internal (service-to-service)
@router.post(
    "/internal/transaction-events",
    response_model=EventResult,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["internal"],
    dependencies=[Depends(require_internal_token), Depends(verify_event_signature)],
)
def ingest_transaction_event(event: TransactionEvent, session: Session = Depends(get_session)) -> EventResult:
    """Called by the wallet integration after a Fineract transaction is final. Never fails the caller."""
    return service.handle_transaction_event(event, session)


@router.post("/internal/notifications/retry", tags=["internal"], dependencies=[Depends(require_internal_token)])
def retry(session: Session = Depends(get_session)) -> dict:
    events = service.process_pending_events(session)
    deliveries = service.retry_failed_deliveries(session)
    return {"events_retried": len(events), "deliveries": deliveries}


# Security routes (anomaly alerts, reports, trusted contacts, history) share the /api/v1 prefix.
from .security_router import router as _security_router  # noqa: E402
from .security_router import router_internal as _security_internal  # noqa: E402

router.include_router(_security_router)
router.include_router(_security_internal)
