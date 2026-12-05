"""Rule-based next steps (reco-v3). Deterministic, explainable, never pushes credit or products.

Rules, in priority order (max 3 open):
1. no submitted assessment               -> take_baseline        (no_baseline)
2. a concept missed >= 2x in last 10 answers -> lesson of concept (repeated_mistake)
2a. (v3) a mistake tag in >= 2 distinct Lab attempts among the last 10 (submitted simulations, completed
   seasons) -> the tag's golden rule, then its replay scenario (mistake_pattern); ``detail`` names what was
   observed (e.g. the months), never a trait of the person
2b. with spending consent only (wallet data labelled simulated, aggregates only):
   last full month outflow > 1.3x the month before   -> scenario monthly_budget     (spending_spike)
   >= 2 of the last 3 months with a negative net      -> scenario unexpected_expense (no_buffer)
   an active goal that misses its date at its pace    -> lesson rule_plan_big_moments (goal_off_track)
3. per dimension, lowest latest % first:
   stage none     -> the dimension's lesson               (knowledge_gap)
   stage discover -> an unpassed practice scenario         (practice_next)
   stage apply    -> an unpassed independent challenge     (ready_for_independent_challenge)
4. last assessment older than 14 days and some stage >= discover -> take_reassessment (reassess)

Dismissed: not recreated for 7 days. Snoozed: hidden until snoozed_until. Completed targets -> done.
Open recommendations that no rule produces any more -> expired.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .assessment import next_form
from .consent import has_consent
from . import mistakes
from .content import Text, get_item, get_mistake, load_content
from .errors import not_found
from .models import (DIMENSIONS, STAGE_RANK, Attempt, AttemptResponse, CapabilityEvidence, Recommendation, SavingsGoal,
                     utcnow)
from .progression import current_stages

RULE_VERSION = "reco-v3"
MIN_PATTERN_ATTEMPTS = 2
MAX_OPEN = 3
DISMISS_COOLDOWN = timedelta(days=7)
REASSESS_AFTER = timedelta(days=14)
RECENT_RESPONSES = 10
SPIKE_NUM, SPIKE_DEN = 13, 10  # last month > 1.3x the previous one

REASONS: dict[str, Text] = {
    "no_baseline": Text(fr="Un court point de départ (10 questions) pour choisir vos prochaines étapes.",
                        ar="نقطة انطلاق قصيرة (10 أسئلة) لاختيار خطواتك القادمة."),
    "repeated_mistake": Text(fr="Cette notion a posé problème deux fois récemment : un rappel peut aider.",
                             ar="هذه الفكرة كانت صعبة مرتين مؤخرًا: مراجعة قصيرة قد تساعد."),
    "mistake_pattern": Text(fr="La même situation est revenue dans plusieurs exercices : une règle d'or et un "
                               "exercice pour la rejouer peuvent aider.",
                            ar="نفس الوضعية تكرّرت في عدة تمارين: قاعدة ذهبية وتمرين لإعادتها قد يساعدان."),
    "knowledge_gap": Text(fr="Une courte leçon pour découvrir les bases de cette compétence.",
                          ar="درس قصير لاكتشاف أساسيات هذه المهارة."),
    "practice_next": Text(fr="Vous connaissez les bases : essayez maintenant une situation concrète.",
                          ar="تعرف الأساسيات: جرّب الآن وضعية عملية."),
    "ready_for_independent_challenge": Text(
        fr="Vous avez réussi plusieurs situations : essayez un défi nouveau, sans aide.",
        ar="نجحت في عدة وضعيات: جرّب تحديًا جديدًا بدون مساعدة."),
    "spending_spike": Text(fr="Le mois dernier, vos dépenses ont nettement augmenté. Un exercice de budget peut vous "
                              "aider à y voir clair, si vous le souhaitez.",
                           ar="في الشهر الماضي ارتفعت مصاريفك بوضوح. تمرين ميزانية قد يساعدك على الفهم، إن أردت."),
    "no_buffer": Text(fr="Plusieurs mois récents ont fini avec plus de sorties que d'entrées. Un exercice sur les "
                         "dépenses imprévues peut aider à préparer une réserve.",
                      ar="انتهت عدة أشهر مؤخرًا بمصاريف أكثر من المداخيل. تمرين عن المصاريف المفاجئة قد يساعد على "
                         "تحضير احتياطي."),
    "goal_off_track": Text(fr="Au rythme actuel, votre objectif d'épargne risque de dépasser sa date. Une courte "
                              "leçon peut aider à ajuster le plan.",
                           ar="بالنسق الحالي قد يتجاوز هدف ادخارك موعده. درس قصير قد يساعد على تعديل الخطة."),
    "reassess": Text(fr="Deux semaines sont passées : refaites le point pour voir votre évolution.",
                     ar="مرّ أسبوعان: أعد التقييم لترى تطورك."),
}


def _lesson_for_dimension(dimension: str) -> str | None:
    return next((l.id for l in load_content().lessons.values() if dimension in l.dimensions), None)


def _passed_scenarios(session: Session, user_id: str, layer: str) -> set[str]:
    return set(session.scalars(select(CapabilityEvidence.content_id).where(
        CapabilityEvidence.user_id == user_id, CapabilityEvidence.layer == layer, CapabilityEvidence.passed)))


def _assessments(session: Session, user_id: str) -> list[Attempt]:
    return list(session.scalars(select(Attempt).where(
        Attempt.user_id == user_id, Attempt.kind == "assessment", Attempt.status == "submitted",
    ).order_by(Attempt.submitted_at)))


def _wallet_signals(session: Session, user_id: str) -> list[tuple[str, str, str]]:
    """(kind, target, reason) from the user's own wallet and goals. Needs the spending consent."""
    from . import goals
    from .spending import service as spending

    if not has_consent(session, user_id, spending.SPENDING_SCOPE):
        return []
    out = []
    flows = {f["offset"]: f for f in spending.monthly_flows(session, user_id, 3)}
    last, prev = flows.get(1), flows.get(2)
    if last and prev and prev["outflow"] > 0 and last["outflow"] * SPIKE_DEN > prev["outflow"] * SPIKE_NUM:
        out.append(("scenario", "monthly_budget", "spending_spike"))
    if sum(1 for f in flows.values() if f["net"] < 0) >= 2:
        out.append(("scenario", "unexpected_expense", "no_buffer"))
    active = session.scalars(select(SavingsGoal).where(SavingsGoal.user_id == user_id, SavingsGoal.status == "active"))
    if any(goals.off_track(session, g) for g in active):
        out.append(("lesson", "rule_plan_big_moments", "goal_off_track"))
    return out


