"""Rule-based categorization v1 (roadmap 1.1, CLAUDE.md §4): deterministic keyword rules, no LLM.

Explainable (each result names its rule), versioned, and 'uncategorized' when nothing matches.
Order matters: the first matching rule wins, so specific rules come before generic ones.
"""
from __future__ import annotations

import hashlib
import unicodedata
from dataclasses import dataclass

# (rule_id, category, direction or None for both, keywords — accent-free, lower case)
RULES: tuple[tuple[str, str, str | None, tuple[str, ...]], ...] = (
    ("reversal", "reversal", "credit", ("annulation",)),
    ("refund", "refund", "credit", ("remboursement",)),
    ("cash_in", "cash_in", "credit", ("depot",)),
    ("income_seasonal", "income_seasonal", "credit", ("paie de recolte", "vente d'olives", "recolte")),
    ("income_daily", "income_daily", "credit", ("paie de la semaine", "journalier")),
    ("business_income", "business_income", "credit", ("vente au souk", "paiement client")),
    ("telecom", "telecom", "debit", ("recharge",)),
    ("utilities", "utilities", "debit", ("facture d'electricite", "facture d'eau", "electricite")),
    ("rent", "rent", "debit", ("loyer",)),
    ("school", "school", "debit", ("scolarite", "ecole", "fournitures scolaires")),
    ("agri_inputs", "agri_inputs", "debit", ("semences", "engrais", "magasin agricole")),
    ("livestock_care", "livestock_care", "debit", ("veterinaire", "aliment et", "fourrage")),
    ("pharmacy", "pharmacy", "debit", ("pharmacie",)),
    ("electronics", "electronics", "debit", ("telephone pour", "electronique")),
    ("stock_purchase", "stock_purchase", "debit", ("achat de stock", "grossiste")),
    ("transport", "transport", "debit", ("louage", "bus", "taxi", "transport")),
    ("family_transfer", "family_transfer", "debit", ("envoi a la famille",)),
    ("food", "food", "debit", ("courses", "epicerie", "superette", "supermarche")),
)
RULES_VERSION = "cat-rules-v1+" + hashlib.sha256(repr(RULES).encode()).hexdigest()[:8]


@dataclass(frozen=True)
class Categorization:
    category: str
    rule_id: str | None
    confidence: float
    rules_version: str = RULES_VERSION


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c)).replace("’", "'")


def categorize(text: str, direction: str) -> Categorization:
    normalized = _normalize(text or "")
    for rule_id, category, rule_direction, keywords in RULES:
        if rule_direction not in (None, direction):
            continue
        if any(k in normalized for k in keywords):
            return Categorization(category, rule_id, 0.9)
    return Categorization("uncategorized", None, 0.0)
