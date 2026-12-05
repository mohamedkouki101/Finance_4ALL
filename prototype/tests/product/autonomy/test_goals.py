from datetime import date

import pytest

BASE = "/api/v1/autonomy"


def create(client, headers, label="Machine à coudre", target="900.000", key=None, **extra):
    h = dict(headers, **({"Idempotency-Key": key} if key else {}))
    return client.post(f"{BASE}/goals", json={"label": label, "target": target, **extra}, headers=h)


def entry(client, headers, goal_id, amount, key=None, entered_on=None):
    h = dict(headers, **({"Idempotency-Key": key} if key else {}))
    body = {"amount": amount, **({"entered_on": entered_on} if entered_on else {})}
    return client.post(f"{BASE}/goals/{goal_id}/entries", json=body, headers=h)


def test_create_and_progress(client, baya_headers):
    r = create(client, baya_headers)
    assert r.status_code == 201, r.text
    goal = r.json()
    assert goal["saved"] == "0.000" and goal["status"] == "active" and goal["rule_version"] == "goals-v1"
    view = entry(client, baya_headers, goal["id"], "240.000").json()
    assert view["saved"] == "240.000" and view["remaining"] == "660.000" and view["progress_pct"] == 26
    reached = {m["pct"]: m["reached_on"] for m in view["milestones"]}
    assert reached[25] is not None and reached[50] is None
    assert view["data_labels"]["saved"] == "user_entered"
    assert [g["id"] for g in client.get(f"{BASE}/goals", headers=baya_headers).json()] == [goal["id"]]


def test_achieved_at_100_and_back(client, baya_headers):
    goal = create(client, baya_headers, target="100.000").json()
    assert entry(client, baya_headers, goal["id"], "100.000").json()["status"] == "achieved"
    assert entry(client, baya_headers, goal["id"], "-10.000").json()["status"] == "active"


def test_negative_total_422(client, baya_headers):
    goal = create(client, baya_headers).json()
    r = entry(client, baya_headers, goal["id"], "-5.000")
    assert r.status_code == 422 and r.json()["detail"]["code"] == "negative_total"


@pytest.mark.parametrize("amount", ["0", "abc", "1e30"])
def test_bad_entry_amount_422(client, baya_headers, amount):
    goal = create(client, baya_headers).json()
    assert entry(client, baya_headers, goal["id"], amount).status_code == 422


def test_idempotent_create_and_entry(client, baya_headers):
    a = create(client, baya_headers, key="g-1").json()
    b = create(client, baya_headers, key="g-1").json()
    assert a["id"] == b["id"]
    assert create(client, baya_headers, label="Autre", key="g-1").status_code == 409
    entry(client, baya_headers, a["id"], "50.000", key="e-1")
    view = entry(client, baya_headers, a["id"], "50.000", key="e-1").json()
    assert view["saved"] == "50.000"


def test_projection_11_months(client, baya_headers):
    goal = create(client, baya_headers).json()
    entry(client, baya_headers, goal["id"], "240.000")
    view = client.get(f"{BASE}/goals/{goal['id']}?monthly_plan=60.000", headers=baya_headers).json()
    assert view["projection"] == {"monthly_plan": "60.000", "months_needed": 11, "status": "on_track",
                                  "on_time": None}


def test_projection_vs_target_date(client, baya_headers):
    goal = create(client, baya_headers, target_date="2027-03-01").json()
    view = client.get(f"{BASE}/goals/{goal['id']}?monthly_plan=60.000", headers=baya_headers).json()
    assert view["projection"]["on_time"] is False


def test_suggestion_needs_consent_and_history(client, baya_headers, monkeypatch):
    from autonomy.spending import service as spending

    goal = create(client, baya_headers).json()
    assert goal["suggestion"] == {"monthly_amount": None, "basis": "estimate", "reason_code": "no_consent"}
    client.post(f"{BASE}/consents", json={"scope": "aut.personalize.spending_summary"}, headers=baya_headers)
    monkeypatch.setattr(spending, "monthly_nets", lambda session, user_id, months=6: [100000, 250000, 300000])
    view = client.get(f"{BASE}/goals/{goal['id']}", headers=baya_headers).json()
    assert view["suggestion"] == {"monthly_amount": "50.000", "basis": "estimate", "reason_code": "median_surplus"}
    monkeypatch.setattr(spending, "monthly_nets", lambda session, user_id, months=6: [100000, 250000])
    view = client.get(f"{BASE}/goals/{goal['id']}", headers=baya_headers).json()
    assert view["suggestion"]["reason_code"] == "insufficient_data"


def test_update_and_archive(client, baya_headers):
    goal = create(client, baya_headers).json()
    r = client.patch(f"{BASE}/goals/{goal['id']}", json={"label": "Moto", "status": "archived"}, headers=baya_headers)
    assert r.json()["label"] == "Moto" and r.json()["status"] == "archived"
    assert client.patch(f"{BASE}/goals/{goal['id']}", json={"target": "0"}, headers=baya_headers).status_code == 422


def test_other_user_goal_404(client, baya_headers, amine_headers):
    goal = create(client, baya_headers).json()
    assert client.get(f"{BASE}/goals/{goal['id']}", headers=amine_headers).status_code == 404
    assert entry(client, amine_headers, goal["id"], "10.000").status_code == 404
    assert client.patch(f"{BASE}/goals/{goal['id']}", json={"label": "x"}, headers=amine_headers).status_code == 404


def test_reach_my_goal_uses_own_goal(client, baya_headers):
    goal = create(client, baya_headers).json()
    entry(client, baya_headers, goal["id"], "240.000")
    client.post(f"{BASE}/consents", json={"scope": "aut.personalize.savings_goals"}, headers=baya_headers)
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": "reach_my_goal", "goal_id": goal["id"]},
                      headers=baya_headers).json()
    assert sim["context_status"] == "ok"
    assert sim["inputs"]["target"]["value"] == 900000 and sim["inputs"]["saved"]["value"] == 240000
    assert sim["inputs"]["saved"]["origin"] == "platform" and sim["inputs"]["saved"]["source"] == "savings_goals"


def test_monthly_nets_full_months_only():
    from autonomy.spending.service import monthly_nets_from
    from autonomy.wallet import Txn

    def t(id, amount, on):
        return Txn(id=id, user_id="baya", booked_on=on, amount=amount, kind="income" if amount > 0 else "merchant",
                   counterparty="x", merchant_type="grocery", status="completed", recurring=False)

    txns = [t("a", 100000, date(2026, 9, 3)), t("b", -40000, date(2026, 9, 9)), t("c", -5000, date(2026, 10, 1)),
            t("d", 70000, date(2026, 11, 2))]
    assert monthly_nets_from(txns, date(2026, 11, 20), 6) == [60000, -5000]
