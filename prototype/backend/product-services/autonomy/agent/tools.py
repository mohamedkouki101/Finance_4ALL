"""Read-only, user-scoped tools for the mentor agent.

Every tool closes over ``user_id``: the model can never pick whose data it reads. Amounts are
returned as display strings ("260.000 DT") so the model never converts millimes itself.
The only side effect is ``request_hint``, which marks the user's own open attempt as assisted.
"""
from __future__ import annotations

from typing import Any, Literal

from fastapi import HTTPException
from langchain_core.tools import BaseTool, ToolException, tool
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..content import get_scenario, load_content
from ..models import Attempt, Recommendation
from ..money import display
from ..progression import get_progress
from ..simulation import ENGINE_VERSION, ENGINES
from ..simulation import service as sim_svc

MONEY_KEYS = {
    "balances", "max_safe_monthly_spend", "end_balance", "min_balance", "monthly_spend", "total_income",
    "monthly_payment", "total_repaid", "total_cost", "principal", "fees", "remaining", "target", "saved",
    "monthly_contribution", "opening_balance", "income_by_month",
}


class ToolError(ToolException):
    """Returned to the model as an error string (the model sees the code, never a stack trace)."""


def humanize(obj: Any, key: str | None = None) -> Any:
    if isinstance(obj, dict):
        return {k: humanize(v, k) for k, v in obj.items()}
    if isinstance(obj, list):
        return [humanize(v, key) for v in obj]
    if key in MONEY_KEYS and isinstance(obj, int) and not isinstance(obj, bool):
        return display(obj)
    return obj


def _guard(fn):
    try:
        return fn()
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, dict) else {}
        raise ToolError(detail.get("code", "error")) from None
    except KeyError:
        raise ToolError("not_found") from None


DATA_NOTES = {
    ("fictional", "fr"): "Les chiffres de la situation sont fictifs (entraînement) : l'apprenant ne les a pas "
                         "saisis. Les montants choisis sont la décision de l'apprenant.",
    ("fictional", "ar"): "أرقام الوضعية خيالية (للتدريب) ولم يُدخلها المتعلّم. المبالغ المختارة هي قرار المتعلّم.",
    ("personal", "fr"): "Les montants de départ ont été saisis par l'apprenant ou viennent de son objectif. "
                        "Les montants choisis sont sa décision.",
    ("personal", "ar"): "المبالغ الأولية أدخلها المتعلّم أو تأتي من هدفه. المبالغ المختارة هي قراره.",
}


def _data(scenario, lang: str) -> dict:
    label = "personal" if scenario.personal else "fictional"
    return {"data_label": label, "data_note": DATA_NOTES[(label, "fr" if lang == "fr" else "ar")]}


def _decision_fields(scenario) -> dict:
    return {name: {"type": f.type, "label": f.label.fr, **({"options": [o.id for o in f.options]} if f.options else {})}
            for name, f in scenario.decision_schema.items()}


