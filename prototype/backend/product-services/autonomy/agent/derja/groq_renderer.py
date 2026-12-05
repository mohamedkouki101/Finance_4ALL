"""Derja via a rewrite-only prompt on Groq (same rotating key pool as the mentor)."""
from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

from . import DerjaUnavailable

PROMPT = """Rewrite the user's text in Tunisian Arabic (Derja), written in Arabic script.
Rules:
- Keep every number, amount and the currency (DT / د.ت) exactly as written, as digits. Do not add, remove or change any number.
- Add no new facts, advice or numbers. Same meaning, same length or shorter.
- Plain text, no markdown. Natural everyday Tunisian, respectful, not childish.
- Use these fixed terms (French or English -> Derja): {glossary}
Return only the rewritten text."""


class GroqDerjaRenderer:
    name = "groq"

    def __init__(self, model):
        self._model = model  # RotatingChatModel or any object with invoke(messages)

    def render(self, text: str, *, glossary: dict[str, str]) -> str:
        terms = "; ".join(f"{k} -> {v}" for k, v in glossary.items())
        reply = self._model.invoke([SystemMessage(PROMPT.format(glossary=terms)), HumanMessage(text)])
        out = (reply.text if hasattr(reply, "text") else str(reply.content)).strip()
        if not out:
            raise DerjaUnavailable("empty")
        return out
