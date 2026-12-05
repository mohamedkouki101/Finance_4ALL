"""LangGraph state for one mentor conversation (messages persist per thread; the rest resets per turn)."""
from __future__ import annotations

from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

Outcome = Literal["answer", "refused", "consent_needed", "fallback"]


class MentorState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    user_message: str
    tool_results: list[dict]
    tools_called: list[str]
    tool_rounds: int
    guard_failures: int
    outcome: Outcome | None
    fallback_reason: str | None  # llm_busy | llm_error | grounding | tool_budget (set by the graph)
    answer: str
    fallback_text: str
    refusal_text: str
    consent_text: str
    money_allowed: bool
