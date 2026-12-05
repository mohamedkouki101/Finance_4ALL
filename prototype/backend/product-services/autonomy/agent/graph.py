"""The mentor graph.

pre_guard ──ok──▶ agent ⇄ tools ──(round limit)──▶ final_answer (no tools) ─┐
    │                  └──────────────────────────────────────────────────┴─▶ grounding ──ok──▶ finalize
    │ refuse/consent     error / still calling tools ─▶ fallback ◀── fail #2 ┘   fail #1 → correction → agent
    └──────────────▶ finalize ◀── fallback
"""
from __future__ import annotations

import json

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph

from .guards import leaks_field_names, leaks_tool_syntax, pre_guard, unsupported_numbers
from .keys import AllKeysUnavailable
from .prompts import correction
from .state import MentorState

MAX_GROUNDING_FAILURES = 2


def _reason(exc: Exception) -> str:
    """Why the model could not be used: every key resting after rate limits, or any other provider error."""
    return "llm_busy" if isinstance(exc, AllKeysUnavailable) else "llm_error"


def _text(message) -> str:
    return message.text if isinstance(message, AIMessage) else str(message.content)


def build_graph(llm: BaseChatModel | None, tools: list[BaseTool], *, system_prompt: str, max_rounds: int,
                checkpointer=None):
    by_name = {t.name: t for t in tools}
    bound = llm.bind_tools(tools) if llm is not None else None

    def guard_node(state: MentorState) -> dict:
        verdict = pre_guard(state["user_message"])
        if verdict == "refuse_money_action":
            return {"outcome": "refused", "answer": state["refusal_text"]}
        if verdict == "own_money" and not state.get("money_allowed"):
            return {"outcome": "consent_needed", "answer": state["consent_text"]}
        return {}

    def after_guard(state: MentorState) -> str:
        if state.get("outcome"):
            return "finalize"
        return "agent" if bound is not None else "fallback"  # the service names the reason (no consent / no key)

    def agent_node(state: MentorState) -> dict:
        try:
            reply = bound.invoke([SystemMessage(system_prompt), *state["messages"]])
        except Exception as exc:  # timeout, 429, network, provider error: never surface it, fall back
            return {"outcome": "fallback", "fallback_reason": _reason(exc)}
        return {"messages": [reply]}

    def after_agent(state: MentorState) -> str:
        if state.get("outcome") == "fallback":
            return "fallback"
        last = state["messages"][-1]
        return "tools" if isinstance(last, AIMessage) and last.tool_calls else "grounding"

    def tools_node(state: MentorState) -> dict:
        results, called, out = list(state["tool_results"]), list(state["tools_called"]), []
        for tc in state["messages"][-1].tool_calls:
            tool = by_name.get(tc["name"])
            try:
                content = tool.invoke(tc["args"]) if tool else {"error": "unknown_tool"}
            except Exception:
                content = {"error": "invalid_arguments"}
            if isinstance(content, str):
                content = {"error": content}
            results.append({"tool": tc["name"], "output": content})
            called.append(tc["name"])
            out.append(ToolMessage(content=json.dumps(content, ensure_ascii=False, default=str),
                                   tool_call_id=tc["id"], name=tc["name"]))
        return {"messages": out, "tool_results": results, "tools_called": called,
                "tool_rounds": state["tool_rounds"] + 1}

    def after_tools(state: MentorState) -> str:
        return "final_answer" if state["tool_rounds"] >= max_rounds else "agent"

    def final_answer_node(state: MentorState) -> dict:
        """Tool budget spent: one last request to answer with what the tools already returned."""
        nudge = HumanMessage("Tool budget reached. Answer the learner now using only the tool results above. "
                             "Do not call any tool.")
        try:
            reply = bound.invoke([SystemMessage(system_prompt), *state["messages"], nudge])
        except Exception as exc:
            return {"outcome": "fallback", "fallback_reason": _reason(exc)}
        if isinstance(reply, AIMessage) and reply.tool_calls:
            return {"messages": [nudge, reply], "outcome": "fallback", "fallback_reason": "tool_budget"}
        return {"messages": [nudge, reply]}

    def after_final(state: MentorState) -> str:
        return "fallback" if state.get("outcome") == "fallback" else "grounding"

    def grounding_node(state: MentorState) -> dict:
        text = _text(state["messages"][-1])
        bad = unsupported_numbers(text, state["tool_results"], state["user_message"])
        leaked = leaks_tool_syntax(text, by_name)
        fields = leaks_field_names(text, state["tool_results"])
        if text.strip() and not bad and not leaked and not fields:
            return {"outcome": "answer", "answer": text}
        failures = state["guard_failures"] + 1
        if failures >= MAX_GROUNDING_FAILURES:
            return {"guard_failures": failures, "outcome": "fallback", "fallback_reason": "grounding"}
        if bad:
            note = correction(sorted(str(n) for n in bad))
        elif fields:
            note = ("Do not write data field names (" + ", ".join(fields) + ") to the learner. Say what they "
                    "mean in plain words.")
        elif leaked:
            note = ("Do not write tool calls, tool names or JSON in your answer. Call the tool for real, "
                    "or answer the learner in plain words.")
        else:
            note = "Your answer was empty. Answer the learner."
        return {"guard_failures": failures, "messages": [HumanMessage(note)]}

    def after_grounding(state: MentorState) -> str:
        return {"answer": "finalize", "fallback": "fallback"}.get(state.get("outcome"), "agent")

    def fallback_node(state: MentorState) -> dict:
        messages = []
        last = state["messages"][-1] if state["messages"] else None
        if isinstance(last, AIMessage) and last.tool_calls:  # keep tool-call pairs valid for the next turn
            messages += [ToolMessage(content='{"error": "skipped"}', tool_call_id=tc["id"], name=tc["name"])
                         for tc in last.tool_calls]
        return {"messages": messages, "outcome": "fallback", "answer": state["fallback_text"]}

    def finalize_node(state: MentorState) -> dict:
        last = state["messages"][-1] if state["messages"] else None
        if state["outcome"] == "answer" and isinstance(last, AIMessage):
            return {}
        return {"messages": [AIMessage(content=state["answer"])]}

    g = StateGraph(MentorState)
    g.add_node("pre_guard", guard_node)
    g.add_node("agent", agent_node)
    g.add_node("tools", tools_node)
    g.add_node("final_answer", final_answer_node)
    g.add_node("grounding", grounding_node)
    g.add_node("fallback", fallback_node)
    g.add_node("finalize", finalize_node)
    g.add_edge(START, "pre_guard")
    g.add_conditional_edges("pre_guard", after_guard, ["agent", "fallback", "finalize"])
    g.add_conditional_edges("agent", after_agent, ["tools", "grounding", "fallback"])
    g.add_conditional_edges("tools", after_tools, ["agent", "final_answer"])
    g.add_conditional_edges("final_answer", after_final, ["grounding", "fallback"])
    g.add_conditional_edges("grounding", after_grounding, ["finalize", "fallback", "agent"])
    g.add_edge("fallback", "finalize")
    g.add_edge("finalize", END)
    return g.compile(checkpointer=checkpointer)
