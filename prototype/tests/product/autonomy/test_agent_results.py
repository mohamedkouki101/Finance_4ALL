import pytest
from agent_fakes import ScriptedChatModel, call, say

BASE = "/api/v1/autonomy"
LESSON = "budget_irregular_income"


def lesson_check_with_one_mistake(client, headers):
    from autonomy.content import get_item, get_lesson

    items = get_lesson(LESSON).check_item_ids
    answers = {i: get_item(i).answer for i in items}
    wrong = items[1]
    item = get_item(wrong)
    answers[wrong] = next(o.id for o in item.options if o.id != item.answer) if item.options else 999999
    r = client.post(f"{BASE}/lessons/{LESSON}/check", json={"answers": answers}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["attempt_id"], item


def tools_for(session, user_id="baya", lang="fr"):
    from autonomy.agent.tools import build_tools

    return {t.name: t for t in build_tools(session, user_id, {"language": lang, "suggested_actions": []})}


def test_recent_results_item_level(client, baya_headers, session):
    attempt_id, wrong_item = lesson_check_with_one_mistake(client, baya_headers)
    out = tools_for(session)["get_my_recent_results"].invoke({"kind": "lesson_check"})
    assert out["results"][0]["attempt_id"] == attempt_id
    wrong = [i for i in out["results"][0]["items"] if not i["correct"]]
    assert len(wrong) == 1
    assert wrong[0]["prompt"] == wrong_item.prompt.fr
    assert wrong[0]["explanation"] == wrong_item.explanation.fr
    assert wrong[0]["your_answer"] != wrong[0]["expected"]


def test_simulation_results_include_explanation(client, baya_headers, session):
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": "harvest_income"}, headers=baya_headers).json()
    client.post(f"{BASE}/simulations/{sim['simulation_id']}/submit",
                json={"decisions": {"monthly_spend": "260.000"}, "reason_ids": ["spend_while_have"],
                      "explanation": "Je dépense pendant la récolte."}, headers=baya_headers)
    out = tools_for(session)["get_my_recent_results"].invoke({"kind": "simulation"})
    first = out["results"][0]
    assert first["passed"] is False and first["explanation"] == "Je dépense pendant la récolte."
    assert first["outputs"]["first_shortfall_month"] == 7


def test_open_attempt_not_exposed(client, baya_headers, session):
    a = client.post(f"{BASE}/assessments", json={"form": "baseline_a"}, headers=baya_headers).json()
    tools = tools_for(session)
    out = tools["get_attempt_feedback"].invoke({"attempt_id": a["attempt_id"]})
    assert "not_submitted" in str(out) and "explanation" not in str(out)
    assert tools["get_my_recent_results"].invoke({})["results"] == []


def test_other_user_attempt_not_found(client, baya_headers, session):
    attempt_id, _ = lesson_check_with_one_mistake(client, baya_headers)
    out = tools_for(session, "amine")["get_attempt_feedback"].invoke({"attempt_id": attempt_id})
    assert "not_found" in str(out) and "prompt" not in str(out)


def test_attempt_chat_fallback_lists_mistakes(client, baya_headers):
    attempt_id, wrong_item = lesson_check_with_one_mistake(client, baya_headers)
    r = client.post(f"{BASE}/mentor/chat", json={"message": "Explique mes erreurs", "attempt_id": attempt_id},
                    headers=baya_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["used_llm"] is False
    assert wrong_item.explanation.fr in body["text"]


def test_attempt_chat_with_llm_reads_feedback(client, baya_headers, monkeypatch):
    from autonomy.agent import service

    attempt_id, wrong_item = lesson_check_with_one_mistake(client, baya_headers)
    client.post(f"{BASE}/consents", json={"scope": "aut.ai_mentor.external_llm"}, headers=baya_headers)
    model = ScriptedChatModel(script=[call("get_attempt_feedback", {"attempt_id": attempt_id}),
                                      say("Une réponse était fausse. Relisez l'explication et réessayez.")])
    monkeypatch.setattr(service, "get_chat_model", lambda: model)
    body = client.post(f"{BASE}/mentor/chat", json={"message": "Pourquoi ?", "attempt_id": attempt_id},
                       headers=baya_headers).json()
    assert body["outcome"] == "answer" and body["tools_called"] == ["get_attempt_feedback"]


def test_attempt_id_other_user_404(client, baya_headers, amine_headers):
    attempt_id, _ = lesson_check_with_one_mistake(client, baya_headers)
    r = client.post(f"{BASE}/mentor/chat", json={"message": "?", "attempt_id": attempt_id}, headers=amine_headers)
    assert r.status_code == 404


def test_levels_in_prompt():
    from autonomy.agent.prompts import system_prompt

    text = system_prompt("fr", "explain", levels={"planning": "none", "knowledge": "master"})
    assert "planning: none" in text and "knowledge: master" in text
    assert "everyday words" in text and "challenge question" in text


def test_run_mentor_passes_levels(client, baya_headers, monkeypatch):
    from autonomy.agent import service

    seen = {}
    real = service.system_prompt

    def spy(*args, **kwargs):
        seen.update(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(service, "system_prompt", spy)
    client.post(f"{BASE}/mentor/chat", json={"message": "bonjour"}, headers=baya_headers)
    assert seen["levels"] == {d: "none" for d in seen["levels"]} and len(seen["levels"]) == 5


@pytest.mark.parametrize("engine,outputs,needle", [
    ("budget_plan", {"monthly_income": 650000, "fixed_costs": 280000, "planned": 630000, "left_over": 20000,
                     "fixed_covered": True, "savings_share_pct": 5, "over_budget_by": 0}, "20.000 DT"),
    ("purchase_options", {"options": {"cash": {"total_paid": 900000, "months_until_owned": 0, "buffer_left": -1},
                                      "installments": {"total_paid": 1040000, "months_until_owned": 0,
                                                       "buffer_left": 280000},
                                      "save_first": {"total_paid": 900000, "months_until_owned": 7,
                                                     "buffer_left": 100000}},
                          "chosen": "installments", "cheapest_safe": "save_first", "min_buffer": 100000},
     "1040.000 DT"),
])
def test_new_engine_summaries(engine, outputs, needle):
    from autonomy.agent.templates import simulation_summary

    assert needle in simulation_summary(engine, outputs, "fr")
    assert needle in simulation_summary(engine, outputs, "ar")
