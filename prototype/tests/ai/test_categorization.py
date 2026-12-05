"""1.1 v1 — rule-based categorization: explainable, versioned, 'uncategorized' allowed."""
import importlib.util
from pathlib import Path

import pytest

from ai_engine.transaction_categorization.rules import RULES_VERSION, categorize

_SEED = Path(__file__).resolve().parents[2] / "data" / "synthetic" / "generate_seed.py"
_spec = importlib.util.spec_from_file_location("generate_seed", _SEED)
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)
SEED_ROWS = [t for t in gen.generate()["transactions"] if t["type"] != "reversal"]


@pytest.mark.parametrize("row", SEED_ROWS, ids=lambda r: r["id"])
def test_matches_the_ground_truth_label_of_every_seed_transaction(row):
    assert categorize(row["description"], row["direction"]).category == row["category"]


def test_unknown_text_is_uncategorized_with_zero_confidence():
    result = categorize("xyz 123", "debit")
    assert result.category == "uncategorized" and result.confidence == 0.0 and result.rule_id is None


def test_accents_and_case_do_not_matter():
    assert categorize("EPICERIE DU QUARTIER", "debit").category == "food"


def test_result_carries_rule_and_version_for_provenance():
    result = categorize("Louage vers la ferme", "debit")
    assert result.rule_id == "transport" and result.rules_version == RULES_VERSION


def test_income_rules_only_apply_to_credits():
    assert categorize("Paiement client", "debit").category == "uncategorized"
    assert categorize("Paiement client", "credit").category == "business_income"
