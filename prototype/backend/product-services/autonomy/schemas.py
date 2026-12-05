"""Request/response models. Requests forbid extra fields (a body can never carry a user_id)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Language = Literal["fr", "ar", "tn"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProfileUpdate(Strict):
    language: Language | None = None
    nudges_enabled: bool | None = None

    @model_validator(mode="after")
    def _not_empty(self):
        if self.language is None and self.nudges_enabled is None:
            raise ValueError("give language or nudges_enabled")
        return self


class ProfileOut(BaseModel):
    user_id: str
    language: Language
    language_experimental: bool
    onboarding_state: str
    nudges_enabled: bool
    stages: dict[str, str]


class ConsentIn(Strict):
    scope: str


class ConsentOut(BaseModel):
    scope: str
    granted: bool
    granted_at: datetime | None
    withdrawn_at: datetime | None


class SimulationStart(Strict):
    scenario_id: str
    inputs: dict[str, str] | None = None  # decimal DT strings for personal inputs, e.g. {"target": "900.000"}
    goal_id: str | None = None


class SimulationSubmit(Strict):
    decisions: dict[str, Any]
    reason_ids: list[str] = Field(default_factory=list)
    event_ids: list[str] = Field(default_factory=list, max_length=5)
    explanation: str | None = Field(default=None, max_length=600)
    prediction_answer: str | int | None = None  # "predict, then run": optional, skipping records nothing


class LabPreview(Strict):
    scenario_id: str = Field(min_length=1, max_length=64)
    decisions: dict[str, Any]
    event_ids: list[str] = Field(default_factory=list, max_length=5)
    simulation_id: str | None = None


class LabCompare(Strict):
    scenario_id: str = Field(min_length=1, max_length=64)
    options: list[dict[str, Any]] = Field(min_length=2, max_length=3)
    event_ids: list[str] = Field(default_factory=list, max_length=5)
    simulation_id: str | None = None


class AnswersIn(Strict):
    answers: dict[str, str | float | int]


class AssessmentStart(Strict):
    form: Literal["baseline_a", "baseline_b"]


class RecommendationAction(Strict):
    action: Literal["dismiss", "snooze", "done"]
    snooze_days: int | None = Field(default=None, ge=1, le=14)


class MentorChatIn(Strict):
    message: str = Field(min_length=1, max_length=2000)
    mode: Literal["explain", "teach", "challenge", "reflect", "hint"] = "explain"
    simulation_id: str | None = None
    lesson_id: str | None = None
    attempt_id: str | None = Field(default=None, max_length=36)
    season_run_id: str | None = Field(default=None, max_length=36)
    season_month: int | None = Field(default=None, ge=1, le=12)  # the month card the learner is looking at
    conversation_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$")


class CategoryCorrection(Strict):
    category: str = Field(min_length=1, max_length=32)
    apply_to_counterparty: bool = False


class GoalIn(Strict):
    label: str = Field(min_length=1, max_length=60)
    target: str = Field(min_length=1, max_length=20)
    target_date: date | None = None


class GoalUpdate(Strict):
    label: str | None = Field(default=None, min_length=1, max_length=60)
    target: str | None = Field(default=None, min_length=1, max_length=20)
    target_date: date | None = None
    status: Literal["active", "archived"] | None = None


class GoalEntryIn(Strict):
    amount: str = Field(min_length=1, max_length=20)
    entered_on: date | None = None


class SelfReportIn(Strict):
    tracked_spending: bool
    kept_budget: bool
    set_aside: bool
    checked_offer: bool
    week_of: date | None = None  # any day of the week the check-in is about; default this week


class SeasonMonthIn(Strict):
    option_id: str = Field(min_length=1, max_length=64)
    set_aside: str | int = Field(description="decimal DT, e.g. \"50.000\"")


class SeasonPredictionIn(Strict):
    month: int = Field(ge=1, le=12)
    option_id: str = Field(min_length=1, max_length=64)
    set_aside: str | int
    answer: Literal["yes", "no"]


class SeasonReplayDecision(Strict):
    option_id: str = Field(min_length=1, max_length=64)
    set_aside: str | int = 0


class SeasonReplayIn(Strict):
    run_id: str = Field(min_length=1, max_length=36)
    from_month: int = Field(ge=1, le=12)
    decisions: list[SeasonReplayDecision] = Field(min_length=1, max_length=12)


SelfCheckKey = Literal["plan_big_expense", "new_decision_alone", "unexpected_expense"]


class SelfCheckIn(Strict):
    answers: dict[SelfCheckKey, int]

    @model_validator(mode="after")
    def _complete(self):
        if set(self.answers) != {"plan_big_expense", "new_decision_alone", "unexpected_expense"}:
            raise ValueError("answer the three statements")
        if any(not 1 <= v <= 5 for v in self.answers.values()):
            raise ValueError("answers are 1 to 5")
        return self
