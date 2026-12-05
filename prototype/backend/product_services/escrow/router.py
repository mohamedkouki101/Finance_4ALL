"""HTTP API for protected purchases (``/api/v1/escrow``). Everything here is SIMULATED: no real money is held."""
from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from . import service
from .auth import get_current_user_id, require_internal_token
from .db import get_session
from .idempotency import remember, replay
from .machine import TransitionError
from .models import EscrowOrder
from .schemas import JoinIn, OrderCreate, OrderOut, OrderPage, ResolveIn, TimeoutResult, TransitionIn

router = APIRouter(prefix="/api/v1", tags=["escrow (simulated)"])


def _guard(session: Session, fn: Callable):
    try:
        return fn()
    except TransitionError as e:
        session.rollback()
        raise HTTPException(e.status, {"code": e.code, "message": e.message}) from None
    except StaleDataError:
        session.rollback()
        raise HTTPException(409, {"code": "concurrent_update", "message": "Order changed meanwhile, reload it"}) from None


def _own_order(session: Session, order_id: str, user_id: str) -> EscrowOrder:
    order = session.get(EscrowOrder, order_id)
    if order is None or order.role_of(user_id) is None:  # 404, not 403: don't reveal other users' orders
        raise HTTPException(404, {"code": "not_found", "message": "Protected purchase not found"})
    return order


@router.post("/escrow", response_model=OrderOut, status_code=201)
def create_order(body: OrderCreate, user_id: str = Depends(get_current_user_id),
                 session: Session = Depends(get_session),
                 idempotency_key: str | None = Header(default=None, max_length=128)):
    if (prior := replay(session, user_id, "escrow.create", idempotency_key, body)) is not None:
        return prior
    order = _guard(session, lambda: service.create_order(session, user_id, body))
    session.flush()
    out = service.order_out(order, user_id).model_dump(mode="json")
    remember(session, user_id, "escrow.create", idempotency_key, body, out)
    session.commit()
    return out


@router.get("/escrow", response_model=OrderPage)
def list_orders(role: Literal["buyer", "seller"] | None = None, state: str | None = Query(default=None, max_length=12),
                page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)):
    mine = {"buyer": EscrowOrder.buyer_id == user_id, "seller": EscrowOrder.seller_id == user_id}
    cond = [mine[role]] if role else [or_(*mine.values())]
    if state:
        cond.append(EscrowOrder.state == state.upper())
    total = session.scalar(select(func.count()).select_from(EscrowOrder).where(*cond))
    rows = session.scalars(select(EscrowOrder).where(*cond).order_by(EscrowOrder.created_at.desc())
                           .offset((page - 1) * page_size).limit(page_size)).all()
    return OrderPage(items=[service.order_out(o, user_id) for o in rows], page=page, page_size=page_size, total=total)


@router.post("/escrow/join", response_model=OrderOut)
def join_order(body: JoinIn, user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)):
    order = _guard(session, lambda: service.join_order(session, user_id, body.reference, body.invite_code))
    return service.order_out(order, user_id)


@router.get("/escrow/{order_id}", response_model=OrderOut)
def get_order(order_id: str, lang: Literal["fr", "ar"] | None = None, user_id: str = Depends(get_current_user_id),
              session: Session = Depends(get_session)):
    return service.order_out(_own_order(session, order_id, user_id), user_id, lang)


@router.post("/escrow/{order_id}/transition", response_model=OrderOut)
def transition(order_id: str, body: TransitionIn, user_id: str = Depends(get_current_user_id),
               session: Session = Depends(get_session),
               idempotency_key: str | None = Header(default=None, max_length=128)):
    scope = f"escrow.transition:{order_id}"
    if (prior := replay(session, user_id, scope, idempotency_key, body)) is not None:
        return prior
    order = _own_order(session, order_id, user_id)

    def run():
        changes = service.apply_action(session, order, user_id, body)
        out = service.order_out(order, user_id).model_dump(mode="json")
        remember(session, user_id, scope, idempotency_key, body, out)
        service.commit_and_emit(session, changes)
        return out

    return _guard(session, run)


# ------------------------------------------------------------------ internal (scheduler, simulated back office)
@router.post("/internal/escrow/{order_id}/resolve", dependencies=[Depends(require_internal_token)])
def resolve(order_id: str, body: ResolveIn, session: Session = Depends(get_session)):
    order = session.get(EscrowOrder, order_id)
    if order is None:
        raise HTTPException(404, {"code": "not_found", "message": "Protected purchase not found"})
    _guard(session, lambda: service.commit_and_emit(session, service.resolve_dispute(session, order, body.outcome,
                                                                                     body.note)))
    return {"id": order.id, "reference": order.reference, "state": order.state, "simulated": True}


@router.post("/internal/escrow/process-timeouts", response_model=TimeoutResult,
             dependencies=[Depends(require_internal_token)])
def timeouts(session: Session = Depends(get_session)):
    return service.process_timeouts(session)
