"""Predict, then run. A prediction is always about an outcome fully determined when it is asked, so it is
checked at once against the engine. Each answer records one ``prediction`` evidence row on the content's
dimensions and on ``knowledge`` (passed if correct). Skipping records nothing. Lab previews never record.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from .errors import api_error
from .evidence import record_evidence
from .models import Prediction
from .simulation import ENGINE_PASSED

YES_NO = ("yes", "no")


def _yn(value: bool) -> str:
    return "yes" if value else "no"


def scenario_expected(scenario, outputs: dict) -> str | int:
    kind = scenario.prediction.kind
    if kind == "engine_passed":
        return _yn(ENGINE_PASSED[scenario.engine](outputs))
    return outputs["first_shortfall_month"] or 0  # first_shortfall_month: 0 means "never"


def parse_scenario_answer(scenario, raw) -> str | int:
    if scenario.prediction.kind == "engine_passed":
        if raw not in YES_NO:
            raise api_error(422, "invalid_prediction", "Answer yes or no")
        return raw
    if isinstance(raw, bool) or not isinstance(raw, int) or not 0 <= raw <= 12:
        raise api_error(422, "invalid_prediction", "Answer a month number, or 0 for never")
    return raw


def checkpoint_expected(kind: str, state: dict) -> str:
    if kind == "essentials_covered":
        return _yn(state["essentials_covered"])
    return _yn(state["reserve_drawn"] > 0)


def record(session: Session, *, user_id: str, attempt_id: str, content_id: str, dimensions: list[str],
           run_id: str | None, month: int | None, kind: str, decision: dict, answer, expected,
           independent: bool, hints_used: int) -> Prediction:
    correct = answer == expected
    row = Prediction(user_id=user_id, attempt_id=attempt_id, run_id=run_id, month=month, content_id=content_id,
                     kind=kind, decision=decision, answer={"value": answer}, expected={"value": expected},
                     correct=correct)
    session.add(row)
    for dimension in dict.fromkeys([*dimensions, "knowledge"]):
        record_evidence(session, user_id=user_id, attempt_id=attempt_id, content_id=content_id, dimension=dimension,
                        layer="prediction", passed=correct, score=1.0 if correct else 0.0, independent=independent,
                        hints_used=hints_used, commit=False)
    return row
