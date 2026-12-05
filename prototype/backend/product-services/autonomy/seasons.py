"""Season runs: a fictional 12-month story played month by month in the Lab.

Every outcome comes from the ``season`` engine, recomputed from month 1 (no hidden state). Months are played in
order; a played month is final. Completing month 12 records one evidence row per dimension, each with its own
pass rule (design §4.2). Hints and the mentor mark the open month as assisted; an independent season refuses
both. Nothing here moves money: seasons are fictional.
"""
from __future__ import annotations

import math

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .content import Season, SeasonMonth, get_mistake, get_season, load_content, season_params
from .errors import api_error, not_found
from .evidence import record_evidence
from .idempotency import request_hash
from .models import Attempt, Prediction, SeasonRun, utcnow
from .money import amount_str, to_millimes
from . import predictions as prediction_svc
from .simulation import ENGINE_VERSION
from .simulation.engines import season as engine

MONTHS = 12
HINTS_PER_EVIDENCE = 4      # up to 4 hints in a season still count as "<= 1 hint" for APPLY
MIN_UNASSISTED = 9
MIN_PREDICTIONS = 2
MAX_PATTERNS = 2


# --- Reading -------------------------------------------------------------------------------------

def _season(season_id: str) -> Season:
    try:
        return get_season(season_id)
    except KeyError:
        raise not_found("season") from None


def list_seasons() -> list[dict]:
    return [{"id": s.id, "version": s.version, "title": s.title.model_dump(), "persona": s.persona.model_dump(),
             "place": s.place.model_dump(), "months": MONTHS, "independent": s.independent,
             "data_label": "fictional"} for s in load_content().seasons.values()]


def get_run(session: Session, user_id: str, run_id: str) -> SeasonRun:
    run = session.get(SeasonRun, run_id)
    if run is None or run.user_id != user_id:
        raise not_found("season_run")
    return run


def _option(month: SeasonMonth, option_id: str):
    return next((o for o in month.event.options if o.id == option_id), None)


def _scheduled_due(season: Season, decisions: list[dict], month: int) -> int:
    total = 0
    for m, d in enumerate(decisions, start=1):
        option = _option(season.months[m - 1], d["option_id"])
        total += sum(s.amount for s in option.schedule if m + s.month_offset == month)
    return total


def _current_card(run: SeasonRun, season: Season) -> dict | None:
    if run.status == "completed":
        return None
    m = run.months_played + 1
    month = season.months[m - 1]
    last = run.states[-1] if run.states else None
    used = int((run.hints_by_month or {}).get(str(m), 0))
    return {
        "month": m, "label": month.label.model_dump(), "income": month.income, "fixed_costs": month.fixed_costs,
        "essentials": month.essentials,
        "balance": last["balance"] if last else season.opening_balance,
        "reserve": last["reserve"] if last else season.opening_reserve,
        "family_debt": last["family_debt"] if last else 0,
        "scheduled_due": _scheduled_due(season, run.decisions, m),
        "event": {"id": month.event.id, "text": month.event.text.model_dump(), "moment": month.event.moment,
                  "options": [{"id": o.id, "text": o.text.model_dump()} for o in month.event.options]},
        "checkpoint": ({"kind": month.checkpoint.kind, "question": month.checkpoint.question.model_dump()}
                       if month.checkpoint else None),
        "hints_available": 0 if run.independent else max(0, len(month.hints) - used),
        "mentor_allowed": not run.independent,
    }


def _predictions(session: Session, run: SeasonRun) -> list[Prediction]:
    return list(session.scalars(select(Prediction).where(Prediction.run_id == run.id).order_by(Prediction.month)))


def _prediction_view(p: Prediction) -> dict:
    return {"month": p.month, "kind": p.kind, "answer": p.answer["value"], "expected": p.expected["value"],
            "correct": p.correct}


