"""Lessons and knowledge checks. Reading a lesson records nothing; only answered checks create evidence."""
from __future__ import annotations

import math

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .content import Item, Lesson, get_item, get_lesson, load_content
from .errors import api_error, not_found
from .evidence import record_evidence
from .idempotency import claim, request_hash
from .models import Attempt, AttemptResponse

ITEM_RUBRIC_VERSION = "items-v1"
KNOWLEDGE_PASS_PCT = 70


def score_item(item: Item, answer) -> bool:
    """single_choice: exact option id. numeric: |answer - expected| <= tolerance."""
    if item.type == "single_choice":
        return isinstance(answer, str) and answer == item.answer
    if isinstance(answer, bool):
        return False
    try:
        value = float(str(answer).replace(",", "."))
    except ValueError:
        return False
    if not math.isfinite(value):
        return False
    return abs(value - float(item.answer)) <= item.tolerance


def public_item(item: Item) -> dict:
    """An item as shown before answering: no answer, no explanation."""
    return {"id": item.id, "dimension": item.dimension, "type": item.type, "prompt": item.prompt.model_dump(),
            "options": [{"id": o.id, "text": o.text.model_dump()} for o in item.options]}


def _lesson(lesson_id: str) -> Lesson:
    try:
        return get_lesson(lesson_id)
    except KeyError:
        raise not_found("lesson") from None


def list_lessons() -> list[dict]:
    return [{"id": l.id, "version": l.version, "domain": l.domain, "dimensions": l.dimensions,
             "title": l.title.model_dump(), "summary": l.summary.model_dump(),
             "rule": l.rule.model_dump(), "try_scenario_id": l.try_scenario_id}
            for l in load_content().lessons.values()]


def lesson_view(lesson_id: str) -> dict:
    lesson = _lesson(lesson_id)
    return {"id": lesson.id, "version": lesson.version, "domain": lesson.domain, "dimensions": lesson.dimensions,
            "title": lesson.title.model_dump(), "summary": lesson.summary.model_dump(),
            "rule": lesson.rule.model_dump(), "story": lesson.story.model_dump(),
            "body": [t.model_dump() for t in lesson.body], "try_scenario_id": lesson.try_scenario_id,
            "check_items": [public_item(get_item(i)) for i in lesson.check_item_ids]}


def grade(session: Session, attempt: Attempt, item_ids: list[str], answers: dict) -> dict:
    """Score answers for exactly ``item_ids``, store responses, record knowledge evidence per dimension."""
    unknown = [k for k in answers if k not in item_ids]
    if unknown:
        raise api_error(422, "unknown_item", "Answer given for an item that is not part of this attempt")
    missing = [i for i in item_ids if i not in answers]
    if missing:
        raise api_error(422, "missing_answer", f"{len(missing)} item(s) not answered")
    by_dimension: dict[str, dict] = {}
    items_out = []
    for item_id in item_ids:
        item = get_item(item_id)
        correct = score_item(item, answers[item_id])
        session.add(AttemptResponse(attempt_id=attempt.id, user_id=attempt.user_id, item_id=item.id,
                                    concept_id=item.concept_id, answer={"value": answers[item_id]},
                                    correct=correct, score=1.0 if correct else 0.0,
                                    rubric_version=ITEM_RUBRIC_VERSION))
        dim = by_dimension.setdefault(item.dimension, {"correct": 0, "total": 0, "pct": 0})
        dim["total"] += 1
        dim["correct"] += int(correct)
        items_out.append({"id": item.id, "correct": correct, "expected": item.answer,
                          "explanation": item.explanation.model_dump()})
    for dim in by_dimension.values():
        dim["pct"] = round(100 * dim["correct"] / dim["total"])
    correct_total = sum(d["correct"] for d in by_dimension.values())
    return {"attempt_id": attempt.id, "correct": correct_total, "total": len(item_ids),
            "by_dimension": by_dimension, "items": items_out, "rubric_version": ITEM_RUBRIC_VERSION}


def finish(session: Session, attempt: Attempt, result: dict, key: str | None, payload_hash: str) -> dict:
    replay = claim(session, attempt, key, payload_hash)  # a concurrent submit already won: its result
    if replay is not None:
        return replay
    attempt.result = result
    for dimension, dim in result["by_dimension"].items():
        record_evidence(session, user_id=attempt.user_id, attempt_id=attempt.id, content_id=attempt.content_id,
                        dimension=dimension, layer="knowledge", passed=dim["pct"] >= KNOWLEDGE_PASS_PCT,
                        score=dim["pct"] / 100, independent=True, hints_used=0, commit=False)
    session.commit()  # attempt, responses and evidence together
    return result


def _previous_check(session: Session, user_id: str, key: str) -> Attempt | None:
    return session.scalar(select(Attempt).where(Attempt.user_id == user_id, Attempt.kind == "lesson_check",
                                                Attempt.idempotency_key == key))


def _replay_check(previous: Attempt | None, payload_hash: str) -> dict:
    if previous is not None and previous.request_hash == payload_hash and previous.status == "submitted":
        return previous.result
    raise api_error(409, "idempotency_conflict", "This Idempotency-Key was used with a different body")


def submit_lesson_check(session: Session, user_id: str, lesson_id: str, answers: dict, key: str | None) -> dict:
    lesson = _lesson(lesson_id)
    payload_hash = request_hash({"lesson_id": lesson_id, "answers": answers})
    if key and (previous := _previous_check(session, user_id, key)) is not None:
        return _replay_check(previous, payload_hash)
    # The key is set at creation: a concurrent request with the same key hits the unique constraint.
    attempt = Attempt(user_id=user_id, kind="lesson_check", content_id=lesson.id, content_version=lesson.version,
                      idempotency_key=key or None, request_hash=payload_hash)
    session.add(attempt)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        return _replay_check(_previous_check(session, user_id, key), payload_hash)
    result = grade(session, attempt, lesson.check_item_ids, answers)
    result["lesson_id"] = lesson.id
    return finish(session, attempt, result, key, payload_hash)
