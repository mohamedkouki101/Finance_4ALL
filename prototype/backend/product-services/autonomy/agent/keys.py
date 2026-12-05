"""Groq API key pool: rotating start key + failover.

Each request starts on the next available key (spreads load). A key that answers 429 rests until its
``retry-after`` (default 60 s); a key that answers 401/403 is dropped for the life of the process.
Any other error is raised at once (the graph then falls back to templates) instead of burning every key.

Keys are referred to by index only: they never appear in errors, logs or API responses.
"""
from __future__ import annotations

import threading
import time
from typing import Callable

DEFAULT_COOLDOWN_S = 60.0
RATE_LIMIT = {429}
AUTH = {401, 403}


class AllKeysUnavailable(RuntimeError):
    """Every configured key is resting or disabled."""


def _status(exc: Exception) -> int | None:
    code = getattr(exc, "status_code", None)
    if code is None:
        code = getattr(getattr(exc, "response", None), "status_code", None)
    return code if isinstance(code, int) else None


def _retry_after(exc: Exception) -> float:
    headers = getattr(getattr(exc, "response", None), "headers", None) or {}
    try:
        return max(1.0, float(headers.get("retry-after")))
    except (TypeError, ValueError):
        return DEFAULT_COOLDOWN_S


class KeyPool:
    def __init__(self, keys: tuple[str, ...] | list[str], clock: Callable[[], float] = time.monotonic):
        self._keys = list(keys)
        self._clock = clock
        self._resting_until = [0.0] * len(self._keys)
        self._disabled = [False] * len(self._keys)
        self._next = 0
        self._lock = threading.Lock()

    def __repr__(self) -> str:  # never show keys
        return f"KeyPool(size={len(self._keys)}, available={len(self.available())})"

    def __len__(self) -> int:
        return len(self._keys)

    def available(self) -> list[int]:
        now = self._clock()
        return [i for i in range(len(self._keys)) if not self._disabled[i] and self._resting_until[i] <= now]

    def order(self) -> list[int]:
        """Available key indexes, starting at the rotation pointer."""
        with self._lock:
            n = len(self._keys)
            start, self._next = self._next, (self._next + 1) % n if n else 0
        ready = set(self.available())
        return [i for i in ((start + k) % n for k in range(n)) if i in ready]

    def key(self, index: int) -> str:
        return self._keys[index]

    def rest(self, index: int, seconds: float) -> None:
        self._resting_until[index] = self._clock() + seconds

    def disable(self, index: int) -> None:
        self._disabled[index] = True

    def counts(self) -> dict[str, int]:
        """How many keys are usable now, resting after a 429, or dropped after 401/403 (counts only)."""
        now = self._clock()
        disabled = sum(self._disabled)
        resting = sum(1 for i in range(len(self._keys)) if not self._disabled[i] and self._resting_until[i] > now)
        return {"available": len(self._keys) - disabled - resting, "resting": resting, "disabled": disabled}

    def seconds_until_next(self) -> int | None:
        """0 if a key is usable now, else whole seconds until the first resting key is back; None if all dropped."""
        now = self._clock()
        waits = [self._resting_until[i] - now for i in range(len(self._keys)) if not self._disabled[i]]
        if not waits:
            return None
        return max(0, int(-(-min(waits) // 1)))


class _Bound:
    def __init__(self, owner: "RotatingChatModel", tools: list | None):
        self._owner, self._tools = owner, tools

    def invoke(self, messages, **kwargs):
        pool = self._owner.pool
        for index in pool.order():
            model = self._owner.factory(pool.key(index))
            try:
                runnable = model.bind_tools(self._tools) if self._tools is not None else model
                return runnable.invoke(messages, **kwargs)
            except Exception as exc:
                code = _status(exc)
                if code in RATE_LIMIT:
                    pool.rest(index, _retry_after(exc))
                    continue
                if code in AUTH:
                    pool.disable(index)
                    continue
                raise
        raise AllKeysUnavailable(f"no Groq key available ({len(pool)} configured)")


class RotatingChatModel:
    """Duck-types the part of BaseChatModel the mentor graph uses: ``bind_tools(tools).invoke(messages)``."""

    def __init__(self, pool: KeyPool, factory: Callable[[str], object]):
        self.pool, self.factory = pool, factory

    def bind_tools(self, tools: list) -> _Bound:
        return _Bound(self, list(tools))

    def invoke(self, messages, **kwargs):
        """Plain chat call without tools (used by the Derja renderer), same rotation and failover."""
        return _Bound(self, None).invoke(messages, **kwargs)
