"""Configuration for access preferences (dimension 1). See ``prototype/.env.example``."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    env: str
    database_url: str
    dev_tokens: dict[str, str]
    ussd_service_code: str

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
        database_url=os.getenv("DATABASE_URL", "sqlite:///./finforall_access_dev.db"),
        dev_tokens=parse_dev_tokens(os.getenv("FINFORALL_DEV_TOKENS", "")),
        ussd_service_code=os.getenv("USSD_SERVICE_CODE", "*123#"),
    )
