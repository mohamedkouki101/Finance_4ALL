from fastapi import APIRouter, Depends

from ..middleware.auth import current_user

router = APIRouter()


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "finforall-backend"}


@router.get("/api/v1/me")
def me(user_id: str = Depends(current_user)) -> dict:
    return {"user_id": user_id}
