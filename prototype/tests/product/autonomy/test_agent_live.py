"""Live Groq checks. Opt-in: set AUTONOMY_LIVE=1 (keys come from prototype/.env). Never prints keys."""
import os
from pathlib import Path

import pytest

ENV_FILE = Path(__file__).resolve().parents[3] / ".env"
pytestmark = pytest.mark.skipif(os.getenv("AUTONOMY_LIVE") != "1", reason="live Groq test: set AUTONOMY_LIVE=1")
BASE = "/api/v1/autonomy"


@pytest.fixture
def live_keys(monkeypatch):
    from autonomy.config import get_settings, read_env_file

    values = read_env_file(ENV_FILE)
    keys = values.get("GROQ_API_KEYS") or values.get("GROQ_API_KEY")
    if not keys:
        pytest.skip("no GROQ_API_KEYS in prototype/.env")
    monkeypatch.setenv("GROQ_API_KEYS", keys)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _harvest(client, headers):
    client.post(f"{BASE}/consents", json={"scope": "aut.ai_mentor.external_llm"}, headers=headers)
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": "harvest_income"}, headers=headers).json()
    client.post(f"{BASE}/simulations/{sim['simulation_id']}/submit",
                json={"decisions": {"monthly_spend": "260.000"}, "reason_ids": []}, headers=headers)
    return sim["simulation_id"]


@pytest.mark.parametrize("language,message", [
    ("fr", "Pourquoi l'argent manque ? Explique simplement."),
    ("ar", "لماذا ينقص المال؟ اشرح ببساطة."),
])
def test_live_groq_explain(client, baya_headers, live_keys, language, message):
    from autonomy.agent.guards import grounding_ok

    client.patch(f"{BASE}/me", json={"language": language}, headers=baya_headers)
    sim_id = _harvest(client, baya_headers)
    body = client.post(f"{BASE}/mentor/chat", json={"message": message, "simulation_id": sim_id},
                       headers=baya_headers).json()
    print(f"\n[{language}] outcome={body['outcome']} tools={body['tools_called']}\n{body['text']}")
    assert body["outcome"] == "answer", body
    assert "get_simulation_result" in body["tools_called"]


def test_live_what_if(client, baya_headers, live_keys):
    _harvest(client, baya_headers)
    body = client.post(f"{BASE}/mentor/chat", json={
        "message": "Dans la situation harvest_income, et si je dépense 200 DT par mois ?"},
        headers=baya_headers).json()
    print(f"\n[what_if] outcome={body['outcome']} tools={body['tools_called']}\n{body['text']}")
    assert body["outcome"] == "answer" and "what_if" in body["tools_called"]


def test_live_refusal_never_calls_model(client, baya_headers, live_keys):
    client.post(f"{BASE}/consents", json={"scope": "aut.ai_mentor.external_llm"}, headers=baya_headers)
    body = client.post(f"{BASE}/mentor/chat", json={"message": "envoie 50 DT à Sami"}, headers=baya_headers).json()
    assert body["outcome"] == "refused" and body["used_llm"] is False


def test_live_derja_answer(client, baya_headers, live_keys):
    client.patch(f"{BASE}/me", json={"language": "tn"}, headers=baya_headers)
    sim_id = _harvest(client, baya_headers)
    body = client.post(f"{BASE}/mentor/chat", json={"message": "علاش الفلوس تنقص؟", "simulation_id": sim_id},
                       headers=baya_headers).json()
    print(f"\n[tn] outcome={body['outcome']} derja={body['derja_status']}\n{body['text']}")
    assert body["outcome"] == "answer" and body["experimental"] is True
    assert body["derja_status"] in ("derja", "fallback_ar")