def build_tools(session: Session, user_id: str, ctx: dict) -> list[BaseTool]:
    lang = ctx.get("language", "fr")
    ctx.setdefault("suggested_actions", [])

    @tool
    def get_my_progress() -> dict:
        """Get the learner's capability stages (none/discover/apply/master) per dimension, baseline and
        latest assessment percentages, and how much evidence was assisted vs independent."""
        p = get_progress(session, user_id)
        return {"stages": p["stages"], "baseline_pct": p["baseline"], "latest_pct": p["latest"],
                "evidence_counts": p["evidence_counts"], "note": p["assessment_disclaimer"][lang]}

    @tool
    def get_simulation_result(simulation_id: str) -> dict:
        """Get one of the learner's own simulations: inputs (with origin fictional/user_entered/platform),
        decisions and the simulator's outputs. Outputs are null while the simulation is still open."""
        def run():
            sim, attempt = sim_svc.get_simulation(session, user_id, simulation_id)
            scenario = get_scenario(sim.scenario_id)
            result = attempt.result or {}
            return {
                "scenario_id": scenario.id, "title": scenario.title.get(lang), "status": attempt.status,
                "is_transfer": scenario.is_transfer, **_data(scenario, lang),
                "inputs": {n: {"value": humanize(v.get("value"), n), "origin": v.get("origin")}
                           for n, v in (sim.inputs or {}).items()},
                "decisions": humanize(sim.decisions or {}), "outputs": humanize(sim.outputs) if sim.outputs else None,
                "passed": result.get("passed"),
            }
        return _guard(run)

    @tool
    def what_if(scenario_id: str, decisions: dict[str, Any], simulation_id: str | None = None) -> dict:
        """Re-run the deterministic simulator for a practice scenario with different decisions, WITHOUT
        saving anything. Amounts are DT strings like "200.000". Personal scenarios need the learner's
        simulation_id for their inputs. Independent challenges cannot be simulated here."""
        def run():
            scenario = get_scenario(scenario_id)
            if scenario.is_transfer:
                raise ToolError("independent_challenge")
            if scenario.personal:
                if not simulation_id:
                    raise ToolError("inputs_required")
                sim, _ = sim_svc.get_simulation(session, user_id, simulation_id)
                if sim.scenario_id != scenario.id:
                    raise ToolError("not_found")
                params = sim_svc.engine_params(scenario, sim)
                if any(v is None for v in params.values()):
                    raise ToolError("inputs_required")
            else:
                params = dict(scenario.params)
            try:
                parsed = sim_svc._parse_decisions(scenario, decisions)
            except HTTPException as exc:  # tell the model the exact field names so it can retry
                return {"error": exc.detail["code"], "expected_decisions": _decision_fields(scenario)}
            try:
                outputs = ENGINES[scenario.engine](params, parsed)
            except ValueError:
                raise ToolError("invalid_decision") from None
            return {"scenario_id": scenario.id, "decisions": humanize(parsed), "outputs": humanize(outputs),
                    **_data(scenario, lang), "saved": False,
                    "engine_version": ENGINE_VERSION}
        return _guard(run)

    @tool
    def list_scenarios() -> list[dict]:
        """List training scenarios with their decision fields (names, types, options) for what_if.
        Independent challenges (is_transfer) cannot be used with what_if."""
        return [{"id": s.id, "title": s.title.get(lang), "is_transfer": s.is_transfer, "personal": s.personal,
                 "decisions": _decision_fields(s)} for s in load_content().scenarios.values()]

    @tool
    def get_lesson(lesson_id: str) -> dict:
        """Get a lesson's title, summary and body text in the learner's language."""
        def run():
            lesson = load_content().lessons[lesson_id]
            return {"id": lesson.id, "title": lesson.title.get(lang), "summary": lesson.summary.get(lang),
                    "body": [t.get(lang) for t in lesson.body]}
        return _guard(run)

    @tool
    def search_lessons(concept: str) -> list[dict]:
        """Find lessons about a concept or keyword (e.g. 'income', 'scam', 'saving', 'crédit')."""
        q = concept.lower().strip()
        return [{"id": l.id, "title": l.title.get(lang)} for l in  load_content().lessons.values()
                if any(q in c.lower() for c in l.concept_ids) or q in l.title.fr.lower() or q in l.title.ar
                or q in l.id]

    @tool
    def list_my_recommendations() -> list[dict]:
        """List the learner's current open next-step recommendations and why each was suggested."""
        from ..recommendations import REASONS

        rows = session.scalars(select(Recommendation).where(Recommendation.user_id == user_id,
                                                            Recommendation.status == "open"))
        return [{"kind": r.kind, "target_id": r.target_id, "reason": REASONS[r.reason_code].get(lang)} for r in rows]

    @tool
    def explain_rubric(scenario_id: str) -> dict:
        """Explain how a scenario is judged (criteria only). Never reveals which reasons score."""
        def run():
            scenario = get_scenario(scenario_id)
            criteria = {
                "income_smoothing": "the money must last every month (no month below zero)",
                "loan_comparison": "choose the offer with the lowest total cost (payments + fees - amount)",
                "scam_spotting": "spot most red flags without false alarms",
                "goal_projection": "a contribution that reaches the goal and that you can keep up",
            }[scenario.engine]
            out = {"scenario_id": scenario.id, "decision_criterion": criteria,
                   "reasoning": "you also choose the reasons behind your decision; good reasons are needed to pass",
                   "independent_challenge": scenario.is_transfer}
            done = session.scalar(select(Attempt).where(Attempt.user_id == user_id, Attempt.kind == "simulation",
                                                        Attempt.content_id == scenario.id,
                                                        Attempt.status == "submitted")
                                  .order_by(Attempt.submitted_at.desc()))
            if done is not None and done.result:
                out["your_last_feedback"] = done.result.get("reason_feedback", [])
            return out
        return _guard(run)

    @tool
    def suggest_activity(kind: Literal["lesson", "scenario", "assessment"], target_id: str, why: str) -> dict:
        """Suggest a next activity as a button the learner can click. You never start it yourself."""
        content = load_content()
        valid = {"lesson": content.lessons, "scenario": content.scenarios, "assessment": content.forms}[kind]
        if target_id not in valid:
            raise ToolError("not_found")
        action = {"kind": kind, "target_id": target_id, "why": why[:200]}
        if action not in ctx["suggested_actions"]:
            ctx["suggested_actions"].append(action)
        return {"ok": True}

    @tool
    def request_hint(simulation_id: str) -> dict:
        """Reveal the next hint for the learner's open practice simulation (counts as help)."""
        def run():
            hint, used = sim_svc.request_hint(session, user_id, simulation_id)
            return {"hint": hint[lang] if lang in hint else hint["fr"], "hints_used": used}
        return _guard(run)

    tools = [get_my_progress, get_simulation_result, what_if, list_scenarios, get_lesson, search_lessons,
             list_my_recommendations, explain_rubric, suggest_activity, request_hint]
    for t in tools:
        t.handle_tool_error = True
    return tools
