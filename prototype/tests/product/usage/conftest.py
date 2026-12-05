"""Fixtures for dimension 2 (escrow + rewards). Self-contained: temp SQLite DB, synthetic users."""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

PRODUCT_SERVICES = Path(__file__).resolve().parents[3] / "backend" / "product-services"
sys.path.insert(0, str(PRODUCT_SERVICES))

USAGE_INTERNAL = "test-usage-internal"


@pytest.fixture(autouse=True)
def usage_env(tmp_path, monkeypatch):
    monkeypatch.setenv("FINFORALL_ENV", "dev")
    monkeypatch.setenv("FINFORALL_DEV_TOKENS", "tok-baya:baya,tok-amine:amine,tok-sami:sami")
    monkeypatch.setenv("ESCROW_INTERNAL_TOKEN", USAGE_INTERNAL)
    monkeypatch.setenv("REWARDS_INTERNAL_TOKEN", USAGE_INTERNAL)
    import escrow.config
    import escrow.db
    import rewards.config
    import rewards.db
    from escrow import hooks as esc_hooks
    from rewards import hooks as rwd_hooks

    for mod in (escrow, rewards):
        getattr(mod, "config").get_settings.cache_clear()
    url = f"sqlite:///{tmp_path / 'usage.db'}"
    escrow.db.configure(url)
    escrow.db.init_db()
    rewards.db.configure(url)
    rewards.db.init_db()
    esc_hooks.reset()
    rwd_hooks.reset()
    yield
    esc_hooks.reset()
    rwd_hooks.reset()
    escrow.db.get_engine().dispose()
    rewards.db.get_engine().dispose()
    for mod in (escrow, rewards):
        getattr(mod, "config").get_settings.cache_clear()


@pytest.fixture
def client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import escrow
    import rewards

    app = FastAPI()
    app.include_router(escrow.router)
    app.include_router(rewards.router)
    return TestClient(app)


@pytest.fixture
def outbox():
    """Captures notifications sent by both modules."""
    from escrow import hooks as esc_hooks
    from rewards import hooks as rwd_hooks

    sent: list[dict] = []
    esc_hooks.set_notifier(lambda uid, title, body, key, data: sent.append(
        {"user": uid, "type": "escrow_update", "title": title, "body": body, "key": key}))
    rwd_hooks.set_notifier(lambda uid, ntype, title, body, key, data: sent.append(
        {"user": uid, "type": ntype, "title": title, "body": body, "key": key}))
    return sent


H = {u: {"Authorization": f"Bearer tok-{u}"} for u in ("baya", "amine", "sami")}
INTERNAL = {"X-Internal-Token": USAGE_INTERNAL}
WHEN = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)  # Wednesday, ISO week 2026-W49

_n = {"n": 0}


def txn(**kw):
    from rewards import TransactionEvent

    _n["n"] += 1
    data = dict(event_id=f"evt-{_n['n']}", txn_id=f"txn-{_n['n']}", user_id="baya", direction="debit",
                txn_type="merchant_payment", amount=Decimal("12.500"), status="completed", occurred_at=WHEN)
    data.update(kw)
    return TransactionEvent(**data)


def behavior(kind, ref=None, user="baya", when=WHEN, module="test"):
    from rewards import BehaviorEvent

    _n["n"] += 1
    return BehaviorEvent(event_id=f"beh-{_n['n']}", user_id=user, kind=kind, ref=ref, occurred_at=when,
                         source_module=module)


# Exposed as fixtures (never `import conftest`: other teams have their own conftest.py after the merge).
@pytest.fixture
def u():
    """Helpers: u.h[user] auth headers, u.internal, u.txn(...), u.behavior(...), u.when."""
    from types import SimpleNamespace

    return SimpleNamespace(h=H, internal=INTERNAL, txn=txn, behavior=behavior, when=WHEN)


@pytest.fixture
def order(client, u):
    """Factory: a protected purchase created by the seller (amine) and joined by the buyer (baya)."""
    def make(amount="320.000", delivery_days=7, join=True):
        r = client.post("/api/v1/escrow", headers=u.h["amine"], json={
            "creator_role": "seller", "title": "Sac en cuir (synthetic)", "amount": amount,
            "seller_label": "Boutique Amine (synthetic)", "delivery_days": delivery_days})
        assert r.status_code == 201, r.text
        o = r.json()
        if join:
            j = client.post("/api/v1/escrow/join", headers=u.h["baya"],
                            json={"reference": o["reference"], "invite_code": o["invite_code"]})
            assert j.status_code == 200, j.text
            o = j.json()
        return o
    return make


@pytest.fixture
def act(client, u):
    def do(order_id, user, action, **extra):
        return client.post(f"/api/v1/escrow/{order_id}/transition", headers=u.h[user],
                           json={"action": action, **extra})
    return do
