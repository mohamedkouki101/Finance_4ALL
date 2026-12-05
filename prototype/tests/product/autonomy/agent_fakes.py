"""Scripted chat model for agent tests: no network, deterministic tool calls."""
from __future__ import annotations

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class ScriptedChatModel(BaseChatModel):
    """Returns the next scripted item per call. An Exception item is raised. Last item repeats."""

    script: list[Any]
    calls: int = 0
    bound_tools: list[str] = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        self.bound_tools = [t.name for t in tools]
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        item = self.script[min(self.calls, len(self.script) - 1)]
        self.calls += 1
        if isinstance(item, Exception):
            raise item
        if isinstance(item, str):
            item = AIMessage(content=item)
        # A real model returns a fresh message (new id, new tool-call ids) every call.
        n = self.calls
        item = item.model_copy(update={
            "id": f"scripted-{n}",
            "tool_calls": [{**tc, "id": f"{tc['id']}-{n}"} for tc in item.tool_calls],
        })
        return ChatResult(generations=[ChatGeneration(message=item)])


def say(text: str) -> AIMessage:
    return AIMessage(content=text)


def call(name: str, args: dict | None = None, call_id: str = "c1") -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args or {}, "id": call_id, "type": "tool_call"}])
