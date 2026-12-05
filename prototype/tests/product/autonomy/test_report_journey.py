from datetime import date, timedelta

import pytest

BASE = "/api/v1/autonomy"
SPEND = "aut.personalize.spending_summary"
YES = {"tracked_spending": True, "kept_budget": False, "set_aside": True, "checked_offer": False}


class FakeSource:
    def __init__(self, rows):
        self.rows = rows

    def transactions(self, user_id, start, end):
        return [t for t in self.rows if t.user_id == user_id and start <= t.booked_on <= end]


def month_start(offset):
    from autonomy.spending.service import period_bounds

    return period_bounds("month", offset, date.today())[0]


def txn(id, amount, on, kind="merchant", mt="grocery"):
    from autonomy.wallet import Txn

    return Txn(id=id, user_id="baya", booked_on=on, amount=amount, kind=kind, counterparty="X", merchant_type=mt,
               status="completed", recurring=False)


@pytest.fixture
def wallet():
    from autonomy.wallet import set_wallet_source

    yield lambda rows: set_wallet_source(FakeSource(rows))
    set_wallet_source(None)


def passing_sim(client, headers, scenario="harvest_income", explanation=None):
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": scenario}, headers=headers).json()
    body = {"decisions": {"monthly_spend": "150.000"}, "reason_ids": ["spread_over_year"]}
    if explanation:
        body["explanation"] = explanation
    r = client.post(f"{BASE}/simulations/{sim['simulation_id']}/submit", json=body, headers=headers)
    assert r.status_code == 200 and r.json()["passed"], r.text
    return r.json()


def pass_lesson(client, headers, lesson_id):
    from autonomy.content import get_item, get_lesson

    answers = {i: get_item(i).answer for i in get_lesson(lesson_id).check_item_ids}
    r = client.post(f"{BASE}/lessons/{lesson_id}/check", json={"answers": answers}, headers=headers)
    assert r.status_code == 200, r.text


def stage(session, user_id, dimension, to):
    from autonomy.models import StageChange

    session.add(StageChange(user_id=user_id, dimension=dimension, from_stage="none", to_stage=to,
                            rule_version="progression-v1", evidence_ids=[]))
    session.commit()


# --- Report --------------------------------------------------------------------------------------

def test_report_separates_evidence_classes(client, baya_headers):
    pass_lesson(client, baya_headers, "budget_irregular_income")
    passing_sim(client, baya_headers)
    client.post(f"{BASE}/self-reports", json=YES, headers=baya_headers)
    r = client.get(f"{BASE}/report", headers=baya_headers)
    assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["rule_version"] == "report-v2"
    ev = rep["evidence"]
    assert set(ev) == {"learning", "simulated", "self_reported", "platform"}
    assert ev["learning"]["lesson_checks_passed"] == 1
    assert ev["simulated"]["simulations"] == 1 and ev["simulated"]["passed"] == 1
    assert ev["self_reported"]["weeks"] == 1
    assert ev["self_reported"]["yes_counts"] == {"tracked_spending": 1, "kept_budget": 0, "set_aside": 1,
                                                 "checked_offer": 0}
    assert ev["platform"] == {"label": "simulated", "consent": False, "months_with_data": None,
                              "months_with_positive_net": None}
    assert [x["lesson_id"] for x in rep["learned"]] == ["budget_irregular_income"]
    assert rep["decision_quality"]["budgeting"]["attempts"] == 1
    assert rep["decision_quality"]["budgeting"]["first_score"] == rep["decision_quality"]["budgeting"]["latest_score"]
    assert rep["skills"]["stages"]["planning"] in ("discover", "none")
    assert rep["insufficient_data"] is False
    assert len(rep["needs_work"]) <= 2
    assert rep["disclaimer"]["fr"] and rep["disclaimer"]["ar"]


def test_report_platform_with_consent(client, baya_headers, wallet):
    wallet([txn("a", 100000, month_start(1), kind="income", mt="farm_employer"),
            txn("b", -30000, month_start(1)), txn("c", -50000, month_start(2))])
    client.post(f"{BASE}/consents", json={"scope": SPEND}, headers=baya_headers)
    ev = client.get(f"{BASE}/report", headers=baya_headers).json()["evidence"]["platform"]
    assert ev == {"label": "simulated", "consent": True, "months_with_data": 2, "months_with_positive_net": 1}


def test_report_nour_empty_not_zero(client):
    h = {"Authorization": "Bearer tok-nour"}
    rep = client.get(f"{BASE}/report", headers=h).json()
    assert rep["insufficient_data"] is True
    assert rep["learned"] == [] and rep["challenges"] == [] and rep["decision_quality"] == {}
    assert rep["needs_work"] == []
    assert rep["evidence"]["self_reported"] == {"weeks": 0, "yes_counts": None}
    assert rep["evidence"]["simulated"] == {"simulations": 0, "passed": None}


# --- Journey -------------------------------------------------------------------------------------

def test_journey_challenge_locked_until_apply(client, baya_headers, session):
    j = client.get(f"{BASE}/journey", headers=baya_headers).json()
    assert j["rule_version"] == "journey-v2" and 1 <= len(j["focus"]) <= 2
    for f in j["focus"]:
        kinds = [s["kind"] for s in f["steps"]]
        assert kinds == ["lesson", "practice", "explain", "challenge"]
        assert f["steps"][-1]["status"] == "locked"
        assert f["steps"][0]["status"] == "current"
    for dim in ("knowledge", "decision_making", "planning", "risk_awareness"):
        stage(session, "baya", dim, "apply")
    j = client.get(f"{BASE}/journey", headers=baya_headers).json()
    assert [f["dimension"] for f in j["focus"]] == ["confidence_independence", "knowledge"]
    knowledge = j["focus"][1]
    assert knowledge["stage"] == "apply" and knowledge["steps"][-1]["status"] != "locked"