def run_view(session: Session, run: SeasonRun) -> dict:
    season = get_season(run.season_id)
    past = []
    for state, month in zip(run.states, season.months):
        option = _option(month, state["option_id"])
        decision = run.decisions[state["month"] - 1]
        past.append({**state, "label": month.label.model_dump(), "event_text": month.event.text.model_dump(),
                     "option_text": option.text.model_dump() if option else None, "why": month.why.model_dump(),
                     "options": [{"id": o.id, "text": o.text.model_dump()} for o in month.event.options],
                     "set_aside_dt": amount_str(decision["set_aside"])})
    view = {
        "run_id": run.id, "season_id": run.season_id, "title": season.title.model_dump(),
        "persona": season.persona.model_dump(), "place": season.place.model_dump(), "status": run.status,
        "independent": run.independent, "months_played": run.months_played,
        "current_month": None if run.status == "completed" else run.months_played + 1,
        "current_card": _current_card(run, season) if season.version == run.season_version else None,
        "season_updated": season.version != run.season_version,
        "past": past, "assisted_months": sorted(run.assisted_months or []),
        "hints_used": sum(int(v) for v in (run.hints_by_month or {}).values()),
        "predictions": [_prediction_view(p) for p in _predictions(session, run)],
        "data_label": "fictional", "engine_version": run.engine_version,
    }
    if run.status == "completed":  # read what was stored at completion: never re-run edited content
        stored = (session.get(Attempt, run.attempt_id).result or {}).get("debrief")
        view["debrief"] = stored if stored is not None else debrief(run)
    return view


def debrief(run: SeasonRun) -> dict:
    """Deterministic end-of-season summary. Patterns are what happened, never a judgement of the person."""
    season = get_season(run.season_id)
    summary = engine.run(season_params(season), {"months": run.decisions})["summary"]
    tags = sorted(summary["mistake_tags"], key=lambda t: (-len(t["months"]), t["months"][0], t["tag"]))
    patterns = []
    for t in tags[:MAX_PATTERNS]:
        mistake = get_mistake(t["tag"])
        patterns.append({"tag": t["tag"], "months": t["months"], "text": mistake.text.model_dump(),
                         "rule_lesson_id": mistake.rule_lesson_id, "replay_scenario_id": mistake.replay_scenario_id})
    weakest = summary["shortfall_months"][0] if summary["shortfall_months"] else summary["lowest_month"]
    return {"lowest_month": summary["lowest_month"], "lowest_balance": summary["lowest_balance"],
            "shortfall_months": summary["shortfall_months"], "events_absorbed": summary["events_absorbed"],
            "reserve_end": summary["reserve_end"], "patterns": patterns, "weakest_month": weakest}


# --- Writing -------------------------------------------------------------------------------------

def start_run(session: Session, user_id: str, season_id: str, key: str | None) -> tuple[SeasonRun, bool]:
    season = _season(season_id)
    payload = request_hash({"season_id": season.id})
    if key:
        existing = _run_for_key(session, user_id, key)
        if existing is not None:
            if existing.season_id != season.id:
                raise api_error(409, "idempotency_conflict", "This Idempotency-Key was used for another season")
            return existing, False
    attempt = Attempt(user_id=user_id, kind="season", content_id=season.id, content_version=season.version,
                      idempotency_key=key, request_hash=payload)
    session.add(attempt)
    try:
        session.flush()
    except IntegrityError:  # a concurrent start with the same key won
        session.rollback()
        existing = _run_for_key(session, user_id, key)
        if existing is None or existing.season_id != season.id:
            raise api_error(409, "idempotency_conflict", "This Idempotency-Key was already used") from None
        return existing, False
    run = SeasonRun(attempt_id=attempt.id, user_id=user_id, season_id=season.id, season_version=season.version,
                    independent=season.independent, decisions=[], states=[], assisted_months=[], hints_by_month={},
                    month_keys={}, engine_version=ENGINE_VERSION)
    session.add(run)
    session.commit()
    return run, True


def _run_for_key(session: Session, user_id: str, key: str) -> SeasonRun | None:
    attempt_id = session.scalar(select(Attempt.id).where(Attempt.user_id == user_id, Attempt.kind == "season",
                                                         Attempt.idempotency_key == key))
    if attempt_id is None:
        return None
    return session.scalar(select(SeasonRun).where(SeasonRun.attempt_id == attempt_id))


def _open_month(run: SeasonRun) -> tuple[Season, SeasonMonth]:
    if run.status == "completed":
        raise api_error(409, "run_completed", "This season is finished; start a new run to play again")
    season = get_season(run.season_id)
    if season.version != run.season_version:
        raise api_error(409, "season_updated", "This season was updated; start a new run")
    return season, season.months[run.months_played]


def parse_set_aside(raw) -> int:
    try:
        if isinstance(raw, bool):
            raise ValueError
        value = to_millimes(str(raw).strip())
    except (ValueError, ArithmeticError):
        raise api_error(422, "invalid_amount", "Amounts must be decimal DT with at most 3 decimals") from None
    if value < 0:
        raise api_error(422, "invalid_amount", "Amounts must not be negative")
    return value


