import pytest


def run(engine, params, decisions):
    from autonomy.simulation import ENGINES

    return ENGINES[engine](params, decisions)


HARVEST = {"income_by_month": [600000, 600000, 600000] + [0] * 9}


def test_harvest_shortfall_month_7():
    out = run("income_smoothing", HARVEST, {"monthly_spend": 260000})
    assert out["first_shortfall_month"] == 7
    assert out["end_balance"] == -1320000
    assert len(out["balances"]) == 12


def test_harvest_no_shortfall():
    out = run("income_smoothing", HARVEST, {"monthly_spend": 150000})
    assert out["first_shortfall_month"] is None
    assert out["end_balance"] == 0


def test_max_safe_monthly_spend():
    assert run("income_smoothing", HARVEST, {"monthly_spend": 1})["max_safe_monthly_spend"] == 150000
    olive = {"income_by_month": [0] * 10 + [900000, 900000], "opening_balance": 1000000}
    assert run("income_smoothing", olive, {"monthly_spend": 1})["max_safe_monthly_spend"] == 100000


def test_opening_balance_counts():
    params = {"income_by_month": [0] * 10 + [900000, 900000], "opening_balance": 1000000}
    assert run("income_smoothing", params, {"monthly_spend": 100000})["first_shortfall_month"] is None
    assert run("income_smoothing", params, {"monthly_spend": 101000})["first_shortfall_month"] == 10


def test_loan_1pct_12m():
    offers = [{"id": "A", "principal": 1000000, "monthly_rate_bp": 100, "months": 12, "fees": 0}]
    out = run("loan_comparison", {"offers": offers}, {"chosen_offer_id": "A"})
    a = out["offers"][0]
    assert a["monthly_payment"] == 88849
    assert a["total_repaid"] == 1066188
    assert a["total_cost"] == 66188


def test_loan_zero_rate_with_fee_is_cheaper():
    offers = [
        {"id": "A", "principal": 1000000, "monthly_rate_bp": 100, "months": 12, "fees": 0},
        {"id": "B", "principal": 1000000, "monthly_rate_bp": 0, "months": 12, "fees": 50000},
    ]
    out = run("loan_comparison", {"offers": offers}, {"chosen_offer_id": "A"})
    assert out["offers"][1]["total_cost"] == 50008
    assert out["cheapest_offer_id"] == "B"
    assert out["chosen_is_cheapest"] is False


def test_loan_unknown_choice_raises():
    offers = [{"id": "A", "principal": 1000000, "monthly_rate_bp": 100, "months": 12, "fees": 0}]
    with pytest.raises(ValueError):
        run("loan_comparison", {"offers": offers}, {"chosen_offer_id": "Z"})


def test_scam_scoring():
    params = {"red_flags": ["a", "b", "c"], "decoys": ["x", "y"]}
    out = run("scam_spotting", params, {"selected": ["a", "b", "x"]})
    assert out["found"] == ["a", "b"]
    assert out["missed"] == ["c"]
    assert out["false_alarms"] == ["x"]
    assert out["score_pct"] == 33


def test_scam_unknown_option_raises():
    with pytest.raises(ValueError):
        run("scam_spotting", {"red_flags": ["a"], "decoys": []}, {"selected": ["zzz"]})


def test_goal_eleven_months():
    out = run("goal_projection", {"target": 900000, "saved": 240000}, {"monthly_contribution": 60000})
    assert out == {"months_needed": 11, "status": "on_track", "remaining": 660000}


def test_goal_reached():
    out = run("goal_projection", {"target": 900000, "saved": 900000}, {"monthly_contribution": 60000})
    assert out["months_needed"] == 0 and out["status"] == "reached"


def test_goal_zero_contribution():
    out = run("goal_projection", {"target": 900000, "saved": 240000}, {"monthly_contribution": 0})
    assert out["months_needed"] is None and out["status"] == "no_contribution"


def test_goal_missing_saved():
    out = run("goal_projection", {"target": 900000, "saved": None}, {"monthly_contribution": 60000})
    assert out["status"] == "insufficient_data" and out["months_needed"] is None


def test_negative_amounts_rejected():
    with pytest.raises(ValueError):
        run("income_smoothing", HARVEST, {"monthly_spend": -1})


def test_engines_are_deterministic():
    from autonomy.content import load_content

    for s in load_content().scenarios.values():
        decisions = {"income_smoothing": {"monthly_spend": 100000},
                     "loan_comparison": {"chosen_offer_id": "A"},
                     "scam_spotting": {"selected": []},
                     "goal_projection": {"monthly_contribution": 50000}}[s.engine]
        params = s.params or {"target": 900000, "saved": 240000}
        assert run(s.engine, params, decisions) == run(s.engine, params, decisions)
