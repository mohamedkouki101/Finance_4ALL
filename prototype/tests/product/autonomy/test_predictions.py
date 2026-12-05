"""Predict, then run: checkpoint predictions in seasons and scenario predictions on submit."""
from __future__ import annotations

from sqlalchemy import func, select

from test_season_api import BASE, count, path, play, start


def predict(client, headers, run_id, month, decision, answer):
    return client.post(f"{BASE}/season-runs/{run_id}/predictions",
                       json={"month": month, **decision, "answer": answer}, headers=headers)


def prediction_evidence():
    from autonomy.db import session_scope
    from autonomy.models import CapabilityEvidence

    with session_scope() as s:
        return list(s.scalars(select(CapabilityEvidence).where(CapabilityEvidence.layer == "prediction")))


def _at_month_2(client, headers):
    run_id = start(client, headers).json()["run_id"]
    play(client, headers, run_id, 1, path("safe")[0])
    return run_id


def test_checkpoint_correct_records_prediction_evidence_on_knowledge(client, baya_headers):
    run_id = _at_month_2(client, baya_headers)
    r = predict(client, baya_headers, run_id, 2, path("safe")[1], "yes")
    assert r.status_code == 200, r.json()
    assert r.json() == {"month": 2, "correct": True, "expected": "yes", "locked": True}
    rows = prediction_evidence()
    assert {e.dimension for e in rows} == {"knowledge", "decision_making", "planning", "risk_awareness",
                                           "confidence_independence"}
    assert all(e.passed and e.content_id == "baya_season" for e in rows)


def test_correct_prediction_reaches_discover(client, baya_headers):
    run_id = _at_month_2(client, baya_headers)
    predict(client, baya_headers, run_id, 2, path("safe")[1], "yes")
    stages = client.get(f"{BASE}/me", headers=baya_headers).json()["stages"]
    assert stages["knowledge"] == "discover"


def test_checkpoint_incorrect_records_failed_evidence(client, baya_headers):
    run_id = _at_month_2(client, baya_headers)
    r = predict(client, baya_headers, run_id, 2, path("safe")[1], "no")
    assert r.json()["correct"] is False and r.json()["expected"] == "yes"
    assert prediction_evidence() and not any(e.passed for e in prediction_evidence())


