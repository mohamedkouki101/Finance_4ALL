"""Security features around the risk engine (FinALL brief, pillar 4):

* "Was this you?" feedback on security alerts
* Fraud report + emergency-freeze *request* (FinALL cannot freeze an external
  wallet: the request is recorded and routed to the provider's support, SIMULATED)
* Trusted contact alerts (simulated SMS, no account access, no amounts)
* Transparent transaction explanation (status, fee, missing fields)
* Security metrics for the demo (prototype test results, not real-world outcomes)
"""
from __future__ import annotations

import secrets

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import money, risk, templates
from .config import get_settings
from .models import (
    Delivery,
    FraudReport,
    InboxEvent,
    Notification,
    NotificationPreference,
    RiskAssessment,
    TrustedContact,
    TrustedContactAlert,
)
from .periods import from_naive_utc, to_naive_utc, utcnow
from .schemas import (
    FraudReportOut,
    FreezeInfo,
    RiskAssessmentOut,
    StatusStep,
    TransactionExplanation,
    TransactionEvent,
    TrustedContactOut,
)

NEXT_STEPS = {
    "fr": [
        "Ne partagez jamais votre code PIN ou un code reçu par SMS.",
        "Contactez le support de votre portefeuille avec la référence du signalement.",
        "Vérifiez vos dernières opérations dans l'historique.",
    ],
    "ar": [
        "لا تشارك أبدًا رمزك السري أو أي رمز يصلك عبر الرسائل القصيرة.",
        "تواصل مع دعم محفظتك مع ذكر مرجع البلاغ.",
        "راجع عملياتك الأخيرة في السجل.",
    ],
}


def mask_phone(phone: str) -> str:
    return f"{phone[:4]} ** *** {phone[-3:]}"


# ---------------------------------------------------------- trusted contacts
def contact_out(c: TrustedContact) -> TrustedContactOut:
    return TrustedContactOut(
        id=c.id,
        display_name=c.display_name,
        phone_masked=mask_phone(c.phone),
        user_alias=c.user_alias,
        language=c.language,
        events=list(c.events or []),
        created_at=from_naive_utc(c.created_at),
    )


def alert_trusted_contacts(session: Session, user_id: str, event_key: str, source_key: str) -> int:
    """Simulated SMS to active contacts subscribed to ``event_key``. Idempotent per (contact, source)."""
    sent = 0
    contacts = session.scalars(
        select(TrustedContact).where(TrustedContact.user_id == user_id, TrustedContact.active.is_(True))
    ).all()
    for c in contacts:
        if event_key not in (c.events or []):
            continue
        dup = session.scalar(
            select(TrustedContactAlert.id).where(
                TrustedContactAlert.contact_id == c.id, TrustedContactAlert.source_key == source_key
            )
        )
        if dup:
            continue
        text = templates.TRUSTED_CONTACT[c.language][event_key].format(alias=c.user_alias)
        session.add(
            TrustedContactAlert(contact_id=c.id, user_id=user_id, source_key=source_key, rendered_text=text[:400])
        )
        sent += 1
    session.flush()
    return sent


# -------------------------------------------------------------- assessments
def assessment_out(a: RiskAssessment, lang: str) -> RiskAssessmentOut:
    return RiskAssessmentOut(
        id=a.id,
        txn_id=a.txn_id,
        risk_score=a.risk_score,
        risk_level=a.risk_level,
        reasons=a.reasons or [],
        checks=a.checks or [],
        explanation=risk.explanation(lang, a.risk_level, a.reasons or [], a.checks or []),
        recommended_action=a.recommended_action,
        provider_verification=risk.provider_verification(a.risk_level),
        rule_version=a.rule_version,
        user_feedback=a.user_feedback,
        assessed_at=from_naive_utc(a.assessed_at),
    )


# ------------------------------------------------------------- fraud reports
def _reference(session: Session) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    while True:
        ref = "FIN-" + "".join(secrets.choice(alphabet) for _ in range(6))
        if not session.scalar(select(FraudReport.id).where(FraudReport.reference == ref)):
            return ref


def report_out(r: FraudReport, lang: str) -> FraudReportOut:
    settings = get_settings()
    return FraudReportOut(
        id=r.id,
        reference=r.reference,
        reason=r.reason,
        txn_id=r.txn_id,
        status=r.status,
        freeze=FreezeInfo(
            requested=r.freeze_requested,
            supported=False,
            message=templates.FREEZE_TEXT[lang] if r.freeze_requested else "",
        ),
        support_contact=settings.support_contact,
        next_steps=NEXT_STEPS[lang],
        simulated=r.simulated,
        created_at=from_naive_utc(r.created_at),
    )


def user_owns_txn(session: Session, user_id: str, txn_id: str) -> bool:
    return bool(
        session.scalar(select(InboxEvent.event_id).where(InboxEvent.user_id == user_id, InboxEvent.txn_id == txn_id))
    )


