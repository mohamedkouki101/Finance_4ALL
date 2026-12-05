"""Cross-user access: another user's ids always give 404 not_found (never 200 or 403)."""
import pytest

BASE = "/api/v1/autonomy"


@pytest.fixture
def baya_ids(client, baya_headers):
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": "harvest_income"}, headers=baya_headers).json()
    assessment = client.post(f"{BASE}/assessments", json={"form": "baseline_a"}, headers=baya_headers).json()
    reco = client.get(f"{BASE}/recommendations", headers=baya_headers).json()[0]
    return {"sim": sim["simulation_id"], "assessment": assessment["attempt_id"], "reco": reco["id"]}


ROUTES = [
    ("get", "/simulations/{sim}", None),
    ("post", "/simulations/{sim}/hint", None),
    ("post", "/simulations/{sim}/submit", {"decisions": {"monthly_spend": "150.000"}, "reason_ids": []}),
    ("post", "/assessments/{assessment}/submit", {"answers": {}}),
    ("post", "/recommendations/{reco}", {"action": "dismiss"}),
    ("post", "/mentor/chat", {"message": "aide", "simulation_id": "{sim}"}),
]


@pytest.mark.parametrize("method,path,body", ROUTES)
def test_other_user_gets_404(client, amine_headers, baya_ids, method, path, body):
    url = BASE + path.format(**baya_ids)
    if body and "simulation_id" in body:
        body = {**body, "simulation_id": baya_ids["sim"]}
    r = getattr(client, method)(url, headers=amine_headers, **({"json": body} if body else {}))
    assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found"


@pytest.mark.parametrize("path,body", [
    ("/simulations", {"scenario_id": "harvest_income", "user_id": "amine"}),
    ("/assessments", {"form": "baseline_a", "user_id": "amine"}),
    ("/consents", {"scope": "aut.ai_mentor.external_llm", "user_id": "amine"}),
    ("/mentor/chat", {"message": "aide", "user_id": "amine"}),
])
def test_body_user_id_rejected(client, baya_headers, path, body):
    r = client.post(BASE + path, json=body, headers=baya_headers)
    assert r.status_code == 422


def test_query_user_id_ignored(client, baya_headers, amine_headers):
    client.post(f"{BASE}/consents", json={"scope": "aut.ai_mentor.external_llm"}, headers=amine_headers)
    body = client.get(f"{BASE}/consents?user_id=amine", headers=baya_headers).json()
    assert body == []


def test_every_user_route_requires_auth(client):
    from autonomy.router import router

    for route in router.routes:
        for method in route.methods - {"HEAD", "OPTIONS"}:
            url = route.path.replace("{", "").replace("}", "")
            r = client.request(method, url, json={})
            assert r.status_code == 401, (method, route.path, r.status_code)


# --- Complete feature: goals, entries, category corrections, attempt feedback, lab on a personal simulation ---
SPEND = "aut.personalize.spending_summary"


@pytest.fixture
def baya_complete_ids(client, baya_headers, amine_headers):
    from autonomy.wallet import get_wallet_source
    from autonomy.spending.service import HISTORY_START, today

    goal = client.post(f"{BASE}/goals", json={"label": "Vélo", "target": "300.000"}, headers=baya_headers).json()
    client.post(f"{BASE}/consents", json={"scope": "aut.personalize.savings_goals"}, headers=baya_headers)
    personal = client.post(f"{BASE}/simulations", json={"scenario_id": "reach_my_goal", "goal_id": goal["id"]},
                           headers=baya_headers).json()
    lesson = client.get(f"{BASE}/lessons", headers=baya_headers).json()[0]["id"]
    check = client.post(f"{BASE}/lessons/{lesson}/check", headers=baya_headers, json={"answers": {
        i["id"]: "x" for i in client.get(f"{BASE}/lessons/{lesson}", headers=baya_headers).json()["check_items"]}})
    txn = get_wallet_source().transactions("baya", HISTORY_START, today())[0].id
    client.post(f"{BASE}/consents", json={"scope": SPEND}, headers=amine_headers)  # so 404 is not a 403
    return {"goal": goal["id"], "personal_sim": personal["simulation_id"], "attempt": check.json()["attempt_id"],
            "txn": txn}


