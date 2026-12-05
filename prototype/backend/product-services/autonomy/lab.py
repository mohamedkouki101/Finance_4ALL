"""The lab: rerun a practice scenario's simulator live, compare options, trigger surprise events.

Nothing is saved and no evidence is recorded: practice in the lab is free. Independent challenges are
refused, so their answer cannot be explored before the challenge. Same engines as a submit.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from .content import Scenario, get_scenario
from .errors import api_error, not_found
from .simulation import ENGINE_PASSED, ENGINE_VERSION, ENGINES
from .simulation import service as sim_svc

# For each engine: how to read one comparable number out of the outputs, and whether higher is better.
METRICS = {
    "income_smoothing": ("min_balance", "max", lambda o: o["min_balance"]),
    "loan_comparison": ("total_cost", "min",
                        lambda o: next(x["total_cost"] for x in o["offers"] if x["id"] == o["chosen_offer_id"])),
    "scam_spotting": ("score_pct", "max", lambda o: o["score_pct"]),
    "goal_projection": ("months_needed", "min", lambda o: o["months_needed"]),
    "budget_plan": ("left_over", "max", lambda o: o["left_over"]),
    "purchase_options": ("total_paid", "min", lambda o: o["options"][o["chosen"]]["total_paid"]),
    "season": ("lowest_balance", "max", lambda o: o["summary"]["lowest_balance"]),
}


def scenario_for_lab(scenario_id: str) -> Scenario:
    try:
        scenario = get_scenario(scenario_id)
    except KeyError:
        raise not_found("scenario") from None
    if scenario.is_transfer:
        raise api_error(403, "independent_challenge", "Independent challenges cannot be explored in the lab")
    return scenario


def params_with_events(scenario: Scenario, base: dict, event_ids: list[str]) -> dict:
    known = {e.id: e for e in scenario.events}
    unknown = [e for e in event_ids if e not in known]
    if unknown:
        raise api_error(422, "unknown_event", "Unknown event for this scenario")
    if not event_ids:
        return base
    return {**base, "events": [*base.get("events", []),
                               *({"month": known[e].month, "amount": known[e].amount} for e in dict.fromkeys(event_ids))]}


def _params(session: Session, user_id: str, scenario: Scenario, simulation_id: str | None) -> dict:
    if not scenario.personal:
        return dict(scenario.params)
    if not simulation_id:
        raise api_error(422, "inputs_required", "Start this personal scenario first to use your own numbers")
    sim, _ = sim_svc.get_simulation(session, user_id, simulation_id)
    if sim.scenario_id != scenario.id:
        raise not_found("simulation")
    params = sim_svc.engine_params(scenario, sim)
    if any(v is None for v in params.values()):
        raise api_error(422, "inputs_required", "Enter the missing amounts first")
    return params


def run_engine(scenario: Scenario, params: dict, decisions: dict) -> dict:
    try:
        return ENGINES[scenario.engine](params, decisions)
    except ValueError as exc:
        raise api_error(422, "invalid_decision", str(exc)) from None


def preview(session: Session, user_id: str, scenario_id: str, decisions: dict, event_ids: list[str] | None = None,
            simulation_id: str | None = None) -> dict:
    scenario = scenario_for_lab(scenario_id)
    event_ids = list(dict.fromkeys(event_ids or []))
    params = params_with_events(scenario, _params(session, user_id, scenario, simulation_id), event_ids)
    parsed = sim_svc._parse_decisions(scenario, decisions)
    outputs = run_engine(scenario, params, parsed)
    return {"scenario_id": scenario.id, "decisions": parsed, "outputs": outputs,
            "engine_ok": ENGINE_PASSED[scenario.engine](outputs), "events_applied": event_ids, "saved": False,
            "engine": scenario.engine, "engine_version": ENGINE_VERSION}


def compare(session: Session, user_id: str, scenario_id: str, options: list[dict], event_ids: list[str] | None = None,
            simulation_id: str | None = None) -> dict:
    results = [preview(session, user_id, scenario_id, o, event_ids, simulation_id) for o in options]
    metric, goal, read = METRICS[results[0]["engine"]]
    values = [read(r["outputs"]) for r in results]
    ranked = [(v, i) for i, v in enumerate(values) if v is not None]
    best = None  # ties go to the first option
    if ranked:
        best = (max(ranked, key=lambda vi: (vi[0], -vi[1])) if goal == "max" else min(ranked))[1]
    return {"results": results, "highlights": [{"metric": metric, "goal": goal, "best_index": best,
                                                "values": values}]}



# --- Season replay: change month N onward on a copy, see both timelines. Nothing saved. ----------------

def season_replay(session: Session, user_id: str, run_id: str, from_month: int, decisions: list[dict]) -> dict:
    from . import seasons
    from .content import get_season, season_params
    from .simulation.engines import season as engine

    run = seasons.get_run(session, user_id, run_id)
    if run.independent:
        raise api_error(403, "independent_challenge", "An independent season cannot be explored in the lab")
    if not 1 <= from_month <= run.months_played:
        raise api_error(422, "invalid_month", "Replay starts from a month you have already played")
    if not decisions or from_month - 1 + len(decisions) > seasons.MONTHS:
        raise api_error(422, "invalid_decision", "Give one decision per month to replay, up to month 12")
    season = get_season(run.season_id)
    if season.version != run.season_version:
        raise api_error(409, "season_updated", "This season was updated; start a new run")
    new = []
    for offset, d in enumerate(decisions):
        month = season.months[from_month - 1 + offset]
        option_id = d.get("option_id")
        if not any(o.id == option_id for o in month.event.options):
            raise api_error(422, "invalid_decision", f"Unknown option for month {month.month}")
        new.append({"option_id": option_id, "set_aside": seasons.parse_set_aside(d.get("set_aside", 0))})
    params = season_params(season)
    original = engine.run(params, {"months": run.decisions})
    replayed = engine.run(params, {"months": [*run.decisions[:from_month - 1], *new]})
    metric, goal, read = METRICS["season"]
    return {"run_id": run.id, "from_month": from_month,
            "original": {"months": original["months"], "summary": original["summary"]},
            "replay": {"months": replayed["months"], "summary": replayed["summary"]},
            "highlight": {"metric": metric, "goal": goal, "values": [read(original), read(replayed)]},
            "saved": False, "data_label": "fictional", "engine_version": ENGINE_VERSION}
