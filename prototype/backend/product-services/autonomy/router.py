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
