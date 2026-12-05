"""Apply prototype/database/migrations/*.sql in order, once each (tracked in schema_migrations).

Run from prototype/backend:  python -m storage.migrate   (reads FINFORALL_DATABASE_URL)
"""
from __future__ import annotations

import os
from pathlib import Path

from .db import Database

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "database" / "migrations"
_LOCK_ID = 7_202_612  # advisory lock so two backends starting together don't race


def migrate(db: Database, directory: Path = MIGRATIONS_DIR) -> list[str]:
    applied_now = []
    with db.connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK_ID,))
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations "
                     "(version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
        done = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
        for path in sorted(directory.glob("*.sql")):
            if path.stem in done:
                continue
            conn.execute(path.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (path.stem,))
            applied_now.append(path.stem)
    return applied_now


if __name__ == "__main__":
    url = os.environ.get("FINFORALL_DATABASE_URL", "")
    print("applied:", migrate(Database(url)) or "nothing new")
