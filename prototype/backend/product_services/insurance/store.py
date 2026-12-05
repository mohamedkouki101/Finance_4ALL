"""Fit feature storage (spec §4b). In memory until the PostgreSQL migration (0.6); same interface afterwards."""
from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class SuggestionRecord:
    user_id: str
    product_type: str
    rule_id: str
    rule_version: str
    signal_count: int
    period_days: int
    source_txn_ids: tuple[str, ...]
    created_at: datetime
    simulated: bool = True


@dataclass(frozen=True)
class FeedbackRecord:
    value: str  # 'useful' | 'not_for_me'
    given_on: date


class SuggestionStore:
    def __init__(self) -> None:
        self._rows: list[SuggestionRecord] = []
        self._lock = threading.Lock()

    def add(self, record: SuggestionRecord) -> None:
        with self._lock:
            self._rows.append(record)

    def for_user(self, user_id: str) -> list[SuggestionRecord]:
        return [r for r in self._rows if r.user_id == user_id]

    def delete_user(self, user_id: str) -> None:
        with self._lock:
            self._rows = [r for r in self._rows if r.user_id != user_id]


class FeedbackStore:
    def __init__(self) -> None:
        self._rows: dict[str, dict[str, FeedbackRecord]] = {}
        self._lock = threading.Lock()

    def set(self, user_id: str, product_type: str, value: str, on: date) -> None:
        with self._lock:
            self._rows.setdefault(user_id, {})[product_type] = FeedbackRecord(value, on)

    def reset(self, user_id: str, product_type: str) -> None:
        with self._lock:
            self._rows.get(user_id, {}).pop(product_type, None)

    def for_user(self, user_id: str) -> dict[str, FeedbackRecord]:
        return dict(self._rows.get(user_id, {}))

    def delete_user(self, user_id: str) -> None:
        with self._lock:
            self._rows.pop(user_id, None)
