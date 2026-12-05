"""AUTONOMY API under /api/v1/autonomy. Thin: validate -> service -> schema."""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy.orm import Session

from . import assessment as assessment_svc
from . import consent as consent_svc
from . import goals as goals_svc
from . import growth as growth_svc
from . import journey as journey_svc
from . import lab as lab_svc
from . import learning as learning_svc
from . import nudges as nudges_svc
from . import recommendations as reco_svc
from . import report as report_svc
from . import seasons as season_svc
from .auth import get_current_user_id
from .content import load_content
from .db import get_session
from .errors import api_error
from .progression import current_stages, get_progress
from .schemas import (AnswersIn, AssessmentStart, ConsentIn, ConsentOut, MentorChatIn, ProfileOut, ProfileUpdate,
                      CategoryCorrection, GoalEntryIn, GoalIn, GoalUpdate, LabCompare, LabPreview, RecommendationAction, SeasonMonthIn, SeasonPredictionIn, SeasonReplayIn, SelfCheckIn, SelfReportIn, SimulationStart, SimulationSubmit)
from .simulation import service as sim_svc
from .spending import service as spending_svc

router = APIRouter(prefix="/api/v1/autonomy", tags=["autonomy"])

UserId = Depends(get_current_user_id)
IdempotencyKey = Header(default=None, alias="Idempotency-Key", max_length=128)
Db = Depends(get_session)


def _profile_out(session: Session, user_id: str) -> ProfileOut:
    profile = consent_svc.get_or_create_profile(session, user_id)
    return ProfileOut(user_id=user_id, language=profile.language, language_experimental=profile.language == "tn",
                      onboarding_state=profile.onboarding_state, nudges_enabled=profile.nudges_enabled,
                      stages=current_stages(session, user_id))


@router.get("/me", response_model=ProfileOut)
def get_me(user_id: str = UserId, session: Session = Db) -> ProfileOut:
    return _profile_out(session, user_id)


@router.patch("/me", response_model=ProfileOut)
def patch_me(body: ProfileUpdate, user_id: str = UserId, session: Session = Db) -> ProfileOut:
    if body.language is not None:
        consent_svc.set_language(session, user_id, body.language)
    if body.nudges_enabled is not None:
        nudges_svc.set_enabled(session, user_id, body.nudges_enabled)
    return _profile_out(session, user_id)


@router.get("/consents", response_model=list[ConsentOut])
def get_consents(user_id: str = UserId, session: Session = Db) -> list[ConsentOut]:
    return [ConsentOut.model_validate(c, from_attributes=True) for c in consent_svc.list_consents(session, user_id)]


@router.post("/consents", response_model=ConsentOut, status_code=201)
def post_consent(body: ConsentIn, user_id: str = UserId, session: Session = Db) -> ConsentOut:
    if body.scope not in consent_svc.CONSENT_SCOPES:
        raise api_error(422, "unknown_scope", f"scope must be one of {', '.join(consent_svc.CONSENT_SCOPES)}")
    return ConsentOut.model_validate(consent_svc.grant_consent(session, user_id, body.scope), from_attributes=True)


@router.delete("/consents/{scope}", status_code=204)
def delete_consent(scope: str, user_id: str = UserId, session: Session = Db) -> Response:
    consent_svc.withdraw_consent(session, user_id, scope)
    return Response(status_code=204)


@router.get("/progress")
def progress(user_id: str = UserId, session: Session = Db) -> dict:
    return get_progress(session, user_id)


# --- Simulations -------------------------------------------------------------------------------

@router.get("/scenarios")
def scenarios(user_id: str = UserId) -> list[dict]:
    return [{"id": s.id, "title": s.title.model_dump(), "domain": s.domain, "dimensions": s.dimensions,
             "personal": s.personal, "is_transfer": s.is_transfer, "lesson_id": s.lesson_id,
             "data_label": "personal" if s.personal else "fictional"}
            for s in load_content().scenarios.values()]


@router.post("/simulations", status_code=201)
def start_simulation(body: SimulationStart, user_id: str = UserId, session: Session = Db) -> dict:
    sim, attempt, meta = sim_svc.start_simulation(session, user_id, body.scenario_id, body.inputs, body.goal_id)
    return sim_svc.simulation_view(sim, attempt, meta)


@router.get("/simulations/{simulation_id}")
def get_simulation(simulation_id: str, user_id: str = UserId, session: Session = Db) -> dict:
    sim, attempt = sim_svc.get_simulation(session, user_id, simulation_id)
    return sim_svc.simulation_view(sim, attempt)


@router.post("/simulations/{simulation_id}/hint")
def simulation_hint(simulation_id: str, user_id: str = UserId, session: Session = Db) -> dict:
    hint, used = sim_svc.request_hint(session, user_id, simulation_id)
    return {"hint": hint, "hints_used": used}


