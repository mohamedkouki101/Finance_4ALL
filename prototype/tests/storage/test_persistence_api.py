"""B1 — with a database, consent and feedback survive a backend restart."""
import os
from datetime import date

import pytest
from fastapi.testclient import TestClient

from api_gateway.app.config import Settings
from api_gateway.app.main import create_app

PG_URL = os.environ.get("FINFORALL_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not PG_URL, reason="FINFORALL_TEST_DATABASE_URL not set")
BAYA = {"Authorization": "Bearer tok-baya"}


def fresh_app():
    settings = Settings(demo_tokens={"tok-baya": "baya"}, database_url=PG_URL)
    return TestClient(create_app(settings, today=lambda: date(2026, 12, 5)))


@pytest.fixture(autouse=True)
def clean_db():
    from storage.db import Database
    from storage.migrate import migrate

    db = Database(PG_URL)
    migrate(db)
    db.wipe_app_tables()


def test_consent_and_feedback_survive_a_restart():
    first = fresh_app()
    first.post("/api/v1/consents", json={"purpose": "insurance_personalization", "granted": True}, headers=BAYA)
    first.post("/api/v1/insurance/feedback", json={"product_type": "accident_travel", "value": "not_for_me"}, headers=BAYA)

    restarted = fresh_app()
    consents = restarted.get("/api/v1/consents", headers=BAYA).json()["items"]
    assert any(c["purpose"] == "insurance_personalization" and c["granted"] for c in consents)
    hidden = restarted.get("/api/v1/insurance/feedback", headers=BAYA).json()["items"]
    assert [h["product_type"] for h in hidden] == ["accident_travel"]


def test_idempotency_key_survives_a_restart():
    body = {"purpose": "insurance_personalization", "granted": True}
    fresh_app().post("/api/v1/consents", json=body, headers={**BAYA, "Idempotency-Key": "k1"})
    r = fresh_app().post("/api/v1/consents", json={**body, "granted": False}, headers={**BAYA, "Idempotency-Key": "k1"})
    assert r.status_code == 409
