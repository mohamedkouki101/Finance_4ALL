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
    # Mount the other dimensions' modules (notifications, escrow, rewards, ussd, access, autonomy).
    # Off when Settings() is built directly (dimension 3 tests); on by default from the environment.
    mount_modules: bool = False
    # SQLAlchemy URL for those modules (DATABASE_URL, e.g. postgresql+psycopg://...). Empty = their dev SQLite files.
    modules_database_url: str = ""
    env: str = "dev"
    # Dev only: seed SYNTHETIC demo alerts for the demo user baya at start-up (notifications.dev_seed),
    # so the app's Alertes tab is not empty. Off unless FINFORALL_DEMO_ALERTS=1. Never outside dev.
    demo_alerts: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        env = os.environ.get("FINFORALL_ENV", "dev").strip() or "dev"
        tokens = _parse_tokens(os.environ.get("FINFORALL_DEMO_TOKENS", ""))
        if env == "dev":  # the other modules' shared dev-token name (to unify: merge decision 3)
            tokens = _parse_tokens(os.environ.get("FINFORALL_DEV_TOKENS", "")) | tokens
        return cls(
            demo_tokens=tokens,
            database_url=os.environ.get("FINFORALL_DATABASE_URL", "").strip(),
            activity_source=os.environ.get("FINFORALL_ACTIVITY_SOURCE", "personas").strip().lower() or "personas",
            mount_modules=os.environ.get("FINFORALL_MODULES", "all").strip().lower() != "none",
            modules_database_url=os.environ.get("DATABASE_URL", "").strip(),
            env=env,
            demo_alerts=os.environ.get("FINFORALL_DEMO_ALERTS", "").strip().lower() in ("1", "true", "yes"),
        )


def _parse_tokens(raw: str) -> dict[str, str]:
    tokens = {}
    for pair in filter(None, (p.strip() for p in raw.split(","))):
        token, _, user = pair.partition(":")
        if token and user:
            tokens[token.strip()] = user.strip()
    return tokens
