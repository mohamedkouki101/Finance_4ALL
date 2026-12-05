"""HTTP API: ``/api/v1/rewards*`` and ``/api/v1/payment-reminders*``."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import hooks, reminders, service
from .auth import get_current_user_id, require_internal_token
from .config import get_settings
from .db import get_session
from .idempotency import remember, replay
from .models import ChallengeEnrollment, LedgerEntry, PaymentReminder, RewardPreference
from .rules import CHALLENGES
from .schemas import (BehaviorEvent, ChallengeOut, EvaluationResult, LedgerPage, PreferencesIn, PreferencesOut,
                      ReminderIn, ReminderOut, ReminderRun, ReminderUpdate, RewardSummary, RulesOut, TransactionEvent)
from .util import naive_utcnow, to_millimes

router = APIRouter(prefix="/api/v1", tags=["rewards"])
Lang = Literal["fr", "ar"]


def _lang(lang: str | None, user_id: str) -> str:
    return lang or hooks.language_of(user_id)


def _404(what: str) -> HTTPException:
    return HTTPException(404, {"code": "not_found", "message": f"{what} not found"})


# ------------------------------------------------------------------ rewards
@router.get("/rewards", response_model=RewardSummary)
def get_rewards(lang: Lang | None = None, user_id: str = Depends(get_current_user_id),
                session: Session = Depends(get_session)):
    return service.summary(session, user_id, _lang(lang, user_id))


@router.get("/rewards/history", response_model=LedgerPage)
def history(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), lang: Lang | None = None,
            user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)):
    lang = _lang(lang, user_id)
    total = session.scalar(select(func.count()).select_from(LedgerEntry).where(LedgerEntry.user_id == user_id))
    rows = session.scalars(select(LedgerEntry).where(LedgerEntry.user_id == user_id)
                           .order_by(LedgerEntry.created_at.desc(), LedgerEntry.id.desc())
                           .offset((page - 1) * page_size).limit(page_size)).all()
    return LedgerPage(items=[service.ledger_item(e, lang) for e in rows], page=page, page_size=page_size, total=total)


@router.get("/rewards/rules", response_model=RulesOut)
def get_rules(lang: Lang | None = None, user_id: str = Depends(get_current_user_id)):
    return service.rules_out(_lang(lang, user_id))


@router.get("/rewards/preferences", response_model=PreferencesOut)
def get_prefs(user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)):
    p = service.get_prefs(session, user_id)
    return PreferencesOut(enabled=p.enabled, show_level=p.show_level)


@router.post("/rewards/preferences", response_model=PreferencesOut)
def set_prefs(body: PreferencesIn, user_id: str = Depends(get_current_user_id),
              session: Session = Depends(get_session)):
    p = session.get(RewardPreference, user_id) or RewardPreference(user_id=user_id, enabled=True, show_level=True)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(p, k, v)
    session.add(p)
    session.commit()
    return PreferencesOut(enabled=p.enabled, show_level=p.show_level)


@router.get("/rewards/challenges", response_model=list[ChallengeOut])
def list_challenges(lang: Lang | None = None, user_id: str = Depends(get_current_user_id),
                    session: Session = Depends(get_session)):
    return service.challenges_out(session, user_id, _lang(lang, user_id))


@router.post("/rewards/challenges/{code}/{op}", response_model=list[ChallengeOut])
def challenge_op(code: str, op: Literal["join", "leave"], user_id: str = Depends(get_current_user_id),
                 session: Session = Depends(get_session)):
    """Opt-in. Joining twice is a no-op; a completed challenge stays completed."""
    if code not in CHALLENGES:
        raise _404("Challenge")
    enr = session.scalar(select(ChallengeEnrollment).where(ChallengeEnrollment.user_id == user_id,
                                                           ChallengeEnrollment.code == code))
    if op == "join" and (enr is None or enr.status == "left"):
        enr = enr or ChallengeEnrollment(user_id=user_id, code=code)
        enr.status, enr.joined_at = "active", naive_utcnow()  # progress counts from (re)joining
        session.add(enr)
    elif op == "leave" and enr is not None and enr.status == "active":
        enr.status = "left"
    session.commit()
    return service.challenges_out(session, user_id, hooks.language_of(user_id))


# ------------------------------------------------------------------ internal intake
@router.post("/rewards/evaluate", response_model=EvaluationResult, dependencies=[Depends(require_internal_token)])
def evaluate(body: TransactionEvent, session: Session = Depends(get_session)):
    """Wallet integration posts each FINAL transaction (same JSON as dimension 4). Never 5xx for a reward issue."""
    return service.evaluate_transaction(body, session)


@router.post("/internal/rewards/behaviors", response_model=EvaluationResult,
             dependencies=[Depends(require_internal_token)])
def behavior(body: BehaviorEvent, session: Session = Depends(get_session)):
    return service.record_behavior(body, session)


@router.post("/internal/payment-reminders/run", response_model=ReminderRun,
             dependencies=[Depends(require_internal_token)])
def run_reminders(session: Session = Depends(get_session)):
    return ReminderRun(reminders_sent=reminders.run_due(session))


# ------------------------------------------------------------------ payment reminders
def _own_reminder(session: Session, rid: int, user_id: str) -> PaymentReminder:
    r = session.get(PaymentReminder, rid)
    if r is None or r.user_id != user_id:
        raise _404("Reminder")
    return r


@router.post("/payment-reminders", response_model=ReminderOut, status_code=201)
def create_reminder(body: ReminderIn, user_id: str = Depends(get_current_user_id),
                    session: Session = Depends(get_session),
                    idempotency_key: str | None = Header(default=None, max_length=128)):
    if (prior := replay(session, user_id, "reminders.create", idempotency_key, body)) is not None:
        return prior
    count = session.scalar(select(func.count()).select_from(PaymentReminder).where(
        PaymentReminder.user_id == user_id, PaymentReminder.active.is_(True)))
    if count >= get_settings().max_reminders_per_user:
        raise HTTPException(422, {"code": "too_many_reminders", "message": "Reminder limit reached"})
    data = body.model_dump(exclude={"expected_amount"})
    r = PaymentReminder(user_id=user_id, **data, active=True,
                        expected_amount_millimes=to_millimes(body.expected_amount) if body.expected_amount else None)
    session.add(r)
    session.flush()
    out = reminders.reminder_out(r).model_dump(mode="json")
    remember(session, user_id, "reminders.create", idempotency_key, body, out)
    session.commit()
    return out


@router.get("/payment-reminders", response_model=list[ReminderOut])
def list_reminders(include_inactive: bool = False, user_id: str = Depends(get_current_user_id),
                   session: Session = Depends(get_session)):
    q = select(PaymentReminder).where(PaymentReminder.user_id == user_id)
    if not include_inactive:
        q = q.where(PaymentReminder.active.is_(True))
    return [reminders.reminder_out(r) for r in session.scalars(q.order_by(PaymentReminder.id)).all()]


@router.get("/payment-reminders/upcoming", response_model=list[ReminderOut])
def upcoming(days: int = Query(14, ge=1, le=62), user_id: str = Depends(get_current_user_id),
             session: Session = Depends(get_session)):
    rows = [reminders.reminder_out(r) for r in session.scalars(select(PaymentReminder).where(
        PaymentReminder.user_id == user_id, PaymentReminder.active.is_(True))).all()]
    return sorted((r for r in rows if r.days_left is not None and r.days_left <= days), key=lambda r: r.days_left)


@router.patch("/payment-reminders/{rid}", response_model=ReminderOut)
def update_reminder(rid: int, body: ReminderUpdate, user_id: str = Depends(get_current_user_id),
                    session: Session = Depends(get_session)):
    r = _own_reminder(session, rid, user_id)
    data = body.model_dump(exclude_unset=True)
    if "expected_amount" in data:
        amt = data.pop("expected_amount")
        r.expected_amount_millimes = to_millimes(amt) if amt is not None else None
    for k, v in data.items():
        if v is not None:
            setattr(r, k, v)
    session.commit()
    return reminders.reminder_out(r)


@router.post("/payment-reminders/{rid}/paid", response_model=ReminderOut)
def paid(rid: int, user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)):
    """User says this cycle is paid (self-reported: no money moves, no points granted)."""
    r = _own_reminder(session, rid, user_id)
    reminders.mark_paid(r)
    session.commit()
    return reminders.reminder_out(r)


@router.delete("/payment-reminders/{rid}", status_code=204)
def delete_reminder(rid: int, user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)):
    _own_reminder(session, rid, user_id).active = False  # soft delete
    session.commit()