def test_reserve_drawn_checkpoint(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    for m in range(1, 4):
        play(client, baya_headers, run_id, m, path("safe")[m - 1])
    r = predict(client, baya_headers, run_id, 4, path("safe")[3], "no")
    assert r.json()["correct"] is True


def test_prediction_locked_then_decision_locked(client, baya_headers):
    run_id = _at_month_2(client, baya_headers)
    decision = path("safe")[1]
    predict(client, baya_headers, run_id, 2, decision, "yes")
    again = predict(client, baya_headers, run_id, 2, decision, "no")
    assert again.status_code == 409 and again.json()["detail"]["code"] == "prediction_locked"
    other = play(client, baya_headers, run_id, 2, {"option_id": "skip_this_year", "set_aside": "0"})
    assert other.status_code == 409 and other.json()["detail"]["code"] == "decision_locked"
    same_value = play(client, baya_headers, run_id, 2, {**decision, "set_aside": decision["set_aside"].rstrip("0")})
    assert same_value.status_code == 200


def test_prediction_not_allowed_on_non_checkpoint(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    r = predict(client, baya_headers, run_id, 1, path("safe")[0], "yes")
    assert r.status_code == 422 and r.json()["detail"]["code"] == "not_a_checkpoint"


def test_prediction_after_month_played_is_409(client, baya_headers):
    run_id = _at_month_2(client, baya_headers)
    play(client, baya_headers, run_id, 2, path("safe")[1])
    r = predict(client, baya_headers, run_id, 2, path("safe")[1], "yes")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "month_already_played"
    ahead = predict(client, baya_headers, run_id, 4, path("safe")[3], "yes")
    assert ahead.status_code == 409 and ahead.json()["detail"]["code"] == "month_out_of_order"


def test_prediction_other_user_404(client, baya_headers, amine_headers):
    run_id = _at_month_2(client, baya_headers)
    assert predict(client, amine_headers, run_id, 2, path("safe")[1], "yes").status_code == 404


def test_skip_records_nothing(client, baya_headers):
    from autonomy.models import Prediction

    run_id = start(client, baya_headers).json()["run_id"]
    for m, body in enumerate(path("safe"), start=1):
        play(client, baya_headers, run_id, m, body)
    assert count(Prediction) == 0 and prediction_evidence() == []


def test_two_correct_predictions_give_season_knowledge_evidence(client, baya_headers):
    from autonomy.db import session_scope
    from autonomy.models import CapabilityEvidence

    run_id = start(client, baya_headers).json()["run_id"]
    expected = {2: "yes", 4: "no", 7: "yes"}
    for m, body in enumerate(path("safe"), start=1):
        if m in expected:
            assert predict(client, baya_headers, run_id, m, body, expected[m]).json()["correct"]
        play(client, baya_headers, run_id, m, body)
    with session_scope() as s:
        rows = list(s.scalars(select(CapabilityEvidence).where(CapabilityEvidence.layer == "application")))
    knowledge = next(r for r in rows if r.dimension == "knowledge")
    assert knowledge.passed and knowledge.score == 1.0 and len(rows) == 5
    view = client.get(f"{BASE}/season-runs/{run_id}", headers=baya_headers).json()
    assert [p["month"] for p in view["predictions"]] == [2, 4, 7]


def test_abandoned_run_keeps_answered_predictions(client, baya_headers):
    from autonomy.models import Prediction

    run_id = _at_month_2(client, baya_headers)
    predict(client, baya_headers, run_id, 2, path("safe")[1], "yes")
    assert count(Prediction) == 1
    view = client.get(f"{BASE}/season-runs/{run_id}", headers=baya_headers).json()
    assert view["predictions"] == [{"month": 2, "kind": "essentials_covered", "answer": "yes", "expected": "yes",
                                    "correct": True}]


def _submit(client, headers, spend: str, answer):
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": "harvest_income"}, headers=headers).json()
    body = {"decisions": {"monthly_spend": spend}, "reason_ids": []}
    if answer is not None:
        body["prediction_answer"] = answer
    return client.post(f"{BASE}/simulations/{sim['simulation_id']}/submit", json=body, headers=headers)


def test_scenario_prediction_on_submit(client, baya_headers):
    right = _submit(client, baya_headers, "200.000", 10).json()
    assert right["prediction"] == {"answer": 10, "expected": 10, "correct": True}
    wrong = _submit(client, baya_headers, "150.000", 4).json()
    assert wrong["prediction"] == {"answer": 4, "expected": 0, "correct": False}
    rows = prediction_evidence()
    assert {e.dimension for e in rows} == {"planning", "knowledge"} and len(rows) == 4
    assert sum(e.passed for e in rows) == 2


def test_scenario_prediction_skip_and_invalid(client, baya_headers):
    from autonomy.models import Prediction

    assert "prediction" not in _submit(client, baya_headers, "150.000", None).json()
    assert count(Prediction) == 0
    bad = _submit(client, baya_headers, "150.000", "maybe")
    assert bad.status_code == 422 and bad.json()["detail"]["code"] == "invalid_prediction"


def test_scenario_prediction_shown_in_view(client, baya_headers):
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": "harvest_income"}, headers=baya_headers).json()
    assert sim["prediction"]["kind"] == "first_shortfall_month" and sim["prediction"]["question"]["ar"]


def test_lab_preview_never_records_predictions(client, baya_headers):
    from autonomy.models import Prediction

    r = client.post(f"{BASE}/lab/preview", json={"scenario_id": "harvest_income",
                                                  "decisions": {"monthly_spend": "200.000"}}, headers=baya_headers)
    assert r.status_code == 200 and count(Prediction) == 0 and prediction_evidence() == []


def test_prediction_kinds_validated_at_load():
    from autonomy.content import load_content

    for s in load_content().scenarios.values():
        if s.prediction and s.prediction.kind == "first_shortfall_month":
            assert s.engine == "income_smoothing", s.id


def test_expected_helpers():
    from autonomy.predictions import checkpoint_expected

    assert checkpoint_expected("essentials_covered", {"essentials_covered": False, "reserve_drawn": 0}) == "no"
    assert checkpoint_expected("reserve_drawn", {"essentials_covered": True, "reserve_drawn": 5}) == "yes"


def test_prediction_count_query(session):
    from autonomy.models import Prediction

    assert session.scalar(select(func.count()).select_from(Prediction)) == 0
