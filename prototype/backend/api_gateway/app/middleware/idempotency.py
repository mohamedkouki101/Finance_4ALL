"""Idempotency for retryable writes: the same (user, Idempotency-Key) never runs twice.

Known limitation: in memory, so it resets when the backend restarts. Move it to PostgreSQL with 0.6.
"""
from __future__ import annotations

import hashlib
import json
import threading
from typing import Any, Callable


class IdempotencyConflict(Exception):
    """Same key reused with a different request body."""


class IdempotencyStore:
    def __init__(self) -> None:
        self._results: dict[tuple[str, str], tuple[str, Any]] = {}
        self._lock = threading.Lock()

    def run(self, user_id: str, key: str, body: Any, compute: Callable[[], Any]) -> Any:
        fingerprint = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
        with self._lock:
            stored = self._results.get((user_id, key))
            if stored is not None:
                if stored[0] != fingerprint:
                    raise IdempotencyConflict(key)
                return stored[1]
            result = compute()
            self._results[(user_id, key)] = (fingerprint, result)
            return result


def idempotent(request, user_id: str, key: str | None, body: Any, compute: Callable[[], Any]) -> Any:
    """Route helper: run `compute` once per (user, Idempotency-Key). No key → just run it."""
    from .errors import ApiError

    if not key:
        return compute()
    try:
        return request.app.state.idempotency.run(user_id, key, body, compute)
    except IdempotencyConflict:
        raise ApiError(409, "Idempotency-Key already used with a different request")
