"""Mount the other dimensions' modules in the one FastAPI app (CLAUDE.md: one FastAPI service).

Wires what each ``docs/merge-dimension-*.md`` §4 asks for:

- dimension 4 ``notifications`` (alerts, thresholds, security engine),
- dimension 2 ``escrow`` (protected purchase, SIMULATED hold) + ``rewards`` (+ payment reminders),
- dimension 1 ``ussd`` (USSD channel, SIMULATED network) + ``access`` (access preferences),
- dimensions 5-6 ``autonomy`` (learning, lab, mentor).

These modules import each other by their top-level names (``import notifications``), so
``backend/product_services`` goes on ``sys.path``. Always import them that way (never
``product_services.notifications``), or Python would load a second copy with separate state.

Auth: the gateway resolves the user once (``current_user``) and every module trusts it
(``dependency_overrides`` on each module's ``get_current_user_id``). The user id never comes
from the request body.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .config import Settings
from .middleware.auth import current_user

log = logging.getLogger(__name__)
PRODUCT_SERVICES = Path(__file__).resolve().parents[2] / "product_services"


def mount_modules(app: FastAPI, settings: Settings) -> list[str]:
    """Configure, wire and mount every module. Returns the mounted module names."""
    if not settings.mount_modules:
        return []
    if str(PRODUCT_SERVICES) not in sys.path:
        sys.path.insert(0, str(PRODUCT_SERVICES))

    import access
    import autonomy
    import escrow
    import notifications
    import rewards
    import ussd
    from autonomy import context as autonomy_context

    url = settings.modules_database_url or None  # SQLAlchemy URL; None = each module's dev default
    for module in (notifications, escrow, rewards, ussd, access, autonomy):
        module.configure(url)
        module.init_db()

    # Cross-module hooks (each is a no-op if the other side is missing)
    escrow.hooks.subscribe(rewards.on_escrow_change)      # completed protected purchase -> reward
    escrow.hooks.wire_notifications()
    rewards.hooks.wire_notifications()
    ussd.hooks.wire_notifications()                       # receipts, language sync, security notices
    access.hooks.wire()                                   # language from dimension 4, USSD status
    autonomy_context.set_provider("c2", notifications.get_user_language)

    # One identity for every module: the gateway's
    for module in (notifications, escrow, rewards, ussd, access, autonomy):
        app.dependency_overrides[module.auth.get_current_user_id] = current_user

    for router in (notifications.router, escrow.router, rewards.router, ussd.router, access.router,
                   autonomy.router):
        app.include_router(router)

    if settings.env == "dev":  # demo-only pieces, never outside dev
        app.include_router(ussd.simulator_router)          # /ussd-simulator (also 404s outside dev by itself)
        with ussd.session_scope() as s:
            ussd.seed_demo(s)                              # synthetic USSD personas, demo PIN in ussd/seed.py
        if settings.demo_alerts:                           # FINFORALL_DEMO_ALERTS=1: synthetic alerts for baya
            from notifications.db import session_scope as notifications_session
            from notifications.dev_seed import DEFAULT_USERS, seed_dev_alerts

            users = [u for u in DEFAULT_USERS if u in settings.demo_tokens.values()]
            with notifications_session() as s:
                seeded = seed_dev_alerts(s, users)
            log.info("demo alerts seeded for %d user(s) (synthetic, dev only)", seeded)
        web = PRODUCT_SERVICES / "autonomy" / "web"
        if web.is_dir():
            app.mount("/autonomy-demo", StaticFiles(directory=web, html=True), name="autonomy-demo")

    names = ["notifications", "escrow", "rewards", "ussd", "access", "autonomy"]
    log.info("modules mounted: %s", ", ".join(names))
    return names
