from sqlalchemy import func, select

BASE = "/api/v1/autonomy"


def correct_answers(item_ids):
    from autonomy.content import get_item

    return {i: get_item(i).answer for i in item_ids}


def evidence(session):
    from autonomy.models import CapabilityEvidence

    session.expire_all()
    return list(session.scalars(select(CapabilityEvidence)))


def test_list_lessons_has_titles(client, baya_headers):
    rows = client.get(f"{BASE}/lessons", headers=baya_headers).json()
    assert {"budget_irregular_income", "saving_goals", "credit_cost_and_scams", "emergency_fund"} <= {
        r["id"] for r in rows}


def test_reading_lesson_creates_no_evidence(client, baya_headers, session):
    body = client.get(f"{BASE}/lessons/budget_irregular_income", headers=baya_headers).json()
    assert body["body"] and all("answer" not in i for i in body["check_items"])
    assert evidence(session) == []


def test_lesson_check_scores_and_records_knowledge_evidence(client, baya_headers, session):
    from autonomy.content import get_lesson

    ids = get_lesson("budget_irregular_income").check_item_ids
    r = client.post(f"{BASE}/lessons/budget_irregular_income/check",
                    json={"answers": correct_answers(ids)}, headers=baya_headers)
    assert r.status_code == 200, r.text
    assert r.json()["correct"] == 3 and r.json()["items"][0]["explanation"]["fr"]
    rows = evidence(session)
    assert rows and all(e.layer == "knowledge" and e.passed for e in rows)
    assert client.get(f"{BASE}/me", headers=baya_headers).json()["stages"]["planning"] == "discover"


def test_wrong_lesson_check_does_not_discover(client, baya_headers):
    from autonomy.content import get_lesson

    ids = get_lesson("budget_irregular_income").check_item_ids
    answers = {i: "zzz" for i in ids}
    client.post(f"{BASE}/lessons/budget_irregular_income/check", json={"answers": answers}, headers=baya_headers)
    assert client.get(f"{BASE}/me", headers=baya_headers).json()["stages"]["planning"] == "none"


def test_numeric_tolerance():
    from autonomy.content import get_item
    from autonomy.learning import score_item

    item = get_item("a_goal_timeline")
    assert score_item(item, "11") and score_item(item, 11.0)
    assert not score_item(item, "12") and not score_item(item, "eleven")


def test_check_requires_all_items(client, baya_headers):
    r = client.post(f"{BASE}/lessons/budget_irregular_income/check",
                    json={"answers": {"a_smooth_irregular_income": 150}}, headers=baya_headers)
    assert r.status_code == 422


def test_unknown_item_answer_is_422(client, baya_headers):
    from autonomy.content import get_lesson

    answers = correct_answers(get_lesson("saving_goals").check_item_ids) | {"nope": "a"}
    r = client.post(f"{BASE}/lessons/saving_goals/check", json={"answers": answers}, headers=baya_headers)
    assert r.status_code == 422


def test_first_assessment_is_form_a_then_b(client, baya_headers):
    assert client.get(f"{BASE}/assessments/next", headers=baya_headers).json() == {"form": "baseline_a", "kind": "baseline"}
    a = client.post(f"{BASE}/assessments", json={"form": "baseline_a"}, headers=baya_headers).json()
    assert len(a["items"]) == 10 and all("answer" not in i for i in a["items"])
    client.post(f"{BASE}/assessments/{a['attempt_id']}/submit",
                json={"answers": correct_answers([i["id"] for i in a["items"]])}, headers=baya_headers)
    assert client.get(f"{BASE}/assessments/next", headers=baya_headers).json() == {"form": "baseline_b", "kind": "reassessment"}


def test_assessment_by_dimension_pct(client, baya_headers):
    from autonomy.content import get_form, get_item

    a = client.post(f"{BASE}/assessments", json={"form": "baseline_a"}, headers=baya_headers).json()
    answers = correct_answers(get_form("baseline_a").item_ids)
    planning = [i for i in answers if get_item(i).dimension == "planning"]
    answers[planning[0]] = "999"
    body = client.post(f"{BASE}/assessments/{a['attempt_id']}/submit", json={"answers": answers},
                       headers=baya_headers).json()
    assert body["by_dimension"]["planning"] == {"correct": 1, "total": 2, "pct": 50}
    assert body["by_dimension"]["awareness"]["pct"] == 100


def test_assessment_submit_idempotent(client, baya_headers, session):
    from autonomy.content import get_form

    a = client.post(f"{BASE}/assessments", json={"form": "baseline_a"}, headers=baya_headers).json()
    body = {"answers": correct_answers(get_form("baseline_a").item_ids)}
    h = baya_headers | {"Idempotency-Key": "as-1"}
    r1 = client.post(f"{BASE}/assessments/{a['attempt_id']}/submit", json=body, headers=h)
    r2 = client.post(f"{BASE}/assessments/{a['attempt_id']}/submit", json=body, headers=h)
    assert r1.json() == r2.json()
    assert len(evidence(session)) == 5


def test_assessment_other_user_404(client, baya_headers, amine_headers):
    a = client.post(f"{BASE}/assessments", json={"form": "baseline_a"}, headers=baya_headers).json()
    r = client.post(f"{BASE}/assessments/{a['attempt_id']}/submit", json={"answers": {}}, headers=amine_headers)
    assert r.status_code == 404


def test_lessons_expose_lab_exercise(client, baya_headers):
    rows = client.get(f"{BASE}/lessons", headers=baya_headers).json()
    assert {r["id"]: r["exercise_scenario_id"] for r in rows}["emergency_fund"] == "unexpected_expense"
    one = client.get(f"{BASE}/lessons/emergency_fund", headers=baya_headers).json()
    assert one["exercise_scenario_id"] == "unexpected_expense"