COMPLETE_ROUTES = [
    ("get", "/goals/{goal}", None),
    ("get", "/goals/{goal}?monthly_plan=10.000", None),
    ("patch", "/goals/{goal}", {"label": "pris"}),
    ("post", "/goals/{goal}/entries", {"amount": "10.000"}),
    ("post", "/money/transactions/{txn}/category", {"category": "food"}),
    ("post", "/mentor/chat", {"message": "explique", "attempt_id": "{attempt}"}),
    ("post", "/lab/preview", {"scenario_id": "reach_my_goal", "decisions": {"monthly_contribution": "10.000"},
                              "simulation_id": "{personal_sim}"}),
]


@pytest.mark.parametrize("method,path,body", COMPLETE_ROUTES)
def test_other_user_gets_404_complete(client, amine_headers, baya_complete_ids, method, path, body):
    url = BASE + path.format(**baya_complete_ids)
    if body:
        body = {k: v.format(**baya_complete_ids) if isinstance(v, str) else v for k, v in body.items()}
    r = getattr(client, method)(url, headers=amine_headers, **({"json": body} if body else {}))
    assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found", r.text


def test_goal_lists_and_reports_are_per_user(client, baya_headers, amine_headers, baya_complete_ids):
    assert client.get(f"{BASE}/goals", headers=amine_headers).json() == []
    assert client.get(f"{BASE}/self-reports", headers=amine_headers).json() == []
    report = client.get(f"{BASE}/report", headers=amine_headers).json()
    assert report["learned"] == [] and report["insufficient_data"] is True


# --- Season runs (fictional) ------------------------------------------------------------------
@pytest.fixture
def baya_run(client, baya_headers):
    run = client.post(f"{BASE}/seasons/baya_season/runs", headers=baya_headers).json()
    client.post(f"{BASE}/season-runs/{run['run_id']}/months/1", json={"option_id": "wait_door", "set_aside": "0"},
                headers=baya_headers)
    return run["run_id"]


SEASON_ROUTES = [
    ("get", "/season-runs/{run}", None),
    ("post", "/season-runs/{run}/months/2", {"option_id": "skip_this_year", "set_aside": "0"}),
    ("post", "/season-runs/{run}/predictions", {"month": 2, "option_id": "skip_this_year", "set_aside": "0",
                                                 "answer": "yes"}),
    ("post", "/season-runs/{run}/hint", None),
    ("post", "/lab/season-replay", {"run_id": "{run}", "from_month": 1,
                                    "decisions": [{"option_id": "fix_door", "set_aside": "0"}]}),
    ("post", "/mentor/chat", {"message": "aide", "season_run_id": "{run}"}),
]


@pytest.mark.parametrize("method,path,body", SEASON_ROUTES)
def test_other_user_gets_404_on_season_routes(client, amine_headers, baya_run, method, path, body):
    url = BASE + path.format(run=baya_run)
    if body:
        body = {k: (v.format(run=baya_run) if isinstance(v, str) else v) for k, v in body.items()}
    r = getattr(client, method)(url, headers=amine_headers, **({"json": body} if body else {}))
    assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found"


def test_season_run_untouched_by_other_user(client, baya_headers, amine_headers, baya_run):
    before = client.get(f"{BASE}/season-runs/{baya_run}", headers=baya_headers).json()
    client.post(f"{BASE}/season-runs/{baya_run}/months/2", json={"option_id": "skip_this_year", "set_aside": "0"},
                headers=amine_headers)
    client.post(f"{BASE}/mentor/chat", json={"message": "aide", "season_run_id": baya_run}, headers=amine_headers)
    assert client.get(f"{BASE}/season-runs/{baya_run}", headers=baya_headers).json() == before


def test_self_check_body_user_id_rejected(client, baya_headers):
    r = client.post(f"{BASE}/self-checks", json={"answers": {"plan_big_expense": 3, "new_decision_alone": 3,
                                                             "unexpected_expense": 3}, "user_id": "amine"},
                    headers=baya_headers)
    assert r.status_code == 422
