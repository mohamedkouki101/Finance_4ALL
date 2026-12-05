"""Simulation sessions: start, hints, submit, rubric. Outcomes come only from the engines."""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..content import Scenario, get_scenario
from ..context import ContextUnavailable, fictional, get_goal_context, user_entered
from ..errors import api_error, not_found
from ..evidence import record_evidence
from ..idempotency import claim, ensure_key_unused, replay_or_conflict, request_hash
from ..models import Attempt, SimulationSession
from ..money import to_millimes
from .. import mistakes, predictions
from . import ENGINE_PASSED, ENGINE_VERSION, ENGINES

RUBRIC_VERSION = "reasons-v1"
MAX_HINTS = 2


def _scenario(scenario_id: str) -> Scenario:
    try:
        return get_scenario(scenario_id)
    except KeyError:
        raise not_found("scenario") from None


def get_simulation(session: Session, user_id: str, simulation_id: str) -> tuple[SimulationSession, Attempt]:
    sim = session.get(SimulationSession, simulation_id)
    if sim is None or sim.user_id != user_id:
        raise not_found("simulation")
    return sim, session.get(Attempt, sim.attempt_id)


def _fictional_inputs(scenario: Scenario) -> dict:
    return {name: fictional(value).as_dict() for name, value in scenario.params.items()}


def start_simulation(session: Session, user_id: str, scenario_id: str, inputs: dict[str, str] | None = None,
                     goal_id: str | None = None) -> tuple[SimulationSession, Attempt, dict]:
    scenario = _scenario(scenario_id)
    meta = {"inputs_required": [], "context_status": None}
    if scenario.personal:
        if inputs:
            missing = [n for n in scenario.personal_inputs if n not in inputs]
            if missing:
                raise api_error(422, "inputs_required", f"Missing inputs: {', '.join(missing)}")
            try:
                values = {n: user_entered(to_millimes(inputs[n])).as_dict() for n in scenario.personal_inputs}
            except ValueError:
                raise api_error(422, "invalid_amount", "Amounts must be decimal DT with at most 3 decimals") from None
            if any(v["value"] < 0 for v in values.values()):
                raise api_error(422, "invalid_amount", "Amounts must not be negative")
        else:
            try:
                values = {n: v.as_dict() for n, v in get_goal_context(session, user_id, goal_id).items()}
                meta["context_status"] = "ok"
                meta["inputs_required"] = [n for n, v in values.items() if v["value"] is None]
            except ContextUnavailable as exc:
                values = {}
                meta["context_status"] = exc.reason
                meta["inputs_required"] = list(scenario.personal_inputs)
    else:
        values = _fictional_inputs(scenario)
    attempt = Attempt(user_id=user_id, kind="simulation", content_id=scenario.id, content_version=scenario.version)
    session.add(attempt)
    session.flush()
    sim = SimulationSession(attempt_id=attempt.id, user_id=user_id, scenario_id=scenario.id,
                            is_transfer=scenario.is_transfer, inputs=values, engine=scenario.engine,
                            engine_version=ENGINE_VERSION)
    session.add(sim)
    session.commit()
    return sim, attempt, meta


def request_hint(session: Session, user_id: str, simulation_id: str) -> tuple[dict, int]:
    sim, attempt = get_simulation(session, user_id, simulation_id)
    scenario = _scenario(sim.scenario_id)
    if sim.is_transfer:
        raise api_error(403, "independent_challenge", "This challenge is solved without help")
    if attempt.status == "submitted":
        raise api_error(409, "already_submitted", "This attempt was already submitted")
    hints = scenario.hints[:MAX_HINTS]
    if attempt.hints_used >= len(hints):
        raise api_error(409, "no_more_hints", "No more hints for this scenario")
    hint = hints[attempt.hints_used]
    attempt.hints_used += 1
    attempt.assisted = True
    session.commit()
    return hint.model_dump(), attempt.hints_used


def mark_assisted(session: Session, user_id: str, simulation_id: str) -> None:
    """Called when the mentor is used on an open simulation. Transfer sessions refuse the mentor."""
    sim, attempt = get_simulation(session, user_id, simulation_id)
    if sim.is_transfer and attempt.status != "submitted":
        raise api_error(403, "independent_challenge", "The mentor is off during an independent challenge")
    if attempt.status != "submitted":
        attempt.assisted = True
        session.commit()


def _parse_decisions(scenario: Scenario, decisions: dict) -> dict:
    parsed: dict = {}
    for name, field in scenario.decision_schema.items():
        if name not in decisions:
            raise api_error(422, "missing_decision", f"Missing decision: {name}")
        raw = decisions[name]
        try:
            if field.type == "amount":
                if isinstance(raw, bool):
                    raise ValueError
                parsed[name] = to_millimes(Decimal(str(raw)))
                if parsed[name] < 0:
                    raise ValueError
            elif field.type == "choice":
                if raw not in {o.id for o in field.options}:
                    raise ValueError
                parsed[name] = raw
            else:
                valid = {o.id for o in field.options}
                if not isinstance(raw, list) or not set(raw) <= valid:
                    raise ValueError
                parsed[name] = list(dict.fromkeys(raw))
        except (ValueError, ArithmeticError):
            raise api_error(422, "invalid_decision", f"Invalid value for {name}") from None
    return parsed


def score_reasons(scenario: Scenario, reason_ids: list[str]) -> int:
    weights = {r.id: r.weight for r in scenario.reasons}
    unknown = [r for r in reason_ids if r not in weights]
    if unknown:
        raise api_error(422, "unknown_reason", "Unknown reason id")
    return sum(weights[r] for r in dict.fromkeys(reason_ids))


