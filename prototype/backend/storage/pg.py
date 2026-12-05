"""PostgreSQL versions of the app stores. Same methods as the in-memory ones (see tests/storage)."""
from __future__ import annotations

import hashlib
import json
from datetime import date
from typing import Any, Callable

from psycopg.types.json import Jsonb

from api_gateway.app.middleware.idempotency import IdempotencyConflict
from product_services.consents.store import ConsentRecord, ConsentStore
from product_services.insurance.store import FeedbackRecord, SuggestionRecord

from .db import Database


class PgConsentStore(ConsentStore):
    def __init__(self, db: Database) -> None:
        super().__init__()
        self.db = db

    def _load(self, user_id: str, purpose: str) -> ConsentRecord | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT purpose, granted, granted_at, withdrawn_at FROM consents WHERE user_id = %s AND purpose = %s",
                (user_id, purpose),
            ).fetchone()
        return ConsentRecord(*row) if row else None

    def _save(self, user_id: str, record: ConsentRecord) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """INSERT INTO consents (user_id, purpose, granted, granted_at, withdrawn_at)
                   VALUES (%s, %s, %s, %s, %s)
                   ON CONFLICT (user_id, purpose) DO UPDATE
                   SET granted = EXCLUDED.granted, granted_at = EXCLUDED.granted_at,
                       withdrawn_at = EXCLUDED.withdrawn_at""",
                (user_id, record.purpose, record.granted, record.granted_at, record.withdrawn_at),
            )


class PgSuggestionStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    def add(self, r: SuggestionRecord) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """INSERT INTO insurance_suggestions
                   (user_id, product_type, rule_id, rule_version, signal_count, period_days,
                    source_txn_ids, created_at, simulated)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (r.user_id, r.product_type, r.rule_id, r.rule_version, r.signal_count, r.period_days,
                 list(r.source_txn_ids), r.created_at, r.simulated),
            )

    def for_user(self, user_id: str) -> list[SuggestionRecord]:
        with self.db.connect() as conn:
            rows = conn.execute(
                """SELECT user_id, product_type, rule_id, rule_version, signal_count, period_days,
                          source_txn_ids, created_at, simulated
                   FROM insurance_suggestions WHERE user_id = %s ORDER BY id""",
                (user_id,),
            ).fetchall()
        return [SuggestionRecord(*r[:6], tuple(r[6]), *r[7:]) for r in rows]

    def delete_user(self, user_id: str) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM insurance_suggestions WHERE user_id = %s", (user_id,))


class PgFeedbackStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    def set(self, user_id: str, product_type: str, value: str, on: date) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """INSERT INTO insurance_feedback (user_id, product_type, value, given_on) VALUES (%s, %s, %s, %s)
                   ON CONFLICT (user_id, product_type) DO UPDATE SET value = EXCLUDED.value, given_on = EXCLUDED.given_on""",
                (user_id, product_type, value, on),
            )

    def reset(self, user_id: str, product_type: str) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM insurance_feedback WHERE user_id = %s AND product_type = %s", (user_id, product_type))

    def for_user(self, user_id: str) -> dict[str, FeedbackRecord]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT product_type, value, given_on FROM insurance_feedback WHERE user_id = %s", (user_id,)
            ).fetchall()
        return {p: FeedbackRecord(v, d) for p, v, d in rows}

    def delete_user(self, user_id: str) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM insurance_feedback WHERE user_id = %s", (user_id,))


class PgIdempotencyStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    def run(self, user_id: str, key: str, body: Any, compute: Callable[[], Any]) -> Any:
        fingerprint = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
        with self.db.connect() as conn:
            # Serialize concurrent requests with the same (user, key) until this transaction ends.
            conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"{user_id}\x1f{key}",))
            row = conn.execute(
                "SELECT fingerprint, result FROM idempotency_keys WHERE user_id = %s AND key = %s", (user_id, key)
            ).fetchone()
            if row:
                if row[0] != fingerprint:
                    raise IdempotencyConflict(key)
                return row[1]
            result = json.loads(json.dumps(compute(), default=str))
            conn.execute(
                "INSERT INTO idempotency_keys (user_id, key, fingerprint, result) VALUES (%s, %s, %s, %s)",
                (user_id, key, fingerprint, Jsonb(result)),
            )
            return result


class PgAccountMap:
    """user_id → Fineract savings account id (ids only, never balances)."""

    def __init__(self, db) -> None:
        self.db = db

    def savings_id_for(self, user_id: str) -> int | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT fineract_savings_id FROM user_account_map WHERE user_id = %s",
                               (user_id,)).fetchone()
        return row[0] if row else None
