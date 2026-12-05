"""``Idempotency-Key`` support for retryable POSTs (scoped per user and per endpoint)."""
from __future__ import annotations

import hashlib
import json

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import IdempotencyRecord


def request_hash(body: BaseModel) -> str:
    return hashlib.sha256(json.dumps(body.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()


def replay(session: Session, user_id: str, scope: str, key: str | None, body: BaseModel) -> dict | None:
    """Stored response for a repeated key, ``None`` if new. Same key + different body -> 409."""
    if not key:
        return None
    prior = session.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.user_id == user_id, IdempotencyRecord.scope == scope, IdempotencyRecord.key == key
        )
    )
    if prior is None:
        return None
    if prior.request_hash != request_hash(body):
        raise HTTPException(
            status_code=409,
            detail={"code": "idempotency_conflict", "message": "Idempotency-Key reused with a different request body"},
        )
    return prior.response


def remember(session: Session, user_id: str, scope: str, key: str | None, body: BaseModel, response: dict) -> None:
    if key:
        session.add(
            IdempotencyRecord(
                user_id=user_id, scope=scope, key=key, request_hash=request_hash(body), response=response
            )
        )
