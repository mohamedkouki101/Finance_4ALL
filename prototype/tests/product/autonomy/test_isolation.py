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
