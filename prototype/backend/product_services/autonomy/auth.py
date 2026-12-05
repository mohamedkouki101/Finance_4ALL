"""Who is calling. The user id NEVER comes from the request body, query or path.

Resolution order (same as notifications/auth.py, contract C1):
1. ``request.state.user_id`` set by the shared api_gateway auth middleware.
2. Dev-only bearer tokens for synthetic demo users (``FINFORALL_ENV=dev`` + ``AUTONOMY_DEV_TOKENS``).

The gateway can replace this with ``app.dependency_overrides[get_current_user_id] = ...``.
"""
from __future__ import annotations

import hmac

from fastapi import Request

from .config import get_settings
from .errors import api_error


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
    raise api_error(401, "unauthorized", "Authentication required", {"WWW-Authenticate": "Bearer"})
