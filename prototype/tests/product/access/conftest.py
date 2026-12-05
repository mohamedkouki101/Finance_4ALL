"""Fixtures for dimension 1 (Access: USSD + access preferences). Temp SQLite DB, synthetic personas."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[3] / "backend"
for p in (BACKEND, BACKEND / "product-services"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

GATEWAY = "test-ussd-gateway"
BAYA, SAMI, AMINE = "+21698123456", "+21650111222", "+21622333444"


@pytest.fixture(autouse=True)
def access_env(tmp_path, monkeypatch):
    monkeypatch.setenv("FINFORALL_ENV", "dev")
    monkeypatch.setenv("FINFORALL_DEV_TOKENS", "tok-baya:baya,tok-sami:sami,tok-nour:nour")
    monkeypatch.setenv("USSD_GATEWAY_TOKEN", GATEWAY)
    import access.config
    import access.db
    import ussd
    import ussd.config

    ussd.config.get_settings.cache_clear()
    access.config.get_settings.cache_clear()
    url = f"sqlite:///{tmp_path / 'access.db'}"
    ussd.configure(url)
    ussd.init_db()
    access.db.configure(url)
    access.db.init_db()
    ussd.set_ledger(ussd.SimulatedLedger())
    ussd.hooks.reset()
    access.hooks.reset()
    with ussd.session_scope() as s:
        ussd.seed_demo(s)
    yield
    ussd.hooks.reset()
    access.hooks.reset()
    ussd.set_ledger(ussd.SimulatedLedger())
    ussd.db.get_engine().dispose()
    access.db.get_engine().dispose()
    ussd.config.get_settings.cache_clear()
    access.config.get_settings.cache_clear()


@pytest.fixture
def client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import access
    import ussd

    app = FastAPI()
    app.include_router(ussd.router)
    app.include_router(ussd.simulator_router)
    app.include_router(access.router)
    return TestClient(app)


class _Phone:
    """Drives one USSD session like an aggregator: ``dial()``, then ``press("1")`` ..."""

    def __init__(self, client, phone, session_id):
        self.client, self.phone, self.session_id, self.path = client, phone, session_id, []

    def post(self, text, token=GATEWAY):
        headers = {"X-USSD-Gateway-Token": token} if token else {}
        return self.client.post("/api/v1/ussd", headers=headers, data={
            "sessionId": self.session_id, "serviceCode": "*123#", "phoneNumber": self.phone, "text": text})

    def dial(self):
        self.path = []
        return self._reply(self.post(""))

    def press(self, *inputs):
        reply = None
        for value in inputs:
            self.path.append(value)
            reply = self._reply(self.post("*".join(self.path)))
        return reply

    @staticmethod
    def _reply(r):
        assert r.status_code == 200, r.text
        assert r.headers["content-type"].startswith("text/plain")
        return r.text


@pytest.fixture
def phone(client):
    """Factory: ``phone(BAYA)`` -> a fresh USSD session for that number."""
    n = {"i": 0}

    def make(number, session_id=None):
        n["i"] += 1
        return _Phone(client, number, session_id or f"ATUid_test{n['i']}")
    return make


@pytest.fixture
def events():
    """Captures the transaction events the USSD module emits (dimension 4 shape)."""
    import ussd

    got: list[dict] = []
    ussd.hooks.set_event_sink(got.append)
    return got


@pytest.fixture
def numbers():
    from types import SimpleNamespace

    return SimpleNamespace(baya=BAYA, sami=SAMI, amine=AMINE, gateway=GATEWAY, pin="1357",
                           h={u: {"Authorization": f"Bearer tok-{u}"} for u in ("baya", "sami", "nour")})
