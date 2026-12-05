from datetime import timedelta

BASE = "/api/v1/autonomy"


def answers_for(item_ids, wrong=()):
    from autonomy.content import get_item

    return {i: ("999" if i in wrong else get_item(i).answer) for i in item_ids}


def take_baseline(client, headers, wrong=()):
    from autonomy.content import get_form

    a = client.post(f"{BASE}/assessments", json={"form": "baseline_a"}, headers=headers).json()
    r = client.post(f"{BASE}/assessments/{a['attempt_id']}/submit",
                    json={"answers": answers_for(get_form("baseline_a").item_ids, wrong)}, headers=headers)
    assert r.status_code == 200, r.text


def pass_scenario(client, headers, scenario_id, decisions, reasons, **start):
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": scenario_id, **start}, headers=headers).json()
    r = client.post(f"{BASE}/simulations/{sim['simulation_id']}/submit",
                    json={"decisions": decisions, "reason_ids": reasons}, headers=headers)
    assert r.json()["passed"] is True, r.text


def recos(client, headers):
    r = client.get(f"{BASE}/recommendations", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_new_user_gets_take_baseline(client, baya_headers):
    rows = recos(client, baya_headers)
    assert rows[0]["kind"] == "take_baseline" and rows[0]["reason_code"] == "no_baseline"
    assert rows[0]["reason"]["fr"] and rows[0]["reason"]["ar"]


def test_max_three_open(client, baya_headers):
    rows = recos(client, baya_headers)
    assert len(rows) == 3 and all(r["status"] == "open" for r in rows)


def test_refresh_is_stable(client, baya_headers):
    assert [r["id"] for r in recos(client, baya_headers)] == [r["id"] for r in recos(client, baya_headers)]


def test_low_planning_recommends_lesson_with_reason(client, baya_headers):
    take_baseline(client, baya_headers, wrong=("a_smooth_irregular_income", "a_goal_timeline"))
    first = recos(client, baya_headers)[0]
    assert (first["kind"], first["target_id"], first["reason_code"]) == ("lesson", "budget_irregular_income",
                                                                         "knowledge_gap")
    assert first["dimension"] == "planning"


def test_repeated_mistake_triggers_concept_lesson(client, baya_headers):
    from autonomy.content import get_lesson

    ids = get_lesson("budget_irregular_income").check_item_ids
    for _ in range(2):
        client.post(f"{BASE}/lessons/budget_irregular_income/check",
                    json={"answers": answers_for(ids, wrong=("a_smooth_irregular_income",))}, headers=baya_headers)
    row = next(r for r in recos(client, baya_headers) if r["target_id"] == "budget_irregular_income")
    assert row["reason_code"] == "repeated_mistake" and len(row["trigger_ids"]) == 2


def test_apply_stage_recommends_transfer(client, baya_headers):
    take_baseline(client, baya_headers)
    pass_scenario(client, baya_headers, "harvest_income", {"monthly_spend": "150.000"},
                  ["spread_over_year", "keep_buffer"])
    pass_scenario(client, baya_headers, "reach_my_goal", {"monthly_contribution": "60.000"},
                  ["sustainable_amount", "check_date"], inputs={"target": "900.000", "saved": "240.000"})
    assert client.get(f"{BASE}/me", headers=baya_headers).json()["stages"]["planning"] == "apply"
    rows = recos(client, baya_headers)
    row = next(r for r in rows if r["target_id"] == "olive_season_transfer")
    assert row["kind"] == "scenario" and row["reason_code"] == "ready_for_independent_challenge"


def test_completed_target_auto_done(client, baya_headers):
    baseline = recos(client, baya_headers)[0]
    take_baseline(client, baya_headers)
    rows = recos(client, baya_headers)
    assert baseline["id"] not in {r["id"] for r in rows}


def test_dismissed_not_recreated_within_7_days(client, baya_headers, session):
    from autonomy.models import utcnow
    from autonomy.recommendations import refresh_recommendations

    rid = recos(client, baya_headers)[0]["id"]
    assert client.post(f"{BASE}/recommendations/{rid}", json={"action": "dismiss"},
                       headers=baya_headers).status_code == 200
    now = utcnow()
    assert "take_baseline" not in {r.kind for r in refresh_recommendations(session, "baya", now + timedelta(days=6))}
    assert "take_baseline" in {r.kind for r in refresh_recommendations(session, "baya", now + timedelta(days=8))}


def test_snooze_hides_until_date(client, baya_headers, session):
    from autonomy.models import utcnow
    from autonomy.recommendations import refresh_recommendations

    rid = recos(client, baya_headers)[0]["id"]
    body = client.post(f"{BASE}/recommendations/{rid}", json={"action": "snooze", "snooze_days": 3},
                       headers=baya_headers).json()
    assert body["status"] == "snoozed" and body["snoozed_until"]
    assert rid not in {r["id"] for r in recos(client, baya_headers)}
    now = utcnow()
    assert rid in {r.id for r in refresh_recommendations(session, "baya", now + timedelta(days=4))}


def test_other_users_recommendation_404(client, baya_headers, amine_headers):
    rid = recos(client, baya_headers)[0]["id"]
    r = client.post(f"{BASE}/recommendations/{rid}", json={"action": "dismiss"}, headers=amine_headers)
    assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found"
