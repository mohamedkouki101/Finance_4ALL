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
                     "goal_projection": {"monthly_contribution": 50000},
                     "budget_plan": {"food": 100000, "transport": 20000, "savings": 10000, "other": 0},
                     "purchase_options": {"choice": "save_first"}}[s.engine]
        params = s.params or {"target": 900000, "saved": 240000}
        assert run(s.engine, params, decisions) == run(s.engine, params, decisions)


def test_budget_plan_left_over():
    from autonomy.simulation import ENGINE_PASSED, ENGINES

    out = ENGINES["budget_plan"]({"income": 600000, "fixed_costs": 250000},
                                 {"food": 200000, "transport": 50000, "savings": 50000, "other": 30000})
    assert out == {"monthly_income": 600000, "fixed_costs": 250000, "planned": 580000, "left_over": 20000,
                   "fixed_covered": True, "savings_share_pct": 8, "over_budget_by": 0}
    assert ENGINE_PASSED["budget_plan"](out)


def test_budget_plan_months_covered_and_over_budget():
    from autonomy.simulation import ENGINE_PASSED, ENGINES

    out = ENGINES["budget_plan"]({"income": 1200000, "fixed_costs": 150000, "months_covered": 4},
                                 {"food": 120000, "transport": 20000, "savings": 0, "other": 30000})
    assert out["monthly_income"] == 300000 and out["left_over"] == -20000 and out["over_budget_by"] == 20000
    assert not ENGINE_PASSED["budget_plan"](out)


def test_purchase_options():
    from autonomy.simulation import ENGINE_PASSED, ENGINES

    params = {"price": 900000, "cash_available": 300000, "monthly_free": 100000, "min_buffer": 100000,
              "installment": {"months": 12, "monthly": 85000, "fee": 20000}}
    out = ENGINES["purchase_options"](params, {"choice": "save_first"})
    assert out["options"]["cash"] == {"total_paid": 900000, "months_until_owned": 0, "buffer_left": -600000}
    assert out["options"]["installments"] == {"total_paid": 1040000, "months_until_owned": 0, "buffer_left": 280000}
    assert out["options"]["save_first"] == {"total_paid": 900000, "months_until_owned": 7, "buffer_left": 100000}
    assert out["cheapest_safe"] == "save_first" and ENGINE_PASSED["purchase_options"](out)
    assert not ENGINE_PASSED["purchase_options"](ENGINES["purchase_options"](params, {"choice": "installments"}))


def test_income_event_lowers_balances_from_its_month():
    from autonomy.simulation import ENGINES

    params = {"income_by_month": [300000] * 6, "opening_balance": 0}
    base = ENGINES["income_smoothing"](params, {"monthly_spend": 250000})
    hit = ENGINES["income_smoothing"]({**params, "events": [{"month": 5, "amount": 150000}]},
                                      {"monthly_spend": 250000})
    assert hit["balances"][:4] == base["balances"][:4]
    assert hit["balances"][4] == base["balances"][4] - 150000
    assert hit["first_shortfall_month"] is None and hit["min_balance"] == 50000
    assert hit["events_applied"] == [{"month": 5, "amount": 150000}]
    worse = ENGINES["income_smoothing"]({**params, "events": [{"month": 2, "amount": 150000}]},
                                        {"monthly_spend": 250000})
    assert worse["first_shortfall_month"] == 2
