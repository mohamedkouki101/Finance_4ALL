"""Live findings (2026-12-05): with all Groq keys resting after a burst, the mentor silently answered from a
template, which looked "prewritten". The reply must say why, and the status must show resting keys. Also seen
live: the model wrote a JSON field name (max_safe_monthly_spend) to the learner."""
import pytest
from agent_fakes import ScriptedChatModel, call, say

BASE = "/api/v1/autonomy"
LLM_SCOPE = "aut.ai_mentor.external_llm"


def chat(client, headers, message="Explique-moi le crédit"):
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


def test_all_keys_resting_says_ai_busy(client, baya_headers, use_model):
    from autonomy.agent.keys import AllKeysUnavailable
    from autonomy.agent.templates import LLM_BUSY

    client.post(f"{BASE}/consents", json={"scope": LLM_SCOPE}, headers=baya_headers)
    use_model(AllKeysUnavailable("no Groq key available (7 configured)"))
    body = chat(client, baya_headers)
    assert body["outcome"] == "fallback" and body["used_llm"] is False
    assert body["fallback_reason"] == "llm_busy"
    assert body["text"].startswith(LLM_BUSY["fr"]) and "hors-ligne" not in body["text"]


def test_provider_error_reason(client, baya_headers, use_model):
    client.post(f"{BASE}/consents", json={"scope": LLM_SCOPE}, headers=baya_headers)
    use_model(TimeoutError("slow"))
    assert chat(client, baya_headers)["fallback_reason"] == "llm_error"


def test_no_consent_reason(client, baya_headers, use_model):
    use_model(say("jamais appelé"))
    assert chat(client, baya_headers)["fallback_reason"] == "no_consent"


def test_no_key_reason(client, baya_headers, monkeypatch):
    from autonomy.agent import service

    client.post(f"{BASE}/consents", json={"scope": LLM_SCOPE}, headers=baya_headers)
    monkeypatch.setattr(service, "get_chat_model", lambda: None)
    assert chat(client, baya_headers)["fallback_reason"] == "no_llm"


def test_answer_has_no_fallback_reason(client, baya_headers, use_model):
    client.post(f"{BASE}/consents", json={"scope": LLM_SCOPE}, headers=baya_headers)
    use_model(say("Un crédit coûte plus que le prix affiché : regardez le coût total."))
    body = chat(client, baya_headers)
    assert body["outcome"] == "answer" and body["fallback_reason"] is None


def test_field_name_leak_is_corrected(client, baya_headers, use_model):
    client.post(f"{BASE}/consents", json={"scope": LLM_SCOPE}, headers=baya_headers)
    model = use_model(call("get_my_progress", {}),
                      say("Restez sous le max_safe_monthly_spend indiqué."),
                      say("Restez sous le montant sûr indiqué par le simulateur."))
    body = chat(client, baya_headers)
    assert body["outcome"] == "answer" and "max_safe" not in body["text"] and model.calls == 3


def test_leaks_field_names_unit():
    from autonomy.agent.guards import leaks_field_names

    results = [{"tool": "x", "output": {"max_safe_monthly_spend": "150.000 DT", "first_shortfall_month": 7}}]
    assert leaks_field_names("gardez le max_safe_monthly_spend", results)
    assert not leaks_field_names("gardez le montant sûr de 150.000 DT", results)


def test_pool_reports_resting_and_next_free():
    from autonomy.agent.keys import KeyPool

    t = [1000.0]
    pool = KeyPool(["a", "b", "c"], clock=lambda: t[0])
    pool.rest(0, 30)
    pool.rest(1, 90)
    pool.disable(2)
    assert pool.counts() == {"available": 0, "resting": 2, "disabled": 1}
    assert pool.seconds_until_next() == 30
    t[0] += 31
    assert pool.seconds_until_next() == 0 and pool.counts()["available"] == 1


def test_status_shows_resting_counts(client, baya_headers, monkeypatch):
    from autonomy.config import get_settings

    monkeypatch.setenv("GROQ_API_KEYS", "gsk_a,gsk_b")
    get_settings.cache_clear()
    try:
        body = client.get(f"{BASE}/mentor/status", headers=baya_headers).json()
    finally:
        get_settings.cache_clear()
    assert body["keys_resting"] == 0 and body["keys_disabled"] == 0 and body["next_key_in_s"] == 0
