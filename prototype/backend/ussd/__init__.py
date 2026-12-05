"""FinALL dimension 1 — Access: USSD channel (SIMULATED, no telecom operator).

Public surface for the api-gateway::

    import ussd
    ussd.configure(); ussd.init_db()
    app.include_router(ussd.router)                 # POST /api/v1/ussd + /api/v1/ussd/* (app side)
    app.include_router(ussd.simulator_router)       # dev-only browser phone at /ussd-simulator
    ussd.hooks.wire_notifications()                 # receipts alerts through dimension 4, once merged
    ussd.set_ledger(real_adapter)                   # when mifos-integration provides one

See README.md in this folder for the contract.
"""
from . import hooks
from .db import configure, init_db, session_scope
from .ledger import SimulatedLedger, get_ledger, set_ledger
from .router import router
from .seed import seed_demo
from .service import handle_request
from .simulator import simulator_router

__all__ = [
    "SimulatedLedger",
    "configure",
    "get_ledger",
    "handle_request",
    "hooks",
    "init_db",
    "router",
    "seed_demo",
    "session_scope",
    "set_ledger",
    "simulator_router",
]
