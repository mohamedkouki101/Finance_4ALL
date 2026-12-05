"""Capability stages, rules ``progression-v2``. Deterministic; never decided by the LLM.

Per dimension:
- DISCOVER: any passed knowledge evidence (knowledge check / assessment >= 70 % on that dimension) or any
            correct prediction ("predict, then run") on that dimension (v2).
- APPLY:    DISCOVER + passed application evidence from >= 2 DISTINCT scenarios, each with <= 1 hint.
- MASTER:   APPLY + a passed transfer scenario solved independently (mentor disabled, no hints).
Stages never go down: a later failure is kept as evidence but does not remove a stage.
Reading or finishing a lesson never creates evidence.
"""
from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import DIMENSIONS, STAGE_RANK, Attempt, CapabilityEvidence, StageChange

RULE_VERSION = "progression-v2"
DISCOVER_LAYERS = ("knowledge", "prediction")
ASSESSMENT_DISCLAIMER = {
    "fr": "Ces résultats mesurent vos réponses dans les exercices. Ils ne prouvent pas un changement dans votre vie financière réelle.",
    "ar": "هذه النتائج تقيس إجاباتك في التمارين. لا تثبت تغييراً في حياتك المالية الحقيقية.",
}


def compute_stage(evidence: Iterable) -> tuple[str, list[str]]:
    """Pure: evidence for ONE dimension -> (stage, ids of the evidence that satisfied the rule)."""
    evidence = list(evidence)
    knowledge = [e for e in evidence if e.layer in DISCOVER_LAYERS and e.passed]
    if not knowledge:
        return "none", []
    used = [knowledge[0].id]
    apply_by_scenario: dict[str, object] = {}
    for e in evidence:
        if e.layer == "application" and e.passed and e.hints_used <= 1:
            apply_by_scenario.setdefault(e.content_id, e)
    if len(apply_by_scenario) < 2:
        return "discover", used
    used += [e.id for e in list(apply_by_scenario.values())[:2]]
    transfer = next((e for e in evidence if e.layer == "transfer" and e.passed and e.independent), None)
    if transfer is None:
        return "apply", used
    return "master", used + [transfer.id]


def _evidence(session: Session, user_id: str, dimension: str) -> list[CapabilityEvidence]:
    return list(session.scalars(
        select(CapabilityEvidence)
        .where(CapabilityEvidence.user_id == user_id, CapabilityEvidence.dimension == dimension)
        .order_by(CapabilityEvidence.created_at, CapabilityEvidence.id)
    ))


def current_stages(session: Session, user_id: str) -> dict[str, str]:
    stages = {d: "none" for d in DIMENSIONS}
    rows = session.scalars(
        select(StageChange).where(StageChange.user_id == user_id).order_by(StageChange.changed_at)
    )
    for row in rows:
        if STAGE_RANK[row.to_stage] > STAGE_RANK[stages[row.dimension]]:
            stages[row.dimension] = row.to_stage
    return stages


def update_stage(session: Session, user_id: str, dimension: str) -> StageChange | None:
    previous = current_stages(session, user_id)[dimension]
    new, evidence_ids = compute_stage(_evidence(session, user_id, dimension))
    if STAGE_RANK[new] <= STAGE_RANK[previous]:
        return None
    change = StageChange(user_id=user_id, dimension=dimension, from_stage=previous, to_stage=new,
                         rule_version=RULE_VERSION, evidence_ids=evidence_ids)
    session.add(change)
    session.flush()
    return change


def _pct_by_dimension(attempt: Attempt | None) -> dict[str, int] | None:
    if attempt is None or not attempt.result:
        return None
    return {d: v["pct"] for d, v in attempt.result.get("by_dimension", {}).items()}


def get_progress(session: Session, user_id: str) -> dict:
    assessments = list(session.scalars(
        select(Attempt).where(Attempt.user_id == user_id, Attempt.kind == "assessment",
                              Attempt.status == "submitted").order_by(Attempt.submitted_at)
    ))
    baseline = next((a for a in assessments if a.assessment_form == "baseline_a"), None)
    latest = assessments[-1] if assessments else None
    evidence = list(session.scalars(select(CapabilityEvidence).where(CapabilityEvidence.user_id == user_id)))
    counts = {d: {"assisted": 0, "independent": 0} for d in DIMENSIONS}
    for e in evidence:
        if e.passed:
            counts[e.dimension]["independent" if e.independent else "assisted"] += 1
    history = list(session.scalars(
        select(StageChange).where(StageChange.user_id == user_id).order_by(StageChange.changed_at)
    ))
    attempts = list(session.scalars(select(Attempt).where(Attempt.user_id == user_id, Attempt.status == "submitted")))
    return {
        "stages": current_stages(session, user_id),
        "history": [{"dimension": h.dimension, "from_stage": h.from_stage, "to_stage": h.to_stage,
                     "rule_version": h.rule_version, "evidence_ids": h.evidence_ids,
                     "changed_at": h.changed_at.isoformat() + "Z"} for h in history],
        "baseline": _pct_by_dimension(baseline),
        "latest": _pct_by_dimension(latest),
        "evidence_counts": counts,
        "engagement": {
            "lesson_checks": sum(1 for a in attempts if a.kind == "lesson_check"),
            "simulations": sum(1 for a in attempts if a.kind == "simulation"),
            "assessments": len(assessments),
        },
        "rule_version": RULE_VERSION,
        "assessment_disclaimer": ASSESSMENT_DISCLAIMER,
    }
