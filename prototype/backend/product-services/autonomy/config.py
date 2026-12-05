"""AUTONOMY configuration, read from environment variables (see prototype/.env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    env: str
    database_url: str
    dev_tokens: dict[str, str]
    enable_context_c3: bool
    enable_context_c4: bool
    groq_api_key: str | None
    llm_model: str
    llm_timeout_s: float
    llm_max_tool_rounds: int
    derja_renderer: str
    derja_groq_model: str | None
    ollama_base_url: str
    derja_ollama_model: str | None
    hf_token: str | None
    derja_hf_model: str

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


def _flag(name: str) -> bool:
    return os.getenv(name, "false").strip().lower() in {"1", "true", "yes", "on"}


@lru_cache
def get_settings() -> Settings:
    return Settings(
        env=os.getenv("FINFORALL_ENV", "dev"),
        database_url=os.getenv("DATABASE_URL", "sqlite:///./finforall_autonomy_dev.db"),
        dev_tokens=_parse_dev_tokens(os.getenv("AUTONOMY_DEV_TOKENS", "")),
        enable_context_c3=_flag("AUTONOMY_ENABLE_CONTEXT_C3"),
        enable_context_c4=_flag("AUTONOMY_ENABLE_CONTEXT_C4"),
        groq_api_key=os.getenv("GROQ_API_KEY") or None,
        llm_model=os.getenv("AUTONOMY_LLM_MODEL", "openai/gpt-oss-120b"),
        llm_timeout_s=float(os.getenv("AUTONOMY_LLM_TIMEOUT_S", "20")),
        llm_max_tool_rounds=int(os.getenv("AUTONOMY_LLM_MAX_TOOL_ROUNDS", "4")),
        derja_renderer=os.getenv("AUTONOMY_DERJA_RENDERER", "groq"),
        derja_groq_model=os.getenv("AUTONOMY_DERJA_GROQ_MODEL") or None,
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        derja_ollama_model=os.getenv("AUTONOMY_DERJA_OLLAMA_MODEL") or None,
        hf_token=os.getenv("HF_TOKEN") or None,
        derja_hf_model=os.getenv("AUTONOMY_DERJA_HF_MODEL", "linagora/Labess-7b-chat"),
    )
