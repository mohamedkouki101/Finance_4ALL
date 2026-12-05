"""The learner's own submitted results, item by item, for the mentor and the "explain my mistakes" flow.

Only submitted attempts are exposed (an open attempt's answers would leak the solution). Texts are given in
the learner's language; amounts stay as stored (the mentor tools humanize them).
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .content import get_item, get_scenario, load_content
from .errors import api_error, not_found
from .models import Attempt, AttemptResponse, SimulationSession

KINDS = ("lesson_check", "assessment", "simulation")


def _option_text(item, value, lang: str):
    for o in item.options:
        if o.id == value:
            return o.text.get(lang)
    return value


def _items(session: Session, attempt: Attempt, lang: str) -> list[dict]:
    rows = session.scalars(select(AttemptResponse).where(AttemptResponse.attempt_id == attempt.id))
    out = []
    for r in rows:
        item = get_item(r.item_id)
        value = (r.answer or {}).get("value")
        out.append({"item_id": item.id, "concept_id": item.concept_id, "dimension": item.dimension,
                    "prompt": item.prompt.get(lang), "your_answer": _option_text(item, value, lang),
                    "correct": bool(r.correct), "expected": _option_text(item, item.answer, lang),
                    "explanation": item.explanation.get(lang)})
    return out


def attempt_result(session: Session, attempt: Attempt, lang: str) -> dict:
    base = {"attempt_id": attempt.id, "kind": attempt.kind, "content_id": attempt.content_id,
            "submitted_at": attempt.submitted_at.isoformat() + "Z" if attempt.submitted_at else None}
    if attempt.kind == "simulation":
        sim = session.scalar(select(SimulationSession).where(SimulationSession.attempt_id == attempt.id))
        scenario = get_scenario(sim.scenario_id)
        result = attempt.result or {}
        return {**base, "scenario_id": scenario.id, "scenario_title": scenario.title.get(lang),
                "engine": scenario.engine, "decisions": sim.decisions, "outputs": sim.outputs,
                "passed": result.get("passed"), "reason_feedback": result.get("reason_feedback", []),
                "assisted": attempt.assisted, "explanation": sim.explanation,
                "data_label": "personal" if scenario.personal else "fictional"}
    result = attempt.result or {}
    return {**base, "correct": result.get("correct"), "total": result.get("total"),
            "items": _items(session, attempt, lang)}


def attempt_feedback(session: Session, user_id: str, attempt_id: str, lang: str) -> dict:
    attempt = session.get(Attempt, attempt_id)
    if attempt is None or attempt.user_id != user_id:
        raise not_found("attempt")
    if attempt.status != "submitted":
        raise api_error(409, "not_submitted", "Results are shown once the attempt is submitted")
    return attempt_result(session, attempt, lang)


def recent_results(session: Session, user_id: str, kind: str, limit: int, lang: str) -> list[dict]:
    query = select(Attempt).where(Attempt.user_id == user_id, Attempt.status == "submitted")
    if kind != "any":
        query = query.where(Attempt.kind == kind)
    scenarios = load_content().scenarios
    attempts = session.scalars(query.order_by(Attempt.submitted_at.desc()))
    # history may point at content removed since (aut_003 keeps old rows): skip it rather than fail
    known = (a for a in attempts if a.kind != "simulation" or a.content_id in scenarios)
    return [attempt_result(session, a, lang) for _, a in zip(range(max(1, min(limit, 5))), known)]
