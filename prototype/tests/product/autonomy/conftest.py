"""Fixtures for AUTONOMY (dimensions 5-6). Self-contained: SQLite temp DB, synthetic dev users."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# Never let dev_app pull real keys from prototype/.env into the test process.
os.environ["AUTONOMY_SKIP_DOTENV"] = "1"

PRODUCT_SERVICES = Path(__file__).resolve().parents[3] / "backend" / "product_services"
sys.path.insert(0, str(PRODUCT_SERVICES))


@pytest.fixture(autouse=True)
def aut_env(tmp_path, monkeypatch):
    monkeypatch.setenv("FINFORALL_ENV", "dev")
    monkeypatch.setenv("AUTONOMY_DEV_TOKENS", "tok-baya:baya,tok-amine:amine,tok-nour:nour")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEYS", raising=False)
    from autonomy import config, db

    config.get_settings.cache_clear()
    db.configure(f"sqlite:///{tmp_path / 'aut.db'}")
    db.init_db()
    yield
    db.get_engine().dispose()
    config.get_settings.cache_clear()


@pytest.fixture
def app():
    from fastapi import FastAPI
    from autonomy import router

    application = FastAPI()
    application.include_router(router)
    return application


@pytest.fixture
def client(app):
    from fastapi.testclient import TestClient

    return TestClient(app)


@pytest.fixture
def session():
    from autonomy.db import session_scope

    with session_scope() as s:
        yield s


@pytest.fixture
def baya_headers():
    return {"Authorization": "Bearer tok-baya"}


@pytest.fixture
def amine_headers():
    return {"Authorization": "Bearer tok-amine"}
