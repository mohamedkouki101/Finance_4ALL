"""Learner profile and consent records. Consent can always be withdrawn."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Consent, LearnerProfile, utcnow

CONSENT_SCOPES = (
    "aut.personalize.spending_summary",  # C3, spending tracker aggregates
    "aut.personalize.savings_goals",     # C4, savings goals
    "aut.ai_mentor.external_llm",        # send learning data to the external LLM provider (Groq)
)


def get_or_create_profile(session: Session, user_id: str) -> LearnerProfile:
    profile = session.get(LearnerProfile, user_id)
    if profile is None:
        from .context import get_user_language

        profile = LearnerProfile(user_id=user_id, language=get_user_language(user_id) or "fr")
        session.add(profile)
        session.commit()
    return profile


def set_language(session: Session, user_id: str, language: str) -> LearnerProfile:
    profile = get_or_create_profile(session, user_id)
    profile.language = language
    session.commit()
    return profile


def _row(session: Session, user_id: str, scope: str) -> Consent | None:
    return session.scalar(select(Consent).where(Consent.user_id == user_id, Consent.scope == scope))


def has_consent(session: Session, user_id: str, scope: str) -> bool:
    row = _row(session, user_id, scope)
    return bool(row and row.granted)


def grant_consent(session: Session, user_id: str, scope: str) -> Consent:
    if scope not in CONSENT_SCOPES:
        raise ValueError("unknown consent scope")
    row = _row(session, user_id, scope) or Consent(user_id=user_id, scope=scope)
    row.granted, row.granted_at, row.withdrawn_at = True, utcnow(), None
    session.add(row)
    session.commit()
    return row


def withdraw_consent(session: Session, user_id: str, scope: str) -> Consent | None:
    row = _row(session, user_id, scope)
    if row is not None:
        row.granted, row.withdrawn_at = False, utcnow()
        session.commit()
    return row


def list_consents(session: Session, user_id: str) -> list[Consent]:
    return list(session.scalars(select(Consent).where(Consent.user_id == user_id).order_by(Consent.scope)))
