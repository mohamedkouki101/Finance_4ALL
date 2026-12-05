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
    # engines-v2 and wallet aggregates
    "monthly_income", "fixed_costs", "planned", "left_over", "over_budget_by", "price", "cash_available",
    "monthly_free", "min_buffer", "total_paid", "buffer_left", "monthly", "fee", "food", "transport", "savings",
    "other", "amount", "income",
    # season-v1
    "balance", "reserve", "short_by", "scheduled_due", "family_debt", "family_repaid", "reserve_drawn",
    "set_aside_applied", "set_aside", "lowest_balance", "reserve_end", "cost_now", "income_change", "essentials",
    "opening_reserve",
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


def localize(obj: Any, lang: str) -> Any:
    """Keep only the learner's language in {"fr", "ar"} texts (fewer tokens, no mixed languages)."""
    if isinstance(obj, dict):
        if set(obj) == {"fr", "ar"}:
            return obj["fr" if lang == "fr" else "ar"]
        return {k: localize(v, lang) for k, v in obj.items()}
    if isinstance(obj, list):
        return [localize(v, lang) for v in obj]
    return obj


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
    def what_if(scenario_id: str, decisions: dict[str, Any], simulation_id: str | None = None,
                event_ids: list[str] | None = None, season_run_id: str | None = None,
                from_month: int | None = None) -> dict:
        """Re-run the deterministic simulator for a practice scenario with different decisions, WITHOUT
        saving anything (same as the lab). Amounts are DT strings like "200.000". Personal scenarios need the
        learner's simulation_id for their inputs. event_ids triggers a scenario's surprise events (see
        list_scenarios). Independent challenges cannot be simulated here.
        For a SEASON run: give season_run_id, from_month (a month already played) and
        decisions={"months": [{"option_id": ..., "set_aside": "50.000"}, ...]} for from_month onward; months
        before from_month keep the learner's choices. Returns both timelines (original and replay)."""
        def run():
            from .. import lab

            if season_run_id:
                out = lab.season_replay(session, user_id, season_run_id, from_month or 1,
                                        list((decisions or {}).get("months", [])))
                return {**humanize({k: out[k] for k in ("original", "replay", "from_month", "saved")}),
                        "data_label": "fictional", "data_note": DATA_NOTES[("fictional", "fr" if lang == "fr" else "ar")],
                        "engine_version": out["engine_version"]}

            scenario = get_scenario(scenario_id)
            try:
                out = lab.preview(session, user_id, scenario_id, decisions, event_ids or [], simulation_id)
            except HTTPException as exc:  # tell the model the exact field names so it can retry
                code = exc.detail["code"] if isinstance(exc.detail, dict) else "error"
                if code in ("invalid_decision", "missing_decision"):
                    return {"error": code, "expected_decisions": _decision_fields(scenario)}
                raise
            return {"scenario_id": scenario.id, "decisions": humanize(out["decisions"]),
                    "outputs": humanize(out["outputs"]), "events_applied": out["events_applied"],
                    **_data(scenario, lang), "saved": False, "engine_version": out["engine_version"]}
        return _guard(run)

    @tool
    def get_my_recent_results(kind: Literal["any", "lesson_check", "assessment", "simulation"] = "any",
                              limit: int = 3) -> dict:
        """Get the learner's latest SUBMITTED results (max 5): for quizzes each question with the learner's
        answer, whether it was correct, the expected answer and the official explanation; for simulations the
        decisions, simulator outputs, pass/fail, reason feedback and the learner's own explanation."""
        from .. import results

        rows = results.recent_results(session, user_id, kind, limit, lang)
        return {"results": [humanize(r) for r in rows]}

    @tool
    def get_attempt_feedback(attempt_id: str) -> dict:
        """Get one submitted attempt of the learner, item by item, to explain their mistakes kindly using the
        official explanations."""
        from .. import results

        return _guard(lambda: humanize(results.attempt_feedback(session, user_id, attempt_id, lang)))

    @tool
    def get_my_spending_summary(period: Literal["month", "week"] = "month", offset: int = 0) -> dict:
        """The learner's own wallet totals (simulated data) for a month or week: inflow, outflow, net, totals
        by category, change vs the previous period, pending payments, a labelled month-end estimate and data
        coverage. offset 0 = current period, 1 = previous. Never single payments or who was paid."""
        from ..spending import service as money

        return _guard(lambda: money.spending_summary(session, user_id, period, max(0, min(offset, 6))))

    @tool
    def get_my_debrief(date: str | None = None) -> dict:
        """The learner's daily debrief (simulated wallet data) for a day (YYYY-MM-DD, default yesterday):
        facts, estimates, what is missing, one learning link and one optional suggestion."""
        from datetime import date as _date

        from ..spending import service as money

        def run():
            day = _date.fromisoformat(date) if date else None
            out = money.debrief_for(session, user_id, day)
            return {k: v for k, v in out.items() if k != "texts"}
        try:
            return _guard(run)
        except ValueError:
            raise ToolError("invalid_date") from None

    @tool
    def get_my_goals() -> dict:
        """The learner's savings goals: target, saved, progress, milestones and projection."""
        from .. import goals

        return {"goals": [{k: v for k, v in g.items() if k != "suggestion"} for g in goals.list_goals(session, user_id)]}

    @tool
    def list_scenarios() -> list[dict]:
        """List training scenarios with their decision fields (names, types, options) for what_if.
        Independent challenges (is_transfer) cannot be used with what_if."""
        return [{"id": s.id, "title": s.title.get(lang), "is_transfer": s.is_transfer, "personal": s.personal,
                 "decisions": _decision_fields(s),
                 "events": [{"id": e.id, "text": e.text.get(lang)} for e in s.events]}
                for s in load_content().scenarios.values()]

    @tool
    def get_lesson(lesson_id: str) -> dict:
        """Get a lesson's title, summary and body text in the learner's language."""
        def run():
            lesson = load_content().lessons[lesson_id]
            return {"id": lesson.id, "title": lesson.title.get(lang), "rule": lesson.rule.get(lang),
                    "story": lesson.story.get(lang), "summary": lesson.summary.get(lang),
                    "body": [t.get(lang) for t in lesson.body], "try_scenario_id": lesson.try_scenario_id}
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

    @tool
    def get_season_run(run_id: str) -> dict:
        """Get one of the learner's own season runs (fictional 12-month story): months played with balance,
        reserve, what was missing, tags, and the open month's card. A finished run includes its debrief."""
        from .. import seasons

        def run():
            view = seasons.run_view(session, seasons.get_run(session, user_id, run_id))
            if view.get("current_card"):
                view["current_card"] = {k: v for k, v in view["current_card"].items() if k != "hints_available"}
            view["data_note"] = DATA_NOTES[("fictional", "fr" if lang == "fr" else "ar")]
            return localize(humanize(view), lang)
        return _guard(run)

    @tool
    def get_my_mistake_patterns() -> dict:
        """The learner's repeated situations in recent Lab play (last 10 exercises and finished seasons):
        each pattern with how many exercises showed it, the months it happened, and the golden rule that
        helps. Start from these when suggesting what to learn."""
        from .. import mistakes

        out = []
        for p in mistakes.mistake_patterns(session, user_id):
            m = load_content().mistakes[p["tag"]]
            months = []
            if p["season_id"]:
                season = load_content().seasons[p["season_id"]]
                months = [season.months[n - 1].label.get(lang) for n in p["months"]]
            out.append({"tag": p["tag"], "attempts": p["attempts"], "months": months, "text": m.text.get(lang),
                        "rule_lesson_id": m.rule_lesson_id, "replay_scenario_id": m.replay_scenario_id})
        return {"patterns": out}

    tools = [get_season_run, get_my_mistake_patterns, get_my_progress, get_simulation_result, what_if, list_scenarios, get_lesson, search_lessons,
             list_my_recommendations, explain_rubric, suggest_activity, request_hint, get_my_recent_results,
             get_attempt_feedback, get_my_spending_summary, get_my_debrief, get_my_goals]
    for t in tools:
        t.handle_tool_error = True
    return tools
