"""Fit feature workflow: consent check → activity → rules → provenance → plain-language answer.

Framework-free (no FastAPI here) so it is easy to test and to reuse from USSD or the Copilot.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Callable

from product_services.consents.store import INSURANCE_PERSONALIZATION, ConsentStore

from .activity import ActivitySource
from .catalog import get_product
from .rules import suggest
from .store import FeedbackStore, SuggestionRecord, SuggestionStore

HIDE_DAYS = 90


class ConsentRequired(Exception):
    pass


class UnknownProduct(Exception):
    pass


class FitService:
    def __init__(
        self,
        consents: ConsentStore,
        activity: ActivitySource,
        today: Callable[[], date] = date.today,
        suggestions: SuggestionStore | None = None,
        feedback: FeedbackStore | None = None,
    ):
        self.consents = consents
        self.activity = activity
        self.today = today
        self.suggestions = suggestions or SuggestionStore()
        self.feedback = feedback or FeedbackStore()

    def suggestions_for(self, user_id: str, lang: str) -> dict:
        if not self.consents.is_granted(user_id, INSURANCE_PERSONALIZATION):
            return {"consent_required": True, "simulated": True}
        today = self.today()
        txns = self.activity.categorized_txns(user_id, today)  # may raise ActivityUnavailable → 503
        result = suggest(txns, today, hidden=self._hidden(user_id, today))
        now = datetime.now(timezone.utc)
        items = []
        for s in result.suggestions:
            self.suggestions.add(SuggestionRecord(
                user_id, s.product_type, s.rule_id, s.rule_version, s.count, s.period_days, s.source_txn_ids, now,
            ))
            items.append({
                "product_type": s.product_type,
                "title": get_product(s.product_type).in_lang(lang)["title"],
                "reason": s.message[lang],
                "rule_id": s.rule_id,
                "rule_version": s.rule_version,
                "count": s.count,
                "period_days": s.period_days,
            })
        return {
            "consent_required": False,
            "insufficient_data": result.insufficient_data,
            "ignored_uncategorized": result.ignored_uncategorized,
            "rule_version": result.rule_version,
            "suggestions": items,
            "simulated": True,
        }

    def give_feedback(self, user_id: str, product_type: str, value: str) -> dict:
        if not self.consents.is_granted(user_id, INSURANCE_PERSONALIZATION):
            raise ConsentRequired()
        if get_product(product_type) is None:
            raise UnknownProduct(product_type)
        if value == "reset":
            self.feedback.reset(user_id, product_type)
        else:
            self.feedback.set(user_id, product_type, value, self.today())
        return {"product_type": product_type, "value": value}

    def forget(self, user_id: str) -> None:
        """Called when personalization consent is withdrawn."""
        self.suggestions.delete_user(user_id)
        self.feedback.delete_user(user_id)

    def _hidden(self, user_id: str, today: date) -> frozenset[str]:
        return frozenset(
            product for product, f in self.feedback.for_user(user_id).items()
            if f.value == "not_for_me" and (today - f.given_on).days < HIDE_DAYS
        )
