"""Consents (spec §7). Nothing is consented by default; withdrawing deletes what features stored."""
from dataclasses import asdict

from fastapi import APIRouter, Depends, Header, Request

from ..middleware.auth import current_user
from ..middleware.idempotency import idempotent
from ..schemas.consents import ConsentIn, ConsentOut

router = APIRouter(prefix="/api/v1/consents", tags=["consents"])


@router.get("")
def list_consents(request: Request, user_id: str = Depends(current_user)) -> dict:
    return {"items": [ConsentOut(**asdict(r)) for r in request.app.state.consents.list(user_id)]}


@router.post("", response_model=ConsentOut)
def set_consent(
    body: ConsentIn,
    request: Request,
    user_id: str = Depends(current_user),
    idempotency_key: str | None = Header(default=None),
):
    store = request.app.state.consents
    return idempotent(request, user_id, idempotency_key, body.model_dump(),
                      lambda: ConsentOut(**asdict(store.set(user_id, body.purpose, body.granted))).model_dump())
