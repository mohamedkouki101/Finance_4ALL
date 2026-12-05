"""Tables owned by the notifications module. Derived/app data only: no balances.

Datetime columns hold naive UTC (see ``periods.py``).
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .periods import to_naive_utc, utcnow


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return to_naive_utc(utcnow())


class InboxEvent(Base):
    """Transaction events received from the wallet integration (DB inbox/outbox pattern).

    ``event_id`` is the idempotency key: replaying an event never duplicates alerts.
    """

    __tablename__ = "ntf_event_inbox"

    event_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default="received", index=True)  # received|processed|failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(String(200))
    received_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime)


class ObservedSpending(Base):
    """One row per completed debit, used only to evaluate user-set thresholds.

    Not a ledger and not a balance: Fineract stays the source of truth. Keyed on
    ``(user_id, txn_id)`` so the same transaction is never counted twice.
    """

    __tablename__ = "ntf_observed_spending"
    __table_args__ = (UniqueConstraint("user_id", "txn_id", name="uq_ntf_spending_user_txn"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    txn_id: Mapped[str] = mapped_column(String(128))
    amount_millimes: Mapped[int] = mapped_column(BigInteger)
    category: Mapped[str | None] = mapped_column(String(40))
    occurred_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    reversed: Mapped[bool] = mapped_column(Boolean, default=False)
    source_event_id: Mapped[str] = mapped_column(String(128))
    reversal_event_id: Mapped[str | None] = mapped_column(String(128))
    simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class SpendingThreshold(Base):
    """A limit the *user* chose. Alerts inform only; they never block a payment."""

    __tablename__ = "ntf_spending_thresholds"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(24))  # single_transaction | period_total
    period: Mapped[str | None] = mapped_column(String(8))  # day | week | month
    amount_millimes: Mapped[int] = mapped_column(BigInteger)
    category: Mapped[str | None] = mapped_column(String(40))
    warn_at_percent: Mapped[int | None] = mapped_column(Integer)
    label: Mapped[str | None] = mapped_column(String(60))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class NotificationPreference(Base):
    __tablename__ = "ntf_preferences"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    language: Mapped[str] = mapped_column(String(2), default="fr")  # fr | ar
    transaction_receipts: Mapped[bool] = mapped_column(Boolean, default=True)
    threshold_alerts: Mapped[bool] = mapped_column(Boolean, default=True)
    push_simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    sms_simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class Notification(Base):
    """In-app notification (functional channel). Carries provenance of what produced it."""

    __tablename__ = "ntf_notifications"
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key", name="uq_ntf_notification_dedupe"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    type: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(2))
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    dedupe_key: Mapped[str] = mapped_column(String(200))
    source_event_id: Mapped[str | None] = mapped_column(String(128))
    source_txn_id: Mapped[str | None] = mapped_column(String(128))
    threshold_id: Mapped[str | None] = mapped_column(String(36))
    rule_version: Mapped[str] = mapped_column(String(32))
    simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime)

    deliveries: Mapped[list[Delivery]] = relationship(back_populates="notification", cascade="all, delete-orphan")


class Delivery(Base):
    """Per-channel delivery attempt. Push and SMS are simulated: nothing leaves the system."""

    __tablename__ = "ntf_deliveries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    notification_id: Mapped[str] = mapped_column(ForeignKey("ntf_notifications.id"), index=True)
    channel: Mapped[str] = mapped_column(String(24))  # in_app | push_simulated | sms_simulated
    status: Mapped[str] = mapped_column(String(12), default="pending", index=True)  # pending|sent|failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(String(200))
    simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    notification: Mapped[Notification] = relationship(back_populates="deliveries")


class IdempotencyRecord(Base):
    """Stored responses for retryable writes carrying an ``Idempotency-Key`` header."""

    __tablename__ = "ntf_idempotency_keys"
    __table_args__ = (UniqueConstraint("user_id", "scope", "key", name="uq_ntf_idempotency"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64))
    scope: Mapped[str] = mapped_column(String(48))
    key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    response: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
