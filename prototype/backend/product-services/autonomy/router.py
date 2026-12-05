"""AUTONOMY API under /api/v1/autonomy."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from .auth import get_current_user_id

router = APIRouter(prefix="/api/v1/autonomy", tags=["autonomy"])


@router.get("/me")
def me(user_id: str = Depends(get_current_user_id)) -> dict:
    return {"user_id": user_id}
