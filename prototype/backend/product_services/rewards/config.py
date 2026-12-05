"""Configuration for the rewards + payment reminders module (dimension 2). See ``prototype/.env.example``."""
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
    max_reminders_per_user: int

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
    return Settings(
        env=os.getenv("FINFORALL_ENV", "dev"),
        database_url=os.getenv("DATABASE_URL", "sqlite:///./finforall_usage_dev.db"),
        internal_token=os.getenv("REWARDS_INTERNAL_TOKEN") or None,
        dev_tokens=parse_dev_tokens(os.getenv("FINFORALL_DEV_TOKENS", "")),
        max_reminders_per_user=int(os.getenv("REWARDS_MAX_REMINDERS_PER_USER", "20")),
    )
