"""Schemas. Amounts are TND decimal strings (3 places), datetimes ISO 8601 with timezone."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Amount = Annotated[Decimal, Field(gt=0, le=Decimal("1000000"), max_digits=10, decimal_places=3)]


class TransactionEvent(BaseModel):
    """Same JSON as dimension 4's transaction event (wallet integration emits it once,
    after the Fineract operation is final). Unknown fields are ignored here."""

    model_config = ConfigDict(extra="ignore")

    event_id: str = Field(min_length=1, max_length=128)
    txn_id: str = Field(min_length=1, max_length=128)
    user_id: str = Field(min_length=1, max_length=64)  # backend-resolved, never from a client
    direction: Literal["debit", "credit"]
    txn_type: str = Field(max_length=32)
    amount: Amount
    currency: Literal["TND"] = "TND"
    status: Literal["completed", "pending", "failed", "reversed"]
    occurred_at: AwareDatetime
    source: Literal["fineract", "synthetic", "ussd_simulator"] = "synthetic"
    simulated: bool = True


class BehaviorEvent(BaseModel):
    """Verified behavior reported by another module (in-process or internal HTTP)."""

    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=1, max_length=128)
    user_id: str = Field(min_length=1, max_length=64)
    kind: Literal["savings_contribution", "budget_week_kept", "learning_completed", "security_feature_enabled",
                  "protected_purchase_completed", "protected_sale_completed"]
    ref: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9:_.\-]+$",
                            description="lesson id, feature name, escrow id...")
    occurred_at: AwareDatetime
    source_module: str = Field(max_length=32)
    simulated: bool = True


class GrantOut(BaseModel):
    rule_code: str
    points: int
    title: str


class EvaluationResult(BaseModel):
    event_id: str
    status: Literal["processed", "duplicate", "not_eligible", "disabled", "error"]
    granted: list[GrantOut] = []
    points_total: int = 0


class BadgeOut(BaseModel):
    code: str
    title: str
    family: str
    earned_at: datetime


class ChallengeOut(BaseModel):
    code: str
    title: str
    description: str
    target: int
    bonus_points: int
    status: Literal["available", "active", "completed", "left"]
    progress: int = 0


class RewardSummary(BaseModel):
    points: int
    level: str | None
    level_title: str | None
    next_level: str | None
    families_achieved: list[str]
    families_missing: list[str]
    next_level_hint: str | None
    badges: list[BadgeOut]
    challenges: list[ChallengeOut]
    enabled: bool
    rule_version: str
    disclaimer: str


class LedgerItem(BaseModel):
    id: int
    points_delta: int
    rule_code: str
    title: str
    explanation: str
    source_txn_id: str | None
    source_event_id: str | None
    reverses_entry_id: int | None
    rule_version: str
    simulated: bool
    created_at: datetime


class LedgerPage(BaseModel):
    items: list[LedgerItem]
    page: int
    page_size: int
    total: int


class RuleOut(BaseModel):
    code: str
    title: str
    how_to_earn: str
    points: int
    family: str
    limit: str


class RulesOut(BaseModel):
    rule_version: str
    rules: list[RuleOut]
    levels: list[dict]
    not_rewarded: list[str]
    disclaimer: str


class PreferencesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    show_level: bool | None = None


class PreferencesOut(BaseModel):
    enabled: bool
    show_level: bool


# ------------------------------------------------------------------ payment reminders
class ReminderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=2, max_length=60)
    expected_amount: Amount | None = None
    schedule: Literal["monthly", "weekly", "once"]
    day_of_month: int | None = Field(default=None, ge=1, le=31)
    weekday: int | None = Field(default=None, ge=0, le=6)
    due_date: date | None = None
    remind_days_before: int = Field(default=2, ge=0, le=7)

    @model_validator(mode="after")
    def _check(self) -> ReminderIn:
        need = {"monthly": "day_of_month", "weekly": "weekday", "once": "due_date"}[self.schedule]
        for f in ("day_of_month", "weekday", "due_date"):
            if (getattr(self, f) is None) == (f == need):
                raise ValueError(f"{self.schedule} reminders need {need} (and only it)")
        return self


class ReminderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, min_length=2, max_length=60)
    expected_amount: Amount | None = None
    remind_days_before: int | None = Field(default=None, ge=0, le=7)
    active: bool | None = None


class ReminderOut(BaseModel):
    id: int
    label: str
    expected_amount: str | None
    schedule: str
    day_of_month: int | None
    weekday: int | None
    due_date: date | None
    remind_days_before: int
    active: bool
    next_due: date | None
    days_left: int | None
    last_paid_due: date | None
    simulated_payment: bool = False  # reminders never move money


class ReminderRun(BaseModel):
    reminders_sent: int
