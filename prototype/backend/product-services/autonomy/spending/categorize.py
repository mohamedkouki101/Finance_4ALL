"""Rule-based, explainable categorization (cat-v1). Users can correct any result.

Priority: a correction for this transaction > a correction for this counterparty > rules. Refunds and
reversals take the category of the transaction they refer to. Anything unmatched is ``uncategorized``.
"""
from __future__ import annotations

from ..wallet import Txn

RULE_VERSION = "cat-v1"
CATEGORIES = ("food", "transport", "phone_internet", "housing_utilities", "health", "education", "family_support",
              "work_inputs", "savings", "cash_withdrawal", "fees", "income", "transfers_in", "transfers_out", "other",
              "uncategorized")

MERCHANT_RULES = {
    "grocery": "food", "transport": "transport", "phone_topup": "phone_internet", "utility": "housing_utilities",
    "pharmacy": "health", "school_supplies": "education", "agri_inputs": "work_inputs", "hardware": "work_inputs",
    "wallet_fee": "fees", "cash_agent": "cash_withdrawal",
}
KIND_RULES = {
    "income": "income", "cash_in": "income", "transfer_in": "transfers_in", "transfer_out": "transfers_out",
    "cash_out": "cash_withdrawal", "fee": "fees",
}


def _result(txn: Txn, category: str, source: str, rule_id: str | None, confidence: float) -> dict:
    return {"txn_id": txn.id, "category": category, "source": source, "rule_id": rule_id, "confidence": confidence,
            "rule_version": RULE_VERSION}


def categorize(txn: Txn, overrides: dict, by_id: dict[str, Txn] | None = None) -> dict:
    """``overrides``: {"txn": {txn_id: category}, "counterparty": {name: category}}."""
    if (cat := overrides.get("txn", {}).get(txn.id)) is not None:
        return _result(txn, cat, "user", None, 1.0)
    if (cat := overrides.get("counterparty", {}).get(txn.counterparty)) is not None:
        return _result(txn, cat, "user", None, 1.0)
    if txn.kind in ("refund", "reversal"):
        original = (by_id or {}).get(txn.refers_to or "")
        if original is not None:
            base = categorize(original, overrides, None)
            return _result(txn, base["category"], base["source"], f"refers:{original.id}", base["confidence"])
    if txn.merchant_type in MERCHANT_RULES:
        return _result(txn, MERCHANT_RULES[txn.merchant_type], "rule", f"mt:{txn.merchant_type}", 0.9)
    if txn.kind in KIND_RULES:
        return _result(txn, KIND_RULES[txn.kind], "rule", f"kind:{txn.kind}", 0.8)
    return _result(txn, "uncategorized", "rule", None, 0.0)
