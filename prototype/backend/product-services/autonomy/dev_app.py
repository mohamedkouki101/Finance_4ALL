"""Standalone dev server so AUTONOMY can run before the branches merge.

Run from ``prototype/backend/product-services``::

    uvicorn autonomy.dev_app:app --reload --port 8005
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import init_db, router


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="FINFORALL — AUTONOMY (dev)", lifespan=lifespan)
app.include_router(router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "module": "autonomy"}
