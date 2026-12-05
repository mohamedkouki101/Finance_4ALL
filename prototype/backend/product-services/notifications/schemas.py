"""Request/response schemas. Amounts are TND decimals (max 3 places), datetimes ISO 8601 with timezone."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

# TND: at most 3 decimals (millimes), positive, capped for a low-limit prototype.
Amount = Annotated[Decimal, Field(gt=0, le=Decimal("1000000"), max_digits=10, decimal_places=3)]
Category = Annotated[str, Field(max_length=40, pattern=r"^[a-z0-9_]+$")]


class TransactionEvent(BaseModel):
    """Contract between the wallet integration (Fineract adapter) and this module.

    Emitted *after* the ledger operation is final. ``user_id`` must be resolved by
    the backend from the Fineract account owner, never taken from a client.
    """

    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=1, max_length=128)
    txn_id: str = Field(min_length=1, max_length=128, description="Fineract transaction id (provenance)")
    user_id: str = Field(min_length=1, max_length=64)
    account_id: str | None = Field(default=None, max_length=64)
    direction: Literal["debit", "credit"]
    txn_type: str = Field(max_length=32, description="transfer, merchant_payment, deposit, withdrawal, refund...")
    amount: Amount
    currency: Literal["TND"] = "TND"
    status: Literal["completed", "pending", "failed", "reversed"]
    occurred_at: AwareDatetime
    category: Category | None = None
    counterparty_label: str | None = Field(default=None, max_length=60)
    source: Literal["fineract", "synthetic", "ussd_simulator"] = "synthetic"
    simulated: bool = True


class EventResult(BaseModel):
    event_id: str
    status: Literal["processed", "duplicate", "failed", "error"]
    notifications_created: int = 0


class ThresholdCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["single_transaction", "period_total"]
    period: Literal["day", "week", "month"] | None = None
    amount: Amount
    category: Category | None = None
    warn_at_percent: int | None = Field(default=None, ge=50, le=95)
    label: str | None = Field(default=None, max_length=60)

    @model_validator(mode="after")
    def _check(self) -> ThresholdCreate:
        if self.kind == "period_total" and self.period is None:
            raise ValueError("period is required for a period_total threshold")
        if self.kind == "single_transaction" and (self.period or self.warn_at_percent):
            raise ValueError("period and warn_at_percent only apply to period_total thresholds")
        return self


class ThresholdUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Amount | None = None
    warn_at_percent: int | None = Field(default=None, ge=50, le=95)
    label: str | None = Field(default=None, max_length=60)
    active: bool | None = None


class ThresholdOut(BaseModel):
    id: str
    kind: str
    period: str | None
    amount: str
    amount_display: str
    currency: str = "TND"
    category: str | None
    warn_at_percent: int | None
    label: str | None
    active: bool
    created_at: datetime


class ThresholdStatus(BaseModel):
    threshold: ThresholdOut
    period_start: datetime | None
    period_end: datetime | None
    observed_spent: str | None
    observed_spent_display: str | None
    percent_used: int | None
    data_note: str


class PreferencesIn(BaseModel):
    """Partial update: omitted fields keep their current value."""

    model_config = ConfigDict(extra="forbid")

    language: Literal["fr", "ar"] | None = None
    transaction_receipts: bool | None = None
    threshold_alerts: bool | None = None
    push_simulated: bool | None = None
    sms_simulated: bool | None = None


class PreferencesOut(BaseModel):
    language: str
    transaction_receipts: bool
    threshold_alerts: bool
    push_simulated: bool
    sms_simulated: bool
    channels_note: str = (
        "in_app is functional. push_simulated and sms_simulated are SIMULATED: no message leaves the system."
    )


class DeliveryOut(BaseModel):
    channel: str
    status: str
    simulated: bool


class NotificationOut(BaseModel):
    id: str
    type: str
    title: str
    body: str
    language: str
    data: dict
    source_txn_id: str | None
    threshold_id: str | None
    rule_version: str
    simulated: bool
    created_at: datetime
    read_at: datetime | None
    deliveries: list[DeliveryOut]


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    page: int
    page_size: int
    total: int
    unread: int
