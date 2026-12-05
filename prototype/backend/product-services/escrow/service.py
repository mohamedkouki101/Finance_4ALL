"""Protected purchase workflows. Functions mutate the session and return the
``EscrowChange`` list; the caller commits, then calls ``hooks.emit`` (so hooks only
see committed transitions). Use ``commit_and_emit`` for that.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import hooks, machine, texts
from .config import get_settings
from .hooks import EscrowChange
from .machine import RULE_VERSION, TransitionError
from .models import EscrowEvent, EscrowOrder
from .schemas import HistoryItem, OrderCreate, OrderOut, TransitionIn
from .util import amount_str, aware, display, local_date, naive_utcnow, to_millimes, to_naive
from .wallet import get_wallet

_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # no 0/O, 1/I/L


# ------------------------------------------------------------------ codes (derived, never stored)
def _code(purpose: str, order_id: str) -> str:
    mac = hmac.new(get_settings().code_secret.encode(), f"{purpose}:{order_id}".encode(), hashlib.sha256).digest()
    return f"{int.from_bytes(mac[:8], 'big') % 1_000_000:06d}"


def invite_code(order: EscrowOrder) -> str:
    return _code("invite", order.id)


def handover_code(order: EscrowOrder) -> str:
    return _code("handover", order.id)


def _new_reference(session: Session) -> str:
    while True:
        ref = "ESC-" + "".join(secrets.choice(_ALPHABET) for _ in range(6))
        if session.scalar(select(EscrowOrder.id).where(EscrowOrder.reference == ref)) is None:
            return ref


# ------------------------------------------------------------------ transitions
def _transition(session: Session, order: EscrowOrder, action: str, actor_role: str,
                actor_id: str | None, note: str | None = None, now: datetime | None = None) -> EscrowChange:
    target = machine.check(action, order.state, actor_role)
    now = now or naive_utcnow()
    source = order.state
    order.state = target
    order.events.append(EscrowEvent(seq=len(order.events) + 1, action=action, from_state=source, to_state=target,
                                    actor_role=actor_role, actor_id=actor_id, note=note,
                                    rule_version=RULE_VERSION, created_at=now))
    wallet = get_wallet()
    if target == "FUNDED":
        order.hold_reference = wallet.hold(order.id, order.buyer_id, order.amount_millimes)
        order.delivery_deadline = now + timedelta(days=order.delivery_days)
    elif target == "DELIVERED":
        order.confirm_deadline = now + timedelta(days=get_settings().confirm_days)
    elif target == "RELEASED":
        order.settlement_reference = wallet.release(order.id, order.seller_id, order.amount_millimes)
    elif target == "REFUNDED":
        order.settlement_reference = wallet.refund(order.id, order.buyer_id, order.amount_millimes)
    return EscrowChange(order.id, order.reference, action, source, target, actor_role, order.buyer_id,
                        order.seller_id, aware(now), RULE_VERSION)


def _release_if_confirmed(session: Session, order: EscrowOrder, changes: list[EscrowChange], now=None) -> None:
    if order.state == "CONFIRMED":
        changes.append(_transition(session, order, "release", "system", None, now=now))


def create_order(session: Session, user_id: str, body: OrderCreate) -> EscrowOrder:
    s = get_settings()
    millimes = to_millimes(body.amount)
    if millimes > s.max_amount_millimes:
        raise TransitionError("amount_too_high", f"Prototype limit is {display(s.max_amount_millimes)}", 422)
    open_count = session.scalar(select(func.count()).select_from(EscrowOrder).where(
        or_(EscrowOrder.buyer_id == user_id, EscrowOrder.seller_id == user_id),
        EscrowOrder.state.in_(machine.OPEN)))
    if open_count >= s.max_open_per_user:
        raise TransitionError("too_many_open_orders", f"At most {s.max_open_per_user} open protected purchases", 422)
    now = naive_utcnow()
    order = EscrowOrder(
        id=uuid.uuid4().hex, reference=_new_reference(session), creator_role=body.creator_role,
        seller_id=user_id if body.creator_role == "seller" else None,
        buyer_id=user_id if body.creator_role == "buyer" else None,
        seller_label=body.seller_label.strip(), title=body.title.strip(), description=body.description,
        amount_millimes=millimes, state="CREATED",
        delivery_days=min(body.delivery_days or s.default_delivery_days, s.max_delivery_days),
        fund_deadline=now + timedelta(hours=s.fund_hours), created_at=now,
    )
    order.events.append(EscrowEvent(seq=1, action="create", from_state=None, to_state="CREATED",
                                    actor_role=body.creator_role, actor_id=user_id, rule_version=RULE_VERSION,
                                    created_at=now))
    session.add(order)
    return order


def join_order(session: Session, user_id: str, reference: str, code: str) -> EscrowOrder:
    order = session.scalar(select(EscrowOrder).where(EscrowOrder.reference == reference))
    # Same answer for "unknown reference" and "wrong code": no enumeration.
    not_found = TransitionError("invalid_invite", "Unknown reference or wrong invite code", 404)
    if order is None:
        raise not_found
    if order.join_failed_attempts >= get_settings().max_code_attempts:
        raise TransitionError("invite_locked", "Too many wrong codes. Ask for a new protected purchase.", 423)
    if not hmac.compare_digest(invite_code(order), code):
        order.join_failed_attempts += 1
        session.commit()
        raise not_found
    if user_id in (order.buyer_id, order.seller_id):
        raise TransitionError("own_order", "You are already a party to this order")
    if order.state != "CREATED" or (order.buyer_id and order.seller_id):
        raise TransitionError("already_joined", "This order already has both parties")
    role = "buyer" if order.buyer_id is None else "seller"
    setattr(order, f"{role}_id", user_id)
    order.events.append(EscrowEvent(seq=len(order.events) + 1, action="join", from_state="CREATED",
                                    to_state="CREATED", actor_role=role, actor_id=user_id,
                                    rule_version=RULE_VERSION, created_at=naive_utcnow()))
    session.commit()
    other_role = "seller" if role == "buyer" else "buyer"
    _notify(order, getattr(order, f"{other_role}_id"), "JOINED", other_role, f"esc:{order.id}:joined")
    return order


def apply_action(session: Session, order: EscrowOrder, user_id: str, body: TransitionIn) -> list[EscrowChange]:
    role = order.role_of(user_id)
    if role is None:
        raise TransitionError("not_found", "Protected purchase not found", 404)
    changes: list[EscrowChange] = []
    if body.action == "fund":
        if not (order.buyer_id and order.seller_id):
            raise TransitionError("counterparty_missing", "The other party has not joined yet")
        # Handshake: the buyer confirms the exact terms they see; any mismatch means tampering or a mistake.
        if to_millimes(body.confirm_amount) != order.amount_millimes or body.confirm_reference != order.reference:
            raise TransitionError("confirmation_mismatch", "Amount or reference does not match this order")
        if naive_utcnow() > order.fund_deadline:
            raise TransitionError("expired", "The payment deadline has passed")
    if body.action == "open_dispute":
        order.dispute_reason, order.dispute_note = body.reason, body.note
    if body.action == "mark_delivered" and body.handover_code:
        machine.check("mark_delivered", order.state, role)
        if order.handover_failed_attempts >= get_settings().max_code_attempts:
            raise TransitionError("handover_locked", "Too many wrong codes: the buyer must confirm in the app", 423)
        if not hmac.compare_digest(handover_code(order), body.handover_code):
            order.handover_failed_attempts += 1
            session.commit()
            raise TransitionError("wrong_handover_code", "Wrong handover code. Delivery not recorded.", 422)
        changes.append(_transition(session, order, "mark_delivered", role, user_id, body.note))
        changes.append(_transition(session, order, "confirm_by_code", role, user_id, "handover code verified"))
    else:
        changes.append(_transition(session, order, body.action, role, user_id, body.note))
    _release_if_confirmed(session, order, changes)
    return changes


def resolve_dispute(session: Session, order: EscrowOrder, outcome: str, note: str | None) -> list[EscrowChange]:
    action = "resolve_refund" if outcome == "refund_buyer" else "resolve_release"
    return [_transition(session, order, action, "mediator", None, note)]


def process_timeouts(session: Session, now: datetime | None = None) -> dict[str, int]:
    """Scheduled job (idempotent): expiry, refund if never delivered, auto-confirm after silence."""
    now = to_naive(now) if now else naive_utcnow()
    counts = {"expired": 0, "refunded": 0, "auto_released": 0}
    jobs = [
        ("CREATED", EscrowOrder.fund_deadline, "expire", "expired"),
        ("FUNDED", EscrowOrder.delivery_deadline, "timeout_refund", "refunded"),
        ("DELIVERED", EscrowOrder.confirm_deadline, "auto_confirm", "auto_released"),
    ]
    for state, deadline, action, key in jobs:
        for order in session.scalars(select(EscrowOrder).where(EscrowOrder.state == state, deadline < now)).all():
            changes = [_transition(session, order, action, "system", None, "deadline passed", now=now)]
            _release_if_confirmed(session, order, changes, now=now)
            commit_and_emit(session, changes)
            counts[key] += 1
    return counts


def commit_and_emit(session: Session, changes: list[EscrowChange]) -> None:
    session.commit()
    for c in changes:
        order = session.get(EscrowOrder, c.order_id)
        if c.to_state == "DELIVERED" and order.state != "DELIVERED":
            continue  # confirmed at once with the handover code: skip the "please confirm" message
        for role in ("buyer", "seller"):
            uid = order.buyer_id if role == "buyer" else order.seller_id
            # Tell the other party; for system / mediator actions tell both.
            if uid and role != c.actor_role and (c.to_state, role) in texts.NOTIFY:
                _notify(order, uid, c.to_state, role, f"esc:{order.id}:{c.to_state}:{role}")
    hooks.emit(changes)


def _notify(order: EscrowOrder, user_id: str | None, key: str, role: str, dedupe: str) -> None:
    if not user_id or (key, role) not in texts.NOTIFY:
        return
    lang = hooks.language_of(user_id)
    title, body = texts.NOTIFY[(key, role)][lang]
    deadline = order.confirm_deadline if key == "DELIVERED" else order.delivery_deadline
    body = body.format(title=order.title, amount=display(order.amount_millimes),
                       date=local_date(deadline) if deadline else "")
    hooks.notify(user_id, title, body, dedupe, {"escrow_id": order.id, "reference": order.reference,
                                                "state": order.state})


# ------------------------------------------------------------------ output
def order_out(order: EscrowOrder, viewer_id: str, lang: str | None = None) -> OrderOut:
    role = order.role_of(viewer_id)
    lang = texts.lang_or_default(lang or hooks.language_of(viewer_id))
    deadline = {"CREATED": order.fund_deadline, "FUNDED": order.delivery_deadline,
                "DELIVERED": order.confirm_deadline}.get(order.state)
    template = texts.NEXT_STEP.get((order.state, role)) or texts.FINAL_STEP.get(order.state, {})
    next_step = template.get(lang, "").format(amount=display(order.amount_millimes), title=order.title,
                                              date=local_date(deadline) if deadline else "")
    joined = bool(order.buyer_id and order.seller_id)
    actions = machine.allowed_actions(order.state, role)
    if not joined:
        actions = [a for a in actions if a != "fund"]
    is_creator = role == order.creator_role
    code = invite_code(order) if is_creator and not joined and order.state == "CREATED" else None
    return OrderOut(
        id=order.id, reference=order.reference, state=order.state, my_role=role, title=order.title,
        description=order.description, seller_label=order.seller_label, amount=amount_str(order.amount_millimes),
        counterparty_joined=joined, allowed_actions=actions, next_step=next_step,
        deadlines={"fund_by": aware(order.fund_deadline), "deliver_by": aware(order.delivery_deadline),
                   "confirm_by": aware(order.confirm_deadline)},
        invite_code=code,
        share_payload=f"finall://escrow/join?ref={order.reference}&code={code}" if code else None,
        handover_code=handover_code(order) if role == "buyer" and order.state in ("FUNDED", "DELIVERED") else None,
        dispute_reason=order.dispute_reason, hold_reference=order.hold_reference,
        settlement_reference=order.settlement_reference,
        history=[HistoryItem(action=e.action, from_state=e.from_state, to_state=e.to_state, actor_role=e.actor_role,
                             note=e.note, at=aware(e.created_at)) for e in order.events],
        rule_version=RULE_VERSION, disclaimer=texts.DISCLAIMER[lang], created_at=aware(order.created_at),
    )