def _candidates(session: Session, user_id: str, now: datetime) -> list[dict]:
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, target: str | None, reason: str, dimension: str | None = None, triggers=(),
            detail: dict | None = None) -> None:
        if target and (kind, target) not in seen:
            seen.add((kind, target))
            out.append({"kind": kind, "target_id": target, "reason_code": reason, "dimension": dimension,
                        "trigger_ids": list(triggers), "detail": detail})

    assessments = _assessments(session, user_id)
    if not assessments:
        add("take_baseline", "baseline_a", "no_baseline")

    recent = list(session.scalars(select(AttemptResponse).where(AttemptResponse.user_id == user_id)
                                  .order_by(AttemptResponse.created_at.desc()).limit(RECENT_RESPONSES)))
    missed = Counter(r.concept_id for r in recent if r.correct is False and r.concept_id)
    for concept, count in sorted(missed.items(), key=lambda kv: (-kv[1], kv[0])):
        if count >= 2:
            ids = [r.id for r in recent if r.concept_id == concept and r.correct is False]
            item = get_item(next(r.item_id for r in recent if r.concept_id == concept))
            add("lesson", item.lesson_id, "repeated_mistake", item.dimension, ids)

    for pattern in mistakes.mistake_patterns(session, user_id):
        if pattern["attempts"] >= MIN_PATTERN_ATTEMPTS:
            mistake = get_mistake(pattern["tag"])
            detail = mistakes.observed_text(pattern["tag"], pattern["season_id"], pattern["months"]).model_dump()
            add("lesson", mistake.rule_lesson_id, "mistake_pattern", None, pattern["attempt_ids"], detail)
            add("scenario", mistake.replay_scenario_id, "mistake_pattern", None, pattern["attempt_ids"], detail)

    for kind, target, reason in _wallet_signals(session, user_id):
        add(kind, target, reason)

    stages = current_stages(session, user_id)
    latest = (assessments[-1].result or {}).get("by_dimension", {}) if assessments else {}
    order = sorted(DIMENSIONS, key=lambda d: (latest.get(d, {}).get("pct", 0), DIMENSIONS.index(d)))
    practiced = _passed_scenarios(session, user_id, "application")
    mastered = _passed_scenarios(session, user_id, "transfer")
    scenarios = list(load_content().scenarios.values())
    for dim in order:
        stage = stages[dim]
        if stage == "none":
            add("lesson", _lesson_for_dimension(dim), "knowledge_gap", dim)
        elif stage == "discover":
            target = next((s.id for s in scenarios if dim in s.dimensions and not s.is_transfer
                           and s.id not in practiced and ("scenario", s.id) not in seen), None)
            add("scenario", target, "practice_next", dim)
        elif stage == "apply":
            target = next((s.id for s in scenarios if dim in s.dimensions and s.is_transfer
                           and s.id not in mastered), None)
            add("scenario", target, "ready_for_independent_challenge", dim)

    if assessments and assessments[-1].submitted_at < now - REASSESS_AFTER \
            and any(STAGE_RANK[s] >= STAGE_RANK["discover"] for s in stages.values()):
        add("take_reassessment", next_form(session, user_id)["form"], "reassess")
    return out


