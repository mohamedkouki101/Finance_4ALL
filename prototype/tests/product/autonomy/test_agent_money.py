import json

import pytest
from agent_fakes import ScriptedChatModel, call, say

BASE = "/api/v1/autonomy"
LLM_SCOPE = "aut.ai_mentor.external_llm"
MONEY_SCOPE = "aut.personalize.spending_summary"


def grant(client, headers, *scopes):
    for s in scopes:
        client.post(f"{BASE}/consents", json={"scope": s}, headers=headers)


def chat(client, headers, message):
    r = client.post(f"{BASE}/mentor/chat", json={"message": message}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def use_model(monkeypatch):
    def _use(*script):
        from autonomy.agent import service

        model = ScriptedChatModel(script=list(script))
        monkeypatch.setattr(service, "get_chat_model", lambda: model)
        return model

    return _use


def test_own_spending_without_consent_asks_consent(client, baya_headers, use_model):
    from autonomy.agent.templates import NEED_SPENDING_CONSENT

    grant(client, baya_headers, LLM_SCOPE)
    model = use_model(say("ok"))
    body = chat(client, baya_headers, "combien j'ai dépensé ce mois ?")
    assert body["outcome"] == "consent_needed" and body["text"] == NEED_SPENDING_CONSENT["fr"]
    assert model.calls == 0


def test_own_spending_with_consents_uses_summary_tool(client, baya_headers, use_model):
    grant(client, baya_headers, LLM_SCOPE, MONEY_SCOPE)
    model = use_model(call("get_my_spending_summary", {"period": "month", "offset": 1}),
                      say("Le mois dernier, vos dépenses sont détaillées par catégorie."))
    body = chat(client, baya_headers, "combien j'ai dépensé le mois dernier ?")
    assert body["outcome"] == "answer" and body["tools_called"] == ["get_my_spending_summary"]
    assert "simulated" in body["data_labels"]


def test_own_spending_without_llm_gives_deterministic_summary(client, baya_headers):
    grant(client, baya_headers, MONEY_SCOPE)
    body = chat(client, baya_headers, "combien j'ai dépensé ce mois ?")
    assert body["outcome"] == "fallback" and body["used_llm"] is False
    assert "DT" in body["text"]


def test_money_tool_has_no_counterparty(session, client, baya_headers):
    from autonomy.agent.tools import build_tools

    grant(client, baya_headers, MONEY_SCOPE)
    tools = {t.name: t for t in build_tools(session, "baya", {"language": "fr", "suggested_actions": []})}
    text = json.dumps([tools["get_my_spending_summary"].invoke({"period": "month", "offset": 1}),
                       tools["get_my_debrief"].invoke({})], ensure_ascii=False)
    for secret in ("Ferme Ben Salah", "syn-baya", "counterparty"):
        assert secret not in text
    assert "by_category" in text


def test_money_tool_without_consent_errors(session):
    from autonomy.agent.tools import build_tools

    tools = {t.name: t for t in build_tools(session, "baya", {"language": "fr", "suggested_actions": []})}
    assert "consent_required" in str(tools["get_my_spending_summary"].invoke({}))


def test_money_action_still_refused(client, baya_headers, use_model):
    grant(client, baya_headers, LLM_SCOPE, MONEY_SCOPE)
    model = use_model(say("ok"))
    assert chat(client, baya_headers, "envoie 50 DT à Sami")["outcome"] == "refused" and model.calls == 0


def test_goals_tool(session, client, baya_headers):
    from autonomy.agent.tools import build_tools

    client.post(f"{BASE}/goals", json={"label": "Moto", "target": "900.000"}, headers=baya_headers)
    tools = {t.name: t for t in build_tools(session, "baya", {"language": "fr", "suggested_actions": []})}
    out = tools["get_my_goals"].invoke({})
    assert out["goals"][0]["target"] == "900.000"


def test_money_fallback_uses_category_names_not_codes():
    from autonomy.agent.templates import money_summary_text

    summary = {"period": {"start": "2026-11-01", "end": "2026-11-30"}, "coverage": {"insufficient_data": False},
               "actual": {"inflow": "100.000", "outflow": "60.000",
                          "by_category": [{"category": "family_support", "outflow": "50.000"}]}}
    assert "aide à la famille 50.000 DT" in money_summary_text("fr", summary)
    assert "مساعدة العائلة" in money_summary_text("tn", summary) and "family_support" not in money_summary_text("ar", summary)
