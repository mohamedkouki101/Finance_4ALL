"""Idempotency for retryable submits: same key + same body -> same stored result; different body -> 409."""
from __future__ import annotations

import hashlib
import json

from .errors import api_error


def request_hash(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def ensure_key_unused(session, attempt, key: str | None) -> None:
    """A key belongs to one attempt. Reusing it on another attempt of the same kind is a conflict."""
    if not key:
        return
    from sqlalchemy import select

    from .models import Attempt

    other = session.scalar(select(Attempt.id).where(Attempt.user_id == attempt.user_id, Attempt.kind == attempt.kind,
                                                    Attempt.idempotency_key == key, Attempt.id != attempt.id))
    if other:
        raise api_error(409, "idempotency_conflict", "This Idempotency-Key was already used for another attempt")


def replay_or_conflict(attempt, key: str | None, payload_hash: str) -> dict | None:
    """Return the stored result for a valid replay, raise 409 on conflict, None if this is a first submit."""
    if attempt.status != "submitted":
        return None
    if key and attempt.idempotency_key == key:
        if attempt.request_hash == payload_hash:
            return attempt.result
        raise api_error(409, "idempotency_conflict", "This Idempotency-Key was used with a different body")
    raise api_error(409, "already_submitted", "This attempt was already submitted")
