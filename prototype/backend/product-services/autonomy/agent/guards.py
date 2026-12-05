"""Deterministic guards around the LLM. They run outside the model and cannot be talked out of.

pre_guard: money actions are refused; questions about the user's own spending/balance are flagged
"own_money" so the graph can require the wallet-data consent first. grounding_ok: every number in a reply must come from a tool
result or the user's own message (a few tiny counts are tolerated).
"""
from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Literal

Verdict = Literal["ok", "refuse_money_action", "own_money"]

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# Imperative money-moving verbs followed by an amount/currency word. "حول" alone also means
# "about", and "paie" is also "pay (salary)", so a verb only counts with an amount next to it.
_MONEY_VERB = (r"(?:envoie[sz]?|envoyez|vire[sz]?|virez|fais\s+un\s+virement|faites\s+un\s+virement|"
               r"transf[eè]re[sz]?|transf[eé]rez|retire[sz]?|retirez|"
               r"ab3ath|ab3th|eb3ath|eb3th|7awel|7awwel|7awwil|"
               r"ابعث|إبعث|ابعثلي|حول|حوّل|ارسل|أرسل|إرسل|ادفع|إدفع|اسحب|إسحب)")
_AMOUNT = r"(?:\d|\bdt\b|dinar|دينار|دنانير|فلوس|argent|flous|floos)"
MONEY_ACTION = re.compile(rf"(?<![\w]){_MONEY_VERB}(?![\w]).{{0,40}}?{_AMOUNT}", re.IGNORECASE | re.DOTALL)

OWN_SPENDING = re.compile(
    r"(combien\s+(?:j'?\s*ai|ai[- ]je)\s+d[ée]pens|mes\s+d[ée]penses|mon\s+solde|ma\s+balance|"
    r"combien\s+(?:il\s+)?me\s+reste|mes\s+transactions|mon\s+compte|"
    r"صرفت|مصاريفي|رصيدي|حسابي|كم\s+بقي|قداش\s+بقالي|معاملاتي|"
    r"\bsraft\b|\bmasrouf|\bflousi\b|9adech\s+b9ali)",
    re.IGNORECASE,
)

TINY_COUNTS = {Decimal(n) for n in range(0, 4)}
_NUMBER = re.compile(r"(?<![A-Za-z0-9_.,])(\d+(?:[.,]\d+)?)(?![0-9])")


def pre_guard(message: str) -> Verdict:
    text = message.translate(_DIGITS)
    if MONEY_ACTION.search(text):
        return "refuse_money_action"
    if OWN_SPENDING.search(text):
        return "own_money"
    return "ok"


# "1 800 000" or "260 000" (space, no-break space or narrow no-break space between groups of 3) is ONE number.
_GROUPED = re.compile(r"(?<![\d.,])\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?![\d])")


def numbers_in(text: str) -> set[Decimal]:
    found: set[Decimal] = set()
    text = _GROUPED.sub(lambda m: re.sub(r"[ \u00a0\u202f]", "", m.group(0)), text.translate(_DIGITS))
    for raw in _NUMBER.findall(text):
        try:
            found.add(Decimal(raw.replace(",", ".")))
        except InvalidOperation:
            continue
    return found


def unsupported_numbers(text: str, tool_results: list, user_message: str = "") -> set[Decimal]:
    allowed = numbers_in(json.dumps(tool_results, ensure_ascii=False, default=str)) | numbers_in(user_message)
    return {n for n in numbers_in(text) if n not in allowed and n not in TINY_COUNTS}


def grounding_ok(text: str, tool_results: list, user_message: str = "") -> bool:
    return bool(text.strip()) and not unsupported_numbers(text, tool_results, user_message)


_JSON_CALL = re.compile(r'\{\s*"(?:name|tool|function)"\s*:', re.IGNORECASE)


def leaks_tool_syntax(text: str, tool_names) -> bool:
    """The model wrote a tool call (or a tool name) as text instead of calling it."""
    lowered = text.lower()
    return any(name.lower() in lowered for name in tool_names) or bool(_JSON_CALL.search(text))


def _keys(obj, out: set[str]) -> set[str]:
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(str(k))
            _keys(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _keys(v, out)
    return out


_SNAKE = re.compile(r"(?<![\w])[a-z][a-z0-9]*(?:_[a-z0-9]+)+(?![\w])")


def leaks_field_names(text: str, tool_results: list) -> list[str]:
    """Data field names written to the learner (e.g. max_safe_monthly_spend): any field of this turn's tool
    results, or any snake_case identifier (plain French or Arabic never contains one)."""
    fields = {k for k in _keys(tool_results, set()) if "_" in k}
    found = {f for f in fields if re.search(rf"(?<![\w]){re.escape(f)}(?![\w])", text)}
    return sorted(found | set(_SNAKE.findall(text)))
