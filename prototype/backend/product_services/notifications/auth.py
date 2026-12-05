"""Who is calling. The user id NEVER comes from the request body or query.

Resolution order:
1. ``request.state.user_id`` set by the shared api_gateway auth middleware
   (the real path once branches are merged).
2. Dev-only bearer tokens for synthetic demo users (``FINFORALL_ENV=dev`` and the
   shared ``FINFORALL_DEV_TOKENS``), so this branch can be demoed alone.

The gateway can also replace this entirely with
``app.dependency_overrides[get_current_user_id] = its_own_dependency``.
"""
from __future__ import annotations

import hashlib
import hmac
import time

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


async def verify_event_signature(
    request: Request,
    x_finall_timestamp: str | None = Header(default=None),
    x_finall_signature: str | None = Header(default=None),
) -> None:
    """Signed event intake (brief §12 webhook security), active when NOTIFICATIONS_WEBHOOK_SECRET is set.

    Signature = ``sha256=`` + hex HMAC-SHA256(secret, "<timestamp>.<raw body>").
    A timestamp outside the tolerance window is rejected (replay protection); replaying a
    valid event inside the window is harmless because events are idempotent on ``event_id``.
    """
    settings = get_settings()
    if not settings.webhook_secret:
        return
    bad = HTTPException(status_code=401, detail={"code": "bad_signature", "message": "Invalid or missing signature"})
    if not x_finall_timestamp or not x_finall_signature or not x_finall_timestamp.isdigit():
        raise bad
    if abs(time.time() - int(x_finall_timestamp)) > settings.webhook_tolerance_seconds:
        raise HTTPException(status_code=401, detail={"code": "stale_timestamp", "message": "Timestamp outside window"})
    body = await request.body()
    expected = "sha256=" + hmac.new(
        settings.webhook_secret.encode(), x_finall_timestamp.encode() + b"." + body, hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, x_finall_signature):
        raise bad


def sign_event(secret: str, body: bytes, timestamp: int | None = None) -> dict[str, str]:
    """Helper for the sender (wallet integration / tests): headers to attach to the POST."""
    ts = str(int(timestamp if timestamp is not None else time.time()))
    sig = "sha256=" + hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    return {"X-FinALL-Timestamp": ts, "X-FinALL-Signature": sig}
