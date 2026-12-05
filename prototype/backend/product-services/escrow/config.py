"""Configuration for the protected purchase (escrow) module, dimension 2.

Read from environment variables so the shared api-gateway can configure it at
merge time without touching this module. See ``prototype/.env.example``.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache

DEV_CODE_SECRET = "dev-only-escrow-secret-change-me"


@dataclass(frozen=True)
class Settings:
    env: str
    database_url: str
    internal_token: str | None
    dev_tokens: dict[str, str]
    code_secret: str
    fund_hours: int
    default_delivery_days: int
    max_delivery_days: int
    confirm_days: int
    max_amount_millimes: int
    max_open_per_user: int
    max_code_attempts: int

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


@lru_cache
def get_settings() -> Settings:
    max_amount = Decimal(os.getenv("ESCROW_MAX_AMOUNT", "2000.000"))
    return Settings(
        env=os.getenv("FINFORALL_ENV", "dev"),
        database_url=os.getenv("DATABASE_URL", "sqlite:///./finforall_usage_dev.db"),
        internal_token=os.getenv("ESCROW_INTERNAL_TOKEN") or None,
        dev_tokens=parse_dev_tokens(os.getenv("FINFORALL_DEV_TOKENS", "")),
        # Derives the invite and handover codes (HMAC), so no code is stored. Random value outside dev.
        code_secret=os.getenv("ESCROW_CODE_SECRET") or DEV_CODE_SECRET,
        fund_hours=int(os.getenv("ESCROW_FUND_HOURS", "48")),
        default_delivery_days=int(os.getenv("ESCROW_DEFAULT_DELIVERY_DAYS", "7")),
        max_delivery_days=int(os.getenv("ESCROW_MAX_DELIVERY_DAYS", "30")),
        confirm_days=int(os.getenv("ESCROW_CONFIRM_DAYS", "3")),
        max_amount_millimes=int(max_amount * 1000),
        max_open_per_user=int(os.getenv("ESCROW_MAX_OPEN_PER_USER", "20")),
        max_code_attempts=int(os.getenv("ESCROW_MAX_CODE_ATTEMPTS", "5")),
    )
