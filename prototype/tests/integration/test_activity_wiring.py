"""B2 wiring: which activity source the app uses, and the user → Fineract account map."""
import os

import pytest

from api_gateway.app.config import Settings
from api_gateway.app.main import ConfigError, create_app
from product_services.insurance.activity import FineractActivitySource, PersonaActivitySource

PG_URL = os.environ.get("FINFORALL_TEST_DATABASE_URL")


def test_personas_are_the_default_source(monkeypatch):
    monkeypatch.delenv("FINFORALL_ACTIVITY_SOURCE", raising=False)
    assert Settings.from_env().activity_source == "personas"
    assert isinstance(create_app(Settings()).state.fit.activity, PersonaActivitySource)


def test_env_selects_fineract(monkeypatch):
    monkeypatch.setenv("FINFORALL_ACTIVITY_SOURCE", "Fineract ")
    assert Settings.from_env().activity_source == "fineract"


def test_fineract_source_needs_a_database_for_the_account_map():
    with pytest.raises(ConfigError, match="FINFORALL_DATABASE_URL"):
        create_app(Settings(activity_source="fineract"))


def test_unknown_source_is_refused():
    with pytest.raises(ConfigError, match="FINFORALL_ACTIVITY_SOURCE"):
        create_app(Settings(activity_source="banana"))


@pytest.mark.skipif(not PG_URL, reason="FINFORALL_TEST_DATABASE_URL not set")
def test_fineract_source_is_wired_with_the_postgres_account_map(monkeypatch):
    from storage.db import Database
    from storage.migrate import migrate

    db = Database(PG_URL)
    migrate(db)
    db.wipe_app_tables()
    with db.connect() as conn:
        conn.execute("INSERT INTO user_account_map VALUES ('baya', 3, 7, now())")
    monkeypatch.setenv("FINERACT_USERNAME", "svc")
    monkeypatch.setenv("FINERACT_PASSWORD", "pw")
    activity = create_app(Settings(database_url=PG_URL, activity_source="fineract")).state.fit.activity
    assert isinstance(activity, FineractActivitySource)
    assert activity.savings_id_for("baya") == 7
    assert activity.savings_id_for("nobody") is None
