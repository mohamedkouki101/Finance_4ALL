from sqlalchemy import func, select

BASE = "/api/v1/autonomy"


def counts():
    from autonomy.db import session_scope
    from autonomy.models import Attempt, CapabilityEvidence

    with session_scope() as s:
        return (s.scalar(select(func.count()).select_from(Attempt)),
                s.scalar(select(func.count()).select_from(CapabilityEvidence)))


def preview(client, headers, scenario_id, decisions, **extra):
    return client.post(f"{BASE}/lab/preview", json={"scenario_id": scenario_id, "decisions": decisions, **extra},
                       headers=headers)


def test_preview_matches_engine_and_saves_nothing(client, baya_headers):
    from autonomy.content import get_scenario
    from autonomy.simulation import ENGINES

    before = counts()
    r = preview(client, baya_headers, "harvest_income", {"monthly_spend": "150.000"})
    assert r.status_code == 200, r.text
    body = r.json()
    expected = ENGINES["income_smoothing"](dict(get_scenario("harvest_income").params), {"monthly_spend": 150000})
    assert body["outputs"] == expected and body["saved"] is False and body["engine_ok"] is True
    assert counts() == before


def test_compare_highlights(client, baya_headers):
    options = [{"monthly_spend": "260.000"}, {"monthly_spend": "150.000"}, {"monthly_spend": "200.000"}]
    r = client.post(f"{BASE}/lab/compare", json={"scenario_id": "harvest_income", "options": options},
                    headers=baya_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["results"]) == 3
    assert body["highlights"] == [{"metric": "min_balance", "goal": "max", "best_index": 1,
                                   "values": [-1320000, 0, -600000]}]


def test_compare_purchase_uses_chosen_total(client, baya_headers):
    options = [{"choice": "cash"}, {"choice": "installments"}, {"choice": "save_first"}]
    body = client.post(f"{BASE}/lab/compare", json={"scenario_id": "purchase_phone", "options": options},
                       headers=baya_headers).json()
    assert body["highlights"][0]["metric"] == "total_paid" and body["highlights"][0]["values"] == [900000, 1040000,
                                                                                                    900000]


def test_compare_needs_two_to_three_options(client, baya_headers):
    for n in (1, 4):
        r = client.post(f"{BASE}/lab/compare", json={"scenario_id": "harvest_income",
                                                     "options": [{"monthly_spend": "100.000"}] * n},
                        headers=baya_headers)
        assert r.status_code == 422


def test_event_changes_outputs(client, baya_headers):
    calm = preview(client, baya_headers, "unexpected_expense", {"monthly_spend": "450.000"}).json()
    hit = preview(client, baya_headers, "unexpected_expense", {"monthly_spend": "450.000"},
                  event_ids=["medical_bill"]).json()
    assert calm["outputs"]["first_shortfall_month"] is None
    assert hit["outputs"]["first_shortfall_month"] == 4
    assert hit["events_applied"] == ["medical_bill"]


def test_transfer_preview_403(client, baya_headers):
    r = preview(client, baya_headers, "market_stall_budget_transfer",
                {"food": "100.000", "transport": "10.000", "savings": "10.000", "other": "0"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "independent_challenge"
    r = client.post(f"{BASE}/lab/compare", json={"scenario_id": "olive_season_transfer",
                                                 "options": [{"monthly_spend": "1"}, {"monthly_spend": "2"}]},
                    headers=baya_headers)
    assert r.status_code == 403


def test_unknown_event_and_bad_decision_422(client, baya_headers):
    r = preview(client, baya_headers, "harvest_income", {"monthly_spend": "100.000"}, event_ids=["meteor"])
    assert r.status_code == 422 and r.json()["detail"]["code"] == "unknown_event"
    assert preview(client, baya_headers, "harvest_income", {"monthly_spend": "abc"}).status_code == 422
    assert preview(client, baya_headers, "nope", {}).status_code == 404


def test_personal_preview_needs_own_simulation(client, baya_headers, amine_headers):
    assert preview(client, baya_headers, "reach_my_goal", {"monthly_contribution": "60.000"}).status_code == 422
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": "reach_my_goal",
                                                   "inputs": {"target": "900.000", "saved": "240.000"}},
                      headers=baya_headers).json()
    ok = preview(client, baya_headers, "reach_my_goal", {"monthly_contribution": "60.000"},
                 simulation_id=sim["simulation_id"])
    assert ok.json()["outputs"]["months_needed"] == 11
    other = preview(client, amine_headers, "reach_my_goal", {"monthly_contribution": "60.000"},
                    simulation_id=sim["simulation_id"])
    assert other.status_code == 404


def test_submit_stores_explanation_and_events(client, baya_headers):
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": "unexpected_expense"}, headers=baya_headers).json()
    assert sim["events"][0]["id"] == "medical_bill"
    r = client.post(f"{BASE}/simulations/{sim['simulation_id']}/submit",
                    json={"decisions": {"monthly_spend": "400.000"}, "reason_ids": ["keep_margin"],
                          "event_ids": ["medical_bill"], "explanation": "Je garde 50 DT par mois pour un imprévu."},
                    headers=baya_headers)
    assert r.status_code == 200, r.text
    assert r.json()["outputs"]["events_applied"] == [{"month": 4, "amount": 200000}]
    view = client.get(f"{BASE}/simulations/{sim['simulation_id']}", headers=baya_headers).json()
    assert view["explanation"] == "Je garde 50 DT par mois pour un imprévu."


def test_explanation_too_long_422(client, baya_headers):
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": "harvest_income"}, headers=baya_headers).json()
    r = client.post(f"{BASE}/simulations/{sim['simulation_id']}/submit",
                    json={"decisions": {"monthly_spend": "150.000"}, "reason_ids": [], "explanation": "x" * 601},
                    headers=baya_headers)
    assert r.status_code == 422


def test_what_if_tool_uses_lab_preview(session):
    from autonomy.agent.tools import build_tools

    tools = {t.name: t for t in build_tools(session, "baya", {"language": "fr", "suggested_actions": []})}
    out = tools["what_if"].invoke({"scenario_id": "unexpected_expense", "decisions": {"monthly_spend": "450.000"},
                                   "event_ids": ["medical_bill"]})
    assert out["outputs"]["first_shortfall_month"] == 4 and out["saved"] is False
