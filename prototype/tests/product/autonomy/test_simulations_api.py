import pytest
from sqlalchemy import func, select

BASE = "/api/v1/autonomy"


def start(client, headers, scenario_id, **body):
    r = client.post(f"{BASE}/simulations", json={"scenario_id": scenario_id, **body}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def submit(client, headers, sim_id, decisions, reasons=(), key=None):
    h = dict(headers)
    if key:
        h["Idempotency-Key"] = key
    return client.post(f"{BASE}/simulations/{sim_id}/submit",
                       json={"decisions": decisions, "reason_ids": list(reasons)}, headers=h)


def evidence_count(session):
    from autonomy.models import CapabilityEvidence

    session.expire_all()
    return session.scalar(select(func.count()).select_from(CapabilityEvidence))


def test_list_scenarios_labels_fictional(client, baya_headers):
    rows = client.get(f"{BASE}/scenarios", headers=baya_headers).json()
    harvest = next(r for r in rows if r["id"] == "harvest_income")
    goal = next(r for r in rows if r["id"] == "reach_my_goal")
    assert harvest["data_label"] == "fictional" and goal["data_label"] == "personal"
    assert "weight" not in str(rows)


def test_start_fictional_labelled(client, baya_headers):
    sim = start(client, baya_headers, "harvest_income")
    assert sim["inputs"] and all(v["origin"] == "fictional" for v in sim["inputs"].values())
    assert all("weight" not in r for r in sim["reasons"])


def test_personal_without_consent_asks_for_inputs(client, baya_headers):
    sim = start(client, baya_headers, "reach_my_goal")
    assert sim["inputs_required"] == ["target", "saved"]
    assert sim["context_status"] == "no_consent"


def test_personal_submit_without_inputs_is_422(client, baya_headers):
    sim = start(client, baya_headers, "reach_my_goal")
    r = submit(client, baya_headers, sim["simulation_id"], {"monthly_contribution": "60.000"})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "inputs_required"


def test_personal_with_user_inputs_labelled_user_entered(client, baya_headers):
    sim = start(client, baya_headers, "reach_my_goal", inputs={"target": "900.000", "saved": "240.000"})
    assert sim["inputs"]["target"]["origin"] == "user_entered"
    r = submit(client, baya_headers, sim["simulation_id"], {"monthly_contribution": "60.000"},
               ["sustainable_amount", "check_date"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["outputs"]["months_needed"] == 11 and body["passed"] is True


def test_bad_personal_input_is_422(client, baya_headers):
    r = client.post(f"{BASE}/simulations", json={"scenario_id": "reach_my_goal",
                                                 "inputs": {"target": "abc", "saved": "1"}}, headers=baya_headers)
    assert r.status_code == 422


def test_submit_records_application_evidence(client, baya_headers, session):
    sim = start(client, baya_headers, "harvest_income")
    r = submit(client, baya_headers, sim["simulation_id"], {"monthly_spend": "150.000"},
               ["spread_over_year", "keep_buffer"])
    body = r.json()
    assert body["passed"] is True and body["outputs"]["first_shortfall_month"] is None
    assert body["outputs"]["max_safe_monthly_spend"] == 150000
    assert evidence_count(session) == 2  # planning + knowledge


def test_failed_decision_explained(client, baya_headers):
    sim = start(client, baya_headers, "harvest_income")
    body = submit(client, baya_headers, sim["simulation_id"], {"monthly_spend": "260.000"},
                  ["spend_while_have"]).json()
    assert body["passed"] is False
    assert body["outputs"]["first_shortfall_month"] == 7
    assert {f["id"]: f["helpful"] for f in body["reason_feedback"]} == {"spend_while_have": False}


def test_unknown_reason_is_422(client, baya_headers):
    sim = start(client, baya_headers, "harvest_income")
    assert submit(client, baya_headers, sim["simulation_id"], {"monthly_spend": "1"}, ["nope"]).status_code == 422


def test_invalid_decision_is_422(client, baya_headers):
    sim = start(client, baya_headers, "two_loan_offers")
    assert submit(client, baya_headers, sim["simulation_id"], {"chosen_offer_id": "Z"}).status_code == 422


def test_hint_increments_and_caps(client, baya_headers):
    sim = start(client, baya_headers, "harvest_income")
    url = f"{BASE}/simulations/{sim['simulation_id']}/hint"
    first = client.post(url, headers=baya_headers).json()
    assert first["hints_used"] == 1 and first["hint"]["fr"]
    assert client.post(url, headers=baya_headers).json()["hints_used"] == 2
    r = client.post(url, headers=baya_headers)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "no_more_hints"


def test_hint_marks_attempt_assisted(client, baya_headers, session):
    from autonomy.models import CapabilityEvidence

    sim = start(client, baya_headers, "harvest_income")
    client.post(f"{BASE}/simulations/{sim['simulation_id']}/hint", headers=baya_headers)
    submit(client, baya_headers, sim["simulation_id"], {"monthly_spend": "150.000"}, ["spread_over_year"])
    session.expire_all()
    rows = session.scalars(select(CapabilityEvidence)).all()
    assert rows and all(not e.independent and e.hints_used == 1 for e in rows)


def test_transfer_hint_forbidden(client, baya_headers):
    sim = start(client, baya_headers, "olive_season_transfer")
    r = client.post(f"{BASE}/simulations/{sim['simulation_id']}/hint", headers=baya_headers)
    assert r.status_code == 403 and r.json()["detail"]["code"] == "independent_challenge"


def test_transfer_records_transfer_layer(client, baya_headers, session):
    from autonomy.models import CapabilityEvidence

    sim = start(client, baya_headers, "olive_season_transfer")
    submit(client, baya_headers, sim["simulation_id"], {"monthly_spend": "100.000"},
           ["cover_until_season", "count_timing"])
    session.expire_all()
    assert {e.layer for e in session.scalars(select(CapabilityEvidence))} == {"transfer"}


def test_submit_idempotent(client, baya_headers, session):
    sim = start(client, baya_headers, "harvest_income")
    a = submit(client, baya_headers, sim["simulation_id"], {"monthly_spend": "150.000"}, ["spread_over_year"], key="k-1")
    b = submit(client, baya_headers, sim["simulation_id"], {"monthly_spend": "150.000"}, ["spread_over_year"], key="k-1")
    assert a.status_code == b.status_code == 200 and a.json() == b.json()
    assert evidence_count(session) == 2
    c = submit(client, baya_headers, sim["simulation_id"], {"monthly_spend": "100.000"}, ["spread_over_year"], key="k-1")
    assert c.status_code == 409


def test_submit_twice_without_key_is_409_already_submitted(client, baya_headers):
    sim = start(client, baya_headers, "harvest_income")
    submit(client, baya_headers, sim["simulation_id"], {"monthly_spend": "150.000"})
    r = submit(client, baya_headers, sim["simulation_id"], {"monthly_spend": "150.000"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "already_submitted"


def test_outputs_match_engine(client, baya_headers):
    from autonomy.content import get_scenario
    from autonomy.simulation import ENGINES

    sim = start(client, baya_headers, "two_loan_offers")
    body = submit(client, baya_headers, sim["simulation_id"], {"chosen_offer_id": "B"}, ["compare_total_cost"]).json()
    assert body["outputs"] == ENGINES["loan_comparison"](get_scenario("two_loan_offers").params, {"chosen_offer_id": "B"})


def test_get_simulation_other_user_404(client, baya_headers, amine_headers):
    sim = start(client, baya_headers, "harvest_income")
    assert client.get(f"{BASE}/simulations/{sim['simulation_id']}", headers=amine_headers).status_code == 404
    assert client.get(f"{BASE}/simulations/{sim['simulation_id']}", headers=baya_headers).status_code == 200


def test_unknown_scenario_404(client, baya_headers):
    r = client.post(f"{BASE}/simulations", json={"scenario_id": "nope"}, headers=baya_headers)
    assert r.status_code == 404


def test_same_key_on_another_simulation_is_409(client, baya_headers):
    s1 = start(client, baya_headers, "harvest_income")
    s2 = start(client, baya_headers, "harvest_income")
    assert submit(client, baya_headers, s1["simulation_id"], {"monthly_spend": "150.000"}, key="dup").status_code == 200
    r = submit(client, baya_headers, s2["simulation_id"], {"monthly_spend": "150.000"}, key="dup")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "idempotency_conflict"


@pytest.mark.parametrize("target", ["1e30", "99999999999999999999"])
def test_personal_huge_amount_is_422(client, baya_headers, target):
    r = client.post(f"{BASE}/simulations", json={"scenario_id": "reach_my_goal",
                                                 "inputs": {"target": target, "saved": "240.000"}},
                    headers=baya_headers)
    assert r.status_code == 422, r.text


def test_submit_huge_decision_is_422(client, baya_headers):
    sim = start(client, baya_headers, "reach_my_goal", inputs={"target": "900.000", "saved": "240.000"})
    r = submit(client, baya_headers, sim["simulation_id"], {"monthly_contribution": "1e30"}, [])
    assert r.status_code == 422, r.text
