"""Mistake patterns from Lab play (learning data only, never a credit or worth signal).

A *Lab attempt* is a submitted simulation or a completed season run; in-progress runs, previews and replays do
not count. One attempt counts once for a tag, however many months carry it. Tags come from season options,
season engine flags, and negative scenario reasons that name a ``mistake_tag``.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .content import Scenario, Text, get_mistake, get_season
from .models import Attempt

RECENT_LAB_ATTEMPTS = 10
NO_MONTHS = Text(fr="dans des exercices", ar="في تمارين")


def tags_from_reasons(scenario: Scenario, reason_ids: list[str]) -> list[dict]:
    by_id = {r.id: r for r in scenario.reasons}
    tags = dict.fromkeys(by_id[r].mistake_tag for r in dict.fromkeys(reason_ids)
                         if r in by_id and by_id[r].weight < 0 and by_id[r].mistake_tag)
    return [{"tag": t, "months": []} for t in tags]


def lab_attempts(session: Session, user_id: str, limit: int = RECENT_LAB_ATTEMPTS) -> list[Attempt]:
    return list(session.scalars(
        select(Attempt).where(Attempt.user_id == user_id, Attempt.kind.in_(("simulation", "season")),
                              Attempt.status == "submitted")
        .order_by(Attempt.submitted_at.desc(), Attempt.id).limit(limit)))


def mistake_patterns(session: Session, user_id: str) -> list[dict]:
    """Tags across the last 10 Lab attempts: attempts counted once; months from the latest season attempt."""
    out: dict[str, dict] = {}
    for attempt in lab_attempts(session, user_id):  # newest first
        result = attempt.result or {}
        for entry in result.get("mistake_tags", []):
            row = out.setdefault(entry["tag"], {"tag": entry["tag"], "attempts": 0, "attempt_ids": [],
                                                "months": [], "season_id": None})
            row["attempts"] += 1
            row["attempt_ids"].append(attempt.id)
            if attempt.kind == "season" and row["season_id"] is None:
                row["season_id"], row["months"] = result.get("season_id"), list(entry.get("months", []))
    return sorted(out.values(), key=lambda p: (-p["attempts"], -len(p["months"]), p["tag"]))


def _join(labels: list[str], last: str) -> str:
    return labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + f" {last} " + labels[-1]


def observed_text(tag: str, season_id: str | None, months: list[int]) -> Text:
    """The mistake's ``observed`` text with the months named (e.g. "septembre et février"), never the person."""
    mistake = get_mistake(tag)
    if season_id and months:
        season = get_season(season_id)
        fr = _join([season.months[m - 1].label.fr.lower() for m in months], "et")
        ar = _join([season.months[m - 1].label.ar for m in months], "و")
        where = Text(fr=fr, ar=ar)
    else:
        where = NO_MONTHS
    return Text(fr=mistake.observed.fr.replace("{months}", where.fr),
                ar=mistake.observed.ar.replace("{months}", where.ar))
