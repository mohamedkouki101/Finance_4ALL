"""Savings goals (goals-v1): objectives, self-reported amounts set aside, milestones, projection, suggestion.

Nothing here moves money. ``saved`` is the sum of what the user says they set aside (origin user_entered).
The monthly suggestion is an estimate from the user's own wallet data and needs the spending consent.
"""
from __future__ import annotations

from datetime import date
from statistics import median

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .consent import has_consent
from .errors import api_error, not_found
from .idempotency import request_hash
from .models import GoalEntry, SavingsGoal
from .money import amount_str, to_millimes
from .simulation import ENGINES

RULE_VERSION = "goals-v1"
MILESTONES = (25, 50, 75, 100)
SUGGESTION_SHARE = 0.2
SUGGESTION_STEP = 5_000  # 5 DT
MIN_MONTHS = 3


def parse_amount(raw: str, *, positive: bool = False, nonzero: bool = False) -> int:
    try:
        value = to_millimes(raw)
    except ValueError:
        raise api_error(422, "invalid_amount", "Amounts are DT decimals with at most 3 decimals") from None
    if (positive and value <= 0) or (nonzero and value == 0):
        raise api_error(422, "invalid_amount", "This amount must be above zero" if positive else "Amount is zero")
    return value


def _get(session: Session, user_id: str, goal_id: str) -> SavingsGoal:
    goal = session.get(SavingsGoal, goal_id)
    if goal is None or goal.user_id != user_id:
        raise not_found("goal")
    return goal


def _entries(session: Session, goal_id: str) -> list[GoalEntry]:
    return list(session.scalars(select(GoalEntry).where(GoalEntry.goal_id == goal_id)
                                .order_by(GoalEntry.entered_on, GoalEntry.created_at)))


def _saved(session: Session, goal_id: str) -> int:
    return sum(e.amount for e in _entries(session, goal_id))


def _sync_status(session: Session, goal: SavingsGoal) -> None:
    if goal.status != "archived":
        goal.status = "achieved" if _saved(session, goal.id) >= goal.target else "active"


def _suggestion(session: Session, user_id: str) -> dict:
    from .spending import service as spending

    out = {"monthly_amount": None, "basis": "estimate", "reason_code": "no_consent"}
    if not has_consent(session, user_id, spending.SPENDING_SCOPE):
        return out
    nets = spending.monthly_nets(session, user_id, 6)
    if len(nets) < MIN_MONTHS:
        return {**out, "reason_code": "insufficient_data"}
    mid = median(nets)
    if mid <= 0:
        return {**out, "reason_code": "no_surplus"}
    amount = int(mid * SUGGESTION_SHARE) // SUGGESTION_STEP * SUGGESTION_STEP
    if amount <= 0:
        return {**out, "reason_code": "no_surplus"}
    return {**out, "monthly_amount": amount_str(amount), "reason_code": "median_surplus"}


