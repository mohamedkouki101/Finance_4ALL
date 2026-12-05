"""Tables (prefix ``rwd_``). Points are a ledger (append-only rows), never a mutable
total, and never money: they are tracked apart from the wallet ledger.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base
from .util import naive_utcnow


class LedgerEntry(Base):
    __tablename__ = "rwd_ledger"
    # One grant per (user, rule, source): replays and retries can never double-issue.
    __table_args__ = (UniqueConstraint("user_id", "rule_code", "source_key", name="uq_rwd_grant"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    points_delta: Mapped[int] = mapped_column(Integer)
    rule_code: Mapped[str] = mapped_column(String(40))
    rule_version: Mapped[str] = mapped_column(String(24))
    source_key: Mapped[str] = mapped_column(String(120))
    period_key: Mapped[str | None] = mapped_column(String(10))  # ISO week, for weekly caps
    source_event_id: Mapped[str | None] = mapped_column(String(128))
    source_txn_id: Mapped[str | None] = mapped_column(String(128), index=True)
    reverses_entry_id: Mapped[int | None] = mapped_column(Integer)
    details: Mapped[dict] = mapped_column(JSON, default=dict)  # never amounts
    simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow)


class ProcessedEvent(Base):
    __tablename__ = "rwd_processed_events"

    event_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(12))  # transaction | behavior
    status: Mapped[str] = mapped_column(String(16))
    points_granted: Mapped[int] = mapped_column(Integer, default=0)
    received_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow)


class ChallengeEnrollment(Base):
    __tablename__ = "rwd_challenge_enrollments"
    __table_args__ = (UniqueConstraint("user_id", "code", name="uq_rwd_challenge"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    code: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(10))  # active | completed | left
    joined_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)


class RewardPreference(Base):
    __tablename__ = "rwd_preferences"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    show_level: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow, onupdate=naive_utcnow)


class PaymentReminder(Base):
    __tablename__ = "rwd_payment_reminders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    label: Mapped[str] = mapped_column(String(60))
    expected_amount_millimes: Mapped[int | None] = mapped_column(BigInteger)
    schedule: Mapped[str] = mapped_column(String(8))  # monthly | weekly | once
    day_of_month: Mapped[int | None] = mapped_column(Integer)
    weekday: Mapped[int | None] = mapped_column(Integer)  # 0 = Monday
    due_date: Mapped[date | None] = mapped_column(Date)
    remind_days_before: Mapped[int] = mapped_column(Integer, default=2)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_notified_due: Mapped[date | None] = mapped_column(Date)
    last_paid_due: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow, onupdate=naive_utcnow)


class IdempotencyRecord(Base):
    __tablename__ = "rwd_idempotency"
    __table_args__ = (UniqueConstraint("user_id", "scope", "key", name="uq_rwd_idem"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64))
    scope: Mapped[str] = mapped_column(String(64))
    key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    response: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=naive_utcnow)
