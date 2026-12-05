"""AUTONOMY configuration, read from environment variables (see prototype/.env.example)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    env: str
    database_url: str
    dev_tokens: dict[str, str]
    enable_context_c3: bool
    enable_context_c4: bool
    groq_api_keys: tuple[str, ...]
    llm_model: str
    llm_timeout_s: float
    llm_max_tool_rounds: int
    derja_renderer: str
    derja_groq_model: str | None
    ollama_base_url: str
    derja_ollama_model: str | None
    hf_token: str | None
    derja_hf_model: str
    wallet_source: str = "synthetic"

    @property
    def groq_api_key(self) -> str | None:
        return self.groq_api_keys[0] if self.groq_api_keys else None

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


def _parse_keys(*raw: str) -> tuple[str, ...]:
    """GROQ_API_KEY first, then GROQ_API_KEYS (comma / semicolon / whitespace separated), deduplicated."""
    keys: list[str] = []
    for chunk in raw:
        for key in re.split(r"[,;\s]+", chunk.strip().strip('"').strip("'")):
            if key and key not in keys:
                keys.append(key)
    return tuple(keys)


def read_env_file(path: Path) -> dict[str, str]:
    """Parse KEY=VALUE lines (comments, blank lines and ``export`` allowed). Values are never logged."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.removeprefix("export ").split("=", 1)
        name, value = name.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if name:
            values[name] = value
    return values


def load_env_file(path: Path) -> int:
    """Dev convenience (no python-dotenv dependency): set missing env vars from a .env file."""
    count = 0
    for name, value in read_env_file(path).items():
        if name not in os.environ:
            os.environ[name] = value
            count += 1
    return count


def _flag(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


@lru_cache
def get_settings() -> Settings:
    return Settings(
        env=os.getenv("FINFORALL_ENV", "dev"),
        database_url=os.getenv("DATABASE_URL", "sqlite:///./finforall_autonomy_dev.db"),
        dev_tokens=_parse_dev_tokens(os.getenv("AUTONOMY_DEV_TOKENS", "")),
        enable_context_c3=_flag("AUTONOMY_ENABLE_CONTEXT_C3"),
        enable_context_c4=_flag("AUTONOMY_ENABLE_CONTEXT_C4", "true"),  # our own goals: on by default
        groq_api_keys=_parse_keys(os.getenv("GROQ_API_KEY", ""), os.getenv("GROQ_API_KEYS", "")),
        llm_model=os.getenv("AUTONOMY_LLM_MODEL", "openai/gpt-oss-120b"),
        llm_timeout_s=float(os.getenv("AUTONOMY_LLM_TIMEOUT_S", "20")),
        llm_max_tool_rounds=int(os.getenv("AUTONOMY_LLM_MAX_TOOL_ROUNDS", "4")),
        derja_renderer=os.getenv("AUTONOMY_DERJA_RENDERER", "groq"),
        derja_groq_model=os.getenv("AUTONOMY_DERJA_GROQ_MODEL") or None,
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        derja_ollama_model=os.getenv("AUTONOMY_DERJA_OLLAMA_MODEL") or None,
        hf_token=os.getenv("HF_TOKEN") or None,
        derja_hf_model=os.getenv("AUTONOMY_DERJA_HF_MODEL", "linagora/Labess-7b-chat"),
        wallet_source=os.getenv("AUTONOMY_WALLET_SOURCE", "synthetic"),
    )
