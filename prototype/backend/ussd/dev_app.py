"""Standalone dev server for the USSD channel, until the api-gateway exists. Delete it after
the merge once the gateway mounts ``ussd.router`` (see merge-dimension-1.md §9).

From ``prototype/backend``::

    FINFORALL_DEV_TOKENS=tok-baya:baya,tok-sami:sami USSD_GATEWAY_TOKEN=dev-gateway \
        uvicorn ussd.dev_app:app --port 8001
    # phone simulator: http://localhost:8001/ussd-simulator
"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import FastAPI

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "product-services"))  # notifications, if merged

import ussd  # noqa: E402

ussd.configure()
ussd.init_db()
with ussd.session_scope() as s:
    ussd.seed_demo(s)  # synthetic personas only
if ussd.hooks.wire_notifications():  # receipt alerts through dimension 4 when it is importable
    import notifications

    notifications.configure()
    notifications.init_db()

app = FastAPI(title="FinALL dimension 1: access (USSD, simulated)", version="0.1.0")
app.include_router(ussd.router)
app.include_router(ussd.simulator_router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "modules": ["ussd (simulated)"], "ledger": ussd.get_ledger().kind}
