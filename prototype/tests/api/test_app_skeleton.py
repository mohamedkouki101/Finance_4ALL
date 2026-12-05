"""0.4 — FastAPI skeleton: /health, auth, error envelope, idempotency."""
import pytest
from fastapi.testclient import TestClient

from api_gateway.app.config import Settings
from api_gateway.app.main import create_app
from api_gateway.app.middleware.idempotency import IdempotencyConflict, IdempotencyStore

TOKENS = {"tok-baya": "baya", "tok-producer": "producer"}


@pytest.fixture
def client():
    return TestClient(create_app(Settings(demo_tokens=TOKENS)))


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_health_is_public_and_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_me_requires_a_token(client):
    r = client.get("/api/v1/me")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"


def test_me_rejects_an_unknown_token(client):
    assert client.get("/api/v1/me", headers=auth("nope")).status_code == 401


def test_me_returns_the_user_from_the_token(client):
    r = client.get("/api/v1/me", headers=auth("tok-baya"))
    assert r.status_code == 200
    assert r.json()["user_id"] == "baya"


def test_client_supplied_user_id_is_ignored(client):
    r = client.get("/api/v1/me?user_id=producer", headers={**auth("tok-baya"), "X-User-Id": "producer"})
    assert r.json()["user_id"] == "baya"


def test_unknown_route_uses_the_error_envelope(client):
    r = client.get("/api/v1/does-not-exist")
    assert r.status_code == 404
    assert set(r.json()["error"]) >= {"code", "message"}


def test_no_tokens_configured_means_nobody_gets_in():
    c = TestClient(create_app(Settings(demo_tokens={})))
    assert c.get("/api/v1/me", headers=auth("tok-baya")).status_code == 401


# --- idempotency store (used by retryable writes such as consents) ----------

def test_same_key_same_body_returns_the_first_result_without_running_again():
    store, calls = IdempotencyStore(), []
    run = lambda: calls.append(1) or {"ok": len(calls)}
    first = store.run("baya", "k1", {"a": 1}, run)
    second = store.run("baya", "k1", {"a": 1}, run)
    assert first == second == {"ok": 1}
    assert len(calls) == 1


def test_same_key_different_body_is_a_conflict():
    store = IdempotencyStore()
    store.run("baya", "k1", {"a": 1}, lambda: "x")
    with pytest.raises(IdempotencyConflict):
        store.run("baya", "k1", {"a": 2}, lambda: "y")


def test_keys_are_scoped_per_user():
    store = IdempotencyStore()
    assert store.run("baya", "k1", {}, lambda: "baya") == "baya"
    assert store.run("producer", "k1", {}, lambda: "producer") == "producer"
