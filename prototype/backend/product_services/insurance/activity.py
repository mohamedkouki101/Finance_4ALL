"""Where the Fit feature gets categorized activity: (category, amount, date, id) per transaction.

Two sources behind the same `categorized_txns` method, so the rest of the feature does not change:
- PersonaActivitySource: synthetic persona files (SIMULATED, used by tests and the quick demo).
- FineractActivitySource: the user's wallet history read from Fineract (read-only, via mifos_integration),
  categorized by the deterministic rules v1 (ai_engine.transaction_categorization).
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Callable, Protocol

from .rules import Txn

PERSONAS_DIR = Path(__file__).resolve().parents[3] / "data" / "synthetic" / "personas"
_SAFE_ID = re.compile(r"[a-z0-9_-]{1,64}")


class ActivityUnavailable(Exception):
    """The activity source failed: answer 503, never guess."""


class ActivitySource(Protocol):
    def categorized_txns(self, user_id: str, today: date) -> list[Txn]: ...


class PersonaActivitySource:
    def __init__(self, directory: Path | str = PERSONAS_DIR) -> None:
        self.directory = Path(directory)

    def categorized_txns(self, user_id: str, today: date) -> list[Txn]:
        if not _SAFE_ID.fullmatch(user_id):
            return []
        path = self.directory / f"{user_id}.json"
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return [
                Txn(t["category"], Decimal(t["amount"]), today - timedelta(days=int(t["days_ago"])), t["id"])
                for t in data["transactions"]
            ]
        except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as exc:
            raise ActivityUnavailable(str(exc)) from exc


class FineractActivitySource:
    """Reads the wallet history from Fineract on each request. Stores nothing (no second ledger)."""

    def __init__(self, client, savings_id_for: Callable[[str], int | None]) -> None:
        self.client = client
        self.savings_id_for = savings_id_for

    def categorized_txns(self, user_id: str, today: date) -> list[Txn]:
        from ai_engine.transaction_categorization.rules import categorize
        from mifos_integration.client import FineractError, FineractUnavailable
        from mifos_integration.transactions import savings_transactions

        savings_id = self.savings_id_for(user_id)
        if savings_id is None:
            return []
        try:
            rows = savings_transactions(self.client, savings_id)
        except (FineractUnavailable, FineractError) as exc:
            raise ActivityUnavailable("Fineract is not available") from exc
        return [
            Txn(categorize(r.note, r.direction).category, r.amount, r.day, r.external_id or f"fineract-{r.id}")
            for r in rows
            if r.is_payment and not r.reversed and r.day <= today
        ]
