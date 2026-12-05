"""AUTONOMY tables: learning records, user-entered goals and category corrections. Never balances or
transactions (those are read from the wallet source).

Must match ``prototype/database/migrations/aut_*.sql``. Timestamps are naive UTC.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base

DIMENSIONS = ("knowledge", "decision_making", "planning", "risk_awareness", "confidence_independence")
STAGES = ("none", "discover", "apply", "master")
STAGE_RANK = {s: i for i, s in enumerate(STAGES)}
LANGUAGES = ("fr", "ar", "tn")


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _uuid() -> str:
    return str(uuid.uuid4())


class LearnerProfile(Base):
    __tablename__ = "aut_learner_profiles"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    language: Mapped[str] = mapped_column(String(2), default="fr")
    onboarding_state: Mapped[str] = mapped_column(String(24), default="new")
    nudges_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Consent(Base):
    __tablename__ = "aut_consents"
    __table_args__ = (UniqueConstraint("user_id", "scope", name="uq_aut_consent_user_scope"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    scope: Mapped[str] = mapped_column(String(64))
    granted: Mapped[bool] = mapped_column(Boolean, default=True)
    granted_at: Mapped[datetime | None] = mapped_column(DateTime)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Attempt(Base):
    __tablename__ = "aut_attempts"
    __table_args__ = (UniqueConstraint("user_id", "kind", "idempotency_key", name="uq_aut_attempt_idem"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # lesson_check | assessment | simulation | season
    content_id: Mapped[str] = mapped_column(String(64))
    content_version: Mapped[int] = mapped_column(Integer, default=1)
    assessment_form: Mapped[str | None] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(12), default="open")  # open | submitted
    assisted: Mapped[bool] = mapped_column(Boolean, default=False)
    hints_used: Mapped[int] = mapped_column(Integer, default=0)
    idempotency_key: Mapped[str | None] = mapped_column(String(128))
    request_hash: Mapped[str | None] = mapped_column(String(64))
    result: Mapped[dict | None] = mapped_column(JSON)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)


class AttemptResponse(Base):
    __tablename__ = "aut_attempt_responses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("aut_attempts.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    item_id: Mapped[str] = mapped_column(String(64))
    concept_id: Mapped[str | None] = mapped_column(String(64))
    answer: Mapped[dict] = mapped_column(JSON)
    correct: Mapped[bool | None] = mapped_column(Boolean)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    rubric_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SimulationSession(Base):
    __tablename__ = "aut_simulation_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("aut_attempts.id", ondelete="CASCADE"), unique=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    scenario_id: Mapped[str] = mapped_column(String(64))
    is_transfer: Mapped[bool] = mapped_column(Boolean, default=False)
    inputs: Mapped[dict] = mapped_column(JSON, default=dict)  # {name: {value, origin, source, as_of}}
    decisions: Mapped[dict | None] = mapped_column(JSON)
    outputs: Mapped[dict | None] = mapped_column(JSON)
    engine: Mapped[str] = mapped_column(String(32))
    engine_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    explanation: Mapped[str | None] = mapped_column(Text)  # learner's own words, deletable


class CapabilityEvidence(Base):
    __tablename__ = "aut_capability_evidence"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    dimension: Mapped[str] = mapped_column(String(32))
    layer: Mapped[str] = mapped_column(String(16))  # knowledge | application | transfer
    passed: Mapped[bool] = mapped_column(Boolean)
    score: Mapped[float] = mapped_column(Float)
    independent: Mapped[bool] = mapped_column(Boolean)
    hints_used: Mapped[int] = mapped_column(Integer, default=0)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("aut_attempts.id", ondelete="CASCADE"), index=True)
    content_id: Mapped[str] = mapped_column(String(64))
    rule_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class StageChange(Base):
    __tablename__ = "aut_capability_stage_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    dimension: Mapped[str] = mapped_column(String(32))
    from_stage: Mapped[str] = mapped_column(String(12))
    to_stage: Mapped[str] = mapped_column(String(12))
    rule_version: Mapped[str] = mapped_column(String(32))
    evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Recommendation(Base):
    __tablename__ = "aut_recommendations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(24))  # take_baseline | lesson | scenario | take_reassessment
    target_id: Mapped[str] = mapped_column(String(64))
    reason_code: Mapped[str] = mapped_column(String(40))
    dimension: Mapped[str | None] = mapped_column(String(32))
    trigger_evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(12), default="open")  # open | dismissed | snoozed | done | expired
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime)
    rule_version: Mapped[str] = mapped_column(String(32))
    detail: Mapped[dict | None] = mapped_column(JSON)  # {"fr", "ar"}: what was observed (reco-v3)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class MentorInteraction(Base):
    """Audit of mentor turns: mode, tool names and outcome only. Never message text."""

    __tablename__ = "aut_mentor_interactions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    mode: Mapped[str] = mapped_column(String(12))
    outcome: Mapped[str] = mapped_column(String(16))
    used_llm: Mapped[bool] = mapped_column(Boolean, default=False)
    tool_calls: Mapped[list] = mapped_column(JSON, default=list)
    simulation_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class CategoryOverride(Base):
    """A user's correction of a category, for one transaction or for every transaction of a counterparty."""

    __tablename__ = "aut_category_overrides"
    __table_args__ = (UniqueConstraint("user_id", "txn_id", name="uq_aut_override_txn"),
                      UniqueConstraint("user_id", "counterparty", name="uq_aut_override_counterparty"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    txn_id: Mapped[str | None] = mapped_column(String(64))
    counterparty: Mapped[str | None] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class SavingsGoal(Base):
    """A user's own savings objective. Progress is self-reported; nothing here moves money."""

    __tablename__ = "aut_savings_goals"
    __table_args__ = (UniqueConstraint("user_id", "idempotency_key", name="uq_aut_goal_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    label: Mapped[str] = mapped_column(String(60))
    target: Mapped[int] = mapped_column(Integer)  # millimes
    target_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(12), default="active")  # active | achieved | archived
    idempotency_key: Mapped[str | None] = mapped_column(String(128))
    request_hash: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class GoalEntry(Base):
    """An amount the user says they set aside (or took back, negative). Self-reported, user_entered."""

    __tablename__ = "aut_goal_entries"
    __table_args__ = (UniqueConstraint("user_id", "idempotency_key", name="uq_aut_goal_entry_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    goal_id: Mapped[str] = mapped_column(ForeignKey("aut_savings_goals.id"), index=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    entered_on: Mapped[date] = mapped_column(Date)
    idempotency_key: Mapped[str | None] = mapped_column(String(128))
    request_hash: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class NudgeDismissal(Base):
    """A suggestion the user dismissed; that key is never suggested again."""

    __tablename__ = "aut_nudge_dismissals"
    __table_args__ = (UniqueConstraint("user_id", "nudge_key", name="uq_aut_nudge_dismissal"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    nudge_key: Mapped[str] = mapped_column(String(128))
    dismissed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SelfReport(Base):
    """The user's own weekly check-in (self-reported behaviour, one row per ISO week)."""

    __tablename__ = "aut_self_reports"
    __table_args__ = (UniqueConstraint("user_id", "week_start", name="uq_aut_self_report_week"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    week_start: Mapped[date] = mapped_column(Date)
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class SeasonRun(Base):
    """One play-through of a fictional season. States are recomputed by the engine; stored for reading."""

    __tablename__ = "aut_season_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("aut_attempts.id", ondelete="CASCADE"), unique=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    season_id: Mapped[str] = mapped_column(String(64))
    season_version: Mapped[int] = mapped_column(Integer)
    independent: Mapped[bool] = mapped_column(Boolean, default=False)
    decisions: Mapped[list] = mapped_column(JSON, default=list)     # [{option_id, set_aside, assisted}]
    states: Mapped[list] = mapped_column(JSON, default=list)        # engine month states
    months_played: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(12), default="in_progress")  # in_progress | completed
    assisted_months: Mapped[list] = mapped_column(JSON, default=list)
    hints_by_month: Mapped[dict] = mapped_column(JSON, default=dict)
    month_keys: Mapped[dict] = mapped_column(JSON, default=dict)    # {month: {key, hash, result}}
    engine_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)


class Prediction(Base):
    """A "predict, then run" answer, checked against the engine when given. Learning data only."""

    __tablename__ = "aut_predictions"
    __table_args__ = (UniqueConstraint("attempt_id", "month", name="uq_aut_prediction_month"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("aut_attempts.id", ondelete="CASCADE"), index=True)
    run_id: Mapped[str | None] = mapped_column(String(36))
    month: Mapped[int | None] = mapped_column(Integer)
    content_id: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(32))
    decision: Mapped[dict] = mapped_column(JSON, default=dict)
    answer: Mapped[dict] = mapped_column(JSON)        # {"value": ...}
    expected: Mapped[dict] = mapped_column(JSON)      # {"value": ...}
    correct: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SelfCheck(Base):
    """Confidence self-check (self-reported, not a validated scale). Never evidence, never a stage."""

    __tablename__ = "aut_self_checks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
