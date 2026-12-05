"""Consents, shared by every feature that personalizes (CLAUDE.md §9).

Nothing is consented by default. Withdrawing notifies the features so they delete what they stored.
Known limitation: in memory until the PostgreSQL migration (0.6); same interface afterwards.
"""
from __future__ import annotations

import threading
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Callable

INSURANCE_PERSONALIZATION = "insurance_personalization"
CASHFLOW_HEADSUP = "cashflow_headsup"
PURPOSES = (INSURANCE_PERSONALIZATION, CASHFLOW_HEADSUP)


@dataclass(frozen=True)
class ConsentRecord:
    purpose: str
    granted: bool = False
    granted_at: datetime | None = None
    withdrawn_at: datetime | None = None


class ConsentStore:
    def __init__(self) -> None:
        self._records: dict[tuple[str, str], ConsentRecord] = {}
        self._on_withdraw: dict[str, list[Callable[[str], None]]] = defaultdict(list)
        self._lock = threading.Lock()

    def on_withdraw(self, purpose: str, callback: Callable[[str], None]) -> None:
        self._on_withdraw[purpose].append(callback)

    # --- storage primitives (the PostgreSQL store overrides these two) ---
    def _load(self, user_id: str, purpose: str) -> ConsentRecord | None:
        return self._records.get((user_id, purpose))

    def _save(self, user_id: str, record: ConsentRecord) -> None:
        self._records[(user_id, record.purpose)] = record

    def get(self, user_id: str, purpose: str) -> ConsentRecord:
        return self._load(user_id, purpose) or ConsentRecord(purpose)

    def is_granted(self, user_id: str, purpose: str) -> bool:
        return self.get(user_id, purpose).granted

    def list(self, user_id: str) -> list[ConsentRecord]:
        return [self.get(user_id, p) for p in PURPOSES]

    def set(self, user_id: str, purpose: str, granted: bool) -> ConsentRecord:
        if purpose not in PURPOSES:
            raise ValueError(f"unknown purpose: {purpose}")
        now = datetime.now(timezone.utc)
        with self._lock:
            current = self.get(user_id, purpose)
            if granted:
                record = current if current.granted else ConsentRecord(purpose, True, now, None)
            else:
                record = replace(current, granted=False, withdrawn_at=now if current.granted else current.withdrawn_at)
            self._save(user_id, record)
        if not granted:
            for callback in self._on_withdraw[purpose]:
                callback(user_id)
        return record
