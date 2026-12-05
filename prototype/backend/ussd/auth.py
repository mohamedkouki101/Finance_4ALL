"""Who is calling.

App endpoints: the user id NEVER comes from the request body or query.
1. ``request.state.user_id`` set by the shared api_gateway auth middleware (after the merge).
2. Dev-only bearer tokens for synthetic users (``FINFORALL_ENV=dev`` + shared ``FINFORALL_DEV_TOKENS``).
The gateway can also use ``app.dependency_overrides[get_current_user_id] = its_dependency``.

USSD endpoint: called by the (simulated) aggregator, authenticated with ``X-USSD-Gateway-Token``.
The user is the network-provided ``phoneNumber``, resolved to a user by the backend.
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


def require_gateway_token(x_ussd_gateway_token: str | None = Header(default=None)) -> None:
    expected = get_settings().gateway_token
    if not expected:
        raise HTTPException(503, {"code": "ussd_disabled", "message": "USSD_GATEWAY_TOKEN is not configured"})
    if not x_ussd_gateway_token or not hmac.compare_digest(expected, x_ussd_gateway_token):
        raise HTTPException(401, {"code": "invalid_gateway_token", "message": "Invalid USSD gateway token"})
