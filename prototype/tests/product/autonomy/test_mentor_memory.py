"""I2: conversation memory is keyed so that one user's threads can never collide with another's."""
import pytest
from agent_fakes import ScriptedChatModel, say

BASE = "/api/v1/autonomy"


@pytest.mark.parametrize("conversation_id", ["a:b", "x/y", "has space", ""])
def test_conversation_id_charset_enforced(client, baya_headers, conversation_id):
    r = client.post(f"{BASE}/mentor/chat", json={"message": "salut", "conversation_id": conversation_id},
                    headers=baya_headers)
    assert r.status_code == 422


def test_thread_keys_cannot_collide():
    from autonomy.agent.service import thread_key

    assert thread_key("a:b", "c") != thread_key("a", "b:c")
    assert thread_key("bay", "c1") != thread_key("baya", "c1")


def test_forget_user_is_exact(client, baya_headers, monkeypatch):
    from autonomy.agent import service

    client.post(f"{BASE}/consents", json={"scope": "aut.ai_mentor.external_llm"}, headers=baya_headers)
    monkeypatch.setattr(service, "get_chat_model", lambda: ScriptedChatModel(script=[say("Bonjour à vous.")]))
    client.post(f"{BASE}/mentor/chat", json={"message": "salut", "conversation_id": "c1"}, headers=baya_headers)
    key = service.thread_key("baya", "c1")
    assert key in service.memory_threads()
    service.forget_user("bay")
    assert key in service.memory_threads()
    service.forget_user("baya")
    assert key not in service.memory_threads()
