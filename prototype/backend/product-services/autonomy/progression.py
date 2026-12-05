"""Capability stages (progression-v1). Filled in Task 9."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import DIMENSIONS, StageChange


def current_stages(session: Session, user_id: str) -> dict[str, str]:
    stages = {d: "none" for d in DIMENSIONS}
    rows = session.scalars(
        select(StageChange).where(StageChange.user_id == user_id).order_by(StageChange.changed_at)
    )
    for row in rows:
        stages[row.dimension] = row.to_stage
    return stages
