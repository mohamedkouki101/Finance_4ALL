"""Append-only capability evidence. Every record re-evaluates the dimension's stage.

Layers: knowledge | application | transfer | prediction (a checked "predict, then run" answer).
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from .models import CapabilityEvidence

EVIDENCE_RULE_VERSION = "evidence-v1"


def record_evidence(
    session: Session,
    *,
    user_id: str,
    attempt_id: str,
    content_id: str,
    dimension: str,
    layer: str,
    passed: bool,
    score: float,
    independent: bool,
    hints_used: int,
    commit: bool = True,
) -> CapabilityEvidence:
    """``commit=False`` lets a submit write the attempt and all its evidence in one transaction."""
    from .progression import update_stage

    row = CapabilityEvidence(user_id=user_id, attempt_id=attempt_id, content_id=content_id, dimension=dimension,
                             layer=layer, passed=passed, score=score, independent=independent,
                             hints_used=hints_used, rule_version=EVIDENCE_RULE_VERSION)
    session.add(row)
    session.flush()
    update_stage(session, user_id, dimension)
    if commit:
        session.commit()
    return row
