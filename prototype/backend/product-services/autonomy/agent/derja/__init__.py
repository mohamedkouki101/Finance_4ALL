"""Tunisian Derja rendering for the mentor (EXPERIMENTAL, Arabic script).

The agent reasons and grounds its answer in Arabic; a pluggable renderer then rewrites that answer in
Derja. The rewrite must keep exactly the same set of numbers and stay grounded in the tool results,
otherwise the learner gets the Arabic answer with a short note. Backends (AUTONOMY_DERJA_RENDERER):

- ``groq`` (default): rewrite-only prompt on Groq, same key pool as the mentor.
- ``ollama``: local model, e.g. a TunCHAT GGUF the user pulls (check the model card licence first).
- ``hf``: planned, only if chosen after the Derja eval (would add huggingface_hub).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal, Protocol

from ..guards import grounding_ok, numbers_in

GLOSSARY_FILE = Path(__file__).resolve().parent / "glossary.json"


class DerjaUnavailable(RuntimeError):
    """The renderer could not produce a Derja text (backend down, not configured, empty output)."""


class DerjaRenderer(Protocol):
    name: str

    def render(self, text: str, *, glossary: dict[str, str]) -> str: ...


@lru_cache
def load_glossary() -> dict[str, str]:
    data = json.loads(GLOSSARY_FILE.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def get_derja_renderer() -> DerjaRenderer | None:
    from ...config import get_settings

    settings = get_settings()
    if settings.derja_renderer == "groq":
        from ..service import get_chat_model
        from .groq_renderer import GroqDerjaRenderer

        model = get_chat_model()
        return GroqDerjaRenderer(model) if model is not None else None
    if settings.derja_renderer == "ollama" and settings.derja_ollama_model:
        from .ollama_renderer import OllamaDerjaRenderer

        return OllamaDerjaRenderer(settings.ollama_base_url, settings.derja_ollama_model)
    return None  # "hf" is planned; unknown values disable Derja rendering


def render_derja(answer: str, tool_results: list, user_message: str = "", *,
                 allowed: bool = True) -> tuple[str, Literal["derja", "fallback_ar"]]:
    """``allowed=False`` (no external-LLM consent) never builds or calls a renderer."""
    renderer = get_derja_renderer() if allowed else None
    if renderer is not None:
        try:
            out = renderer.render(answer, glossary=load_glossary()).strip()
        except Exception:  # DerjaUnavailable, provider errors: never surface them
            out = ""
        if out and numbers_in(out) == numbers_in(answer) and grounding_ok(out, tool_results, user_message):
            return out, "derja"
    from ..templates import DERJA_FALLBACK_NOTE

    return f"{DERJA_FALLBACK_NOTE}\n{answer}", "fallback_ar"