def test_journey_marks_done_steps(client, baya_headers, session):
    for dim in ("knowledge", "decision_making", "risk_awareness", "confidence_independence"):
        stage(session, "baya", dim, "master")
    pass_lesson(client, baya_headers, "budget_irregular_income")
    passing_sim(client, baya_headers, explanation="Je garde une part pour les mois sans travail.")
    j = client.get(f"{BASE}/journey", headers=baya_headers).json()
    assert [f["dimension"] for f in j["focus"]] == ["planning"]
    steps = {s["kind"]: s for s in j["focus"][0]["steps"]}
    assert steps["lesson"] == {"kind": "lesson", "target_id": "budget_irregular_income", "status": "done"}
    assert steps["practice"]["target_id"] == "harvest_income" and steps["practice"]["status"] == "done"
    assert steps["explain"]["status"] == "done"
    assert steps["challenge"]["status"] == "locked"  # planning is only at discover


def test_journey_all_mastered_empty_focus(client, baya_headers, session):
    from autonomy.models import DIMENSIONS

    for dim in DIMENSIONS:
        stage(session, "baya", dim, "master")
    assert client.get(f"{BASE}/journey", headers=baya_headers).json()["focus"] == []


# --- Self-reports --------------------------------------------------------------------------------

def test_self_report_upsert_week(client, baya_headers):
    r = client.post(f"{BASE}/self-reports", json=YES, headers=baya_headers)
    assert r.status_code == 200, r.text
    monday = date.today() - timedelta(days=date.today().weekday())
    assert r.json()["week_start"] == monday.isoformat() and r.json()["origin"] == "self_reported"
    client.post(f"{BASE}/self-reports", json=dict(YES, kept_budget=True), headers=baya_headers)
    items = client.get(f"{BASE}/self-reports", headers=baya_headers).json()
    assert len(items) == 1 and items[0]["answers"]["kept_budget"] is True


def test_self_report_past_week_and_future_refused(client, baya_headers):
    past = (date.today() - timedelta(days=9)).isoformat()
    r = client.post(f"{BASE}/self-reports", json=dict(YES, week_of=past), headers=baya_headers)
    assert r.status_code == 200
    future = (date.today() + timedelta(days=8)).isoformat()
    r = client.post(f"{BASE}/self-reports", json=dict(YES, week_of=future), headers=baya_headers)
    assert r.status_code == 422 and r.json()["detail"]["code"] == "future_week"
    assert len(client.get(f"{BASE}/self-reports", headers=baya_headers).json()) == 1  # the refused one is not stored


def test_self_report_requires_all_answers(client, baya_headers):
    assert client.post(f"{BASE}/self-reports", json={"tracked_spending": True},
                       headers=baya_headers).status_code == 422


def test_self_reports_are_per_user(client, baya_headers, amine_headers):
    client.post(f"{BASE}/self-reports", json=YES, headers=baya_headers)
    assert client.get(f"{BASE}/self-reports", headers=amine_headers).json() == []


# --- Wallet-aware recommendations ----------------------------------------------------------------

def reco_targets(client, headers):
    return {r["reason_code"]: r["target_id"] for r in client.get(f"{BASE}/recommendations", headers=headers).json()}


def test_spike_reco_needs_consent(client, baya_headers, wallet):
    wallet([txn("p", -100000, month_start(2)), txn("l", -200000, month_start(1))])
    assert "spending_spike" not in reco_targets(client, baya_headers)
    client.post(f"{BASE}/consents", json={"scope": SPEND}, headers=baya_headers)
    recos = client.get(f"{BASE}/recommendations", headers=baya_headers).json()
    spike = next(r for r in recos if r["reason_code"] == "spending_spike")
    assert spike["kind"] == "scenario" and spike["target_id"] == "monthly_budget"
    assert spike["reason"]["fr"] and spike["reason"]["ar"]
    client.delete(f"{BASE}/consents/{SPEND}", headers=baya_headers)
    assert "spending_spike" not in reco_targets(client, baya_headers)


def test_no_spike_when_stable(client, baya_headers, wallet):
    wallet([txn("p", -100000, month_start(2)), txn("l", -120000, month_start(1))])
    client.post(f"{BASE}/consents", json={"scope": SPEND}, headers=baya_headers)
    assert "spending_spike" not in reco_targets(client, baya_headers)


def test_no_buffer_reco(client, baya_headers, wallet):
    wallet([txn("a", -10000, month_start(3)), txn("b", -10000, month_start(2)),
            txn("c", 50000, month_start(1), kind="income", mt="farm_employer")])
    client.post(f"{BASE}/consents", json={"scope": SPEND}, headers=baya_headers)
    assert reco_targets(client, baya_headers).get("no_buffer") == "unexpected_expense"


def test_goal_off_track_reco(client, baya_headers, wallet):
    wallet([])
    client.post(f"{BASE}/consents", json={"scope": SPEND}, headers=baya_headers)
    soon = (date.today() + timedelta(days=40)).isoformat()
    goal = client.post(f"{BASE}/goals", json={"label": "Moto", "target": "2000.000", "target_date": soon},
                       headers=baya_headers).json()
    client.post(f"{BASE}/goals/{goal['id']}/entries", json={"amount": "50.000"}, headers=baya_headers)
    assert reco_targets(client, baya_headers).get("goal_off_track") == "saving_goals"


def test_nour_has_no_wallet_recos(client):
    h = {"Authorization": "Bearer tok-nour"}
    client.post(f"{BASE}/consents", json={"scope": SPEND}, headers=h)
    codes = set(reco_targets(client, h))
    assert not codes & {"spending_spike", "no_buffer", "goal_off_track"}
