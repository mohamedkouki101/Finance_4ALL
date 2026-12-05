"""Small PostgreSQL helper. One short connection per operation: simple and safe for a prototype.

Never logs the connection URL (it contains the password).
"""
from __future__ import annotations

from contextlib import contextmanager

import psycopg

APP_TABLES = ("consents", "insurance_suggestions", "insurance_feedback", "idempotency_keys", "user_account_map")


class Database:
    def __init__(self, url: str) -> None:
        if not url:
            raise ValueError("database url is empty")
        self._url = url

    @contextmanager
    def connect(self):
        """A transaction: commits on success, rolls back on error."""
        with psycopg.connect(self._url, connect_timeout=5) as conn:
            yield conn

    def wipe_app_tables(self) -> None:
        """Tests only: empty the FINFORALL tables."""
        with self.connect() as conn:
            conn.execute(f"TRUNCATE {', '.join(APP_TABLES)} RESTART IDENTITY")
