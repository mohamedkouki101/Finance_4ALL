"""Standalone dev server for dimension 2 (escrow + rewards), until the api-gateway exists.

From ``prototype/backend/product-services``::

    FINFORALL_DEV_TOKENS=tok-baya:baya,tok-amine:amine uvicorn escrow.dev_app:app --reload
"""
from __future__ import annotations

from fastapi import FastAPI

import escrow
import rewards

escrow.configure()
escrow.init_db()
rewards.configure()
rewards.init_db()
escrow.hooks.subscribe(rewards.on_escrow_change)  # completed protected purchase -> reward
escrow.hooks.wire_notifications()                 # no-op until dimension 4 is merged
rewards.hooks.wire_notifications()

app = FastAPI(title="FinALL dimension 2: usage (protected purchase + rewards)", version="0.1.0")
app.include_router(escrow.router)
app.include_router(rewards.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "modules": ["escrow (simulated)", "rewards", "payment-reminders"]}
