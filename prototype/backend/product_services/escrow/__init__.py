"""Dimension 2 (Usage): protected purchase ("escrow"), a SIMULATED hold for online shopping.

The buyer's payment is held (simulated) until the buyer confirms receipt, then released
to the seller; refunds on non-delivery or dispute. FinALL never holds real money.

Usage in the api_gateway::

    import escrow
    escrow.configure()                 # DATABASE_URL or the shared engine
    app.include_router(escrow.router)
    escrow.hooks.wire_notifications()  # optional, uses dimension 4 if present
"""
from . import hooks
from .db import configure, init_db
from .hooks import EscrowChange
from .router import router
from .service import process_timeouts

__all__ = ["configure", "init_db", "router", "hooks", "EscrowChange", "process_timeouts"]