def _completed(session: Session, rec: Recommendation) -> bool:
    if rec.kind == "take_baseline":
        return bool(_assessments(session, rec.user_id))
    kind = {"take_reassessment": "assessment", "lesson": "lesson_check", "scenario": "simulation"}[rec.kind]
    query = select(Attempt.id).where(Attempt.user_id == rec.user_id, Attempt.kind == kind,
                                     Attempt.status == "submitted", Attempt.submitted_at >= rec.created_at)
    if rec.kind != "take_reassessment":
        query = query.where(Attempt.content_id == rec.target_id)
    return session.scalar(query) is not None


def refresh_recommendations(session: Session, user_id: str, now: datetime | None = None) -> list[Recommendation]:
    now = now or utcnow()
    existing = list(session.scalars(select(Recommendation).where(
        Recommendation.user_id == user_id, Recommendation.status.in_(("open", "snoozed", "dismissed")),
    ).order_by(Recommendation.created_at)))
    live: dict[tuple[str, str], Recommendation] = {}
    for rec in existing:
        if rec.status in ("open", "snoozed") and _completed(session, rec):
            rec.status = "done"
        else:
            live[(rec.kind, rec.target_id)] = rec
    session.flush()

    result: list[Recommendation] = []
    for cand in _candidates(session, user_id, now):
        if len(result) == MAX_OPEN:
            break
        rec = live.get((cand["kind"], cand["target_id"]))
        if rec is not None:
            if rec.status == "dismissed" and rec.updated_at > now - DISMISS_COOLDOWN:
                continue
            if rec.status == "snoozed" and rec.snoozed_until and rec.snoozed_until > now:
                continue
            rec.status, rec.snoozed_until = "open", None
        else:
            rec = Recommendation(user_id=user_id, kind=cand["kind"], target_id=cand["target_id"],
                                 rule_version=RULE_VERSION, reason_code=cand["reason_code"])
            session.add(rec)
        rec.reason_code, rec.dimension = cand["reason_code"], cand["dimension"]
        rec.trigger_evidence_ids = cand["trigger_ids"]
        rec.detail = cand.get("detail")
        result.append(rec)
    for rec in live.values():
        if rec.status == "open" and rec not in result:
            rec.status = "expired"
    session.commit()
    return result


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() + "Z" if value else None


def recommendation_view(rec: Recommendation) -> dict:
    return {"id": rec.id, "kind": rec.kind, "target_id": rec.target_id, "reason_code": rec.reason_code,
            "reason": REASONS[rec.reason_code].model_dump(), "dimension": rec.dimension,
            "trigger_ids": rec.trigger_evidence_ids or [], "detail": rec.detail, "status": rec.status,
            "snoozed_until": _iso(rec.snoozed_until), "rule_version": rec.rule_version,
            "created_at": _iso(rec.created_at)}


def act_on(session: Session, user_id: str, rec_id: str, action: str, snooze_days: int | None) -> Recommendation:
    rec = session.get(Recommendation, rec_id)
    if rec is None or rec.user_id != user_id:
        raise not_found("recommendation")
    if action == "snooze":
        rec.status, rec.snoozed_until = "snoozed", utcnow() + timedelta(days=snooze_days or 3)
    else:
        rec.status = {"dismiss": "dismissed", "done": "done"}[action]
        rec.snoozed_until = None
    rec.updated_at = utcnow()
    session.commit()
    return rec
