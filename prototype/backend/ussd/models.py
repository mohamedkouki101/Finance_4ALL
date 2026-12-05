"""USSD channel tables (``ussd_`` prefix). Channel state only: no balance, no clear PIN, no raw ``text``.

- ``ussd_phone_links``: phone -> user + wallet account reference, PIN hash, lockout, self-block.
- ``ussd_sessions``: TTL bookkeeping per aggregator session.
- ``ussd_step_checks``: verdict of each PIN / activation-code entry, keyed by (session, position),
  so an aggregator retry never counts the same attempt twice.
- ``ussd_receipts``: one row per transfer, with provenance (ledger txn id, ledger kind, rule version).
- ``ussd_audit``: security-relevant channel events, visible to the user (no PIN, no ``text``).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base
from .util import naive, utcnow


def _now() -> datetime:
    return naive(utcnow())


class PhoneLink(Base):
    __tablename__ = "ussd_phone_links"

    phone_e164: Mapped[str] = mapped_column(String(16), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    account_ref: Mapped[str] = mapped_column(String(64))  # wallet/Fineract account, resolved by the backend
    display_name: Mapped[str] = mapped_column(String(24))  # first name shown to a sender for confirmation
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending | active | disabled
    pin_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pin_salt: Mapped[str | None] = mapped_column(String(32), nullable=True)
    failed_pin_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    transfers_blocked: Mapped[bool] = mapped_column(Boolean, default=False)  # user's own safety switch
    language: Mapped[str | None] = mapped_column(String(2), nullable=True)  # chosen on USSD; else app language
    activation_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    activation_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    activation_attempts: Mapped[int] = mapped_column(Integer, default=0)
    synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class UssdSession(Base):
    __tablename__ = "ussd_sessions"

    session_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    phone_e164: Mapped[str] = mapped_column(String(16))
    started_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    offset: Mapped[int] = mapped_column(Integer, default=0)  # inputs ignored after a TTL restart
    flow: Mapped[str] = mapped_column(String(10), default="menu")  # menu | activation, fixed at session start


class StepCheck(Base):
    __tablename__ = "ussd_step_checks"
    __table_args__ = (UniqueConstraint("session_id", "position", name="uq_ussd_step"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(128))
    position: Mapped[int] = mapped_column(Integer)  # absolute index of the input in ``text``
    kind: Mapped[str] = mapped_column(String(12))  # pin | activation
    verdict: Mapped[str] = mapped_column(String(8))  # ok | wrong | locked
    attempts_left: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class Receipt(Base):
    __tablename__ = "ussd_receipts"
    __table_args__ = (
        Index("ix_ussd_receipts_sender_day", "sender_user_id", "created_at"),
        Index("ix_ussd_receipts_recipient", "recipient_user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reference: Mapped[str | None] = mapped_column(String(16), unique=True, nullable=True)
    idem_key: Mapped[str] = mapped_column(String(64), unique=True)  # sha256, never includes the PIN
    session_id: Mapped[str] = mapped_column(String(128))
    sender_user_id: Mapped[str] = mapped_column(String(64))
    recipient_user_id: Mapped[str] = mapped_column(String(64))
    sender_label: Mapped[str] = mapped_column(String(24))
    recipient_label: Mapped[str] = mapped_column(String(24))
    amount_millimes: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), default="TND")
    ledger_txn_id: Mapped[str] = mapped_column(String(64))  # provenance: id returned by the ledger
    ledger_kind: Mapped[str] = mapped_column(String(16))  # simulated | fineract
    channel: Mapped[str] = mapped_column(String(8), default="ussd")
    rule_version: Mapped[str] = mapped_column(String(16))
    simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class AuditEvent(Base):
    __tablename__ = "ussd_audit"
    __table_args__ = (Index("ix_ussd_audit_user", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    phone_masked: Mapped[str] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(32))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
