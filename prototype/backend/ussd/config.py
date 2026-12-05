"""Configuration for the USSD channel (dimension 1, Access). SIMULATED: no telecom operator.

Read from environment variables so the shared api_gateway can configure it at merge
time without touching this module. See ``prototype/.env.example``.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache

DEV_PIN_PEPPER = "dev-only-ussd-pepper-change-me"


@dataclass(frozen=True)
class Settings:
    env: str
    database_url: str
    gateway_token: str | None
    dev_tokens: dict[str, str]
    pin_pepper: str
    brand: str
    service_code: str
    max_transfer_millimes: int
    daily_limit_millimes: int
    session_ttl_seconds: int
    max_pin_attempts: int
    lockout_minutes: int
    activation_minutes: int
    max_activation_attempts: int
    simulator_enabled: bool

    @property
    def dev_auth_enabled(self) -> bool:
        return self.env == "dev" and bool(self.dev_tokens)


def parse_dev_tokens(raw: str) -> dict[str, str]:
    """Parse ``token:user_id,token2:user_id2`` (synthetic demo users only)."""
    tokens: dict[str, str] = {}
    for pair in filter(None, (p.strip() for p in raw.split(","))):
        token, sep, user_id = pair.partition(":")
        if sep and token.strip() and user_id.strip():
            tokens[token.strip()] = user_id.strip()
    return tokens


def _millimes(name: str, default: str) -> int:
    return int(Decimal(os.getenv(name, default)) * 1000)


@lru_cache
def get_settings() -> Settings:
    env = os.getenv("FINFORALL_ENV", "dev")
    return Settings(
        env=env,
        database_url=os.getenv("DATABASE_URL", "sqlite:///./finforall_access_dev.db"),
        # Shared secret sent by the (simulated) USSD aggregator. The endpoint refuses calls without it.
        gateway_token=os.getenv("USSD_GATEWAY_TOKEN") or None,
        dev_tokens=parse_dev_tokens(os.getenv("FINFORALL_DEV_TOKENS", "")),
        # Server-side secret mixed into every PIN hash and activation code (per-row salts are random).
        pin_pepper=os.getenv("USSD_PIN_PEPPER") or DEV_PIN_PEPPER,
        # Branding is an open decision (CLAUDE.md §12, IMPLEMENTATION_PLAN D6, default FINFORALL).
        brand=os.getenv("USSD_BRAND_NAME", "FINFORALL")[:14],
        service_code=os.getenv("USSD_SERVICE_CODE", "*123#"),
        max_transfer_millimes=_millimes("USSD_MAX_TRANSFER_DT", "200"),
        daily_limit_millimes=_millimes("USSD_DAILY_LIMIT_DT", "500"),
        session_ttl_seconds=int(os.getenv("USSD_SESSION_TTL_SECONDS", "180")),
        max_pin_attempts=int(os.getenv("USSD_MAX_PIN_ATTEMPTS", "3")),
        lockout_minutes=int(os.getenv("USSD_LOCKOUT_MINUTES", "15")),
        activation_minutes=int(os.getenv("USSD_ACTIVATION_MINUTES", "15")),
        max_activation_attempts=int(os.getenv("USSD_MAX_ACTIVATION_ATTEMPTS", "3")),
        # Browser phone simulator for the demo: dev only, never in production.
        simulator_enabled=env == "dev" and os.getenv("USSD_SIMULATOR_ENABLED", "true").lower() == "true",
    )
