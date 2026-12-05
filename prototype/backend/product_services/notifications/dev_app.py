"""Standalone dev server so dimension 4 can be run and demoed before the branches merge.

Run from ``prototype/backend/product_services``::

    uvicorn notifications.dev_app:app --reload --port 8004

After the merge, the api_gateway mounts ``notifications.router`` instead and this file can go.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import init_db, router


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="FINFORALL — Notifications & spending thresholds (dev)", lifespan=lifespan)
app.include_router(router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "module": "notifications", "simulated_channels": ["push_simulated", "sms_simulated"]}