def _stored_replay(run: SeasonRun, month: int, key: str | None, payload: str) -> dict | None:
    if not key:
        return None
    for m, stored in (run.month_keys or {}).items():
        if stored["key"] != key:
            continue
        if int(m) == month and stored["hash"] == payload:
            return stored["result"]
        raise api_error(409, "idempotency_conflict", "This Idempotency-Key was used with a different request")
    return None


def play_month(session: Session, user_id: str, run_id: str, month: int, option_id: str, set_aside,
               key: str | None) -> dict:
    run = get_run(session, user_id, run_id)
    payload = request_hash({"month": month, "option_id": option_id, "set_aside": str(set_aside)})
    replay = _stored_replay(run, month, key, payload)
    if replay is not None:
        return replay
    if run.status == "completed":
        raise api_error(409, "run_completed", "This season is finished; start a new run to play again")
    if month <= run.months_played:
        raise api_error(409, "month_already_played", "This month was already played")
    if month != run.months_played + 1:
        raise api_error(409, "month_out_of_order", f"Play month {run.months_played + 1} first")
    season, card = _open_month(run)
    amount = parse_set_aside(set_aside)
    if _option(card, option_id) is None:
        raise api_error(422, "invalid_decision", "Unknown option for this month")
    _check_locked_prediction(session, run, month, option_id, amount)
    decision = {"option_id": option_id, "set_aside": amount, "assisted": month in (run.assisted_months or [])}
    decisions = [*run.decisions, decision]
    outputs = engine.run(season_params(season), {"months": decisions})

    won = session.execute(
        update(SeasonRun).where(SeasonRun.id == run.id, SeasonRun.months_played == month - 1)
        .values(months_played=month).execution_options(synchronize_session=False)
    ).rowcount == 1
    if not won:  # a concurrent request played this month first
        session.rollback()
        session.refresh(run)
        replay = _stored_replay(run, month, key, payload)
        if replay is not None:
            return replay
        raise api_error(409, "month_already_played", "This month was already played")

    run.months_played = month
    run.decisions = decisions
    run.states = outputs["months"]
    completed = month == MONTHS
    if completed:
        _complete(session, run, season, outputs)
    result = {"run": run_view(session, run), "state": outputs["months"][-1], "why": card.why.model_dump(),
              "completed": completed}
    if completed:
        result["debrief"] = result["run"]["debrief"]
    if key:
        run.month_keys = {**(run.month_keys or {}), str(month): {"key": key, "hash": payload, "result": result}}
    session.commit()
    return result


def _check_locked_prediction(session: Session, run: SeasonRun, month: int, option_id: str, amount: int) -> None:
    """A checkpoint answer locks the month's decision (added with predictions)."""
    locked = session.scalar(select(Prediction).where(Prediction.run_id == run.id, Prediction.month == month))
    if locked is not None and (locked.decision.get("option_id"), locked.decision.get("set_aside")) != (option_id, amount):
        raise api_error(409, "decision_locked", "Your prediction was made for another choice this month")


def _complete(session: Session, run: SeasonRun, season: Season, outputs: dict) -> None:
    attempt = session.get(Attempt, run.attempt_id)
    hints = sum(int(v) for v in (run.hints_by_month or {}).values())
    predictions = [p.correct for p in _predictions(session, run)]
    rows = season_evidence(outputs["summary"], outputs["months"], run.assisted_months or [], hints, predictions,
                           run.independent, season.dimensions)
    for row in rows:
        record_evidence(session, user_id=run.user_id, attempt_id=attempt.id, content_id=season.id, commit=False, **row)
    now = utcnow()
    run.status, run.completed_at = "completed", now
    attempt.status, attempt.submitted_at = "submitted", now
    attempt.hints_used, attempt.assisted = hints, bool(run.assisted_months)
    attempt.result = {"season_id": season.id, "run_id": run.id, "summary": outputs["summary"],
                      "mistake_tags": outputs["summary"]["mistake_tags"], "debrief": debrief(run),
                      "engine_version": run.engine_version, "passed": engine.passed(outputs)}


