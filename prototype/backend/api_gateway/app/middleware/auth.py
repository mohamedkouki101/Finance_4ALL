"""Who is calling. The user id comes ONLY from the token — never from a query param, header or body.

SIMULATED for the prototype (demo tokens from the environment). The real method is an open decision.
"""
from __future__ import annotations

from fastapi import Header, Request

from .errors import ApiError


def current_user(request: Request, authorization: str | None = Header(default=None)) -> str:
    scheme, _, token = (authorization or "").partition(" ")
    user = request.app.state.settings.demo_tokens.get(token.strip()) if scheme.lower() == "bearer" else None
    if not user:
        raise ApiError(401, "Missing or invalid token")
    return user
