"""FinALL dimension 4 — Quality & security: notifications, spending thresholds, security engine.

Public surface for the api-gateway and other modules::

    from notifications import router, init_db, configure, handle_transaction_event, TransactionEvent
    from notifications import notify_user, UserNotification, get_user_language   # other modules

See README.md in this folder for the integration contract.
"""
from .db import configure, init_db
from .router import router
from .schemas import NotifyResult, TransactionEvent, UserNotification
from .service import (
    get_user_language,
    handle_transaction_event,
    notify_user,
    process_pending_events,
    retry_failed_deliveries,
)

__all__ = [
    "NotifyResult",
    "TransactionEvent",
    "UserNotification",
    "get_user_language",
    "notify_user",
    "configure",
    "handle_transaction_event",
    "init_db",
    "process_pending_events",
    "retry_failed_deliveries",
    "router",
]
