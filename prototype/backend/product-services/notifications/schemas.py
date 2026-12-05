"""Request/response schemas. Amounts are TND decimals (max 3 places), datetimes ISO 8601 with timezone."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

# TND: at most 3 decimals (millimes), positive, capped for a low-limit prototype.
Amount = Annotated[Decimal, Field(gt=0, le=Decimal("1000000"), max_digits=10, decimal_places=3)]
Category = Annotated[str, Field(max_length=40, pattern=r"^[a-z0-9_]+$")]
NonNegAmount = Annotated[Decimal, Field(ge=0, le=Decimal("10000000"), max_digits=11, decimal_places=3)]
HHMM = Annotated[str, Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]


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
    # Optional, only when the wallet provides them (shown as "not provided" otherwise)
    fee: NonNegAmount | None = None
    balance_after: NonNegAmount | None = Field(default=None, description="Wallet-provided snapshot, never authoritative")
    # Optional security signals: used ONLY with the user's consent, stored only as salted hashes
    device_id: str | None = Field(default=None, max_length=128)
    location_region: str | None = Field(default=None, max_length=40, description="Coarse region, e.g. governorate")
    auth_failed_attempts: int | None = Field(default=None, ge=0, le=20)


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
    lock_screen_details: bool | None = None
    quiet_hours_start: HHMM | None = None
    quiet_hours_end: HHMM | None = None
    security_signals_consent: bool | None = None
    learning_suggestions: bool | None = None


class PreferencesOut(BaseModel):
    language: str
    transaction_receipts: bool
    threshold_alerts: bool
    push_simulated: bool
    sms_simulated: bool
    lock_screen_details: bool
    quiet_hours_start: str | None
    quiet_hours_end: str | None
    security_signals_consent: bool
    learning_suggestions: bool
    channels_note: str = (
        "in_app is functional. push_simulated and sms_simulated are SIMULATED: no message leaves the system. "
        "Security alerts are always kept in-app and ignore quiet hours."
    )


class DeliveryOut(BaseModel):
    channel: str
    status: str
    simulated: bool
    rendered_text: str | None = None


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


# ------------------------------------------------------------------ security
class RiskReason(BaseModel):
    code: str
    points: int
    detail: str


class RiskCheck(BaseModel):
    code: str
    result: Literal["triggered", "passed", "skipped"]
    note: str | None = None


class RiskAssessmentOut(BaseModel):
    id: str
    txn_id: str
    risk_score: int
    risk_level: Literal["none", "low", "medium", "high"]
    reasons: list[RiskReason]
    checks: list[RiskCheck]
    explanation: str
    recommended_action: str
    provider_verification: str
    rule_version: str
    user_feedback: str | None
    assessed_at: datetime
    disclaimer: str = "Risk indicator from transparent rules, not a fraud verdict. No transaction was blocked."


class AlertPage(BaseModel):
    items: list[RiskAssessmentOut]
    page: int
    page_size: int
    total: int


class AlertFeedbackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recognized: bool
    request_freeze: bool = False


class FraudReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Literal["not_me", "suspicious_message", "lost_phone", "wrong_amount", "other"]
    txn_id: str | None = Field(default=None, max_length=128)
    description: str | None = Field(default=None, max_length=500)
    request_freeze: bool = False


class FreezeInfo(BaseModel):
    requested: bool
    supported: bool = False
    message: str


class FraudReportOut(BaseModel):
    id: str
    reference: str
    reason: str
    txn_id: str | None
    status: str
    freeze: FreezeInfo
    support_contact: str
    next_steps: list[str]
    simulated: bool
    created_at: datetime


class TrustedContactIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=1, max_length=60)
    phone: str = Field(pattern=r"^\+216[0-9]{8}$", description="Tunisian number, +216XXXXXXXX")
    user_alias: str = Field(default="Votre proche", min_length=1, max_length=40)
    language: Literal["fr", "ar"] = "fr"
    events: list[Literal["security_alert_high", "fraud_report"]] = Field(
        default_factory=lambda: ["security_alert_high", "fraud_report"], min_length=1
    )


class TrustedContactOut(BaseModel):
    id: str
    display_name: str
    phone_masked: str
    user_alias: str
    language: str
    events: list[str]
    created_at: datetime
    access_note: str = "Alerts only (simulated SMS). The contact has no account access and sees no amounts."


class StatusStep(BaseModel):
    status: str
    at: datetime
    meaning: str


class TransactionExplanation(BaseModel):
    txn_id: str
    direction: str
    txn_type: str
    amount: str
    amount_display: str
    currency: str = "TND"
    fee_display: str | None
    counterparty: str | None
    category: str | None
    balance_after_display: str | None
    balance_note: str | None
    occurred_at: datetime
    current_status: str
    status_meaning: str
    timeline: list[StatusStep]
    missing_fields: list[str]
    risk: RiskAssessmentOut | None
    notifications: list[str]
    source: str
    simulated: bool
    data_note: str = "Built from events sent by the wallet integration. The wallet ledger remains the source of truth."


# ------------------------------------------------- cross-module (contract C5)
class UserNotification(BaseModel):
    """Non-transaction notification requested by another module (AUTONOMY learning nudges,
    dimension 2 protected purchase / rewards / payment reminders, dimension 1 USSD security notices)."""

    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=64)  # backend-resolved
    type: Literal["learning_suggestion", "escrow_update", "reward_earned", "payment_reminder", "account_security"]
    title: str = Field(min_length=1, max_length=120)  # already in the user's language
    body: str = Field(min_length=1, max_length=500)  # plain text; amounts only for the user's own order/reminder
    dedupe_key: str = Field(min_length=1, max_length=150, pattern=r"^[A-Za-z0-9:_.\-]+$")
    data: dict = Field(default_factory=dict)
    rule_version: str = Field(min_length=1, max_length=32)
    simulated: bool = False


class NotifyResult(BaseModel):
    status: Literal["created", "duplicate", "suppressed_by_preference", "error"]
    notification_id: str | None = None


class AuditOut(BaseModel):
    action: str
    actor: str
    object_type: str
    object_id: str | None
    outcome: str
    details: dict
    created_at: datetime


class AuditPage(BaseModel):
    items: list[AuditOut]
    page: int
    page_size: int
    total: int
