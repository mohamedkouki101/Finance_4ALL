"""User-visible activity log (FinALL brief §11: auditability of security decisions and consent changes).

Details stay minimal: field names, levels, counts. Never amounts, phone numbers or free text.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from .models import AuditEvent


def audit(
    session: Session,
    user_id: str,
    action: str,
    object_type: str,
    object_id: str | None = None,
    *,
    actor: str = "user",
    outcome: str = "ok",
    details: dict | None = None,
) -> None:
    session.add(
        AuditEvent(
            user_id=user_id,
            actor=actor,
            action=action,
            object_type=object_type,
            object_id=object_id,
            outcome=outcome,
            details=details or {},
        )
    )
