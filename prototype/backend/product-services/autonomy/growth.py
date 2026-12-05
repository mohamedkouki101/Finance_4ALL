"""Growth story (pillar C): progress shown as what changed in Lab behaviour, never as engagement.

- Then vs now: for each season played twice or more, first vs latest completed run.
- Stage timeline, and mistake patterns that stopped appearing in the latest season runs.
- Confidence self-check: self-reported, not a validated scale, shown apart; never evidence, never a stage.
- Weekly real-life tasks (self-reported) and wallet signals (simulated, consent only) stay separate.
No counter of lessons read, time spent or completions appears here.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .content import Text, get_mistake, get_season
from .errors import api_error
from .models import Prediction, SeasonRun, SelfCheck, utcnow

RULE_VERSION = "growth-v1"
SELF_CHECK_EVERY = timedelta(days=14)
MIN_ABSENT_RUNS = 2
SELF_CHECK_LABEL = "self_reported_not_validated"
SELF_CHECK_STATEMENTS: dict[str, Text] = {
    "plan_big_expense": Text(fr="Je sais comment prévoir une dépense importante.",
                             ar="أعرف كيف أستعدّ لمصروف كبير."),
    "new_decision_alone": Text(fr="Je peux prendre une décision d'argent nouvelle sans aide.",
                               ar="أستطيع اتخاذ قرار مالي جديد دون مساعدة."),
    "unexpected_expense": Text(fr="Je sais quoi faire si une dépense imprévue arrive.",
                               ar="أعرف ماذا أفعل إذا جاء مصروف غير متوقّع."),
}
SELF_CHECK_NOTE = Text(
    fr="Ce que vous en pensez vous-même : formulations inspirées des items de compétence financière du CFPB, "
       "ce n'est pas une échelle validée. Cela ne change jamais votre progression.",
    ar="رأيك الشخصي: صياغة مستوحاة من بنود الكفاءة المالية لـ CFPB، وليست مقياسًا معتمدًا. لا تغيّر تقدّمك أبدًا.")


# --- Confidence self-check -----------------------------------------------------------------------

def _checks(session: Session, user_id: str) -> list[SelfCheck]:
    return list(session.scalars(select(SelfCheck).where(SelfCheck.user_id == user_id)
                                .order_by(SelfCheck.created_at)))


def self_check_due(session: Session, user_id: str, now: datetime | None = None) -> bool:
    now = now or utcnow()
    started = session.scalar(select(SeasonRun.id).where(SeasonRun.user_id == user_id).limit(1)) is not None
    if not started:
        return False
    checks = _checks(session, user_id)
    return not checks or now - checks[-1].created_at >= SELF_CHECK_EVERY


def _check_view(row: SelfCheck) -> dict:
    return {"date": row.created_at.date().isoformat(), "answers": row.answers, "origin": "self_reported"}


def save_self_check(session: Session, user_id: str, answers: dict[str, int], now: datetime | None = None) -> dict:
    now = now or utcnow()
    if not self_check_due(session, user_id, now):
        raise api_error(409, "too_soon", "The confidence check is offered at the first season, then every 14 days")
    row = SelfCheck(user_id=user_id, answers=dict(answers), created_at=now)
    session.add(row)
    session.commit()
    return _check_view(row)


def self_checks_view(session: Session, user_id: str) -> dict:
    return {"due": self_check_due(session, user_id), "label": SELF_CHECK_LABEL,
            "statements": {k: v.model_dump() for k, v in SELF_CHECK_STATEMENTS.items()},
            "note": SELF_CHECK_NOTE.model_dump(),
            "entries": [_check_view(r) for r in _checks(session, user_id)]}


# --- Growth story --------------------------------------------------------------------------------

def _completed_runs(session: Session, user_id: str) -> list[SeasonRun]:
    return list(session.scalars(select(SeasonRun).where(SeasonRun.user_id == user_id,
                                                        SeasonRun.status == "completed")
                                .order_by(SeasonRun.completed_at, SeasonRun.id)))


def _metrics(session: Session, run: SeasonRun) -> dict:
    from . import seasons

    states = run.states
    predictions = list(session.scalars(select(Prediction.correct).where(Prediction.run_id == run.id)))
    return {
        "lowest_balance": min(s["balance"] for s in states),
        "shortfall_months": sum(1 for s in states if s["short_by"] > 0),
        "events_absorbed": sum(1 for s in states if s["essentials_covered"]),
        "months_unassisted": seasons.MONTHS - len(set(run.assisted_months or [])),
        "prediction_accuracy": round(sum(predictions) / len(predictions), 2) if predictions else None,
        "completed_on": run.completed_at.date().isoformat(),
    }


def _then_vs_now(session: Session, runs: list[SeasonRun]) -> list[dict]:
    by_season: dict[str, list[SeasonRun]] = {}
    for r in runs:
        by_season.setdefault(r.season_id, []).append(r)
    return [{"season_id": sid, "title": get_season(sid).title.model_dump(), "runs": len(rs),
             "first": _metrics(session, rs[0]), "latest": _metrics(session, rs[-1])}
            for sid, rs in by_season.items() if len(rs) >= 2]


def _tags(run: SeasonRun) -> set[str]:
    return {t for s in run.states for t in s["tags"]}


def _patterns_gone(runs: list[SeasonRun]) -> list[dict]:
    out = []
    seen = set().union(*(_tags(r) for r in runs)) if runs else set()
    for tag in sorted(seen):
        absent = 0
        for r in reversed(runs):
            if tag in _tags(r):
                break
            absent += 1
        if absent >= MIN_ABSENT_RUNS:
            out.append({"tag": tag, "text": get_mistake(tag).text.model_dump(), "absent_for_runs": absent})
    return out


def growth_story(session: Session, user_id: str) -> dict:
    from .progression import get_progress
    from .report import _platform, _self_reported

    runs = _completed_runs(session, user_id)
    return {
        "seasons": _then_vs_now(session, runs),
        "stage_timeline": get_progress(session, user_id)["history"],
        "patterns_gone": _patterns_gone(runs),
        "confidence": {"label": SELF_CHECK_LABEL, "note": SELF_CHECK_NOTE.model_dump(),
                       "statements": {k: v.model_dump() for k, v in SELF_CHECK_STATEMENTS.items()},
                       "entries": [_check_view(r) for r in _checks(session, user_id)]},
        "weekly_tasks": _self_reported(session, user_id),
        "platform": _platform(session, user_id),
        "data_label": "fictional",
        "rule_version": RULE_VERSION,
    }
