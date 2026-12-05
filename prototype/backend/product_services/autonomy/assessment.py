"""Baseline (form A) and reassessment (form B): parallel forms, same concepts, different items."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .content import get_form, get_item
from .errors import not_found
from .idempotency import ensure_key_unused, replay_or_conflict, request_hash
from .learning import finish, grade, public_item
from .models import Attempt

FORM_VERSION = 1


def next_form(session: Session, user_id: str) -> dict:
    took_baseline = session.scalar(select(Attempt.id).where(
        Attempt.user_id == user_id, Attempt.kind == "assessment", Attempt.status == "submitted",
        Attempt.assessment_form == "baseline_a"))
    if took_baseline:
        return {"form": "baseline_b", "kind": "reassessment"}
    return {"form": "baseline_a", "kind": "baseline"}


def start_assessment(session: Session, user_id: str, form: str) -> dict:
    spec = get_form(form)
    attempt = Attempt(user_id=user_id, kind="assessment", content_id=spec.id, content_version=FORM_VERSION,
                      assessment_form=spec.id)
    session.add(attempt)
    session.commit()
    return {"attempt_id": attempt.id, "form": spec.id, "items": [public_item(get_item(i)) for i in spec.item_ids]}


def _attempt(session: Session, user_id: str, attempt_id: str) -> Attempt:
    attempt = session.get(Attempt, attempt_id)
    if attempt is None or attempt.user_id != user_id or attempt.kind != "assessment":
        raise not_found("assessment")
    return attempt


def submit_assessment(session: Session, user_id: str, attempt_id: str, answers: dict, key: str | None) -> dict:
    attempt = _attempt(session, user_id, attempt_id)
    payload_hash = request_hash({"answers": answers})
    replay = replay_or_conflict(attempt, key, payload_hash)
    if replay is not None:
        return replay
    ensure_key_unused(session, attempt, key)
    result = grade(session, attempt, get_form(attempt.assessment_form).item_ids, answers)
    result["form"] = attempt.assessment_form
    return finish(session, attempt, result, key, payload_hash)
