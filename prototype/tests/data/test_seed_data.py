"""0.3 — synthetic seed data (CLAUDE.md §8): reproducible, labelled, covers every edge case."""
import importlib.util
import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

import pytest

SYNTHETIC = Path(__file__).resolve().parents[2] / "data" / "synthetic"
_spec = importlib.util.spec_from_file_location("generate_seed", SYNTHETIC / "generate_seed.py")
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)


@pytest.fixture(scope="module")
def data():
    return gen.generate()


def test_generation_is_reproducible(data):
    assert gen.generate() == data


def test_every_row_is_labelled_synthetic_in_tnd(data):
    for t in data["transactions"]:
        assert t["simulated"] is True and t["currency"] == "TND"
        assert Decimal(t["amount"]) > 0 and len(t["amount"].split(".")[1]) == 3
    assert all(p["simulated"] is True for p in data["personas"])


def test_ids_are_unique(data):
    ids = [t["id"] for t in data["transactions"]]
    assert len(ids) == len(set(ids))


def test_completed_balance_never_goes_negative(data):
    """Needed to load the history into Fineract without overdrafts."""
    balance = defaultdict(Decimal)
    for t in gen.chronological(data["transactions"]):
        if t["status"] != "completed":
            continue
        sign = 1 if t["direction"] == "credit" else -1
        balance[t["persona"]] += sign * Decimal(t["amount"])
        assert balance[t["persona"]] >= 0, t["id"]


@pytest.mark.parametrize("kind", ["deposit", "withdrawal", "transfer_in", "transfer_out",
                                  "merchant_payment", "bill_payment", "refund", "reversal"])
def test_every_transaction_type_is_present(data, kind):
    assert any(t["type"] == kind for t in data["transactions"])


@pytest.mark.parametrize("status", ["completed", "pending", "failed"])
def test_every_status_is_present(data, status):
    assert any(t["status"] == status for t in data["transactions"])


@pytest.mark.parametrize("tag", ["seasonal", "duplicate_looking", "recurring", "spike", "irregular"])
def test_every_edge_case_tag_is_present(data, tag):
    assert any(tag in t["tags"] for t in data["transactions"])


def test_short_and_empty_histories_exist(data):
    by_persona = defaultdict(list)
    for t in data["transactions"]:
        by_persona[t["persona"]].append(t)
    ids = {p["id"] for p in data["personas"]}
    assert any(not by_persona[i] for i in ids), "an empty history"
    assert any(by_persona[i] and max(t["days_ago"] for t in by_persona[i]) < 30 for i in ids), "a short history"


def test_reversal_points_to_a_real_payment_with_the_same_amount(data):
    rows = {t["id"]: t for t in data["transactions"]}
    reversals = [t for t in data["transactions"] if t["type"] == "reversal"]
    assert reversals
    for r in reversals:
        original = rows[r["reverses"]]
        assert original["persona"] == r["persona"] and original["amount"] == r["amount"]
        assert original["direction"] != r["direction"]


def test_uncategorized_rows_exist_for_the_categorizer(data):
    assert any(t["category"] == "uncategorized" for t in data["transactions"])


def test_phone_numbers_are_obviously_fake(data):
    assert all(p["phone"].startswith("+216 00") for p in data["personas"])


def test_fit_view_keeps_only_settled_payments(data):
    rows = {t["id"]: t for t in data["transactions"]}
    reversed_ids = {t["reverses"] for t in data["transactions"] if t["type"] == "reversal"}
    for persona in data["personas"]:
        for item in gen.fit_view(data["transactions"], persona["id"]):
            source = rows[item["id"]]
            assert source["status"] == "completed"
            assert source["type"] != "reversal" and item["id"] not in reversed_ids
            assert set(item) == {"id", "category", "amount", "days_ago"}


def test_committed_files_match_the_generator(data):
    """Run `python data/synthetic/generate_seed.py` after changing the generator."""
    seed = json.loads((SYNTHETIC / "seed" / "transactions.json").read_text(encoding="utf-8"))
    assert seed == data["transactions"]
    for persona in data["personas"]:
        fit = json.loads((SYNTHETIC / "personas" / f"{persona['id']}.json").read_text(encoding="utf-8"))
        assert fit["transactions"] == gen.fit_view(data["transactions"], persona["id"])
