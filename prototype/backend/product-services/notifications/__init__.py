"""FINFORALL dimension 4 — Quality & safety: notifications + user-set spending thresholds.

Public surface for the api-gateway and other modules::

    from notifications import router, init_db, configure, handle_transaction_event, TransactionEvent

See README.md in this folder for the integration contract.
"""
from .db import configure, init_db
from .router import router
from .schemas import TransactionEvent
from .service import handle_transaction_event, process_pending_events, retry_failed_deliveries

__all__ = [
    "TransactionEvent",
    "configure",
    "handle_transaction_event",
    "init_db",
    "process_pending_events",
    "retry_failed_deliveries",
    "router",
]
