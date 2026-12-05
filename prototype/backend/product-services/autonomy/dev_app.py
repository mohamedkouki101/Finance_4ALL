"""Standalone dev server so AUTONOMY can run before the branches merge.

Run from ``prototype/backend/product-services``::

    uvicorn autonomy.dev_app:app --reload --port 8005
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from .config import load_env_file

# prototype/.env (git-ignored) holds GROQ_API_KEYS etc. Real env vars win over the file.
load_env_file(Path(__file__).resolve().parents[3] / ".env")

from . import init_db, router  # noqa: E402  (after env is loaded)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="FINFORALL — AUTONOMY (dev)", lifespan=lifespan)
app.include_router(router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "module": "autonomy"}
