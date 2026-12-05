"""Request/response schemas. Amounts are TND decimal strings (3 places), datetimes ISO 8601 with timezone."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Amount = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=3)]
Reference = Annotated[str, Field(pattern=r"^ESC-[2-9A-HJKMNP-Z]{6}$")]
Code = Annotated[str, Field(pattern=r"^[0-9]{6}$")]
DisputeReason = Literal["not_received", "not_as_described", "damaged", "wrong_item", "other"]


class OrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    creator_role: Literal["buyer", "seller"]
    title: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    amount: Amount
    seller_label: str = Field(min_length=2, max_length=60, description="Shop or seller display name")
    delivery_days: int | None = Field(default=None, ge=1, le=60)


class JoinIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reference: Reference
    invite_code: Code


class TransitionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["fund", "cancel", "mark_delivered", "confirm_receipt", "open_dispute", "refund"]
    # fund: the "handshake". The buyer re-types the exact amount and reference they agree to.
    confirm_amount: Amount | None = None
    confirm_reference: Reference | None = None
    # mark_delivered: optional handover code the buyer gave at the door -> confirms receipt at once
    handover_code: Code | None = None
    # open_dispute
    reason: DisputeReason | None = None
    note: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _check(self) -> TransitionIn:
        if self.action == "fund" and (self.confirm_amount is None or self.confirm_reference is None):
            raise ValueError("fund requires confirm_amount and confirm_reference")
        if self.action == "open_dispute" and self.reason is None:
            raise ValueError("open_dispute requires a reason")
        if self.handover_code and self.action != "mark_delivered":
            raise ValueError("handover_code only applies to mark_delivered")
        return self


class ResolveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["refund_buyer", "release_to_seller"]
    note: str | None = Field(default=None, max_length=300)


class HistoryItem(BaseModel):
    action: str
    from_state: str | None
    to_state: str
    actor_role: str
    note: str | None
    at: datetime


class OrderOut(BaseModel):
    id: str
    reference: str
    state: str
    my_role: Literal["buyer", "seller"]
    title: str
    description: str | None
    seller_label: str
    amount: str
    currency: str = "TND"
    counterparty_joined: bool
    allowed_actions: list[str]
    next_step: str
    deadlines: dict[str, datetime | None]
    invite_code: str | None = None  # creator only, until the other party joins
    share_payload: str | None = None  # deep link / QR content (simulated)
    handover_code: str | None = None  # buyer only, while the item is on its way
    dispute_reason: str | None = None
    hold_reference: str | None = None
    settlement_reference: str | None = None
    history: list[HistoryItem]
    rule_version: str
    simulated: bool = True
    disclaimer: str
    created_at: datetime


class OrderPage(BaseModel):
    items: list[OrderOut]
    page: int
    page_size: int
    total: int


class TimeoutResult(BaseModel):
    expired: int
    refunded: int
    auto_released: int
