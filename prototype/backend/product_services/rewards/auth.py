"""Who is calling. The user id NEVER comes from the request body or query.

1. ``request.state.user_id`` set by the shared api_gateway auth middleware (after the merge).
2. Dev-only bearer tokens for synthetic users (``FINFORALL_ENV=dev`` + shared ``FINFORALL_DEV_TOKENS``).

The gateway can also use ``app.dependency_overrides[get_current_user_id] = its_dependency``.
"""
from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, Request, status

from .config import get_settings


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
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, {"code": "unauthorized", "message": "Authentication required"},
                        headers={"WWW-Authenticate": "Bearer"})


def require_internal_token(x_internal_token: str | None = Header(default=None)) -> None:
    """Event intake from the wallet integration and other modules, scheduler."""
    expected = get_settings().internal_token
    if not expected:
        raise HTTPException(503, {"code": "internal_disabled", "message": "REWARDS_INTERNAL_TOKEN is not configured"})
    if not x_internal_token or not hmac.compare_digest(expected, x_internal_token):
        raise HTTPException(403, {"code": "forbidden", "message": "Invalid internal token"})
