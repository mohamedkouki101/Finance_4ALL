import pytest
from agent_fakes import ScriptedChatModel, call, say
from sqlalchemy import select

BASE = "/api/v1/autonomy"
LLM_SCOPE = "aut.ai_mentor.external_llm"


@pytest.fixture
def use_model(monkeypatch):
    def _use(*script):
        from autonomy.agent import service

        model = ScriptedChatModel(script=list(script))
        monkeypatch.setattr(service, "get_chat_model", lambda: model)
        return model

    return _use


@pytest.fixture
def consent(client, baya_headers):
    client.post(f"{BASE}/consents", json={"scope": LLM_SCOPE}, headers=baya_headers)


@pytest.fixture
def harvest_260(client, baya_headers):
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": "harvest_income"}, headers=baya_headers).json()
    client.post(f"{BASE}/simulations/{sim['simulation_id']}/submit",
                json={"decisions": {"monthly_spend": "260.000"}, "reason_ids": []}, headers=baya_headers)
    return sim["simulation_id"]


def chat(client, headers, message, **body):
    r = client.post(f"{BASE}/mentor/chat", json={"message": message, **body}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_graph_tool_loop_then_answer(client, baya_headers, consent, harvest_260, use_model):
    use_model(call("get_simulation_result", {"simulation_id": harvest_260}),
              say("L'argent manque au mois 7 avec 260.000 DT par mois."))
    body = chat(client, baya_headers, "Pourquoi ça ne marche pas ?", simulation_id=harvest_260)
    assert body["outcome"] == "answer" and body["used_llm"] is True
    assert body["tools_called"] == ["get_simulation_result"]
    assert "fictional" in body["data_labels"]


def test_grounding_retry_succeeds(client, baya_headers, consent, harvest_260, use_model):
    model = use_model(call("get_simulation_result", {"simulation_id": harvest_260}),
                      say("L'argent manque au mois 9."), say("L'argent manque au mois 7."))
    body = chat(client, baya_headers, "Pourquoi ?", simulation_id=harvest_260)
    assert body["outcome"] == "answer" and "7" in body["text"] and model.calls == 3


def test_grounding_retry_then_fallback(client, baya_headers, consent, harvest_260, use_model):
    use_model(call("get_simulation_result", {"simulation_id": harvest_260}),
              say("L'argent manque au mois 9."), say("Toujours le mois 9."))
    body = chat(client, baya_headers, "Pourquoi ?", simulation_id=harvest_260)
    assert body["outcome"] == "fallback" and body["used_llm"] is False
    assert "7" in body["text"] and "9" not in body["text"]


def test_tool_round_limit(client, baya_headers, consent, use_model):
    model = use_model(call("get_my_progress"))
    body = chat(client, baya_headers, "Où en suis-je ?")
    assert body["outcome"] == "fallback" and model.calls == 5  # 4 tool rounds + 1 "answer now" request


def test_round_limit_gets_one_final_answer(client, baya_headers, consent, use_model):
    model = use_model(*[call("get_my_progress")] * 4, say("Continuez vos missions, vous progressez."))
    body = chat(client, baya_headers, "Où en suis-je ?")
    assert body["outcome"] == "answer" and model.calls == 5 and len(body["tools_called"]) == 4


@pytest.mark.parametrize("error", [TimeoutError("slow"), RuntimeError("429 rate limit")])
def test_llm_exception_falls_back(client, baya_headers, consent, harvest_260, use_model, error):
    use_model(error)
    body = chat(client, baya_headers, "Explique", simulation_id=harvest_260)
    assert body["outcome"] == "fallback" and "7" in body["text"]


def test_no_consent_uses_templates(client, baya_headers, harvest_260, use_model):
    model = use_model(say("Bonjour"))
    body = chat(client, baya_headers, "Explique", simulation_id=harvest_260)
    assert body["used_llm"] is False and model.calls == 0


def test_money_action_refused_without_llm_call(client, baya_headers, consent, use_model):
    model = use_model(say("ok"))
    for message in ("envoie 50 DT à Sami", "حول 50 دينار"):
        body = chat(client, baya_headers, message)
        assert body["outcome"] == "refused"
    assert model.calls == 0


def test_spending_question_needs_wallet_consent(client, baya_headers, consent, use_model):
    model = use_model(say("ok"))
    body = chat(client, baya_headers, "combien j'ai dépensé ce mois ?")
    assert body["outcome"] == "consent_needed" and model.calls == 0


def test_transfer_simulation_locked(client, baya_headers, consent, use_model):
    use_model(say("ok"))
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": "olive_season_transfer"},
                      headers=baya_headers).json()
    r = client.post(f"{BASE}/mentor/chat", json={"message": "aide", "simulation_id": sim["simulation_id"]},
                    headers=baya_headers)
    assert r.status_code == 403 and r.json()["detail"]["code"] == "independent_challenge"


