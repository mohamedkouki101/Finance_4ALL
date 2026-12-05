"""Configuration for the notifications + spending thresholds module (dimension 4).

Read from environment variables so the shared api-gateway can configure it at
merge time without touching this module. See ``prototype/.env.example``.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    env: str
    database_url: str
    internal_token: str | None
    dev_tokens: dict[str, str]
    max_delivery_attempts: int
    max_thresholds_per_user: int
    max_trusted_contacts: int
    signal_salt: str
    support_contact: str
    webhook_secret: str | None
    webhook_tolerance_seconds: int

    @property
    def dev_auth_enabled(self) -> bool:
        return self.env == "dev" and bool(self.dev_tokens)


def _parse_dev_tokens(raw: str) -> dict[str, str]:
    """Parse ``token:user_id,token2:user_id2`` (synthetic demo users only)."""
    tokens: dict[str, str] = {}
    for pair in filter(None, (p.strip() for p in raw.split(","))):
        token, sep, user_id = pair.partition(":")
        if sep and token.strip() and user_id.strip():
            tokens[token.strip()] = user_id.strip()
    return tokens


@lru_cache
def get_settings() -> Settings:
    return Settings(
        env=os.getenv("FINFORALL_ENV", "dev"),
        database_url=os.getenv("DATABASE_URL", "sqlite:///./finforall_notifications_dev.db"),
        internal_token=os.getenv("NOTIFICATIONS_INTERNAL_TOKEN") or None,
        # One shared variable for every module (AUTONOMY contract C1); the old name still works.
        dev_tokens=_parse_dev_tokens(
            os.getenv("FINFORALL_DEV_TOKENS") or os.getenv("NOTIFICATIONS_DEV_TOKENS", "")
        ),
        max_delivery_attempts=int(os.getenv("NOTIFICATIONS_MAX_DELIVERY_ATTEMPTS", "5")),
        max_thresholds_per_user=int(os.getenv("NOTIFICATIONS_MAX_THRESHOLDS_PER_USER", "20")),
        max_trusted_contacts=int(os.getenv("SECURITY_MAX_TRUSTED_CONTACTS", "2")),
        # Salt for hashing device ids / regions. Set a random value outside dev.
        signal_salt=os.getenv("SECURITY_SIGNAL_SALT", "dev-only-salt-change-me"),
        support_contact=os.getenv(
            "SECURITY_SUPPORT_CONTACT", "Service client de votre portefeuille électronique (simulé)"
        ),
        # When set, /internal/transaction-events requires an HMAC signature + fresh timestamp
        webhook_secret=os.getenv("NOTIFICATIONS_WEBHOOK_SECRET") or None,
        webhook_tolerance_seconds=int(os.getenv("NOTIFICATIONS_WEBHOOK_TOLERANCE_SECONDS", "300")),
    )
