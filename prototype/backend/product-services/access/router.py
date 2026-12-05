"""Access preferences API (dimension 1). Every route is user-scoped; the user id comes from auth."""
from __future__ import annotations

from datetime import timezone
from typing import Literal

from fastapi import APIRouter, Depends, Header, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from . import hooks, profile
from .auth import get_current_user_id
from .config import get_settings
from .db import get_session
from .models import AccessPreference

router = APIRouter(prefix="/api/v1/access", tags=["access"])


class PreferencesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    interface_mode: Literal["standard", "simplified"] | None = None
    guided_help: bool | None = None
    text_size: Literal["normal", "large", "xlarge"] | None = None
    high_contrast: bool | None = None
    reduce_motion: bool | None = None
    screen_reader_hints: bool | None = None
    low_data: Literal["auto", "on", "off"] | None = None


FIELDS = list(PreferencesIn.model_fields)


def _out(p: AccessPreference, is_default: bool) -> dict:
    data = {f: getattr(p, f) for f in FIELDS}
    data["is_default"] = is_default
    data["updated_at"] = p.updated_at.replace(tzinfo=timezone.utc) if p.updated_at else None
    return data


@router.get("/preferences", summary="My access preferences (defaults if never set)")
def get_preferences(user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session)) -> dict:
    stored = session.get(AccessPreference, user_id)
    return _out(stored or profile.defaults(user_id), stored is None)


@router.patch("/preferences", summary="Change some of my access preferences")
def patch_preferences(body: PreferencesIn, user_id: str = Depends(get_current_user_id),
                      session: Session = Depends(get_session)) -> dict:
    stored = session.get(AccessPreference, user_id)
    if stored is None:
        stored = profile.defaults(user_id)
        session.add(stored)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(stored, field, value)
    session.commit()
    return _out(stored, False)


@router.delete("/preferences", status_code=204, summary="Forget my access preferences (back to defaults)")
def delete_preferences(user_id: str = Depends(get_current_user_id),
                       session: Session = Depends(get_session)) -> Response:
    stored = session.get(AccessPreference, user_id)
    if stored is not None:
        session.delete(stored)
        session.commit()
    return Response(status_code=204)


@router.get("/profile", summary="How the app should adapt right now, with the reasons")
def get_profile(user_id: str = Depends(get_current_user_id), session: Session = Depends(get_session),
                save_data: str | None = Header(default=None, alias="Save-Data"),
                ect: str | None = Header(default=None, alias="ECT")) -> dict:
    prefs = session.get(AccessPreference, user_id) or profile.defaults(user_id)
    return profile.resolve(prefs, profile.Hints.from_headers(save_data, ect), hooks.language_of(user_id),
                           hooks.ussd_status_of(user_id), get_settings().ussd_service_code)
