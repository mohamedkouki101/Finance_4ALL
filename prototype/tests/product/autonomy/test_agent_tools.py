from sqlalchemy import func, select

BASE = "/api/v1/autonomy"


def start(client, headers, scenario_id):
    return client.post(f"{BASE}/simulations", json={"scenario_id": scenario_id}, headers=headers).json()


def tools_by_name(session, user_id, ctx=None):
    from autonomy.agent.tools import build_tools

    return {t.name: t for t in build_tools(session, user_id, ctx if ctx is not None else {})}


def test_tools_are_user_scoped(client, session, baya_headers, amine_headers):
    amine_sim = start(client, amine_headers, "harvest_income")
    tools = tools_by_name(session, "baya")
    for tool in tools.values():
        assert "user_id" not in tool.args
    out = tools["get_simulation_result"].invoke({"simulation_id": amine_sim["simulation_id"]})
    assert "not_found" in str(out) and "harvest" not in str(out)


def test_tool_set_is_the_allowlist(session):
    assert set(tools_by_name(session, "baya")) == {
        "get_my_progress", "get_simulation_result", "what_if", "get_lesson", "search_lessons",
        "list_my_recommendations", "explain_rubric", "suggest_activity", "request_hint", "list_scenarios",
        "get_my_recent_results", "get_attempt_feedback",
        "get_my_spending_summary", "get_my_debrief", "get_my_goals", "get_season_run", "get_my_mistake_patterns"}


def test_what_if_matches_engine_and_saves_nothing(client, session, baya_headers):
    from autonomy.content import get_scenario
    from autonomy.models import Attempt, CapabilityEvidence
    from autonomy.simulation import ENGINES

    tools = tools_by_name(session, "baya")
    out = tools["what_if"].invoke({"scenario_id": "harvest_income", "decisions": {"monthly_spend": "200.000"}})
    raw = ENGINES["income_smoothing"](get_scenario("harvest_income").params, {"monthly_spend": 200000})
    assert out["outputs"]["first_shortfall_month"] == raw["first_shortfall_month"]
    assert out["outputs"]["monthly_spend"] == "200.000 DT"
    assert out["data_label"] == "fictional"
    assert session.scalar(select(func.count()).select_from(Attempt)) == 0
    assert session.scalar(select(func.count()).select_from(CapabilityEvidence)) == 0


def test_what_if_bad_decision_is_error_not_crash(session):
    out = tools_by_name(session, "baya")["what_if"].invoke({"scenario_id": "harvest_income",
                                                            "decisions": {"monthly_spend": "abc"}})
    assert "invalid" in str(out)


def test_simulation_result_humanises_amounts(client, session, baya_headers):
    sim = start(client, baya_headers, "harvest_income")
    client.post(f"{BASE}/simulations/{sim['simulation_id']}/submit",
                json={"decisions": {"monthly_spend": "260.000"}, "reason_ids": []}, headers=baya_headers)
    out = tools_by_name(session, "baya")["get_simulation_result"].invoke({"simulation_id": sim["simulation_id"]})
    assert out["outputs"]["first_shortfall_month"] == 7 and out["outputs"]["monthly_spend"] == "260.000 DT"


def test_suggest_activity_validates_target(session):
    ctx: dict = {}
    tools = tools_by_name(session, "baya", ctx)
    bad = tools["suggest_activity"].invoke({"kind": "lesson", "target_id": "nope", "why": "x"})
    assert "not_found" in str(bad) and not ctx.get("suggested_actions")
    tools["suggest_activity"].invoke({"kind": "scenario", "target_id": "harvest_income", "why": "pratiquer"})
    assert ctx["suggested_actions"] == [{"kind": "scenario", "target_id": "harvest_income", "why": "pratiquer"}]


def test_explain_rubric_hides_weights_while_open(client, session, baya_headers):
    start(client, baya_headers, "harvest_income")
    out = tools_by_name(session, "baya")["explain_rubric"].invoke({"scenario_id": "harvest_income"})
    assert "weight" not in str(out) and "helpful" not in str(out)


def test_what_if_wrong_field_name_tells_expected_fields(session):
    out = tools_by_name(session, "baya")["what_if"].invoke({"scenario_id": "harvest_income",
                                                            "decisions": {"monthly_expense": "200.000"}})
    assert out["error"] == "missing_decision"
    assert out["expected_decisions"]["monthly_spend"]["type"] == "amount"


def test_list_scenarios_shows_decision_fields_without_answers(session):
    rows = tools_by_name(session, "baya")["list_scenarios"].invoke({})
    harvest = next(r for r in rows if r["id"] == "harvest_income")
    assert harvest["decisions"]["monthly_spend"]["type"] == "amount" and harvest["is_transfer"] is False
    loans = next(r for r in rows if r["id"] == "two_loan_offers")
    assert loans["decisions"]["chosen_offer_id"]["options"] == ["A", "B"]
    assert "weight" not in str(rows) and "cheapest" not in str(rows)


def test_prompt_forbids_markdown_and_tool_names():
    from autonomy.agent.prompts import system_prompt

    p = system_prompt("fr", "explain")
    assert "markdown" in p.lower() and "tool names" in p.lower() and "بيانات غير كافية" not in p


def test_results_carry_localised_data_note(session):
    out = tools_by_name(session, "baya", {"language": "ar"})["what_if"].invoke(
        {"scenario_id": "harvest_income", "decisions": {"monthly_spend": "200.000"}})
    assert "خيالية" in out["data_note"]
    out = tools_by_name(session, "baya")["what_if"].invoke(
        {"scenario_id": "harvest_income", "decisions": {"monthly_spend": "200.000"}})
    assert "fictifs" in out["data_note"] and "décision" in out["data_note"]
