"""Browser phone simulator for the demo. SIMULATED network, dev only (``FINFORALL_ENV=dev``).

It plays the aggregator: it calls the same ``service.handle_request`` as ``POST /api/v1/ussd``,
so the demo exercises the real menu, PIN, limits, receipts and alerts. It is disabled (404)
outside dev or when ``USSD_SIMULATOR_ENABLED=false``. Mount it with
``app.include_router(ussd.simulator_router)``.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from . import service
from .config import get_settings
from .db import get_session
from .models import PhoneLink
from .router import SESSION_ID, TEXT
from .util import normalize_phone

PAGE = Path(__file__).with_name("simulator_phone.html")


def _enabled() -> None:
    if not get_settings().simulator_enabled:
        raise HTTPException(404, {"code": "not_found", "message": "Not found"})


simulator_router = APIRouter(prefix="/ussd-simulator", tags=["ussd simulator (dev only)"],
                             dependencies=[Depends(_enabled)], include_in_schema=False)


class SimIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sessionId: str = Field(pattern=SESSION_ID.pattern)
    phoneNumber: str
    text: str = Field(default="", pattern=TEXT.pattern)


@simulator_router.get("", response_class=HTMLResponse)
def page() -> HTMLResponse:
    html = PAGE.read_text(encoding="utf-8").replace("{{SERVICE_CODE}}", get_settings().service_code)
    return HTMLResponse(html)


@simulator_router.get("/phones")
def phones(session: Session = Depends(get_session)) -> list[dict]:
    """Synthetic demo phones and pending enrollments (to demo the activation)."""
    rows = session.scalars(select(PhoneLink).where(
        or_(PhoneLink.synthetic.is_(True), PhoneLink.status == "pending")).order_by(PhoneLink.display_name))
    return [{"phone": r.phone_e164, "label": r.display_name, "status": r.status} for r in rows]


@simulator_router.post("/send")
def send(body: SimIn, session: Session = Depends(get_session)) -> dict:
    phone = normalize_phone(body.phoneNumber)
    if phone is None:
        raise HTTPException(400, {"code": "malformed_request", "message": "phoneNumber must be E.164"})
    reply = service.handle_request(session, session_id=body.sessionId, phone=phone,
                                   service_code=get_settings().service_code, text=body.text)
    return {"reply": reply}
