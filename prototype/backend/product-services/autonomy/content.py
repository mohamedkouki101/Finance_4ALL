"""Versioned learning content (JSON files in git, FR + AR).

Content is data, not code: lessons, quiz items, scenarios and assessment forms live in
``autonomy/content/*.json``. Every attempt stores ``content_id`` + ``version`` so results
stay explainable after content changes. Derja (``tn``) users see the ``ar`` text.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

CONTENT_DIR = Path(__file__).resolve().parent / "content"


class Text(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fr: str = Field(min_length=1)
    ar: str = Field(min_length=1)

    def get(self, language: str) -> str:
        return self.fr if language == "fr" else self.ar


class Option(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    text: Text


class Lesson(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    version: int
    domain: str
    dimensions: list[str]
    concept_ids: list[str]
    title: Text
    summary: Text
    body: list[Text]
    check_item_ids: list[str]
    exercise_scenario_id: str | None = None  # the lab scenario to practise this lesson


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    version: int
    dimension: str
    concept_id: str
    lesson_id: str
    type: Literal["single_choice", "numeric"]
    prompt: Text
    options: list[Option] = []
    answer: str | float
    tolerance: float = 0
    explanation: Text


class Reason(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    text: Text
    weight: int


class DecisionField(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["amount", "choice", "multi"]
    label: Text
    options: list[Option] = []


class Event(BaseModel):
    """A surprise the learner can trigger in the lab, e.g. a medical bill in month 4 (millimes)."""

    id: str
    month: int = Field(ge=1)
    amount: int = Field(gt=0)
    text: Text


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    version: int
    domain: str
    engine: Literal["income_smoothing", "loan_comparison", "scam_spotting", "goal_projection", "budget_plan",
                    "purchase_options"]
    dimensions: list[str]
    is_transfer: bool = False
    personal: bool = False
    title: Text
    context: Text
    params: dict[str, Any] = {}
    personal_inputs: list[str] = []
    decision_schema: dict[str, DecisionField]
    reasons: list[Reason]
    pass_threshold: int
    hints: list[Text] = []
    lesson_id: str | None = None
    events: list[Event] = []


class AssessmentForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    item_ids: list[str]


class ContentBundle(BaseModel):
    lessons: dict[str, Lesson]
    items: dict[str, Item]
    scenarios: dict[str, Scenario]
    forms: dict[str, AssessmentForm]


def _read(path: Path, name: str) -> list[dict]:
    return json.loads((path / f"{name}.json").read_text(encoding="utf-8"))


@lru_cache
def _load(path: Path) -> ContentBundle:
    return ContentBundle(
        lessons={d["id"]: Lesson(**d) for d in _read(path, "lessons")},
        items={d["id"]: Item(**d) for d in _read(path, "items")},
        scenarios={d["id"]: Scenario(**d) for d in _read(path, "scenarios")},
        forms={d["id"]: AssessmentForm(**d) for d in _read(path, "assessments")},
    )


def load_content(path: Path | None = None) -> ContentBundle:
    return _load(path or CONTENT_DIR)


def get_lesson(lesson_id: str) -> Lesson:
    return load_content().lessons[lesson_id]


def get_item(item_id: str) -> Item:
    return load_content().items[item_id]


def get_scenario(scenario_id: str) -> Scenario:
    return load_content().scenarios[scenario_id]


def get_form(form: str) -> AssessmentForm:
    return load_content().forms[form]