def engine_params(scenario: Scenario, sim: SimulationSession) -> dict:
    if scenario.personal:
        return {n: (sim.inputs.get(n) or {}).get("value") for n in scenario.personal_inputs}
    return dict(scenario.params)


def submit_simulation(session: Session, user_id: str, simulation_id: str, decisions: dict, reason_ids: list[str],
                      idempotency_key: str | None, event_ids: list[str] | None = None,
                      explanation: str | None = None, prediction_answer: str | int | None = None) -> dict:
    from ..lab import params_with_events

    sim, attempt = get_simulation(session, user_id, simulation_id)
    event_ids = list(dict.fromkeys(event_ids or []))
    explanation = (explanation or "").strip() or None
    payload = {"decisions": decisions, "reason_ids": reason_ids}
    if event_ids or explanation:
        payload |= {"event_ids": event_ids, "explanation": explanation}
    if prediction_answer is not None:
        payload["prediction_answer"] = prediction_answer
    payload_hash = request_hash(payload)
    replay = replay_or_conflict(attempt, idempotency_key, payload_hash)
    if replay is not None:
        return replay
    ensure_key_unused(session, attempt, idempotency_key)
    scenario = _scenario(sim.scenario_id)
    params = engine_params(scenario, sim)
    if scenario.personal and any(v is None for v in params.values()):
        raise api_error(422, "inputs_required", "Enter the missing amounts to run this scenario")
    params = params_with_events(scenario, params, event_ids)
    parsed = _parse_decisions(scenario, decisions)
    reasons_score = score_reasons(scenario, reason_ids)
    answer = None
    if prediction_answer is not None and scenario.prediction is not None:
        answer = predictions.parse_scenario_answer(scenario, prediction_answer)
    try:
        outputs = ENGINES[scenario.engine](params, parsed)
    except ValueError as exc:
        raise api_error(422, "invalid_decision", str(exc)) from None
    engine_ok = ENGINE_PASSED[scenario.engine](outputs)
    passed = engine_ok and reasons_score >= scenario.pass_threshold
    weights = {r.id: r.weight for r in scenario.reasons}
    result = {
        "simulation_id": sim.id, "attempt_id": attempt.id, "scenario_id": scenario.id,
        "outputs": outputs, "engine": scenario.engine, "engine_version": ENGINE_VERSION,
        "engine_ok": engine_ok, "reasons_score": reasons_score, "pass_threshold": scenario.pass_threshold,
        "passed": passed, "rubric_version": RUBRIC_VERSION, "is_transfer": scenario.is_transfer,
        "hints_used": attempt.hints_used, "assisted": attempt.assisted,
        "reason_feedback": [{"id": r, "helpful": weights[r] > 0} for r in dict.fromkeys(reason_ids)],
        "mistake_tags": mistakes.tags_from_reasons(scenario, reason_ids),
    }
    replay = claim(session, attempt, idempotency_key, payload_hash)  # one concurrent submit wins
    if replay is not None:
        return replay
    sim.decisions, sim.outputs, sim.explanation = parsed, outputs, explanation
    result["explanation"] = explanation
    independent = not attempt.assisted and attempt.hints_used == 0
    if answer is not None:
        expected = predictions.scenario_expected(scenario, outputs)
        predictions.record(session, user_id=user_id, attempt_id=attempt.id, content_id=scenario.id,
                           dimensions=scenario.dimensions, run_id=None, month=None, kind=scenario.prediction.kind,
                           decision=parsed, answer=answer, expected=expected, independent=independent,
                           hints_used=attempt.hints_used)
        result["prediction"] = {"answer": answer, "expected": expected, "correct": answer == expected}
    attempt.result = result
    max_score = sum(w for w in weights.values() if w > 0) or 1
    for dimension in scenario.dimensions:
        record_evidence(session, user_id=user_id, attempt_id=attempt.id, content_id=scenario.id,
                        dimension=dimension, layer="transfer" if scenario.is_transfer else "application",
                        passed=passed, score=max(0.0, reasons_score / max_score), independent=independent,
                        hints_used=attempt.hints_used, commit=False)
    session.commit()  # attempt, session and evidence together
    return result


def simulation_view(sim: SimulationSession, attempt: Attempt, meta: dict | None = None) -> dict:
    scenario = _scenario(sim.scenario_id)
    meta = meta or {}
    view = {
        "simulation_id": sim.id, "scenario_id": scenario.id, "title": scenario.title.model_dump(),
        "context": scenario.context.model_dump(), "is_transfer": scenario.is_transfer,
        "personal": scenario.personal, "data_label": "personal" if scenario.personal else "fictional",
        "params": scenario.params, "inputs": sim.inputs,
        "inputs_required": meta.get("inputs_required", []), "context_status": meta.get("context_status"),
        "decision_schema": {k: v.model_dump() for k, v in scenario.decision_schema.items()},
        "reasons": [{"id": r.id, "text": r.text.model_dump()} for r in scenario.reasons],
        "hints_available": 0 if scenario.is_transfer else min(MAX_HINTS, len(scenario.hints)),
        "hints_used": attempt.hints_used, "mentor_allowed": not scenario.is_transfer,
        "status": attempt.status, "lesson_id": scenario.lesson_id, "engine": scenario.engine,
        "events": [{"id": e.id, "month": e.month, "amount": e.amount, "text": e.text.model_dump()}
                   for e in scenario.events],
        "explanation": sim.explanation,
        "prediction": ({"kind": scenario.prediction.kind, "question": scenario.prediction.question.model_dump()}
                       if scenario.prediction else None),
    }
    if attempt.status == "submitted":
        view["result"] = attempt.result
    return view


def list_simulations(session: Session, user_id: str) -> list[SimulationSession]:
    return list(session.scalars(select(SimulationSession).where(SimulationSession.user_id == user_id)))
