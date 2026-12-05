from datetime import date, timedelta

import pytest

BASE = "/api/v1/autonomy"
SPEND = "aut.personalize.spending_summary"


class FakeSource:
    def __init__(self, rows):
        self.rows = rows

    def transactions(self, user_id, start, end):
        return [t for t in self.rows if t.user_id == user_id and start <= t.booked_on <= end]


@pytest.fixture
def wallet_yesterday_spend():
    from autonomy.wallet import Txn, set_wallet_source

    yesterday = date.today() - timedelta(days=1)
    rows = [Txn(id=f"x{i}", user_id="baya", booked_on=yesterday - timedelta(days=i), amount=-12000, kind="merchant",
                counterparty="Épicerie", merchant_type="grocery", status="completed", recurring=False)
            for i in range(20)]
    set_wallet_source(FakeSource(rows))
    yield yesterday
    set_wallet_source(None)


def nudges(client, headers):
    r = client.get(f"{BASE}/nudges", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def failed_simulation(client, headers, scenario="harvest_income"):
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": scenario}, headers=headers).json()
    r = client.post(f"{BASE}/simulations/{sim['simulation_id']}/submit",
                    json={"decisions": {"monthly_spend": "260.000"}, "reason_ids": ["spend_while_have"]}, headers=headers)
    assert r.status_code == 200 and r.json()["passed"] is False, r.text
    return r.json()


def test_failed_sim_creates_explain_nudge(client, baya_headers):
    result = failed_simulation(client, baya_headers)
    items = nudges(client, baya_headers)
    first = items[0]
    assert first["key"] == f"explain_mistakes:{result['attempt_id']}"
    assert first["kind"] == "explain_mistakes"
    assert first["text"]["fr"] and first["text"]["ar"]
    assert first["action"] == {"type": "mentor", "attempt_id": result["attempt_id"],
                               "simulation_id": result["simulation_id"], "mode": "explain"}
    assert first["rule_version"] == "nudges-v1"


def test_dismissed_not_returned(client, baya_headers):
    failed_simulation(client, baya_headers)
    key = nudges(client, baya_headers)[0]["key"]
    r = client.post(f"{BASE}/nudges/{key}/dismiss", headers=baya_headers)
    assert r.status_code == 200 and r.json() == {"key": key, "dismissed": True}
    assert client.post(f"{BASE}/nudges/{key}/dismiss", headers=baya_headers).status_code == 200  # idempotent
    assert key not in [n["key"] for n in nudges(client, baya_headers)]


def test_dismiss_unknown_kind_422(client, baya_headers):
    assert client.post(f"{BASE}/nudges/buy_now:1/dismiss", headers=baya_headers).status_code == 422


def test_dismissal_is_per_user(client, baya_headers, amine_headers):
    failed_simulation(client, baya_headers)
    key = nudges(client, baya_headers)[0]["key"]
    client.post(f"{BASE}/nudges/{key}/dismiss", headers=amine_headers)
    assert key in [n["key"] for n in nudges(client, baya_headers)]


def test_disabled_returns_empty(client, baya_headers):
    failed_simulation(client, baya_headers)
    r = client.patch(f"{BASE}/me", json={"nudges_enabled": False}, headers=baya_headers)
    assert r.status_code == 200 and r.json()["nudges_enabled"] is False
    assert r.json()["language"] == "fr"  # language untouched
    assert nudges(client, baya_headers) == []
    client.patch(f"{BASE}/me", json={"nudges_enabled": True}, headers=baya_headers)
    assert nudges(client, baya_headers)


def test_patch_me_empty_body_422(client, baya_headers):
    assert client.patch(f"{BASE}/me", json={}, headers=baya_headers).status_code == 422


def test_debrief_nudge_needs_consent(client, baya_headers, wallet_yesterday_spend):
    assert not [n for n in nudges(client, baya_headers) if n["kind"] == "debrief_ready"]
    client.post(f"{BASE}/consents", json={"scope": SPEND}, headers=baya_headers)
    debrief = [n for n in nudges(client, baya_headers) if n["kind"] == "debrief_ready"]
    assert debrief and debrief[0]["key"] == f"debrief_ready:{wallet_yesterday_spend.isoformat()}"
    assert debrief[0]["action"] == {"type": "open", "tab": "money", "date": wallet_yesterday_spend.isoformat()}
    client.delete(f"{BASE}/consents/{SPEND}", headers=baya_headers)
    assert not [n for n in nudges(client, baya_headers) if n["kind"] == "debrief_ready"]


def test_milestone_nudge(client, baya_headers):
    goal = client.post(f"{BASE}/goals", json={"label": "Vélo", "target": "100.000"}, headers=baya_headers).json()
    client.post(f"{BASE}/goals/{goal['id']}/entries", json={"amount": "60.000"}, headers=baya_headers)
    ms = [n for n in nudges(client, baya_headers) if n["kind"] == "milestone"]
    assert [n["key"] for n in ms] == [f"milestone:{goal['id']}:50"]
    assert ms[0]["action"] == {"type": "open", "tab": "goals", "goal_id": goal["id"]}


def test_old_milestone_not_nudged(client, baya_headers):
    goal = client.post(f"{BASE}/goals", json={"label": "Vélo", "target": "100.000"}, headers=baya_headers).json()
    old = (date.today() - timedelta(days=30)).isoformat()
    client.post(f"{BASE}/goals/{goal['id']}/entries", json={"amount": "60.000", "entered_on": old},
                headers=baya_headers)
    assert not [n for n in nudges(client, baya_headers) if n["kind"] == "milestone"]


def test_ready_challenge_nudge(session):
    from autonomy import nudges as svc
    from autonomy.models import StageChange

    session.add(StageChange(user_id="baya", dimension="planning", from_stage="discover", to_stage="apply",
                            rule_version="progression-v1", evidence_ids=[]))
    session.commit()
    items = svc.list_nudges(session, "baya")
    ready = [n for n in items if n["kind"] == "ready_challenge"]
    assert ready and ready[0]["key"] == "ready_challenge:planning"
    assert ready[0]["action"]["type"] == "open" and ready[0]["action"]["tab"] == "lab"
    from autonomy.content import get_scenario

    assert get_scenario(ready[0]["action"]["scenario_id"]).is_transfer


def test_max_three(client, baya_headers):
    for _ in range(4):
        failed_simulation(client, baya_headers)
    items = nudges(client, baya_headers)
    assert len(items) == 3 and all(n["kind"] == "explain_mistakes" for n in items)


def test_correct_lesson_check_no_nudge(client, baya_headers):
    lesson = client.get(f"{BASE}/lessons", headers=baya_headers).json()[0]
    view = client.get(f"{BASE}/lessons/{lesson['id']}", headers=baya_headers).json()
    from autonomy.content import get_item

    answers = {i["id"]: get_item(i["id"]).answer for i in view["check_items"]}
    client.post(f"{BASE}/lessons/{lesson['id']}/check", json={"answers": answers}, headers=baya_headers)
    assert not [n for n in nudges(client, baya_headers) if n["kind"] == "explain_mistakes"]


def test_nudges_require_auth(client):
    assert client.get(f"{BASE}/nudges").status_code == 401
