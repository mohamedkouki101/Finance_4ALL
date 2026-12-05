"""Dimension 2 (Usage): responsible rewards (points ledger, badges, levels, challenges)
and smart payment reminders.

Usage in the api-gateway::

    import rewards
    rewards.configure()
    app.include_router(rewards.router)
    rewards.hooks.wire_notifications()                 # optional, dimension 4
    escrow.hooks.subscribe(rewards.on_escrow_change)   # protected purchase -> reward

Other modules call ``rewards.record_behavior(BehaviorEvent(...))``; the wallet
integration calls ``rewards.evaluate_transaction(TransactionEvent(...))``.
"""
from . import hooks
from .db import configure, init_db
from .reminders import run_due as run_due_reminders
from .router import router
from .schemas import BehaviorEvent, EvaluationResult, TransactionEvent
from .service import evaluate_transaction, on_escrow_change, record_behavior

__all__ = ["configure", "init_db", "router", "hooks", "BehaviorEvent", "EvaluationResult", "TransactionEvent",
           "evaluate_transaction", "record_behavior", "on_escrow_change", "run_due_reminders"]
