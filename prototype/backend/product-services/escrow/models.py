"""Tables (prefix ``esc_``). No balance is stored here: an order records a
SIMULATED hold, never money. Fineract stays the only source of truth.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .util import naive_utcnow


class EscrowOrder(Base):
    __tablename__ = "esc_orders"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    reference: Mapped[str] = mapped_column(String(16), unique=True)
    creator_role: Mapped[str] = mapped_column(String(8))  # buyer | seller
    seller_id: Mapped[str | None] = mapped_column(String(64), index=True)
    buyer_id: Mapped[str | None] = mapped_column(String(64), index=True)
    seller_label: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(String(500))
    amount_millimes: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), default="TND")
    state: Mapped[str] = mapped_column(String(12), index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_days: Mapped[int] = mapped_column(Integer)
    fund_deadline: Mapped[datetime] = mapped_column(DateTime)
    delivery_deadline: Mapped[datetime | None] = mapped_column(DateTime)
    confirm_deadline: Mapped[datetime | None] = mapped_column(DateTime)
    hold_reference: Mapped[str | None] = mapped_column(String(40))
    settlement_reference: Mapped[str | None] = mapped_column(String(40))
    dispute_reason: Mapped[str | None] = mapped_column(String(32))
    dispute_note: Mapped[str | None] = mapped_column(String(500))
    join_failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    handover_failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow, onupdate=naive_utcnow)

    events: Mapped[list[EscrowEvent]] = relationship(
        back_populates="order", order_by="EscrowEvent.seq", cascade="all, delete-orphan"
    )

    # Optimistic locking: two concurrent transitions on the same order -> one gets 409.
    __mapper_args__ = {"version_id_col": version}

    def role_of(self, user_id: str) -> str | None:
        if user_id == self.buyer_id:
            return "buyer"
        if user_id == self.seller_id:
            return "seller"
        return None


class EscrowEvent(Base):
    """Append-only audit history of every transition (who, from, to, when)."""

    __tablename__ = "esc_events"
    __table_args__ = (UniqueConstraint("escrow_id", "seq", name="uq_esc_event_seq"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    escrow_id: Mapped[str] = mapped_column(ForeignKey("esc_orders.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(20))
    from_state: Mapped[str | None] = mapped_column(String(12))
    to_state: Mapped[str] = mapped_column(String(12))
    actor_role: Mapped[str] = mapped_column(String(10))  # buyer | seller | system | mediator
    actor_id: Mapped[str | None] = mapped_column(String(64))  # never shown to the other party
    note: Mapped[str | None] = mapped_column(String(300))
    rule_version: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow)

    order: Mapped[EscrowOrder] = relationship(back_populates="events")


class IdempotencyRecord(Base):
    __tablename__ = "esc_idempotency"
    __table_args__ = (UniqueConstraint("user_id", "scope", "key", name="uq_esc_idem"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64))
    scope: Mapped[str] = mapped_column(String(64))
    key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    response: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow)