@router.post("/simulations/{simulation_id}/submit")
def submit_simulation(simulation_id: str, body: SimulationSubmit, user_id: str = UserId, session: Session = Db,
                      idempotency_key: str | None = IdempotencyKey) -> dict:
    return sim_svc.submit_simulation(session, user_id, simulation_id, body.decisions, body.reason_ids,
                                     idempotency_key, body.event_ids, body.explanation, body.prediction_answer)


# --- Lessons and assessments --------------------------------------------------------------------
@router.get("/lessons")
def lessons(user_id: str = UserId) -> list[dict]:
    return learning_svc.list_lessons()


@router.get("/lessons/{lesson_id}")
def lesson(lesson_id: str, user_id: str = UserId) -> dict:
    return learning_svc.lesson_view(lesson_id)


@router.post("/lessons/{lesson_id}/check")
def lesson_check(lesson_id: str, body: AnswersIn, user_id: str = UserId, session: Session = Db,
                 idempotency_key: str | None = IdempotencyKey) -> dict:
    return learning_svc.submit_lesson_check(session, user_id, lesson_id, body.answers, idempotency_key)


@router.get("/assessments/next")
def assessment_next(user_id: str = UserId, session: Session = Db) -> dict:
    return assessment_svc.next_form(session, user_id)


@router.post("/assessments", status_code=201)
def assessment_start(body: AssessmentStart, user_id: str = UserId, session: Session = Db) -> dict:
    return assessment_svc.start_assessment(session, user_id, body.form)


@router.post("/assessments/{attempt_id}/submit")
def assessment_submit(attempt_id: str, body: AnswersIn, user_id: str = UserId, session: Session = Db,
                      idempotency_key: str | None = IdempotencyKey) -> dict:
    return assessment_svc.submit_assessment(session, user_id, attempt_id, body.answers, idempotency_key)


# --- Recommendations ----------------------------------------------------------------------------
@router.get("/recommendations")
def recommendations(user_id: str = UserId, session: Session = Db) -> list[dict]:
    return [reco_svc.recommendation_view(r) for r in reco_svc.refresh_recommendations(session, user_id)]


@router.post("/recommendations/{rec_id}")
def recommendation_action(rec_id: str, body: RecommendationAction, user_id: str = UserId,
                          session: Session = Db) -> dict:
    return reco_svc.recommendation_view(reco_svc.act_on(session, user_id, rec_id, body.action, body.snooze_days))


# --- Mentor (LangGraph + Groq; imported lazily so the rest of the module runs without it) -------
@router.post("/mentor/chat")
def mentor_chat(body: MentorChatIn, user_id: str = UserId, session: Session = Db) -> dict:
    from .agent.service import run_mentor

    return run_mentor(session, user_id, body)


@router.get("/mentor/status")
def mentor_status(user_id: str = UserId, session: Session = Db) -> dict:
    from .agent.service import mentor_status as status

    return status(session, user_id)


# --- Privacy ------------------------------------------------------------------------------------
@router.delete("/me/data")
def delete_my_data(user_id: str = UserId, session: Session = Db) -> dict:
    from .privacy import delete_learning_data

    return {"deleted": delete_learning_data(session, user_id)}


# --- My money (wallet data labelled simulated; consent aut.personalize.spending_summary) -------------
Period = Query(default="month", pattern="^(week|month)$")


@router.get("/money/transactions")
def money_transactions(period: Literal["week", "month"] = Period, offset: int = Query(default=0, ge=0, le=24),
                       page: int = Query(default=1, ge=1), size: int = Query(default=50, ge=1, le=100),
                       user_id: str = UserId, session: Session = Db) -> dict:
    return spending_svc.list_transactions(session, user_id, period, offset, page, size)


@router.post("/money/transactions/{txn_id}/category")
def money_correct_category(txn_id: str, body: CategoryCorrection, user_id: str = UserId,
                           session: Session = Db) -> dict:
    return spending_svc.correct_category(session, user_id, txn_id, body.category, body.apply_to_counterparty)


@router.get("/money/summary")
def money_summary(period: Literal["week", "month"] = Period, offset: int = Query(default=0, ge=0, le=24),
                  user_id: str = UserId, session: Session = Db) -> dict:
    return spending_svc.spending_summary(session, user_id, period, offset)


@router.get("/money/debrief")
def money_debrief(day: date | None = Query(default=None, alias="date"), user_id: str = UserId,
                  session: Session = Db) -> dict:
    return spending_svc.debrief_for(session, user_id, day)


# --- Savings goals (self-reported; nothing moves money) ------------------------------------------------
@router.get("/goals")
def goals_list(user_id: str = UserId, session: Session = Db) -> list[dict]:
    return goals_svc.list_goals(session, user_id)


@router.post("/goals", status_code=201)
def goals_create(body: GoalIn, response: Response, key: str | None = IdempotencyKey, user_id: str = UserId,
                 session: Session = Db) -> dict:
    view, created = goals_svc.create_goal(session, user_id, body.label, body.target, body.target_date, key)
    if not created:
        response.status_code = 200
    return view


@router.get("/goals/{goal_id}")
def goals_get(goal_id: str, monthly_plan: str | None = Query(default=None, max_length=20), user_id: str = UserId,
              session: Session = Db) -> dict:
    return goals_svc.get_goal(session, user_id, goal_id, monthly_plan)


