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

from pydantic import BaseModel, ConfigDict, Field, model_validator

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
    rule: Text                       # the golden rule, one line
    story: Text                      # a ~30-second real-life story
    body: list[Text] = Field(max_length=2)
    check_item_ids: list[str] = Field(min_length=1, max_length=2)
    try_scenario_id: str             # "Try it": the lab scenario that practises this rule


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
    mistake_tag: str | None = None  # a negative reason may name a pattern from mistakes.json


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


class ScenarioPrediction(BaseModel):
    """Asked after the learner sets the decision, before the result. ``engine_passed``: yes/no;
    ``first_shortfall_month``: a month number or 0 for never (income_smoothing only)."""

    model_config = ConfigDict(extra="forbid")
    question: Text
    kind: Literal["engine_passed", "first_shortfall_month"]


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
    prediction: ScenarioPrediction | None = None


class AssessmentForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    item_ids: list[str]


# --- Seasons (fictional 12-month story games) and the mistake catalogue -------------------------------

class MistakeTagRef(BaseModel):
    """A pattern an option may show. ``shortfall_within_3``: only if essentials go uncovered in this month or
    the next 3. Family-support options may only use that conditional form."""

    model_config = ConfigDict(extra="forbid")
    tag: str
    when: Literal["always", "shortfall_within_3"]


class ScheduledCost(BaseModel):
    model_config = ConfigDict(extra="forbid")
    month_offset: int = Field(ge=1)
    amount: int = Field(gt=0)


class SeasonOption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    text: Text
    cost_now: int = Field(default=0, ge=0)
    income_change: int = 0
    from_reserve: bool = False
    schedule: list[ScheduledCost] = []
    mistake_tags: list[MistakeTagRef] = []
    family_support: bool = False
    scam: bool = False


class SeasonEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    text: Text
    moment: bool = False  # a known calendar moment (Ramadan, Aïd, rentrée)
    options: list[SeasonOption] = Field(min_length=2)


class Checkpoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["essentials_covered", "reserve_drawn"]
    question: Text


class SeasonMonth(BaseModel):
    model_config = ConfigDict(extra="forbid")
    month: int = Field(ge=1, le=12)
    label: Text
    income: int = Field(ge=0)
    fixed_costs: int = Field(ge=0)
    essentials: int = Field(ge=0)
    event: SeasonEvent
    hints: list[Text] = Field(default=[], max_length=2)
    why: Text
    checkpoint: Checkpoint | None = None


class Season(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    version: int
    title: Text
    persona: Text
    place: Text
    independent: bool = False
    dimensions: list[str] = Field(default_factory=lambda: list(_dimensions()))
    opening_balance: int = Field(ge=0)
    opening_reserve: int = Field(ge=0)
    months: list[SeasonMonth] = Field(min_length=12, max_length=12)
    check_paths: dict[Literal["safe", "learning"], list[dict]]  # tests and demo only, never served

    @model_validator(mode="after")
    def _months_in_order(self) -> "Season":
        if [m.month for m in self.months] != list(range(1, 13)):
            raise ValueError(f"season {self.id}: months must be numbered 1..12")
        return self


class Mistake(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    text: Text           # neutral: describes what happened, never the person
    observed: Text       # "why" for a recommendation; must contain {months}
    rule_lesson_id: str
    replay_scenario_id: str

    @model_validator(mode="after")
    def _has_placeholder(self) -> "Mistake":
        if "{months}" not in self.observed.fr or "{months}" not in self.observed.ar:
            raise ValueError(f"mistake {self.id}: observed text needs a {{months}} placeholder")
        return self


def _dimensions() -> tuple[str, ...]:
    from .models import DIMENSIONS

    return DIMENSIONS


class ContentBundle(BaseModel):
    lessons: dict[str, Lesson]
    items: dict[str, Item]
    scenarios: dict[str, Scenario]
    forms: dict[str, AssessmentForm]
    seasons: dict[str, Season] = {}
    mistakes: dict[str, Mistake] = {}


def _validate(bundle: ContentBundle) -> ContentBundle:
    """Cross-file checks. A bad file fails at load (and in tests), never half-way through a demo."""
    tags = bundle.mistakes
    for m in tags.values():
        if m.rule_lesson_id not in bundle.lessons or m.replay_scenario_id not in bundle.scenarios:
            raise ValueError(f"mistake {m.id}: unknown rule lesson or replay scenario")
    for lesson in bundle.lessons.values():
        if lesson.try_scenario_id not in bundle.scenarios:
            raise ValueError(f"lesson {lesson.id}: unknown try_scenario_id")
    for s in bundle.scenarios.values():
        if s.prediction and s.prediction.kind == "first_shortfall_month" and s.engine != "income_smoothing":
            raise ValueError(f"scenario {s.id}: first_shortfall_month needs the income_smoothing engine")
        for r in s.reasons:
            if r.mistake_tag and r.mistake_tag not in tags:
                raise ValueError(f"scenario {s.id}: unknown mistake tag {r.mistake_tag}")
    for season in bundle.seasons.values():
        for month in season.months:
            if season.independent and month.hints:
                raise ValueError(f"season {season.id}: an independent season has no hints")
            for o in month.event.options:
                for ref in o.mistake_tags:
                    if ref.tag not in tags:
                        raise ValueError(f"season {season.id}: unknown mistake tag {ref.tag}")
                    if o.family_support and ref.when == "always":
                        raise ValueError(f"season {season.id}: family support option {o.id} can only carry "
                                         "conditional tags")
    return bundle


def _read(path: Path, name: str) -> list[dict]:
    return json.loads((path / f"{name}.json").read_text(encoding="utf-8"))


@lru_cache
def _load(path: Path) -> ContentBundle:
    return _validate(ContentBundle(
        lessons={d["id"]: Lesson(**d) for d in _read(path, "lessons")},
        items={d["id"]: Item(**d) for d in _read(path, "items")},
        scenarios={d["id"]: Scenario(**d) for d in _read(path, "scenarios")},
        forms={d["id"]: AssessmentForm(**d) for d in _read(path, "assessments")},
        seasons={d["id"]: Season(**d) for d in _read(path, "seasons")},
        mistakes={d["id"]: Mistake(**d) for d in _read(path, "mistakes")},
    ))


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


def get_season(season_id: str) -> Season:
    return load_content().seasons[season_id]


def get_mistake(tag: str) -> Mistake:
    return load_content().mistakes[tag]


def season_params(season: Season) -> dict:
    """Engine params for the ``season`` engine (millimes)."""
    return {
        "opening_balance": season.opening_balance,
        "opening_reserve": season.opening_reserve,
        "months": [{
            "income": m.income, "fixed_costs": m.fixed_costs, "essentials": m.essentials,
            "event": {"id": m.event.id, "moment": m.event.moment,
                      "options": [o.model_dump(exclude={"text"}) for o in m.event.options]},
        } for m in season.months],
    }
