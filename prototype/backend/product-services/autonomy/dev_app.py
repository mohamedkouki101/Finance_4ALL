"""Standalone dev server so AUTONOMY can run before the branches merge.

Run from ``prototype/backend/product-services``::

    uvicorn autonomy.dev_app:app --reload --port 8005

Demo personas (synthetic): ``demo-baya`` (seasonal farm worker), ``demo-amine`` (small producer) and
``demo-nour`` (new user, no wallet history). They are the default dev tokens when ``FINFORALL_ENV=dev`` and
``AUTONOMY_DEV_TOKENS`` is not set.
"""
from __future__ import annotations

import mimetypes
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from .config import load_env_file

# prototype/.env (git-ignored) holds GROQ_API_KEYS etc. Real env vars win over the file.
# Tests set AUTONOMY_SKIP_DOTENV=1 so real keys never enter the test process.
if os.getenv("AUTONOMY_SKIP_DOTENV") != "1":
    load_env_file(Path(__file__).resolve().parents[3] / ".env")

if os.getenv("FINFORALL_ENV") == "dev":
    os.environ.setdefault("AUTONOMY_DEV_TOKENS", "demo-baya:baya,demo-amine:amine,demo-nour:nour")
# The demo is ES modules: some Windows registries map .js to text/plain, which browsers refuse for modules.
mimetypes.add_type("text/javascript", ".js")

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


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/autonomy-demo/")


# Demo UI (vanilla HTML/JS, no build step). Calls the API above with a dev token.
app.mount("/autonomy-demo", StaticFiles(directory=Path(__file__).resolve().parent / "web", html=True),
          name="autonomy-demo")
