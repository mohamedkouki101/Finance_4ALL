"""F3 — suggestion rules for the Fit feature (specs/features/fit-insurance-discovery.md §5)."""
from datetime import date, timedelta
from decimal import Decimal

from product_services.insurance.rules import (
    DEFAULT_RULES,
    Rule,
    Txn,
    rules_version,
    suggest,
)

TODAY = date(2026, 12, 5)


def txns(category, n, days_ago=1, amount="10"):
    """n transactions of one category, all `days_ago` days before TODAY."""
    return [Txn(category, Decimal(amount), TODAY - timedelta(days=days_ago)) for _ in range(n)]


def history(n=10, days_ago=40):
    """Neutral filler so the user has enough history (≥30 days, ≥10 categorized)."""
    return txns("food", n - 1, days_ago=1) + txns("food", 1, days_ago=days_ago)


def types(result):
    return [s.product_type for s in result.suggestions]


# --- each rule fires at its threshold and not one below ---------------------

def test_transport_fires_at_4_payments_in_60_days():
    assert "accident_travel" in types(suggest(history() + txns("transport", 4, days_ago=59), TODAY))


def test_transport_does_not_fire_at_3_payments():
    assert "accident_travel" not in types(suggest(history() + txns("transport", 3), TODAY))


def test_transport_ignores_payments_older_than_60_days():
    assert "accident_travel" not in types(suggest(history() + txns("transport", 10, days_ago=61), TODAY))


def test_agri_fires_at_2_purchases_in_90_days():
    assert "agricultural" in types(suggest(history() + txns("agri_inputs", 2, days_ago=89), TODAY))


def test_agri_does_not_fire_at_1_purchase():
    assert "agricultural" not in types(suggest(history() + txns("agri_inputs", 1), TODAY))


def test_business_fires_at_10_receipts_in_30_days():
    assert "small_business" in types(suggest(history() + txns("business_income", 10, days_ago=29), TODAY))


def test_business_does_not_fire_at_9_receipts():
    assert "small_business" not in types(suggest(history() + txns("business_income", 9), TODAY))


def test_school_fires_at_2_payments_in_90_days():
    assert "education" in types(suggest(history() + txns("school", 2), TODAY))


def test_device_fires_on_one_purchase_of_300_dt():
    assert "device" in types(suggest(history() + txns("electronics", 1, amount="300"), TODAY))


def test_device_does_not_fire_below_300_dt():
    assert "device" not in types(suggest(history() + txns("electronics", 3, amount="299.999"), TODAY))


# --- fairness and privacy ---------------------------------------------------

def test_health_spending_never_produces_a_suggestion():
    result = suggest(history() + txns("health", 50) + txns("pharmacy", 50), TODAY)
    assert result.suggestions == []


def test_health_rule_is_refused_even_if_someone_adds_one():
    rules = DEFAULT_RULES + (Rule("health", "health", "health", min_count=1, window_days=90),)
    result = suggest(history() + txns("health", 5), TODAY, rules=rules)
    assert "health" not in types(result)


def test_short_history_gives_insufficient_data_and_no_suggestions():
    result = suggest(txns("transport", 20, days_ago=5), TODAY)  # only 5 days of history
    assert result.insufficient_data is True
    assert result.suggestions == []


def test_too_few_categorized_transactions_gives_insufficient_data():
    result = suggest(txns("transport", 5, days_ago=1) + txns("food", 1, days_ago=40), TODAY)  # 6 txns
    assert result.insufficient_data is True


def test_empty_history_is_insufficient_data_not_an_error():
    result = suggest([], TODAY)
    assert result.insufficient_data is True
    assert result.suggestions == []


def test_uncategorized_are_ignored_and_counted():
    result = suggest(history() + txns("uncategorized", 7) + txns("transport", 4), TODAY)
    assert result.ignored_uncategorized == 7
    assert "accident_travel" in types(result)


def test_uncategorized_do_not_count_toward_enough_history():
    result = suggest(txns("uncategorized", 30, days_ago=1) + txns("food", 1, days_ago=40), TODAY)
    assert result.insufficient_data is True


# --- output shape -------------------------------------------------------------

def test_at_most_three_suggestions_strongest_first():
    data = (
        history()
        + txns("transport", 12)          # 3x threshold
        + txns("agri_inputs", 2)         # 1x
        + txns("business_income", 20)    # 2x
        + txns("school", 2)              # 1x
        + txns("electronics", 1, amount="500")  # 1x
    )
    result = suggest(data, TODAY)
    assert len(result.suggestions) == 3
    assert types(result)[:2] == ["accident_travel", "small_business"]


def test_suggestion_carries_provenance():
    s = suggest(history() + txns("transport", 6), TODAY).suggestions[0]
    assert s.rule_id == "transport"
    assert s.count == 6
    assert s.period_days == 60
    assert s.rule_version == rules_version()


def test_changing_a_threshold_changes_the_rule_version():
    changed = tuple(
        Rule(r.rule_id, r.category, r.product_type, r.min_count + 1, r.window_days, r.min_amount)
        if r.rule_id == "transport" else r
        for r in DEFAULT_RULES
    )
    assert rules_version(changed) != rules_version(DEFAULT_RULES)


# --- plain-language messages --------------------------------------------------

def test_message_in_french_and_arabic_with_the_real_count():
    s = suggest(history() + txns("transport", 6), TODAY).suggestions[0]
    assert "6" in s.message["fr"] and "6" in s.message["ar"]
    assert "pas une offre" in s.message["fr"]
    assert "ليست عرضاً" in s.message["ar"]


def test_every_french_message_is_at_most_25_words():
    data = (history() + txns("transport", 4) + txns("agri_inputs", 2) + txns("business_income", 10)
            + txns("school", 2) + txns("electronics", 1, amount="300"))
    for rules_slice in (DEFAULT_RULES[:3], DEFAULT_RULES[3:]):
        for s in suggest(data, TODAY, rules=rules_slice).suggestions:
            assert len(s.message["fr"].split()) <= 25, s.message["fr"]


def test_messages_avoid_jargon_and_judgement():
    data = history() + txns("transport", 4) + txns("agri_inputs", 2) + txns("school", 2)
    banned = ("prime", "franchise", "souscri", "risque", "pauvre", "difficulté")
    for s in suggest(data, TODAY).suggestions:
        assert not any(w in s.message["fr"].lower() for w in banned), s.message["fr"]


# --- stage A: feedback and provenance -----------------------------------------

def test_hidden_card_is_skipped_and_the_next_one_moves_up():
    data = history() + txns("transport", 8) + txns("agri_inputs", 2)
    result = suggest(data, TODAY, hidden=frozenset({"accident_travel"}))
    assert types(result) == ["agricultural"]


def test_suggestion_keeps_the_ids_of_the_transactions_behind_it():
    data = history() + [Txn("transport", Decimal("2"), TODAY - timedelta(days=d), txn_id=f"t{d}") for d in (1, 2, 3, 4)]
    s = suggest(data, TODAY).suggestions[0]
    assert sorted(s.source_txn_ids) == ["t1", "t2", "t3", "t4"]
