"""``acc_preferences``: what the user chose about how the app looks and behaves. Nothing inferred.

The language is NOT stored here: dimension 4's notification preferences own it
(``get_user_language``), so the app, alerts and USSD stay in sync.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AccessPreference(Base):
    __tablename__ = "acc_preferences"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    interface_mode: Mapped[str] = mapped_column(String(12), default="standard")  # standard | simplified
    guided_help: Mapped[bool] = mapped_column(Boolean, default=False)  # step-by-step explanations
    text_size: Mapped[str] = mapped_column(String(8), default="normal")  # normal | large | xlarge
    high_contrast: Mapped[bool] = mapped_column(Boolean, default=False)
    reduce_motion: Mapped[bool] = mapped_column(Boolean, default=False)
    screen_reader_hints: Mapped[bool] = mapped_column(Boolean, default=False)
    low_data: Mapped[str] = mapped_column(String(4), default="auto")  # auto | on | off
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)
