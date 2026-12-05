"""Who is calling. The user id NEVER comes from the request body or query.

Resolution order:
1. ``request.state.user_id`` set by the shared api-gateway auth middleware
   (the real path once branches are merged).
2. Dev-only bearer tokens for synthetic demo users (``FINFORALL_ENV=dev`` and
   ``NOTIFICATIONS_DEV_TOKENS``), so this branch can be demoed alone.

The gateway can also replace this entirely with
``app.dependency_overrides[get_current_user_id] = its_own_dependency``.
"""
from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, Request, status

from .config import get_settings


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": "unauthorized", "message": "Authentication required"},
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user_id(request: Request) -> str:
    user_id = getattr(request.state, "user_id", None)
    if user_id:
        return str(user_id)
    settings = get_settings()
    if settings.dev_auth_enabled:
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() == "bearer" and token:
            for known, uid in settings.dev_tokens.items():
                if hmac.compare_digest(known, token):
                    return uid
    raise _unauthorized()


def require_internal_token(x_internal_token: str | None = Header(default=None)) -> None:
    """Service-to-service calls (event ingestion from the wallet integration, retries)."""
    expected = get_settings().internal_token
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "internal_disabled", "message": "NOTIFICATIONS_INTERNAL_TOKEN is not configured"},
        )
    if not x_internal_token or not hmac.compare_digest(expected, x_internal_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "forbidden", "message": "Invalid internal token"},
        )
