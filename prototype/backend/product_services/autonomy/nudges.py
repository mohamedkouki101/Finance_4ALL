"""Proactive but controlled suggestions (nudges-v1). Deterministic, at most 3, dismissible, can be turned off.

Rules, in priority order:
1. explain_mistakes:{attempt_id}   a submitted attempt in the last 24 h with a wrong item or a failed simulation
2. milestone:{goal_id}:{pct}       a goal milestone reached (entry dated) in the last 7 days; highest one per goal
3. ready_challenge:{dimension}     stage ``apply`` and an independent challenge of that dimension not passed yet
4. debrief_ready:{date}            spending consent, and yesterday's debrief has at least one observation
                                   (``no_activity`` alone does not count)

A dismissed key never comes back. Nudges only point somewhere (mentor or a tab); they never act.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .consent import get_or_create_profile, has_consent
from .content import Text, load_content
from .errors import api_error
from .models import DIMENSIONS, Attempt, CapabilityEvidence, NudgeDismissal, SavingsGoal, SimulationSession, utcnow
from .progression import current_stages

RULE_VERSION = "nudges-v1"
MAX_NUDGES = 3
RECENT_ATTEMPTS = timedelta(hours=24)
RECENT_MILESTONE = timedelta(days=7)
KEY_PATTERN = re.compile(r"^(explain_mistakes|milestone|ready_challenge|debrief_ready):[A-Za-z0-9:_-]{1,100}$")

TEXTS: dict[str, Text] = {
    "explain_mistakes": Text(fr="Votre dernier exercice a des points à revoir. Le mentor peut vous les expliquer.",
                             ar="في تمرينك الأخير نقاط تستحق المراجعة. يمكن للمرشد أن يشرحها لك."),
    "milestone": Text(fr="Bravo : votre objectif « {label} » a atteint {pct} %.",
                      ar="أحسنت: هدفك « {label} » بلغ {pct} %."),
    "ready_challenge": Text(fr="Vous êtes prêt·e pour un défi sans aide dans cette compétence, si vous le souhaitez.",
                            ar="أنت جاهز لتحدٍّ بدون مساعدة في هذه المهارة، إن أردت."),
    "debrief_ready": Text(fr="Le résumé de votre journée d'hier est prêt.",
                          ar="ملخص يومك أمس جاهز."),
}


def _text(kind: str, **values) -> dict:
    t = TEXTS[kind]
    return {"fr": t.fr.format(**values), "ar": t.ar.format(**values)}


def _nudge(key: str, kind: str, action: dict, **values) -> dict:
    return {"key": key, "kind": kind, "text": _text(kind, **values), "action": action, "rule_version": RULE_VERSION}


def _has_mistake(attempt: Attempt) -> bool:
    result = attempt.result or {}
    if attempt.kind == "simulation":
        return result.get("passed") is False
    return result.get("correct") is not None and result.get("correct") < result.get("total", 0)


def _explain_mistakes(session: Session, user_id: str, now: datetime) -> list[dict]:
    attempts = session.scalars(select(Attempt).where(
        Attempt.user_id == user_id, Attempt.status == "submitted", Attempt.submitted_at >= now - RECENT_ATTEMPTS,
    ).order_by(Attempt.submitted_at.desc()))
    out = []
    for a in attempts:
        if not _has_mistake(a):
            continue
        action = {"type": "mentor", "attempt_id": a.id, "mode": "explain"}
        if a.kind == "simulation":
            sim_id = session.scalar(select(SimulationSession.id).where(SimulationSession.attempt_id == a.id))
            action = {"type": "mentor", "attempt_id": a.id, "simulation_id": sim_id, "mode": "explain"}
        out.append(_nudge(f"explain_mistakes:{a.id}", "explain_mistakes", action))
    return out


def _milestones(session: Session, user_id: str, now: datetime) -> list[dict]:
    from .goals import goal_view

    since = (now - RECENT_MILESTONE).date()
    out = []
    goals = session.scalars(select(SavingsGoal).where(SavingsGoal.user_id == user_id, SavingsGoal.status != "archived")
                            .order_by(SavingsGoal.created_at))
    for goal in goals:
        recent = [m["pct"] for m in goal_view(session, goal)["milestones"]
                  if m["reached_on"] and m["reached_on"] >= since.isoformat()]
        if recent:
            pct = max(recent)
            out.append(_nudge(f"milestone:{goal.id}:{pct}", "milestone",
                              {"type": "open", "tab": "goals", "goal_id": goal.id}, label=goal.label, pct=pct))
    return out


def _ready_challenges(session: Session, user_id: str) -> list[dict]:
    stages = current_stages(session, user_id)
    mastered = set(session.scalars(select(CapabilityEvidence.content_id).where(
        CapabilityEvidence.user_id == user_id, CapabilityEvidence.layer == "transfer", CapabilityEvidence.passed)))
    scenarios = list(load_content().scenarios.values())
    out = []
    for dim in DIMENSIONS:
        if stages[dim] != "apply":
            continue
        target = next((s.id for s in scenarios if dim in s.dimensions and s.is_transfer and s.id not in mastered), None)
        if target:
            out.append(_nudge(f"ready_challenge:{dim}", "ready_challenge",
                              {"type": "open", "tab": "lab", "scenario_id": target, "dimension": dim}))
    return out


def _debrief_ready(session: Session, user_id: str) -> list[dict]:
    from .spending import service as spending

    if not has_consent(session, user_id, spending.SPENDING_SCOPE):
        return []
    day = spending.today() - timedelta(days=1)
    debrief = spending.debrief_for(session, user_id, day)
    if not any(f["code"] != "no_activity" for f in debrief["facts"]):
        return []
    return [_nudge(f"debrief_ready:{day.isoformat()}", "debrief_ready",
                   {"type": "open", "tab": "money", "date": day.isoformat()})]


def _dismissed(session: Session, user_id: str) -> set[str]:
    return set(session.scalars(select(NudgeDismissal.nudge_key).where(NudgeDismissal.user_id == user_id)))


def list_nudges(session: Session, user_id: str, now: datetime | None = None) -> list[dict]:
    now = now or utcnow()
    if not get_or_create_profile(session, user_id).nudges_enabled:
        return []
    dismissed = _dismissed(session, user_id)
    out: list[dict] = []
    for rule in (lambda: _explain_mistakes(session, user_id, now), lambda: _milestones(session, user_id, now),
                 lambda: _ready_challenges(session, user_id), lambda: _debrief_ready(session, user_id)):
        out += [n for n in rule() if n["key"] not in dismissed]
        if len(out) >= MAX_NUDGES:
            break
    return out[:MAX_NUDGES]


def dismiss(session: Session, user_id: str, key: str) -> dict:
    if not KEY_PATTERN.match(key):
        raise api_error(422, "unknown_nudge", "Unknown suggestion")
    if key not in _dismissed(session, user_id):
        session.add(NudgeDismissal(user_id=user_id, nudge_key=key))
        try:
            session.commit()
        except IntegrityError:  # a concurrent dismiss already stored it
            session.rollback()
    return {"key": key, "dismissed": True}


def set_enabled(session: Session, user_id: str, enabled: bool) -> None:
    profile = get_or_create_profile(session, user_id)
    profile.nudges_enabled = enabled
    session.commit()