@router.patch("/goals/{goal_id}")
def goals_update(goal_id: str, body: GoalUpdate, user_id: str = UserId, session: Session = Db) -> dict:
    return goals_svc.update_goal(session, user_id, goal_id, body.model_dump(exclude_unset=True))


@router.post("/goals/{goal_id}/entries")
def goals_entry(goal_id: str, body: GoalEntryIn, key: str | None = IdempotencyKey, user_id: str = UserId,
                session: Session = Db) -> dict:
    return goals_svc.add_entry(session, user_id, goal_id, body.amount, body.entered_on, key)


# --- Lab (nothing saved) -----------------------------------------------------------------------------
@router.post("/lab/preview")
def lab_preview(body: LabPreview, user_id: str = UserId, session: Session = Db) -> dict:
    return lab_svc.preview(session, user_id, body.scenario_id, body.decisions, body.event_ids, body.simulation_id)


@router.post("/lab/compare")
def lab_compare(body: LabCompare, user_id: str = UserId, session: Session = Db) -> dict:
    return lab_svc.compare(session, user_id, body.scenario_id, body.options, body.event_ids, body.simulation_id)


# --- Nudges (deterministic suggestions, dismissible, can be turned off in PATCH /me) ----------------
@router.get("/nudges")
def nudges_list(user_id: str = UserId, session: Session = Db) -> list[dict]:
    return nudges_svc.list_nudges(session, user_id)


@router.post("/nudges/{key}/dismiss")
def nudges_dismiss(key: str, user_id: str = UserId, session: Session = Db) -> dict:
    return nudges_svc.dismiss(session, user_id, key)


# --- Report, journey and weekly self-reports ------------------------------------------------------
@router.get("/report")
def report(user_id: str = UserId, session: Session = Db) -> dict:
    return report_svc.build_report(session, user_id)


@router.get("/journey")
def journey(user_id: str = UserId, session: Session = Db) -> dict:
    return journey_svc.build_journey(session, user_id)


@router.get("/self-reports")
def self_reports(user_id: str = UserId, session: Session = Db) -> list[dict]:
    return report_svc.list_self_reports(session, user_id)


@router.post("/self-reports")
def self_report_upsert(body: SelfReportIn, key: str | None = IdempotencyKey, user_id: str = UserId,
                       session: Session = Db) -> dict:
    # An upsert per ISO week: replaying the same body is naturally idempotent; the key is accepted for clients
    # that always send one.
    return report_svc.upsert_self_report(session, user_id, body.model_dump(exclude={"week_of"}), body.week_of)


# --- Seasons (fictional 12-month story games in the Lab) -----------------------------------------
@router.get("/seasons")
def seasons_list(user_id: str = UserId) -> list[dict]:
    return season_svc.list_seasons()


@router.post("/seasons/{season_id}/runs", status_code=201)
def season_start(season_id: str, response: Response, key: str | None = IdempotencyKey, user_id: str = UserId,
                 session: Session = Db) -> dict:
    run, created = season_svc.start_run(session, user_id, season_id, key)
    if not created:
        response.status_code = 200
    return season_svc.run_view(session, run)


@router.get("/season-runs/{run_id}")
def season_run(run_id: str, user_id: str = UserId, session: Session = Db) -> dict:
    return season_svc.run_view(session, season_svc.get_run(session, user_id, run_id))


@router.post("/season-runs/{run_id}/months/{month}")
def season_play(run_id: str, month: int, body: SeasonMonthIn, key: str | None = IdempotencyKey,
                user_id: str = UserId, session: Session = Db) -> dict:
    return season_svc.play_month(session, user_id, run_id, month, body.option_id, body.set_aside, key)


@router.post("/season-runs/{run_id}/hint")
def season_hint(run_id: str, user_id: str = UserId, session: Session = Db) -> dict:
    return season_svc.request_hint(session, user_id, run_id)


@router.post("/season-runs/{run_id}/predictions")
def season_predict(run_id: str, body: SeasonPredictionIn, user_id: str = UserId, session: Session = Db) -> dict:
    return season_svc.predict(session, user_id, run_id, body.month, body.option_id, body.set_aside, body.answer)


@router.post("/lab/season-replay")
def lab_season_replay(body: SeasonReplayIn, user_id: str = UserId, session: Session = Db) -> dict:
    return lab_svc.season_replay(session, user_id, body.run_id, body.from_month,
                                 [d.model_dump() for d in body.decisions])


# --- Confidence self-check (self-reported, not a validated scale; never changes a stage) -----------
@router.get("/self-checks")
def self_checks(user_id: str = UserId, session: Session = Db) -> dict:
    return growth_svc.self_checks_view(session, user_id)


@router.post("/self-checks", status_code=201)
def self_check_add(body: SelfCheckIn, user_id: str = UserId, session: Session = Db) -> dict:
    return growth_svc.save_self_check(session, user_id, body.answers)
