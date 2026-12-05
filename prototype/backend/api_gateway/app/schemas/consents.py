from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Purpose = Literal["insurance_personalization", "cashflow_headsup"]


class ConsentIn(BaseModel):
    purpose: Purpose
    granted: bool


class ConsentOut(BaseModel):
    purpose: Purpose
    granted: bool
    granted_at: datetime | None
    withdrawn_at: datetime | None
