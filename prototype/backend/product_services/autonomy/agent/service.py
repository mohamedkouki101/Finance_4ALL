"""Mentor entry point: consent + model selection, graph run, audit row (no message text ever stored).

Groq receives only learning data: the learner's message, lesson text and training-simulation numbers,
and only with consent scope ``aut.ai_mentor.external_llm``. Without consent or without a key the same
graph runs in template mode.
"""
from __future__ import annotations

import hashlib
import uuid

from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy.orm import Session

from ..config import get_settings
from ..consent import get_or_create_profile, has_consent
from ..content import get_lesson, get_scenario
from ..errors import not_found
from ..models import MentorInteraction
from ..schemas import MentorChatIn
from .. import results
from ..progression import current_stages
from ..simulation import service as sim_svc
from . import derja, templates
from .graph import build_graph
from .guards import pre_guard
from .keys import KeyPool, RotatingChatModel
from .prompts import system_prompt
from .tools import build_tools

LLM_SCOPE = "aut.ai_mentor.external_llm"
MONEY_SCOPE = "aut.personalize.spending_summary"
PROVIDER = "groq"

# In-process conversation memory keyed by user + conversation. Resets on restart (documented limit).
_MEMORY = MemorySaver()


_POOL: tuple[tuple[str, ...], KeyPool] | None = None


def _pool(keys: tuple[str, ...]) -> KeyPool:
    """One pool per process (cool-downs must survive across requests); rebuilt if the key set changes."""
    global _POOL
    if _POOL is None or _POOL[0] != keys:
        _POOL = (keys, KeyPool(keys))
    return _POOL[1]


def _groq(key: str):
    from langchain_groq import ChatGroq

    settings = get_settings()
    extra = {"reasoning_effort": "low"} if "gpt-oss" in settings.llm_model else {}
    # max_retries=0: on 429 we move to the next key instead of retrying the same one.
    return ChatGroq(model=settings.llm_model, api_key=key, temperature=0.2, max_tokens=1024,
                    timeout=settings.llm_timeout_s, max_retries=0, **extra)


def get_chat_model():
    """Key-rotating ChatGroq when GROQ_API_KEY(S) are set, else None. Tests replace this function."""
    keys = get_settings().groq_api_keys
    if not keys:
        return None
    return RotatingChatModel(_pool(keys), _groq)


def mentor_status(session: Session, user_id: str) -> dict:
    settings = get_settings()
    keys = settings.groq_api_keys
    configured = bool(keys)
    counts = _pool(keys).counts() if keys else {"available": 0, "resting": 0, "disabled": 0}
    return {"llm_configured": configured, "model": settings.llm_model if configured else None,
            "keys_configured": len(keys), "keys_available": counts["available"], "keys_resting": counts["resting"],
            "keys_disabled": counts["disabled"],
            "next_key_in_s": _pool(keys).seconds_until_next() if keys else None,
            "consent": has_consent(session, user_id, LLM_SCOPE), "derja_renderer": settings.derja_renderer,
            "provider": PROVIDER}


def _fallback(session: Session, user_id: str, req: MentorChatIn, lang: str, consent: bool) -> tuple[str, list]:
    labels: list[str] = []
    if pre_guard(req.message) == "own_money" and has_consent(session, user_id, MONEY_SCOPE):
        from ..spending import service as money

        labels.append("simulated")
        prefix = "" if consent else templates.NO_CONSENT[lang]
        return prefix + templates.money_summary_text(lang, money.spending_summary(session, user_id, "month", 0)), labels
    if req.attempt_id:
        feedback = results.attempt_feedback(session, user_id, req.attempt_id, lang)
        prefix = "" if consent else templates.NO_CONSENT[lang]
        return prefix + templates.mistakes_text(lang, feedback), labels
    if req.simulation_id:
        sim, attempt = sim_svc.get_simulation(session, user_id, req.simulation_id)
        scenario = get_scenario(sim.scenario_id)
        labels.append("personal" if scenario.personal else "fictional")
        if attempt.status == "submitted" and sim.outputs:
            return templates.fallback_text(lang, consent=consent, engine=scenario.engine, outputs=sim.outputs), labels
        return templates.fallback_text(lang, consent=consent, open_simulation=True), labels
    if req.lesson_id:
        return templates.fallback_text(lang, consent=consent,
                                       lesson_summary=get_lesson(req.lesson_id).summary.get(lang)), labels
    return templates.fallback_text(lang, consent=consent), labels


