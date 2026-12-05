"""Right to erasure for AUTONOMY: delete every aut_* row of one user (consents and profile included)
plus their in-process mentor conversation memory. Other users' rows are never touched."""
from __future__ import annotations

from sqlalchemy import delete
from sqlalchemy.orm import Session

from .db import Base


def delete_learning_data(session: Session, user_id: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for table in reversed(Base.metadata.sorted_tables):  # children before parents
        if "user_id" in table.c:
            counts[table.name] = session.execute(delete(table).where(table.c.user_id == user_id)).rowcount or 0
    session.commit()
    try:
        from .agent.service import forget_user
    except ImportError:  # agent dependencies not installed: nothing in memory either
        return counts
    forget_user(user_id)
    return counts
