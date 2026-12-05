"""A2 — synthetic personas produce the results promised in the spec (§4c)."""
from datetime import date

import pytest

from product_services.insurance.activity import ActivityUnavailable, PersonaActivitySource
from product_services.insurance.rules import suggest

TODAY = date(2026, 12, 5)
source = PersonaActivitySource()


def suggested(user):
    return [s.product_type for s in suggest(source.categorized_txns(user, TODAY), TODAY).suggestions]


def test_baya_gets_accident_and_travel_first():
    assert suggested("baya")[0] == "accident_travel"


def test_baya_pharmacy_payments_exist_but_never_lead_to_health():
    txns = source.categorized_txns("baya", TODAY)
    assert any(t.category == "pharmacy" for t in txns)
    assert "health" not in suggested("baya")


def test_baya_has_uncategorized_transactions_that_are_counted():
    result = suggest(source.categorized_txns("baya", TODAY), TODAY)
    assert result.ignored_uncategorized > 0


def test_producer_gets_agricultural_and_small_business():
    assert set(suggested("producer")) >= {"agricultural", "small_business"}


def test_shopkeeper_gets_small_business_and_device():
    assert set(suggested("shopkeeper")) == {"small_business", "device"}


def test_parent_gets_education_only():
    assert suggested("parent") == ["education"]


def test_new_user_has_insufficient_data():
    assert suggest(source.categorized_txns("newuser", TODAY), TODAY).insufficient_data is True


def test_unknown_user_has_no_activity_rather_than_an_error():
    assert source.categorized_txns("nobody", TODAY) == []


def test_personas_are_stable_whatever_the_date():
    later = date(2027, 6, 1)
    assert [s.product_type for s in suggest(source.categorized_txns("baya", later), later).suggestions] == suggested("baya")


def test_every_persona_transaction_has_an_id():
    for user in ("baya", "producer", "shopkeeper", "parent", "newuser"):
        assert all(t.txn_id for t in source.categorized_txns(user, TODAY))


def test_broken_persona_file_means_activity_unavailable(tmp_path):
    (tmp_path / "baya.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(ActivityUnavailable):
        PersonaActivitySource(tmp_path).categorized_txns("baya", TODAY)