def create_report(
    session: Session,
    *,
    user_id: str,
    prefs: NotificationPreference,
    reason: str,
    txn_id: str | None,
    description: str | None,
    request_freeze: bool,
    assessment_id: str | None = None,
) -> FraudReport:
    from .service import create_notification  # local import: service imports this module

    report = FraudReport(
        reference=_reference(session),
        user_id=user_id,
        txn_id=txn_id,
        assessment_id=assessment_id,
        reason=reason,
        description=description,
        freeze_requested=request_freeze,
    )
    session.add(report)
    session.flush()
    lang = prefs.language
    title, body = templates.render_security(
        lang,
        "fraud_report_received",
        reference=report.reference,
        support=get_settings().support_contact,
        freeze=templates.FREEZE_TEXT[lang] if request_freeze else "",
    )
    create_notification(
        session,
        user_id=user_id,
        prefs=prefs,
        ntype="fraud_report_received",
        title=title,
        body=body.strip(),
        data={"report_id": report.id, "reference": report.reference, "freeze_requested": request_freeze},
        dedupe_key=f"report:{report.id}",
        rule_version="reports-v1",
        source_txn_id=txn_id,
    )
    alert_trusted_contacts(session, user_id, "fraud_report", f"report:{report.id}")
    return report


# -------------------------------------------------------- transaction history
FIELD_LABELS = ["fee", "counterparty_label", "balance_after", "category"]


def explain_transaction(session: Session, user_id: str, txn_id: str, lang: str) -> TransactionExplanation | None:
    rows = session.scalars(
        select(InboxEvent)
        .where(InboxEvent.user_id == user_id, InboxEvent.txn_id == txn_id)
        .order_by(InboxEvent.received_at)
    ).all()
    if not rows:
        return None
    events = [TransactionEvent.model_validate(r.payload) for r in rows]
    events.sort(key=lambda e: e.occurred_at)
    first, last = events[0], events[-1]
    meaning = templates.STATUS_MEANING[lang if lang in templates.STATUS_MEANING else "fr"]

    def pick(field):
        for e in reversed(events):
            v = getattr(e, field)
            if v is not None:
                return v
        return None

    fee, cp, bal, cat = (pick(f) for f in FIELD_LABELS)
    missing = [f for f, v in zip(FIELD_LABELS, (fee, cp, bal, cat)) if v is None]
    a = session.scalar(
        select(RiskAssessment).where(RiskAssessment.user_id == user_id, RiskAssessment.txn_id == txn_id)
    )
    notif_types = session.scalars(
        select(Notification.type)
        .where(Notification.user_id == user_id, Notification.source_txn_id == txn_id)
        .order_by(Notification.created_at)
    ).all()
    amount = money.to_millimes(first.amount)
    return TransactionExplanation(
        txn_id=txn_id,
        direction=first.direction,
        txn_type=first.txn_type,
        amount=money.amount_str(amount),
        amount_display=money.display(amount),
        fee_display=money.display(money.to_millimes(fee)) if fee is not None else None,
        counterparty=cp,
        category=cat,
        balance_after_display=money.display(money.to_millimes(bal)) if bal is not None else None,
        balance_note="Snapshot provided by the wallet at transaction time; not a live balance." if bal is not None else None,
        occurred_at=first.occurred_at,
        current_status=last.status,
        status_meaning=meaning[last.status],
        timeline=[StatusStep(status=e.status, at=e.occurred_at, meaning=meaning[e.status]) for e in events],
        missing_fields=missing,
        risk=assessment_out(a, lang) if a else None,
        notifications=list(notif_types),
        source=last.source,
        simulated=last.simulated,
    )


# ------------------------------------------------------------------- metrics
def metrics(session: Session) -> dict:
    """Aggregates for the jury demo. Prototype test results, NOT real-world outcomes."""

    def count(stmt):
        return int(session.scalar(stmt) or 0)

    by = lambda col: {k: v for k, v in session.execute(select(col, func.count()).group_by(col)).all()}  # noqa: E731

    # Alert latency: event received -> notification created (in-process, seconds)
    pairs = session.execute(
        select(InboxEvent.received_at, Notification.created_at).join(
            Notification, Notification.source_event_id == InboxEvent.event_id
        ).where(Notification.type.in_(("security_alert", "threshold_reached", "threshold_warning")))
    ).all()
    latencies = sorted((n - r).total_seconds() for r, n in pairs)
    feedback = by(RiskAssessment.user_feedback)
    recognized, not_recognized = feedback.get("recognized", 0), feedback.get("not_recognized", 0)
    answered = recognized + not_recognized
    return {
        "label": "Prototype test results on synthetic data, not real-world outcomes.",
        "events_received": count(select(func.count()).select_from(InboxEvent)),
        "events_by_status": by(InboxEvent.status),
        "duplicate_events_ignored": count(select(func.coalesce(func.sum(InboxEvent.duplicate_count), 0))),
        "notifications_by_type": by(Notification.type),
        "deliveries_by_status": by(Delivery.status),
        "risk_assessments_by_level": by(RiskAssessment.risk_level),
        "alert_latency_seconds": {
            "count": len(latencies),
            "avg": round(sum(latencies) / len(latencies), 3) if latencies else None,
            "max": round(latencies[-1], 3) if latencies else None,
        },
        "alert_feedback": {
            "recognized_by_user": recognized,
            "not_recognized_by_user": not_recognized,
            "false_positive_rate_proxy": round(recognized / answered, 3) if answered else None,
        },
        "fraud_reports": count(select(func.count()).select_from(FraudReport)),
        "trusted_contact_alerts": count(select(func.count()).select_from(TrustedContactAlert)),
        "generated_at": utcnow().isoformat(),
    }


def record_feedback(session: Session, a: RiskAssessment, recognized: bool) -> None:
    a.user_feedback = "recognized" if recognized else "not_recognized"
    a.feedback_at = to_naive_utc(utcnow())
