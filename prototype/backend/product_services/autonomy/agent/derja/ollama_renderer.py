"""Derja via a local Ollama model (e.g. a TunCHAT GGUF). Nothing leaves the machine."""
from __future__ import annotations

import httpx

from . import DerjaUnavailable
from .groq_renderer import PROMPT


class OllamaDerjaRenderer:
    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout_s: float = 30.0, transport: httpx.BaseTransport | None = None):
        self._client = httpx.Client(base_url=base_url, timeout=timeout_s, transport=transport)
        self._model = model

    def render(self, text: str, *, glossary: dict[str, str]) -> str:
        terms = "; ".join(f"{k} -> {v}" for k, v in glossary.items())
        try:
            r = self._client.post("/api/chat", json={
                "model": self._model, "stream": False, "options": {"temperature": 0.2},
                "messages": [{"role": "system", "content": PROMPT.format(glossary=terms)},
                             {"role": "user", "content": text}],
            })
            r.raise_for_status()
            out = (r.json().get("message") or {}).get("content", "").strip()
        except (httpx.HTTPError, ValueError) as exc:
            raise DerjaUnavailable(type(exc).__name__) from None
        if not out:
            raise DerjaUnavailable("empty")
        return out
