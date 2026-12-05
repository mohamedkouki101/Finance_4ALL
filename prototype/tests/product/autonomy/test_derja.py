import httpx
import pytest
from agent_fakes import ScriptedChatModel, call, say

BASE = "/api/v1/autonomy"


class FakeRenderer:
    name = "fake"

    def __init__(self, fn):
        self.fn, self.calls, self.glossary = fn, 0, None

    def render(self, text, *, glossary):
        self.calls += 1
        self.glossary = glossary
        return self.fn(text)


@pytest.fixture
def setup(client, baya_headers, monkeypatch):
    """Derja user with consent, a submitted harvest simulation, a scripted model and a fake renderer."""
    from autonomy.agent import derja, service

    def _setup(render_fn, language="tn", answer="ينقص المال في الشهر 7 مع إنفاق 260.000 DT."):
        client.patch(f"{BASE}/me", json={"language": language}, headers=baya_headers)
        client.post(f"{BASE}/consents", json={"scope": "aut.ai_mentor.external_llm"}, headers=baya_headers)
        sim = client.post(f"{BASE}/simulations", json={"scenario_id": "harvest_income"}, headers=baya_headers).json()
        client.post(f"{BASE}/simulations/{sim['simulation_id']}/submit",
                    json={"decisions": {"monthly_spend": "260.000"}, "reason_ids": []}, headers=baya_headers)
        model = ScriptedChatModel(script=[call("get_simulation_result", {"simulation_id": sim["simulation_id"]}),
                                          say(answer)])
        renderer = FakeRenderer(render_fn)
        monkeypatch.setattr(service, "get_chat_model", lambda: model)
        monkeypatch.setattr(derja, "get_derja_renderer", lambda: renderer)
        return sim["simulation_id"], renderer

    return _setup


def ask(client, headers, message, sim_id=None):
    body = {"message": message, **({"simulation_id": sim_id} if sim_id else {})}
    r = client.post(f"{BASE}/mentor/chat", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_tn_routes_through_renderer(client, baya_headers, setup):
    sim_id, renderer = setup(lambda t: "الفلوس تنقص في الشهر 7 كي تصرف 260.000 DT.")
    body = ask(client, baya_headers, "علاش الفلوس تنقص؟", sim_id)
    assert body["language_rendered"] == "tn" and body["experimental"] is True
    assert body["derja_status"] == "derja" and body["text"].startswith("الفلوس") and renderer.calls == 1


def test_renderer_changing_number_falls_back(client, baya_headers, setup):
    sim_id, _ = setup(lambda t: "الفلوس تنقص في الشهر 8 كي تصرف 260.000 DT.")
    body = ask(client, baya_headers, "علاش؟", sim_id)
    assert body["derja_status"] == "fallback_ar" and body["language_rendered"] == "ar"
    assert "الشهر 7" in body["text"] and "8" not in body["text"]


def test_renderer_dropping_number_falls_back(client, baya_headers, setup):
    sim_id, _ = setup(lambda t: "الفلوس تنقص في الشهر 7.")
    assert ask(client, baya_headers, "علاش؟", sim_id)["derja_status"] == "fallback_ar"


def test_renderer_unavailable_falls_back(client, baya_headers, setup):
    from autonomy.agent.derja import DerjaUnavailable

    def boom(_):
        raise DerjaUnavailable("down")

    sim_id, _ = setup(boom)
    body = ask(client, baya_headers, "علاش؟", sim_id)
    assert body["derja_status"] == "fallback_ar" and "260.000" in body["text"]


def test_refusal_and_handoff_have_derja_templates(client, baya_headers, setup):
    from autonomy.agent.templates import NEED_SPENDING_CONSENT, REFUSAL

    _, renderer = setup(lambda t: t)
    refused = ask(client, baya_headers, "ab3ath 20 dt l sami")
    handoff = ask(client, baya_headers, "9adech sraft el chhar hedha")
    assert refused["text"] == REFUSAL["tn"] and handoff["text"] == NEED_SPENDING_CONSENT["tn"]
    assert refused["language_rendered"] == "tn" and renderer.calls == 0


def test_glossary_passed_to_renderer(client, baya_headers, setup):
    sim_id, renderer = setup(lambda t: "الفلوس تنقص في الشهر 7 كي تصرف 260.000 DT.")
    ask(client, baya_headers, "علاش؟", sim_id)
    assert renderer.glossary["épargne"] == "التوفير"


@pytest.mark.parametrize("language", ["fr", "ar"])
def test_fr_and_ar_skip_renderer(client, baya_headers, setup, language):
    sim_id, renderer = setup(lambda t: t, language=language)
    body = ask(client, baya_headers, "Pourquoi ?", sim_id)
    assert renderer.calls == 0 and body["derja_status"] is None and body["experimental"] is False


def test_no_renderer_configured_falls_back(client, baya_headers, setup, monkeypatch):
    from autonomy.agent import derja

    sim_id, _ = setup(lambda t: t)
    monkeypatch.setattr(derja, "get_derja_renderer", lambda: None)
    assert ask(client, baya_headers, "علاش؟", sim_id)["derja_status"] == "fallback_ar"


def test_groq_renderer_uses_key_pool_without_tools():
    from langchain_core.messages import AIMessage

    from autonomy.agent.derja.groq_renderer import GroqDerjaRenderer
    from autonomy.agent.keys import KeyPool, RotatingChatModel

    seen = {}

    class Model:
        def __init__(self, key):
            pass

        def invoke(self, messages):
            seen["prompt"] = messages[0].content
            return AIMessage(content="  نص بالتونسي 7  ")

    renderer = GroqDerjaRenderer(RotatingChatModel(KeyPool(["k"]), Model))
    assert renderer.render("نص 7", glossary={"épargne": "التوفير"}) == "نص بالتونسي 7"
    assert "التوفير" in seen["prompt"] and "number" in seen["prompt"].lower()


def test_ollama_renderer_calls_chat_api():
    from autonomy.agent.derja import DerjaUnavailable
    from autonomy.agent.derja.ollama_renderer import OllamaDerjaRenderer

    def handler(request):
        assert request.url.path == "/api/chat"
        return httpx.Response(200, json={"message": {"content": "نص 7"}})

    r = OllamaDerjaRenderer("http://ollama.test", "tunchat", transport=httpx.MockTransport(handler))
    assert r.render("x 7", glossary={}) == "نص 7"
    down = OllamaDerjaRenderer("http://ollama.test", "tunchat",
                               transport=httpx.MockTransport(lambda req: httpx.Response(500)))
    with pytest.raises(DerjaUnavailable):
        down.render("x", glossary={})


def test_glossary_file_loads_fr_and_concepts():
    from autonomy.agent.derja import load_glossary

    g = load_glossary()
    assert g["crédit"] == "الكريدي" and g["arnaque"] == "تحيل" and len(g) >= 10


def test_tn_without_consent_never_calls_renderer(client, baya_headers, monkeypatch):
    """C1: Derja rendering may use an external LLM, so it needs the same consent as the mentor."""
    from autonomy.agent import derja

    renderer = FakeRenderer(lambda t: "نص")
    monkeypatch.setattr(derja, "get_derja_renderer", lambda: renderer)
    client.patch(f"{BASE}/me", json={"language": "tn"}, headers=baya_headers)
    body = ask(client, baya_headers, "شنوة الميزانية؟")
    assert renderer.calls == 0
    assert body["derja_status"] == "fallback_ar"
    assert body["used_llm"] is False