def _months_between(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + end.month - start.month


def goal_view(session: Session, goal: SavingsGoal, monthly_plan: int | None = None) -> dict:
    entries = _entries(session, goal.id)
    saved = sum(e.amount for e in entries)
    milestones, running = [], 0
    reached = {}
    for e in entries:
        running += e.amount
        for pct in MILESTONES:
            if pct not in reached and running * 100 >= goal.target * pct:
                reached[pct] = e.entered_on.isoformat()
    milestones = [{"pct": pct, "reached_on": reached.get(pct)} for pct in MILESTONES]
    projection = {"monthly_plan": None, "months_needed": None, "status": None, "on_time": None}
    if monthly_plan is not None:
        out = ENGINES["goal_projection"]({"target": goal.target, "saved": saved},
                                         {"monthly_contribution": monthly_plan})
        on_time = None
        if goal.target_date and out["months_needed"] is not None:
            on_time = out["months_needed"] <= _months_between(date.today(), goal.target_date)
        projection = {"monthly_plan": amount_str(monthly_plan), "months_needed": out["months_needed"],
                      "status": out["status"], "on_time": on_time}
    return {
        "id": goal.id, "label": goal.label, "target": amount_str(goal.target), "saved": amount_str(saved),
        "remaining": amount_str(max(goal.target - saved, 0)),
        "progress_pct": min(100, saved * 100 // goal.target) if goal.target else 0,
        "target_date": goal.target_date.isoformat() if goal.target_date else None, "status": goal.status,
        "milestones": milestones, "projection": projection, "suggestion": _suggestion(session, goal.user_id),
        "data_labels": {"saved": "user_entered", "suggestion": "estimate"}, "rule_version": RULE_VERSION,
    }


def off_track(session: Session, goal: SavingsGoal, today: date | None = None) -> bool | None:
    """At the pace set aside so far (saved / months since the goal was created, at least 1), will the goal miss
    its target date? None when it cannot be judged: no date, nothing entered yet, or not active."""
    today = today or date.today()
    entries = _entries(session, goal.id)
    if goal.status != "active" or goal.target_date is None or not entries:
        return None
    saved = sum(e.amount for e in entries)
    remaining = goal.target - saved
    if remaining <= 0:
        return False
    rate = saved // max(1, _months_between(goal.created_at.date(), today))
    if rate <= 0:
        return True
    months_needed = -(-remaining // rate)
    return months_needed > _months_between(today, goal.target_date)


def list_goals(session: Session, user_id: str) -> list[dict]:
    goals = session.scalars(select(SavingsGoal).where(SavingsGoal.user_id == user_id)
                            .order_by(SavingsGoal.created_at))
    return [goal_view(session, g) for g in goals]


def get_goal(session: Session, user_id: str, goal_id: str, monthly_plan: str | None = None) -> dict:
    plan = parse_amount(monthly_plan) if monthly_plan is not None else None
    if plan is not None and plan < 0:
        raise api_error(422, "invalid_amount", "The monthly plan cannot be negative")
    return goal_view(session, _get(session, user_id, goal_id), plan)


def _replay(row, payload_hash: str):
    if row.request_hash != payload_hash:
        raise api_error(409, "idempotency_conflict", "This Idempotency-Key was used with a different body")


def create_goal(session: Session, user_id: str, label: str, target: str, target_date: date | None,
                key: str | None) -> tuple[dict, bool]:
    payload_hash = request_hash({"label": label, "target": target, "target_date": str(target_date)})
    if key and (old := session.scalar(select(SavingsGoal).where(SavingsGoal.user_id == user_id,
                                                                SavingsGoal.idempotency_key == key))):
        _replay(old, payload_hash)
        return goal_view(session, old), False
    goal = SavingsGoal(user_id=user_id, label=label, target=parse_amount(target, positive=True),
                       target_date=target_date, idempotency_key=key, request_hash=payload_hash)
    session.add(goal)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        old = session.scalar(select(SavingsGoal).where(SavingsGoal.user_id == user_id,
                                                       SavingsGoal.idempotency_key == key))
        _replay(old, payload_hash)
        return goal_view(session, old), False
    return goal_view(session, goal), True


def update_goal(session: Session, user_id: str, goal_id: str, changes: dict) -> dict:
    goal = _get(session, user_id, goal_id)
    if "label" in changes:
        goal.label = changes["label"]
    if "target" in changes:
        goal.target = parse_amount(changes["target"], positive=True)
    if "target_date" in changes:
        goal.target_date = changes["target_date"]
    if "status" in changes:
        goal.status = changes["status"]
    _sync_status(session, goal)
    session.commit()
    return goal_view(session, goal)


def add_entry(session: Session, user_id: str, goal_id: str, amount: str, entered_on: date | None,
              key: str | None) -> dict:
    goal = _get(session, user_id, goal_id)
    payload_hash = request_hash({"goal_id": goal_id, "amount": amount, "entered_on": str(entered_on)})
    if key and (old := session.scalar(select(GoalEntry).where(GoalEntry.user_id == user_id,
                                                              GoalEntry.idempotency_key == key))):
        _replay(old, payload_hash)
        return goal_view(session, goal)
    value = parse_amount(amount, nonzero=True)
    if _saved(session, goal.id) + value < 0:
        raise api_error(422, "negative_total", "You cannot take back more than you set aside")
    session.add(GoalEntry(goal_id=goal.id, user_id=user_id, amount=value, entered_on=entered_on or date.today(),
                          idempotency_key=key, request_hash=payload_hash))
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        old = session.scalar(select(GoalEntry).where(GoalEntry.user_id == user_id, GoalEntry.idempotency_key == key))
        _replay(old, payload_hash)
        return goal_view(session, goal)
    _sync_status(session, goal)
    session.commit()
    return goal_view(session, goal)


def context_provider(user_id: str) -> list[dict]:
    """C4 for the simulator's personal scenario: the user's active goals, saved = self-reported entries."""
    from .db import session_scope

    with session_scope() as session:
        goals = session.scalars(select(SavingsGoal).where(SavingsGoal.user_id == user_id,
                                                          SavingsGoal.status != "archived")
                                .order_by(SavingsGoal.created_at))
        out = []
        for g in goals:
            entries = _entries(session, g.id)
            last = entries[-1].created_at if entries else g.created_at
            out.append({"goal_id": g.id, "label": g.label, "target_amount": amount_str(g.target),
                        "saved_amount": amount_str(sum(e.amount for e in entries)), "saved_amount_kind": "estimate",
                        "as_of": last.isoformat() + "Z", "source": "savings_goals", "simulated": False})
        return out
