"""Reward engine: verified events in, ledger entries out. Idempotent and never raises
into the caller (a reward problem must never affect a payment).
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import hooks, rules
from .db import session_scope
from .models import ChallengeEnrollment, LedgerEntry, ProcessedEvent, RewardPreference
from .rules import CHALLENGE_BONUS, CHALLENGES, RULE_VERSION, RULES, t
from .schemas import (BadgeOut, BehaviorEvent, ChallengeOut, EvaluationResult, GrantOut, LedgerItem, RewardSummary,
                      RuleOut, RulesOut, TransactionEvent)
from .util import aware, naive_utcnow, week_key

log = logging.getLogger(__name__)

BEHAVIOR_RULES = {
    "savings_contribution": "savings_week",
    "budget_week_kept": "budget_week_kept",
    "learning_completed": "learning_completed",
    "security_feature_enabled": "security_feature",
    "protected_purchase_completed": "first_protected_purchase",
    "protected_sale_completed": "first_protected_sale",
}


def get_prefs(session: Session, user_id: str) -> RewardPreference:
    return session.get(RewardPreference, user_id) or RewardPreference(user_id=user_id, enabled=True, show_level=True)


# ------------------------------------------------------------------ ledger primitives
def _not_reversed(user_id: str):
    reversed_ids = select(LedgerEntry.reverses_entry_id).where(
        LedgerEntry.user_id == user_id, LedgerEntry.reverses_entry_id.is_not(None))
    return LedgerEntry.id.not_in(reversed_ids)


def _active_grants(user_id: str, rule_code: str):
    return select(LedgerEntry).where(LedgerEntry.user_id == user_id, LedgerEntry.rule_code == rule_code,
                                     LedgerEntry.points_delta > 0, _not_reversed(user_id))


def _insert(session: Session, entry: LedgerEntry) -> LedgerEntry | None:
    """Insert unless the (user, rule, source) grant already exists (unique constraint)."""
    exists = session.scalar(select(LedgerEntry.id).where(
        LedgerEntry.user_id == entry.user_id, LedgerEntry.rule_code == entry.rule_code,
        LedgerEntry.source_key == entry.source_key))
    if exists is not None:
        return None
    try:
        with session.begin_nested():
            session.add(entry)
    except IntegrityError:  # concurrent duplicate
        return None
    return entry


def _apply_rule(session: Session, user_id: str, code: str, *, when: datetime, event_id: str,
                ref: str | None = None, txn_id: str | None = None) -> LedgerEntry | None:
    rule = RULES[code]
    week = week_key(when)
    if rule.cap == "once":
        if session.scalar(_active_grants(user_id, code).limit(1)) is not None:
            return None
        key = f"txn:{txn_id}" if txn_id else f"ref:{ref or event_id}"
    elif rule.cap == "weekly":
        key = f"week:{week}"
    else:  # per_ref
        if not ref:
            return None
        key = f"ref:{ref}"
        if rule.weekly_max is not None:
            used = session.scalar(select(func.count()).select_from(LedgerEntry).where(
                LedgerEntry.user_id == user_id, LedgerEntry.rule_code == code, LedgerEntry.period_key == week,
                LedgerEntry.points_delta > 0))
            if used >= rule.weekly_max:
                return None
    return _insert(session, LedgerEntry(
        user_id=user_id, points_delta=rule.points, rule_code=code, rule_version=RULE_VERSION, source_key=key,
        period_key=week, source_event_id=event_id, source_txn_id=txn_id, details={"ref": ref} if ref else {},
        simulated=True))


def _reverse_txn(session: Session, user_id: str, txn_id: str, event_id: str) -> list[LedgerEntry]:
    """A reversed/refunded transaction takes back what it earned (compensating rows, ledger-style)."""
    out = []
    for g in session.scalars(select(LedgerEntry).where(
            LedgerEntry.user_id == user_id, LedgerEntry.source_txn_id == txn_id, LedgerEntry.points_delta > 0,
            _not_reversed(user_id))).all():
        e = _insert(session, LedgerEntry(
            user_id=user_id, points_delta=-g.points_delta, rule_code=g.rule_code, rule_version=RULE_VERSION,
            source_key=f"{g.source_key}:reversal", period_key=g.period_key, source_event_id=event_id,
            source_txn_id=txn_id, reverses_entry_id=g.id, details={"reason": "transaction_reversed"}))
        if e:
            out.append(e)
    return out


# ------------------------------------------------------------------ challenges
def challenge_progress(session: Session, enr: ChallengeEnrollment) -> int:
    c = CHALLENGES[enr.code]
    q = _active_grants(enr.user_id, c.rule).where(LedgerEntry.created_at >= enr.joined_at)
    return min(session.scalar(select(func.count()).select_from(q.subquery())), c.target)


def _check_challenges(session: Session, user_id: str, event_id: str) -> list[LedgerEntry]:
    out = []
    for enr in session.scalars(select(ChallengeEnrollment).where(
            ChallengeEnrollment.user_id == user_id, ChallengeEnrollment.status == "active")).all():
        c = CHALLENGES[enr.code]
        if challenge_progress(session, enr) >= c.target:
            enr.status, enr.completed_at = "completed", naive_utcnow()
            e = _insert(session, LedgerEntry(  # once per user, ever: leaving and re-joining can't farm it
                user_id=user_id, points_delta=c.bonus, rule_code=CHALLENGE_BONUS, rule_version=RULE_VERSION,
                source_key=f"challenge:{c.code}", source_event_id=event_id, details={"challenge": c.code}))
            if e:
                out.append(e)
    return out


# ------------------------------------------------------------------ event processing
def _process(session: Session, event_id: str, user_id: str, kind: str,
             work: Callable[[], list[LedgerEntry]]) -> EvaluationResult:
    if session.get(ProcessedEvent, event_id) is not None:
        return EvaluationResult(event_id=event_id, status="duplicate")
    record = ProcessedEvent(event_id=event_id, user_id=user_id, kind=kind, status="processed")
    session.add(record)
    if not get_prefs(session, user_id).enabled:
        record.status = "disabled"
        session.commit()
        return EvaluationResult(event_id=event_id, status="disabled")
    entries = work()
    if any(e.points_delta > 0 for e in entries):
        entries += _check_challenges(session, user_id, event_id)
    record.points_granted = sum(e.points_delta for e in entries)
    record.status = "processed" if entries else "not_eligible"
    try:
        session.commit()
    except IntegrityError:  # same event processed concurrently
        session.rollback()
        return EvaluationResult(event_id=event_id, status="duplicate")
    lang = hooks.language_of(user_id)
    granted = []
    for e in entries:
        title = t(e.rule_code, lang)[0]
        granted.append(GrantOut(rule_code=e.rule_code, points=e.points_delta, title=title))
        if e.points_delta > 0:
            head, body = rules.GRANT_MSG[lang]
            hooks.notify(user_id, "reward_earned", head.format(points=e.points_delta, title=title),
                         body.format(how=t(e.rule_code, lang)[1]), f"reward:{e.id}",
                         {"ledger_entry_id": e.id, "rule_code": e.rule_code})
    return EvaluationResult(event_id=event_id, status=record.status, granted=granted,
                            points_total=points_balance(session, user_id))


def _safe(fn: Callable[[Session], EvaluationResult], event_id: str, session: Session | None) -> EvaluationResult:
    try:
        if session is None:
            with session_scope() as s:
                return fn(s)
        return fn(session)
    except Exception:  # noqa: BLE001
        log.exception("reward evaluation failed event=%s", event_id)
        if session is not None:
            session.rollback()
        return EvaluationResult(event_id=event_id, status="error")


def evaluate_transaction(ev: TransactionEvent, session: Session | None = None) -> EvaluationResult:
    """Call after each FINAL wallet transaction. Never raises."""
    eid = f"txn:{ev.event_id}"

    def work(s: Session) -> list[LedgerEntry]:
        if ev.status == "reversed":
            return _reverse_txn(s, ev.user_id, ev.txn_id, eid)
        if ev.status != "completed":
            return []
        out = []
        if ev.direction == "debit" and ev.txn_type in rules.PAYMENT_TYPES:
            out.append(_apply_rule(s, ev.user_id, "first_digital_payment", when=ev.occurred_at, event_id=eid,
                                   txn_id=ev.txn_id))
            if ev.txn_type == "bill_payment":
                out.append(_apply_rule(s, ev.user_id, "first_bill_payment", when=ev.occurred_at, event_id=eid,
                                       txn_id=ev.txn_id))
        if ev.txn_type in rules.SAVINGS_TYPES:
            out.append(_apply_rule(s, ev.user_id, "savings_week", when=ev.occurred_at, event_id=eid,
                                   txn_id=ev.txn_id))
        return [e for e in out if e]

    r = _safe(lambda s: _process(s, eid, ev.user_id, "transaction", lambda: work(s)), eid, session)
    return r.model_copy(update={"event_id": ev.event_id})


def record_behavior(ev: BehaviorEvent, session: Session | None = None) -> EvaluationResult:
    """In-process entry point for other modules (savings, budgets, learning, security, escrow). Never raises."""
    eid = f"beh:{ev.source_module}:{ev.event_id}"

    def work(s: Session) -> list[LedgerEntry]:
        code = BEHAVIOR_RULES[ev.kind]
        if code == "security_feature" and ev.ref not in rules.SECURITY_FEATURES:
            return []  # e.g. data-sharing consent is never rewarded
        e = _apply_rule(s, ev.user_id, code, when=ev.occurred_at, event_id=eid, ref=ev.ref)
        return [e] if e else []

    r = _safe(lambda s: _process(s, eid, ev.user_id, "behavior", lambda: work(s)), eid, session)
    return r.model_copy(update={"event_id": ev.event_id})


def on_escrow_change(change) -> None:
    """Listener for ``escrow.hooks.subscribe``: a completed protected purchase rewards both sides."""
    if getattr(change, "to_state", None) != "RELEASED":
        return
    for uid, kind, role in ((change.buyer_id, "protected_purchase_completed", "buyer"),
                            (change.seller_id, "protected_sale_completed", "seller")):
        if uid:
            record_behavior(BehaviorEvent(event_id=f"{change.order_id}:{role}", user_id=uid, kind=kind,
                                          ref=change.order_id, occurred_at=change.occurred_at,
                                          source_module="escrow", simulated=True))


# ------------------------------------------------------------------ reads
def points_balance(session: Session, user_id: str) -> int:
    return session.scalar(select(func.coalesce(func.sum(LedgerEntry.points_delta), 0))
                          .where(LedgerEntry.user_id == user_id))


def summary(session: Session, user_id: str, lang: str) -> RewardSummary:
    prefs = get_prefs(session, user_id)
    badges: dict[str, BadgeOut] = {}
    for e in session.scalars(select(LedgerEntry).where(
            LedgerEntry.user_id == user_id, LedgerEntry.points_delta > 0, LedgerEntry.rule_code != CHALLENGE_BONUS,
            _not_reversed(user_id)).order_by(LedgerEntry.created_at)).all():
        if e.rule_code not in badges:
            badges[e.rule_code] = BadgeOut(code=e.rule_code, title=t(e.rule_code, lang)[0],
                                           family=RULES[e.rule_code].family, earned_at=aware(e.created_at))
    achieved = [f for f in rules.FAMILIES if any(b.family == f for b in badges.values())]
    missing = [f for f in rules.FAMILIES if f not in achieved]
    level, nxt, needed = rules.level_for(len(achieved))
    hint = None
    if prefs.show_level and nxt:
        names = ("، " if lang == "ar" else ", ").join(t(f, lang)[0] for f in missing)
        hint = (f"Encore {needed} type(s) d'habitude pour devenir « {t(nxt, lang)[0]} » : {names}." if lang != "ar"
                else f"تبقّى {needed} نوع/أنواع من العادات لتصبح « {t(nxt, lang)[0]} »: {names}.")
    return RewardSummary(
        points=points_balance(session, user_id),
        level=level if prefs.show_level else None,
        level_title=t(level, lang)[0] if prefs.show_level else None,
        next_level=nxt if prefs.show_level else None,
        families_achieved=achieved, families_missing=missing, next_level_hint=hint,
        badges=list(badges.values()), challenges=challenges_out(session, user_id, lang),
        enabled=prefs.enabled, rule_version=RULE_VERSION, disclaimer=rules.DISCLAIMER[lang],
    )


def challenges_out(session: Session, user_id: str, lang: str) -> list[ChallengeOut]:
    enrolled = {e.code: e for e in session.scalars(
        select(ChallengeEnrollment).where(ChallengeEnrollment.user_id == user_id)).all()}
    out = []
    for c in CHALLENGES.values():
        enr = enrolled.get(c.code)
        title, desc = t(c.code, lang)
        progress = c.target if enr and enr.status == "completed" else (
            challenge_progress(session, enr) if enr and enr.status == "active" else 0)
        out.append(ChallengeOut(code=c.code, title=title, description=desc, target=c.target, bonus_points=c.bonus,
                                status=enr.status if enr else "available", progress=progress))
    return out


def ledger_item(e: LedgerEntry, lang: str) -> LedgerItem:
    title, how = t(e.rule_code, lang)
    if e.reverses_entry_id:
        how = ("Points retirés : la transaction a été annulée ou remboursée." if lang != "ar"
               else "تم سحب النقاط: أُلغيت المعاملة أو استُرجع مبلغها.")
    elif e.rule_code == CHALLENGE_BONUS:
        name = t(e.details.get("challenge", "learn_3"), lang)[0]
        how = f"Défi « {name} » réussi." if lang != "ar" else f"تم إكمال تحدي « {name} »."
    return LedgerItem(id=e.id, points_delta=e.points_delta, rule_code=e.rule_code, title=title, explanation=how,
                      source_txn_id=e.source_txn_id, source_event_id=e.source_event_id,
                      reverses_entry_id=e.reverses_entry_id, rule_version=e.rule_version, simulated=e.simulated,
                      created_at=aware(e.created_at))


def rules_out(lang: str) -> RulesOut:
    limits = {"once": {"fr": "une fois", "ar": "مرة واحدة"}, "weekly": {"fr": "une fois par semaine", "ar": "مرة في الأسبوع"},
              "per_ref": {"fr": "une fois par élément", "ar": "مرة لكل عنصر"}}
    lk = "ar" if lang == "ar" else "fr"
    return RulesOut(
        rule_version=RULE_VERSION,
        rules=[RuleOut(code=r.code, title=t(r.code, lang)[0], how_to_earn=t(r.code, lang)[1], points=r.points,
                       family=r.family, limit=limits[r.cap][lk]) for r in RULES.values()],
        levels=[{"code": c, "title": t(c, lang)[0], "habit_families_needed": n} for c, n in rules.LEVELS],
        not_rewarded=(["Dépenser plus ou faire plus de transactions", "Le montant d'un paiement",
                       "Accepter de partager des données (le consentement reste libre)"] if lk == "fr" else
                      ["إنفاق المزيد أو إجراء معاملات أكثر", "قيمة الدفع",
                       "الموافقة على مشاركة البيانات (تبقى الموافقة حرة)"]),
        disclaimer=rules.DISCLAIMER[lk],
    )
