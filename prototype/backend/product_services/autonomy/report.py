"""Progress report (report-v1) and weekly self-reports. Deterministic; the four evidence classes stay apart:

- learning:      lesson checks and assessments (what the learner knows in exercises)
- simulated:     simulations in the lab (decisions on fictional or personal scenarios)
- self_reported: the learner's own weekly check-in (not verified)
- platform:      wallet data, labelled simulated in this prototype, only with the spending consent

No class is turned into another, nothing is a credit or worth signal, and no data reads "insufficient", not 0.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import growth
from .consent import has_consent
from .content import load_content
from .errors import api_error
from .models import DIMENSIONS, STAGE_RANK, Attempt, CapabilityEvidence, SelfReport, utcnow
from .progression import ASSESSMENT_DISCLAIMER, get_progress

RULE_VERSION = "report-v2"  # v2: + growth_story
SELF_REPORT_KEYS = ("tracked_spending", "kept_budget", "set_aside", "checked_offer")
MAX_NEEDS_WORK = 2


def _day(value: datetime) -> str:
    return value.date().isoformat()


def _first_passes(session: Session, user_id: str, layer: str, ids: set[str] | None = None) -> list[tuple[str, str]]:
    rows = session.scalars(select(CapabilityEvidence).where(
        CapabilityEvidence.user_id == user_id, CapabilityEvidence.layer == layer, CapabilityEvidence.passed,
    ).order_by(CapabilityEvidence.created_at))
    seen: dict[str, str] = {}
    for e in rows:
        if (ids is None or e.content_id in ids) and e.content_id not in seen:
            seen[e.content_id] = _day(e.created_at)
    return list(seen.items())


def _decision_quality(attempts: list[Attempt]) -> dict:
    out: dict[str, dict] = {}
    scenarios = load_content().scenarios
    for a in attempts:
        result = a.result or {}
        scenario = scenarios.get(result.get("scenario_id") or a.content_id)
        if scenario is None:  # content removed since (history kept by aut_003): not counted
            continue
        best = sum(r.weight for r in scenario.reasons if r.weight > 0) or 1
        score = round(max(0, result.get("reasons_score", 0)) / best, 2)
        row = out.setdefault(scenario.domain, {"first_score": score, "latest_score": score, "attempts": 0,
                                               "latest_passed": None})
        row["latest_score"], row["latest_passed"] = score, bool(result.get("passed"))
        row["attempts"] += 1
    return out


def _self_reported(session: Session, user_id: str) -> dict:
    rows = list(session.scalars(select(SelfReport).where(SelfReport.user_id == user_id)))
    if not rows:
        return {"weeks": 0, "yes_counts": None}
    return {"weeks": len(rows),
            "yes_counts": {k: sum(1 for r in rows if (r.answers or {}).get(k)) for k in SELF_REPORT_KEYS}}


def _platform(session: Session, user_id: str) -> dict:
    from .spending import service as spending

    out = {"label": "simulated", "consent": False, "months_with_data": None, "months_with_positive_net": None}
    if not has_consent(session, user_id, spending.SPENDING_SCOPE):
        return out
    flows = spending.monthly_flows(session, user_id, 6)
    return {**out, "consent": True, "months_with_data": len(flows),
            "months_with_positive_net": sum(1 for f in flows if f["net"] > 0) if flows else None}


def build_report(session: Session, user_id: str, now: datetime | None = None) -> dict:
    from .recommendations import recommendation_view, refresh_recommendations

    now = now or utcnow()
    progress = get_progress(session, user_id)
    stages, latest = progress["stages"], progress["latest"] or {}
    submitted = list(session.scalars(select(Attempt).where(Attempt.user_id == user_id, Attempt.status == "submitted")
                                     .order_by(Attempt.submitted_at)))
    simulations = [a for a in submitted if a.kind == "simulation"]
    insufficient = not submitted
    learned = _first_passes(session, user_id, "knowledge", set(load_content().lessons))
    challenges = _first_passes(session, user_id, "transfer")
    needs_work = [] if insufficient else sorted(
        (d for d in DIMENSIONS if stages[d] != "master"),
        key=lambda d: (STAGE_RANK[stages[d]], latest.get(d, 0), DIMENSIONS.index(d)))[:MAX_NEEDS_WORK]
    return {
        "learned": [{"lesson_id": i, "passed_on": d} for i, d in learned],
        "skills": {"stages": stages, "timeline": progress["history"]},
        "challenges": [{"scenario_id": i, "passed_on": d} for i, d in challenges],
        "decision_quality": _decision_quality(simulations),
        "needs_work": needs_work,
        "next": [recommendation_view(r) for r in refresh_recommendations(session, user_id, now)],
        "evidence": {
            "learning": {"lesson_checks_passed": len(learned),
                         "assessments": progress["engagement"]["assessments"],
                         "baseline": progress["baseline"], "latest": progress["latest"]},
            "simulated": {"simulations": len(simulations),
                          "passed": sum(1 for a in simulations if (a.result or {}).get("passed"))
                          if simulations else None},
            "self_reported": _self_reported(session, user_id),
            "platform": _platform(session, user_id),
        },
        "growth_story": growth.growth_story(session, user_id),
        "insufficient_data": insufficient,
        "disclaimer": ASSESSMENT_DISCLAIMER,
        "rule_version": RULE_VERSION,
    }


# --- Weekly self-report ---------------------------------------------------------------------------

def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def self_report_view(row: SelfReport) -> dict:
    return {"week_start": row.week_start.isoformat(), "answers": row.answers, "origin": "self_reported",
            "updated_at": row.updated_at.isoformat() + "Z"}


def upsert_self_report(session: Session, user_id: str, answers: dict, week_of: date | None) -> dict:
    today = date.today()
    week = _monday(week_of or today)
    if week > _monday(today):
        raise api_error(422, "future_week", "A check-in can only be about this week or a past one")
    row = session.scalar(select(SelfReport).where(SelfReport.user_id == user_id, SelfReport.week_start == week))
    if row is None:
        row = SelfReport(user_id=user_id, week_start=week)
        session.add(row)
    row.answers = {k: bool(answers[k]) for k in SELF_REPORT_KEYS}
    row.updated_at = utcnow()
    session.commit()
    return self_report_view(row)


def list_self_reports(session: Session, user_id: str, limit: int = 12) -> list[dict]:
    rows = session.scalars(select(SelfReport).where(SelfReport.user_id == user_id)
                           .order_by(SelfReport.week_start.desc()).limit(limit))
    return [self_report_view(r) for r in rows]
