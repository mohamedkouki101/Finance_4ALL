import re
from pathlib import Path

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

MIGRATIONS = Path(__file__).resolve().parents[3] / "database" / "migrations"


def test_init_db_creates_only_aut_tables():
    from autonomy.db import get_engine

    from autonomy.db import Base

    names = inspect(get_engine()).get_table_names()
    assert all(n.startswith("aut_") for n in names)
    assert set(names) == set(Base.metadata.tables)


def test_attempt_idempotency_unique(session):
    from autonomy.models import Attempt

    for _ in range(2):
        session.add(Attempt(user_id="baya", kind="simulation", content_id="harvest_income",
                            content_version=1, idempotency_key="k1"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_migration_matches_models():
    from autonomy.db import Base

    sql = "\n".join(p.read_text(encoding="utf-8") for p in sorted(MIGRATIONS.glob("aut_*.sql")))
    tables = set(re.findall(r"CREATE TABLE IF NOT EXISTS (aut_\w+)", sql))
    assert tables == set(Base.metadata.tables)
