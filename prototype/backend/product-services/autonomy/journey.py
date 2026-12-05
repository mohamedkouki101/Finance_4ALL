"""Adaptive learning path (journey-v1): LEARN -> PRACTISE -> EXPLAIN -> INDEPENDENT CHALLENGE.

Focus: at most 2 dimensions not yet mastered, lowest stage first, then lowest latest assessment %, then the
fixed dimension order. Per dimension the steps are:
- lesson:    the dimension's first lesson; done once its check is passed
- practice:  that lesson's lab exercise (or the first non-personal practice scenario of the dimension); done
             once passed
- explain:   the same scenario submitted with the learner's own explanation
- challenge: an independent challenge of the dimension; locked until stage ``apply``; done once passed
The first step that is neither done nor locked is ``current``; the others are ``available``.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .content import load_content
from .models import DIMENSIONS, STAGE_RANK, CapabilityEvidence, SeasonRun, SimulationSession
from .progression import get_progress

RULE_VERSION = "journey-v2"  # v2: + season block
MAX_FOCUS = 2


def _passed(session: Session, user_id: str, layer: str) -> set[str]:
    return set(session.scalars(select(CapabilityEvidence.content_id).where(
        CapabilityEvidence.user_id == user_id, CapabilityEvidence.layer == layer, CapabilityEvidence.passed)))


def _targets(dimension: str) -> tuple[str | None, str | None, list[str]]:
    content = load_content()
    lesson = next((l for l in content.lessons.values() if dimension in l.dimensions), None)
    practice_ok = [s for s in content.scenarios.values()
                   if dimension in s.dimensions and not s.is_transfer and not s.personal]
    practice = None
    if lesson and lesson.exercise_scenario_id in {s.id for s in practice_ok}:
        practice = lesson.exercise_scenario_id
    elif practice_ok:
        practice = practice_ok[0].id
    challenges = [s.id for s in content.scenarios.values() if dimension in s.dimensions and s.is_transfer]
    return (lesson.id if lesson else None), practice, challenges


def build_journey(session: Session, user_id: str) -> dict:
    progress = get_progress(session, user_id)
    stages, latest = progress["stages"], progress["latest"] or {}
    focus_dims = sorted((d for d in DIMENSIONS if stages[d] != "master"),
                        key=lambda d: (STAGE_RANK[stages[d]], latest.get(d, 0), DIMENSIONS.index(d)))[:MAX_FOCUS]
    knowledge = _passed(session, user_id, "knowledge")
    applied = _passed(session, user_id, "application")
    mastered = _passed(session, user_id, "transfer")
    explained = set(session.scalars(select(SimulationSession.scenario_id).where(
        SimulationSession.user_id == user_id, SimulationSession.explanation.is_not(None))))
    focus = []
    for dim in focus_dims:
        lesson, practice, challenges = _targets(dim)
        challenge = next((c for c in challenges if c not in mastered), challenges[0] if challenges else None)
        raw = [("lesson", lesson, lesson in knowledge, False),
               ("practice", practice, practice in applied, False),
               ("explain", practice, practice in explained, False),
               ("challenge", challenge, challenge in mastered, STAGE_RANK[stages[dim]] < STAGE_RANK["apply"])]
        steps, current_set = [], False
        for kind, target, done, locked in raw:
            if target is None:
                continue
            if done:
                status = "done"
            elif locked:
                status = "locked"
            elif not current_set:
                status, current_set = "current", True
            else:
                status = "available"
            steps.append({"kind": kind, "target_id": target, "status": status})
        focus.append({"dimension": dim, "stage": stages[dim], "steps": steps})
    return {"focus": focus, "season": _season_step(session, user_id, stages), "rule_version": RULE_VERSION}


def _season_step(session: Session, user_id: str, stages: dict[str, str]) -> dict | None:
    """The next season to play: the first guided season without a completed run; once all are completed and
    planning has reached APPLY, the independent season; otherwise the latest completed one."""
    seasons = list(load_content().seasons.values())
    runs = list(session.scalars(select(SeasonRun).where(SeasonRun.user_id == user_id)
                                .order_by(SeasonRun.created_at, SeasonRun.id)))

    def step(season_id: str) -> dict:
        mine = [r for r in runs if r.season_id == season_id]
        open_run = next((r for r in reversed(mine) if r.status == "in_progress"), None)
        if open_run:
            return {"season_id": season_id, "status": "in_progress", "run_id": open_run.id}
        if mine:
            return {"season_id": season_id, "status": "completed", "run_id": mine[-1].id}
        return {"season_id": season_id, "status": "not_started", "run_id": None}

    done = {r.season_id for r in runs if r.status == "completed"}
    guided = [s for s in seasons if not s.independent]
    nxt = next((s for s in guided if s.id not in done), None)
    if nxt is not None:
        return step(nxt.id)
    independent = next((s for s in seasons if s.independent and s.id not in done), None)
    if independent is not None and STAGE_RANK[stages["planning"]] >= STAGE_RANK["apply"]:
        return step(independent.id)
    return step(guided[-1].id) if guided else None
