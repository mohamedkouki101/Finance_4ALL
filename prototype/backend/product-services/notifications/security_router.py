"""HTTP routes for the security side of dimension 4 (mounted under /api/v1 by router.py).

All user routes derive the user from auth and return 404 for anything not owned.
Nothing here moves money or changes wallet state.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import idempotency, security, service
from .audit import audit
from .auth import get_current_user_id, require_internal_token
from .config import get_settings
from .db import get_session
from .models import AuditEvent, FraudReport, RiskAssessment, TrustedContact, TrustedContactAlert
from .periods import from_naive_utc
from .schemas import (
    AlertFeedbackIn,
    AlertPage,
    AuditOut,
    AuditPage,
    FraudReportIn,
    FraudReportOut,
    RiskAssessmentOut,
    TransactionExplanation,
    TrustedContactIn,
    TrustedContactOut,
)

router = APIRouter(prefix="/security", tags=["security"])
internal = APIRouter(tags=["internal"], dependencies=[Depends(require_internal_token)])

LEVEL_ORDER = {"none": 0, "low": 1, "medium": 2, "high": 3}


def _404(what: str) -> HTTPException:
    return HTTPException(status_code=404, detail={"code": "not_found", "message": f"{what} not found"})


def _lang(session: Session, user_id: str) -> str:
    return service.get_preferences(session, user_id).language


def _owned_assessment(session: Session, user_id: str, assessment_id: str) -> RiskAssessment:
    a = session.get(RiskAssessment, assessment_id)
    if a is None or a.user_id != user_id:
        raise _404("Alert")
    return a


# -------------------------------------------------------------------- alerts
@router.get("/alerts", response_model=AlertPage)
def list_alerts(
    min_level: str = Query("low", pattern="^(low|medium|high)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user_id: str = Depends(get_current_user_id),
    session: Session = Depends(get_session),
) -> AlertPage:
    levels = [lvl for lvl, rank in LEVEL_ORDER.items() if rank >= LEVEL_ORDER[min_level]]
    base = select(RiskAssessment).where(RiskAssessment.user_id == user_id, RiskAssessment.risk_level.in_(levels))
    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = session.scalars(
        base.order_by(RiskAssessment.assessed_at.desc(), RiskAssessment.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    lang = _lang(session, user_id)
    return AlertPage(
        items=[security.assessment_out(a, lang) for a in rows], page=page, page_size=page_size, total=total
    )


@router.get("/alerts/{assessment_id}", response_model=RiskAssessmentOut)
def get_alert(
    assessment_id: str, user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)
) -> RiskAssessmentOut:
    return security.assessment_out(_owned_assessment(session, user_id, assessment_id), _lang(session, user_id))


@router.post("/alerts/{assessment_id}/feedback")
def alert_feedback(
    assessment_id: str,
    body: AlertFeedbackIn,
    user_id: str = Depends(get_current_user_id),
    session: Session = Depends(get_session),
) -> dict:
    """"Was this you?" Yes = recorded (false-positive signal). No = a fraud report is opened."""
    a = _owned_assessment(session, user_id, assessment_id)
    prefs = service.get_preferences(session, user_id)
    if a.user_feedback is not None:  # idempotent: first answer wins
        existing = session.scalar(select(FraudReport).where(FraudReport.assessment_id == a.id))
        return {
            "alert": security.assessment_out(a, prefs.language),
            "report": security.report_out(existing, prefs.language) if existing else None,
        }
    security.record_feedback(session, a, body.recognized)
    audit(session, user_id, "alert.feedback", "risk_assessment", a.id,
          details={"recognized": body.recognized, "freeze_requested": body.request_freeze})
    report = None
    if not body.recognized:
        report = security.create_report(
            session,
            user_id=user_id,
            prefs=prefs,
            reason="not_me",
            txn_id=a.txn_id,
            description=None,
            request_freeze=body.request_freeze,
            assessment_id=a.id,
        )
    session.commit()
    service.deliver_pending(session, _pending_ids(session, user_id))
    return {
        "alert": security.assessment_out(a, prefs.language),
        "report": security.report_out(report, prefs.language) if report else None,
    }


def _pending_ids(session: Session, user_id: str) -> list[str]:
    from .models import Delivery, Notification

    return list(
        session.scalars(
            select(Notification.id)
            .join(Delivery, Delivery.notification_id == Notification.id)
            .where(Notification.user_id == user_id, Delivery.status == "pending")
        ).all()
    )


# ------------------------------------------------------------------- reports
@router.post("/reports", response_model=FraudReportOut, status_code=status.HTTP_201_CREATED)
def create_report(
    body: FraudReportIn,
    response: Response,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
    user_id: str = Depends(get_current_user_id),
    session: Session = Depends(get_session),
) -> FraudReportOut:
    scope = "security-reports:create"
    prior = idempotency.replay(session, user_id, scope, idempotency_key, body)
    if prior is not None:
        response.headers["Idempotent-Replayed"] = "true"
        return FraudReportOut.model_validate(prior)
    if body.txn_id and not security.user_owns_txn(session, user_id, body.txn_id):
        raise _404("Transaction")
    prefs = service.get_preferences(session, user_id)
    report = security.create_report(
        session,
        user_id=user_id,
        prefs=prefs,
        reason=body.reason,
        txn_id=body.txn_id,
        description=body.description,
        request_freeze=body.request_freeze,
    )
    audit(session, user_id, "report.created", "fraud_report", report.id,
          details={"reason": body.reason, "freeze_requested": body.request_freeze})
    out = security.report_out(report, prefs.language)
    idempotency.remember(session, user_id, scope, idempotency_key, body, out.model_dump(mode="json"))
    session.commit()
    service.deliver_pending(session, _pending_ids(session, user_id))
    return out


@router.get("/reports", response_model=list[FraudReportOut])
def list_reports(user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)):
    lang = _lang(session, user_id)
    rows = session.scalars(
        select(FraudReport).where(FraudReport.user_id == user_id).order_by(FraudReport.created_at.desc())
    ).all()
    return [security.report_out(r, lang) for r in rows]


@router.get("/reports/{report_id}", response_model=FraudReportOut)
def get_report(report_id: str, user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)):
    r = session.get(FraudReport, report_id)
    if r is None or r.user_id != user_id:
        raise _404("Report")
    return security.report_out(r, _lang(session, user_id))


# ---------------------------------------------------------- trusted contacts
@router.post("/trusted-contacts", response_model=TrustedContactOut, status_code=status.HTTP_201_CREATED)
def add_contact(
    body: TrustedContactIn, user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)
) -> TrustedContactOut:
    active = session.scalar(
        select(func.count()).where(TrustedContact.user_id == user_id, TrustedContact.active.is_(True))
    )
    if active >= get_settings().max_trusted_contacts:
        raise HTTPException(422, detail={"code": "too_many_contacts", "message": "Maximum trusted contacts reached"})
    c = TrustedContact(user_id=user_id, **{**body.model_dump(), "events": sorted(set(body.events))})
    session.add(c)
    session.flush()
    audit(session, user_id, "trusted_contact.added", "trusted_contact", c.id, details={"events": c.events})
    session.commit()
    return security.contact_out(c)


@router.get("/trusted-contacts", response_model=list[TrustedContactOut])
def list_contacts(user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)):
    rows = session.scalars(
        select(TrustedContact)
        .where(TrustedContact.user_id == user_id, TrustedContact.active.is_(True))
        .order_by(TrustedContact.created_at)
    ).all()
    return [security.contact_out(c) for c in rows]


@router.delete("/trusted-contacts/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_contact(contact_id: str, user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)):
    c = session.get(TrustedContact, contact_id)
    if c is None or c.user_id != user_id or not c.active:
        raise _404("Contact")
    c.active = False
    audit(session, user_id, "trusted_contact.removed", "trusted_contact", c.id)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/trusted-contacts/alerts")
def contact_alerts(user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)) -> list[dict]:
    """What was (simulated-)sent to my contacts: full transparency for the user."""
    rows = session.execute(
        select(TrustedContactAlert, TrustedContact.display_name)
        .join(TrustedContact, TrustedContact.id == TrustedContactAlert.contact_id)
        .where(TrustedContactAlert.user_id == user_id)
        .order_by(TrustedContactAlert.created_at.desc())
    ).all()
    return [
        {
            "contact": name,
            "channel": a.channel,
            "status": a.status,
            "text": a.rendered_text,
            "simulated": a.simulated,
            "created_at": from_naive_utc(a.created_at),
        }
        for a, name in rows
    ]


# -------------------------------------------------------- transparent history
@router.get("/transactions/{txn_id}", response_model=TransactionExplanation)
def explain(txn_id: str, user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)):
    out = security.explain_transaction(session, user_id, txn_id, _lang(session, user_id))
    if out is None:
        raise _404("Transaction")
    return out


# ----------------------------------------------------------------- audit log
@router.get("/audit", response_model=AuditPage)
def my_activity(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user_id: str = Depends(get_current_user_id),
    session: Session = Depends(get_session),
) -> AuditPage:
    """Everything that changed my security settings or was decided about my account."""
    base = select(AuditEvent).where(AuditEvent.user_id == user_id)
    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = session.scalars(
        base.order_by(AuditEvent.created_at.desc(), AuditEvent.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return AuditPage(
        items=[
            AuditOut(action=r.action, actor=r.actor, object_type=r.object_type, object_id=r.object_id,
                     outcome=r.outcome, details=r.details or {}, created_at=from_naive_utc(r.created_at))
            for r in rows
        ],
        page=page,
        page_size=page_size,
        total=total,
    )


# ------------------------------------------------------------------- metrics
@internal.get("/internal/security/metrics")
def security_metrics(session: Session = Depends(get_session)) -> dict:
    return security.metrics(session)


router_internal = internal
