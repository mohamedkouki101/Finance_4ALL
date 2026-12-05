"""AUTONOMY API under /api/v1/autonomy. Thin: validate -> service -> schema."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from . import consent as consent_svc
from .auth import get_current_user_id
from .db import get_session
from .errors import api_error
from .progression import current_stages, get_progress
from .schemas import ConsentIn, ConsentOut, ProfileOut, ProfileUpdate

router = APIRouter(prefix="/api/v1/autonomy", tags=["autonomy"])

UserId = Depends(get_current_user_id)
Db = Depends(get_session)


def _profile_out(session: Session, user_id: str) -> ProfileOut:
    profile = consent_svc.get_or_create_profile(session, user_id)
    return ProfileOut(user_id=user_id, language=profile.language, language_experimental=profile.language == "tn",
                      onboarding_state=profile.onboarding_state, stages=current_stages(session, user_id))


@router.get("/me", response_model=ProfileOut)
def get_me(user_id: str = UserId, session: Session = Db) -> ProfileOut:
    return _profile_out(session, user_id)


@router.patch("/me", response_model=ProfileOut)
def patch_me(body: ProfileUpdate, user_id: str = UserId, session: Session = Db) -> ProfileOut:
    consent_svc.set_language(session, user_id, body.language)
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
from fastapi import Header  # noqa: E402

from .content import load_content  # noqa: E402
from .schemas import SimulationStart, SimulationSubmit  # noqa: E402
from .simulation import service as sim_svc  # noqa: E402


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
                      idempotency_key: str | None = Header(default=None, max_length=128)) -> dict:
    return sim_svc.submit_simulation(session, user_id, simulation_id, body.decisions, body.reason_ids,
                                     idempotency_key)
