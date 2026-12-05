"""API schemas for the app side of the USSD channel (the USSD endpoint itself is form + text/plain)."""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+[1-9]\d{7,14}$")]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24,
                                               pattern=r"^[^\W\d_]+([ '\-][^\W\d_]+)*$")]


class EnrollmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone: Phone = Field(description="E.164, e.g. +21698123456")
    display_name: DisplayName = Field(description="First name shown to people who send you money by USSD")


class EnrollmentOut(BaseModel):
    phone_masked: str
    status: Literal["pending"]
    activation_code: str = Field(description="Shown once. Dial the service code from this phone and type it.")
    expires_at: datetime
    service_code: str
    instructions: dict[str, str]
    simulated: bool = True


class AuditOut(BaseModel):
    action: str
    at: datetime
    details: dict


class LinkOut(BaseModel):
    phone_masked: str
    status: Literal["pending", "active"]
    display_name: str
    transfers_blocked: bool
    locked_until: datetime | None
    language: str | None
    service_code: str
    max_transfer: str
    daily_limit: str
    sent_today: str
    daily_left: str
    currency: Literal["TND"] = "TND"
    recent_activity: list[AuditOut]
    simulated: bool = True


class BlockIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    blocked: bool


class ReceiptOut(BaseModel):
    reference: str
    direction: Literal["sent", "received"]
    counterparty_label: str
    amount: str
    currency: Literal["TND"] = "TND"
    created_at: datetime
    channel: Literal["ussd"] = "ussd"
    ledger_txn_id: str
    ledger_kind: str
    rule_version: str
    simulated: bool


class ReceiptPage(BaseModel):
    items: list[ReceiptOut]
    total: int
    limit: int
    offset: int