def season_evidence(summary: dict, states: list[dict], assisted_months: list[int], total_hints: int,
                    predictions: list[bool], independent_season: bool, dimensions: list[str]) -> list[dict]:
    """Pure: one evidence row per dimension, each with its own pass rule (design §4.2)."""
    unassisted = MONTHS - len(set(assisted_months))
    tagged_months = sum(1 for s in states if set(s["tags"]) - set(s["flags"]))
    shortfalls = len(summary["shortfall_months"])
    absorbed = summary["events_absorbed"]
    rules: dict[str, tuple[bool, float]] = {
        "planning": (shortfalls == 0 and (summary["reserve_end"] or 0) > 0, (MONTHS - shortfalls) / MONTHS),
        "risk_awareness": (absorbed * 4 >= MONTHS * 3 and not summary["scam_chosen"],
                           0.0 if summary["scam_chosen"] else absorbed / MONTHS),
        "decision_making": (summary["option_tag_count"] <= 1, (MONTHS - tagged_months) / MONTHS),
        "confidence_independence": (unassisted >= MIN_UNASSISTED, unassisted / MONTHS),
    }
    if len(predictions) >= MIN_PREDICTIONS:
        correct = sum(1 for p in predictions if p)
        rules["knowledge"] = (correct >= MIN_PREDICTIONS, correct / len(predictions))
    common = {"layer": "transfer" if independent_season else "application", "independent": not assisted_months,
              "hints_used": math.ceil(total_hints / HINTS_PER_EVIDENCE)}
    return [{"dimension": d, "passed": rules[d][0], "score": rules[d][1], **common}
            for d in dimensions if d in rules]


def request_hint(session: Session, user_id: str, run_id: str) -> dict:
    run = get_run(session, user_id, run_id)
    if run.independent and run.status != "completed":
        raise api_error(403, "independent_challenge", "This season is played without help")
    _, card = _open_month(run)
    m = run.months_played + 1
    used = int((run.hints_by_month or {}).get(str(m), 0))
    if used >= len(card.hints):
        raise api_error(409, "no_more_hints", "No more hints for this month")
    hint = card.hints[used]
    run.hints_by_month = {**(run.hints_by_month or {}), str(m): used + 1}
    _mark(run, m)
    session.commit()
    return {"hint": hint.model_dump(), "hints_used": used + 1, "month": m}


def _mark(run: SeasonRun, month: int) -> None:
    if month not in (run.assisted_months or []):
        run.assisted_months = sorted({*(run.assisted_months or []), month})


def mark_month_assisted(session: Session, user_id: str, run_id: str, shown_month: int | None = None) -> None:
    """The mentor was used on this run: the open month counts as assisted. Independent seasons refuse it.

    ``shown_month`` is the month the learner is looking at; reflecting on a month already played (its outcome
    still on screen) does not mark the next, unseen month."""
    run = get_run(session, user_id, run_id)
    if run.status == "completed":
        return
    if run.independent:
        raise api_error(403, "independent_challenge", "The mentor is off during an independent season")
    if shown_month is not None and shown_month != run.months_played + 1:
        return
    _mark(run, run.months_played + 1)
    session.commit()


def predict(session: Session, user_id: str, run_id: str, month: int, option_id: str, set_aside, answer: str) -> dict:
    """Checkpoint: answered after choosing, before the month is revealed. Scored at once; locks the decision."""
    run = get_run(session, user_id, run_id)
    if run.status == "completed":
        raise api_error(409, "run_completed", "This season is finished")
    if month <= run.months_played:
        raise api_error(409, "month_already_played", "This month was already played")
    if month != run.months_played + 1:
        raise api_error(409, "month_out_of_order", f"Month {run.months_played + 1} is the open month")
    season, card = _open_month(run)
    if card.checkpoint is None:
        raise api_error(422, "not_a_checkpoint", "This month has no prediction question")
    amount = parse_set_aside(set_aside)
    if _option(card, option_id) is None:
        raise api_error(422, "invalid_decision", "Unknown option for this month")
    if session.scalar(select(Prediction.id).where(Prediction.run_id == run.id, Prediction.month == month)):
        raise api_error(409, "prediction_locked", "This month's prediction was already answered")
    decision = {"option_id": option_id, "set_aside": amount}
    outputs = engine.run(season_params(season), {"months": [*run.decisions, decision]})
    expected = prediction_svc.checkpoint_expected(card.checkpoint.kind, outputs["months"][-1])
    try:
        prediction_svc.record(session, user_id=user_id, attempt_id=run.attempt_id, content_id=season.id,
                              dimensions=season.dimensions, run_id=run.id, month=month, kind=card.checkpoint.kind,
                              decision=decision, answer=answer, expected=expected,
                              independent=month not in (run.assisted_months or []),
                              hints_used=int((run.hints_by_month or {}).get(str(month), 0)))
        session.commit()
    except IntegrityError:  # a concurrent answer for the same month won
        session.rollback()
        raise api_error(409, "prediction_locked", "This month's prediction was already answered") from None
    return {"month": month, "correct": answer == expected, "expected": expected, "locked": True}
