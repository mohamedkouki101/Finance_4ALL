"""Database wiring, local to this module (same pattern as notifications/db.py).

All tables use the ``aut_`` prefix and this module's own metadata, so ``init_db()``
only creates AUTONOMY tables. The api-gateway may pass a shared engine to ``configure``.
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


_engine: Engine | None = None
SessionLocal = sessionmaker(expire_on_commit=False)


def configure(url_or_engine: str | Engine | None = None) -> Engine:
    """Bind the module to a database. Call once at startup (or in tests)."""
    global _engine
    if isinstance(url_or_engine, Engine):
        _engine = url_or_engine
    else:
        url = url_or_engine or get_settings().database_url
        kwargs = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {}
        _engine = create_engine(url, **kwargs)
    SessionLocal.configure(bind=_engine)
    return _engine


def get_engine() -> Engine:
    return _engine or configure()


def init_db() -> None:
    """Create this module's tables (dev/demo). Postgres DDL lives in database/migrations/aut_001_*.sql."""
    from . import models  # noqa: F401  (register tables)

    Base.metadata.create_all(get_engine())


@contextmanager
def session_scope() -> Iterator[Session]:
    get_engine()
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def get_session() -> Iterator[Session]:
    """FastAPI dependency."""
    with session_scope() as session:
        yield session