def run_mentor(session: Session, user_id: str, req: MentorChatIn) -> dict:
    settings = get_settings()
    language = get_or_create_profile(session, user_id).language
    lang = "fr" if language == "fr" else "ar"  # tn reasons in Arabic; Derja rendering comes after
    if req.simulation_id:
        sim_svc.mark_assisted(session, user_id, req.simulation_id)  # 404 not owner, 403 open challenge
    if req.season_run_id:
        from .. import seasons

        seasons.mark_month_assisted(session, user_id, req.season_run_id, req.season_month)  # 404, 403 independent
    if req.lesson_id:
        try:
            get_lesson(req.lesson_id)
        except KeyError:
            raise not_found("lesson") from None

    consent = has_consent(session, user_id, LLM_SCOPE)
    llm = get_chat_model() if consent else None
    fallback_text, labels = _fallback(session, user_id, req, lang, consent)
    ctx: dict = {"language": lang, "suggested_actions": []}
    graph = build_graph(llm, build_tools(session, user_id, ctx),
                        system_prompt=system_prompt(lang, req.mode, req.simulation_id, req.lesson_id,
                                                  attempt_id=req.attempt_id,
                                                  levels=current_stages(session, user_id),
                                                  season_run_id=req.season_run_id),
                        max_rounds=settings.llm_max_tool_rounds, checkpointer=_MEMORY)
    conversation_id = req.conversation_id or uuid.uuid4().hex
    from langchain_core.messages import HumanMessage

    final = graph.invoke(
        {"messages": [HumanMessage(req.message)], "user_message": req.message, "tool_results": [],
         "tools_called": [], "tool_rounds": 0, "guard_failures": 0, "outcome": None, "fallback_reason": None,
         "answer": "",
         "fallback_text": fallback_text, "refusal_text": templates.REFUSAL[lang],
         "consent_text": templates.NEED_SPENDING_CONSENT[lang],
         "money_allowed": has_consent(session, user_id, MONEY_SCOPE)},
        config={"configurable": {"thread_id": thread_key(user_id, conversation_id)}, "recursion_limit": 40},
    )
    outcome = final["outcome"]
    text, language_rendered, derja_status = final["answer"], lang, None
    reason = retry_after = None
    if outcome == "fallback":
        reason = "no_consent" if not consent else ("no_llm" if llm is None else final.get("fallback_reason"))
        if reason in ("llm_busy", "llm_error") and text == templates.OFFLINE[lang]:
            text = templates.KEEP_GOING[lang]  # the note below already says the AI is not answering
        if reason == "llm_busy":
            text = templates.LLM_BUSY[lang] + text
            retry_after = _pool(settings.groq_api_keys).seconds_until_next() if settings.groq_api_keys else None
        elif reason == "llm_error":
            text = templates.LLM_ERROR[lang] + text
    if language == "tn":  # experimental Derja: fixed texts for guards, renderer + number check otherwise
        if outcome in ("refused", "consent_needed"):
            text = (templates.REFUSAL if outcome == "refused" else templates.NEED_SPENDING_CONSENT)["tn"]
            language_rendered, derja_status = "tn", "template"
        else:
            # The renderer may call an external LLM: same consent as the mentor, or no rendering at all.
            text, derja_status = derja.render_derja(text, final.get("tool_results", []), req.message,
                                                    allowed=consent)
            language_rendered = "tn" if derja_status == "derja" else "ar"
    for result in final.get("tool_results", []):
        output = result.get("output")
        if isinstance(output, dict) and output.get("data_label") and output["data_label"] not in labels:
            labels.append(output["data_label"])
    tools_called = final.get("tools_called", [])
    used_llm = outcome == "answer"
    session.add(MentorInteraction(user_id=user_id, mode=req.mode, outcome=outcome, used_llm=used_llm,
                                  tool_calls=tools_called, simulation_id=req.simulation_id))
    session.commit()
    return {
        "conversation_id": conversation_id, "text": text, "outcome": outcome, "used_llm": used_llm,
        "mode": req.mode, "tools_called": tools_called, "suggested_actions": ctx["suggested_actions"],
        "sources": sorted(set(tools_called)), "data_labels": labels, "language": language,
        "language_rendered": language_rendered, "experimental": language == "tn", "derja_status": derja_status,
        "fallback_reason": reason, "retry_after_s": retry_after,
    }


def _user_prefix(user_id: str) -> str:
    return hashlib.sha256(user_id.encode("utf-8")).hexdigest() + "/"


def thread_key(user_id: str, conversation_id: str) -> str:
    """Memory key: fixed-length hash of the user id, so no user id or conversation id can collide."""
    return _user_prefix(user_id) + conversation_id


def memory_threads() -> list[str]:
    """Thread ids held in conversation memory (see ``thread_key``)."""
    return sorted({key for key in getattr(_MEMORY, "storage", {})})


def forget_user(user_id: str) -> None:
    prefix = _user_prefix(user_id)
    for thread_id in memory_threads():
        if thread_id.startswith(prefix):
            _MEMORY.delete_thread(thread_id)
