"""Fixtures for dimension 4 (notifications + spending thresholds). Self-contained: SQLite temp DB."""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

PRODUCT_SERVICES = Path(__file__).resolve().parents[3] / "backend" / "product-services"
sys.path.insert(0, str(PRODUCT_SERVICES))

INTERNAL = "test-internal-token"


@pytest.fixture(autouse=True)
def ntf_env(tmp_path, monkeypatch):
    monkeypatch.setenv("FINFORALL_ENV", "dev")
    monkeypatch.setenv("NOTIFICATIONS_DEV_TOKENS", "tok-baya:baya,tok-amine:amine")
    monkeypatch.setenv("NOTIFICATIONS_INTERNAL_TOKEN", INTERNAL)
    from notifications import config, db

    config.get_settings.cache_clear()
    db.configure(f"sqlite:///{tmp_path / 'ntf.db'}")
    db.init_db()
    yield
    db.get_engine().dispose()
    config.get_settings.cache_clear()


@pytest.fixture
def client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from notifications import router

    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


@pytest.fixture
def session():
    from notifications.db import session_scope

    with session_scope() as s:
        yield s


BAYA = {"Authorization": "Bearer tok-baya"}
AMINE = {"Authorization": "Bearer tok-amine"}
INTERNAL_HEADERS = {"X-Internal-Token": INTERNAL}

_counter = {"n": 0}


def make_event(**overrides):
    from notifications import TransactionEvent

    _counter["n"] += 1
    n = _counter["n"]
    data = {
        "event_id": f"evt-{n}",
        "txn_id": f"txn-{n}",
        "user_id": "baya",
        "direction": "debit",
        "txn_type": "merchant_payment",
        "amount": Decimal("10.000"),
        "status": "completed",
        # Wednesday 2026-12-02 10:00 Tunis time
        "occurred_at": datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc),
        "category": "groceries",
        "counterparty_label": "Épicerie (synthetic)",
        "source": "synthetic",
        "simulated": True,
    }
    data.update(overrides)
    return TransactionEvent(**data)


@pytest.fixture
def ev():
    """Factory for synthetic transaction events."""
    return make_event


@pytest.fixture
def hdr():
    return {"baya": BAYA, "amine": AMINE, "internal": INTERNAL_HEADERS}