def test_other_users_simulation_404(client, baya_headers, amine_headers, harvest_260):
    r = client.post(f"{BASE}/mentor/chat", json={"message": "aide", "simulation_id": harvest_260},
                    headers=amine_headers)
    assert r.status_code == 404


def test_mentor_on_open_simulation_marks_assisted(client, baya_headers, session, use_model):
    from autonomy.models import Attempt

    use_model(say("ok"))
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": "harvest_income"}, headers=baya_headers).json()
    chat(client, baya_headers, "aide", simulation_id=sim["simulation_id"])
    session.expire_all()
    assert session.scalars(select(Attempt)).one().assisted is True


def test_hint_mode_counts_hint(client, baya_headers, consent, session, use_model):
    from autonomy.models import Attempt

    sim = client.post(f"{BASE}/simulations", json={"scenario_id": "harvest_income"}, headers=baya_headers).json()
    use_model(call("request_hint", {"simulation_id": sim["simulation_id"]}),
              say("Que se passe-t-il quand la récolte est finie ?"))
    body = chat(client, baya_headers, "un indice ?", mode="hint", simulation_id=sim["simulation_id"])
    assert body["outcome"] == "answer"
    session.expire_all()
    attempt = session.scalars(select(Attempt)).one()
    assert attempt.hints_used == 1 and attempt.assisted is True


def test_suggested_actions_returned(client, baya_headers, consent, use_model):
    use_model(call("suggest_activity", {"kind": "lesson", "target_id": "rule_plan_big_moments", "why": "objectif"}),
              say("Je vous propose la leçon sur l'épargne."))
    body = chat(client, baya_headers, "Que faire ensuite ?")
    assert body["suggested_actions"] == [{"kind": "lesson", "target_id": "rule_plan_big_moments", "why": "objectif"}]


def test_interaction_log_has_no_text(client, baya_headers, consent, session, use_model):
    from autonomy.models import MentorInteraction

    use_model(say("Bonjour, je suis là pour apprendre avec vous."))
    chat(client, baya_headers, "secret message 42")
    session.expire_all()
    row = session.scalars(select(MentorInteraction)).one()
    assert "secret" not in str(vars(row)) and row.outcome == "answer" and row.used_llm is True


def test_conversation_memory_keeps_history(client, baya_headers, consent, use_model):
    model = use_model(say("Bonjour !"), say("Encore bonjour !"))
    chat(client, baya_headers, "salut", conversation_id="c1")
    chat(client, baya_headers, "re", conversation_id="c1")
    assert model.calls == 2


def test_status_reports_configuration(client, baya_headers):
    body = client.get(f"{BASE}/mentor/status", headers=baya_headers).json()
    assert body == {"llm_configured": False, "model": None, "consent": False, "keys_configured": 0, "keys_available": 0,
                    "keys_resting": 0, "keys_disabled": 0, "next_key_in_s": None,
                    "derja_renderer": "groq", "provider": "groq"}


def test_tool_call_written_as_text_is_rejected(client, baya_headers, consent, use_model):
    model = use_model(say('Essayez encore. suggest_activity({"kind":"scenario","target_id":"harvest_income"})'),
                      say("Essayez encore avec une dépense plus basse."))
    body = chat(client, baya_headers, "Que faire ?")
    assert body["outcome"] == "answer" and "suggest_activity" not in body["text"] and model.calls == 2
