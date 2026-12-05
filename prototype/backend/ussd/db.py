"""Database wiring, local to this module so the branch merges without conflicts.

At merge time the api_gateway can call ``configure(engine)`` with the shared engine.
All tables use the ``ussd_`` prefix and their own metadata, so ``init_db()`` only
creates this module's tables. No balance is ever stored here (Fineract owns money).
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import DEV_PIN_PEPPER, get_settings


class Base(DeclarativeBase):
    pass


_engine: Engine | None = None
SessionLocal = sessionmaker(expire_on_commit=False)


def configure(url_or_engine: str | Engine | None = None) -> Engine:
    """Bind the module to a database. Call once at startup (or in tests)."""
    global _engine
    settings = get_settings()
    if settings.env != "dev" and settings.pin_pepper == DEV_PIN_PEPPER:
        raise RuntimeError("USSD_PIN_PEPPER must be set outside FINFORALL_ENV=dev")
    if isinstance(url_or_engine, Engine):
        _engine = url_or_engine
    else:
        url = url_or_engine or settings.database_url
        kwargs = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {}
        _engine = create_engine(url, **kwargs)
    SessionLocal.configure(bind=_engine)
    return _engine


def get_engine() -> Engine:
    return _engine or configure()


def init_db() -> None:
    """Create this module's tables (dev/demo). Postgres DDL also lives in database/migrations/."""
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
