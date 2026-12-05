"""Settings read from the environment (.env is never committed; see prototype/.env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    # SIMULATED auth for the prototype: "token:user_id" pairs. Replace with real auth before any real use.
    demo_tokens: dict[str, str] = field(default_factory=dict)
    # Empty = keep data in memory (tests, quick demo). Set to use PostgreSQL (infrastructure/docker-compose.yml).
    database_url: str = ""
    # Where Fit reads activity: "personas" (synthetic files, SIMULATED) or "fineract" (live wallet history, read-only).
    activity_source: str = "personas"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            demo_tokens=_parse_tokens(os.environ.get("FINFORALL_DEMO_TOKENS", "")),
            database_url=os.environ.get("FINFORALL_DATABASE_URL", "").strip(),
            activity_source=os.environ.get("FINFORALL_ACTIVITY_SOURCE", "personas").strip().lower() or "personas",
        )


def _parse_tokens(raw: str) -> dict[str, str]:
    tokens = {}
    for pair in filter(None, (p.strip() for p in raw.split(","))):
        token, _, user = pair.partition(":")
        if token and user:
            tokens[token.strip()] = user.strip()
    return tokens
