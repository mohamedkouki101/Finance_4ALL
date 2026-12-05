"""FINFORALL backend entry point.

Run (from prototype/backend):  uvicorn api_gateway.app.main:create_app --factory --reload
Docs: http://127.0.0.1:8000/docs
"""
from datetime import date
from pathlib import Path
from typing import Callable

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from product_services.consents.store import INSURANCE_PERSONALIZATION, ConsentStore
from product_services.insurance.activity import ActivitySource, FineractActivitySource, PersonaActivitySource
from product_services.insurance.service import FitService
from product_services.insurance.store import FeedbackStore, SuggestionStore

from .config import Settings
from .middleware.errors import register_error_handlers
from .middleware.idempotency import IdempotencyStore
from .modules import mount_modules
from .routes import consents, insurance, system

# Demo web screen (fallback until the Mifos Pay screen exists). Calls the same API.
DEMO_DIR = Path(__file__).resolve().parents[3] / "web-demo"


class ConfigError(RuntimeError):
    """The settings cannot work together: fail at start-up, not on the first request."""


def create_app(
    settings: Settings | None = None,
    activity: ActivitySource | None = None,
    today: Callable[[], date] = date.today,
) -> FastAPI:
    app = FastAPI(title="FINFORALL API (prototype — synthetic data, no real money)", version="0.1.0")
    app.state.settings = settings = settings or Settings.from_env()
    stores = _stores(settings.database_url)
    app.state.idempotency, app.state.consents = stores["idempotency"], stores["consents"]
    activity = activity or _activity(settings)
    app.state.fit = FitService(app.state.consents, activity, today,
                               suggestions=stores["suggestions"], feedback=stores["feedback"])
    app.state.consents.on_withdraw(INSURANCE_PERSONALIZATION, app.state.fit.forget)
    register_error_handlers(app)
    app.include_router(system.router)
    app.include_router(consents.router)
    app.include_router(insurance.router)
    app.state.modules = mount_modules(app, settings)  # dimensions 1, 2, 4, 5-6 (see modules.py)
    if DEMO_DIR.is_dir():
        app.mount("/demo", StaticFiles(directory=DEMO_DIR, html=True), name="demo")
    return app


def _activity(settings: Settings) -> ActivitySource:
    if settings.activity_source == "personas":
        return PersonaActivitySource()  # SIMULATED: synthetic persona files
    if settings.activity_source != "fineract":
        raise ConfigError("FINFORALL_ACTIVITY_SOURCE must be 'personas' or 'fineract'")
    if not settings.database_url:
        raise ConfigError("FINFORALL_ACTIVITY_SOURCE=fineract needs FINFORALL_DATABASE_URL (user → account map)")
    from mifos_integration.client import FineractClient
    from storage.db import Database
    from storage.pg import PgAccountMap

    return FineractActivitySource(FineractClient.from_env(), PgAccountMap(Database(settings.database_url)).savings_id_for)


def _stores(database_url: str) -> dict:
    """PostgreSQL when a database URL is set (data survives restarts), otherwise in memory."""
    if not database_url:
        return {"idempotency": IdempotencyStore(), "consents": ConsentStore(),
                "suggestions": SuggestionStore(), "feedback": FeedbackStore()}
    from storage.db import Database
    from storage.migrate import migrate
    from storage.pg import PgConsentStore, PgFeedbackStore, PgIdempotencyStore, PgSuggestionStore

    db = Database(database_url)
    migrate(db)
    return {"idempotency": PgIdempotencyStore(db), "consents": PgConsentStore(db),
            "suggestions": PgSuggestionStore(db), "feedback": PgFeedbackStore(db)}
