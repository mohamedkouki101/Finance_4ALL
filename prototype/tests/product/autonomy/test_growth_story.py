"""Growth story (then vs now from Lab behaviour), confidence self-check (self-reported), seasons in the journey."""
from __future__ import annotations

from datetime import timedelta

import pytest

from test_season_api import BASE, play_all, start

BANNED = {"lesson_checks", "simulations", "assessments", "time_spent", "streak", "xp", "badges", "engagement"}
ANSWERS = {"plan_big_expense": 3, "new_decision_alone": 2, "unexpected_expense": 4}


def run(client, headers, name):
    run_id = start(client, headers).json()["run_id"]
    play_all(client, headers, run_id, name)
    return run_id


def story(client, headers):
    return client.get(f"{BASE}/report", headers=headers).json()["growth_story"]


def keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from keys(v)


def test_then_vs_now_from_two_runs(client, baya_headers):
    run(client, baya_headers, "learning")
    run(client, baya_headers, "safe")
    rep = client.get(f"{BASE}/report", headers=baya_headers).json()
    assert rep["rule_version"] == "report-v2"
    row = rep["growth_story"]["seasons"][0]
    assert row["season_id"] == "baya_season" and row["runs"] == 2
    assert row["first"]["shortfall_months"] >= 1 and row["latest"]["shortfall_months"] == 0
    assert row["latest"]["events_absorbed"] == 12 and row["latest"]["lowest_balance"] == 0
    assert row["first"]["prediction_accuracy"] is None and row["latest"]["months_unassisted"] == 12


def test_single_run_has_no_then_vs_now(client, baya_headers):
    run(client, baya_headers, "learning")
    assert story(client, baya_headers)["seasons"] == []


def test_engagement_absent_from_growth_story(client, baya_headers):
    run(client, baya_headers, "learning")
    run(client, baya_headers, "safe")
    client.post(f"{BASE}/seasons/baya_season/runs", headers=baya_headers)
    client.post(f"{BASE}/self-checks", json={"answers": ANSWERS}, headers=baya_headers)
    assert not BANNED & set(keys(story(client, baya_headers)))


def test_patterns_gone(client, baya_headers):
    run(client, baya_headers, "learning")
    run(client, baya_headers, "safe")
    run(client, baya_headers, "safe")
    gone = {p["tag"]: p for p in story(client, baya_headers)["patterns_gone"]}
    assert gone["empty_reserve_at_event"]["absent_for_runs"] == 2
    assert gone["empty_reserve_at_event"]["text"]["fr"]


def test_patterns_not_gone_after_one_clean_run(client, baya_headers):
    run(client, baya_headers, "learning")
    run(client, baya_headers, "safe")
    assert story(client, baya_headers)["patterns_gone"] == []


def test_stage_timeline_in_story(client, baya_headers):
    run(client, baya_headers, "safe")
    timeline = story(client, baya_headers)["stage_timeline"]
    assert isinstance(timeline, list)


def test_platform_only_with_consent(client, baya_headers):
    platform = story(client, baya_headers)["platform"]
    assert platform["consent"] is False and platform["months_with_data"] is None


def test_self_check_never_changes_stage_or_evidence(client, baya_headers, session):
    from sqlalchemy import func, select

    from autonomy.models import CapabilityEvidence

    start(client, baya_headers)
    before = client.get(f"{BASE}/me", headers=baya_headers).json()["stages"]
    r = client.post(f"{BASE}/self-checks", json={"answers": ANSWERS}, headers=baya_headers)
    assert r.status_code == 201 and r.json()["origin"] == "self_reported"
    assert session.scalar(select(func.count()).select_from(CapabilityEvidence)) == 0
    assert client.get(f"{BASE}/me", headers=baya_headers).json()["stages"] == before
    conf = story(client, baya_headers)["confidence"]
    assert conf["label"] == "self_reported_not_validated" and conf["entries"][0]["answers"] == ANSWERS
    assert set(conf["statements"]) == set(ANSWERS)


def test_self_check_cadence_14_days(client, baya_headers, session):
    from autonomy import growth
    from autonomy.models import utcnow

    assert client.get(f"{BASE}/self-checks", headers=baya_headers).json()["due"] is False  # no season yet
    start(client, baya_headers)
    body = client.get(f"{BASE}/self-checks", headers=baya_headers).json()
    assert body["due"] is True and body["statements"]["plan_big_expense"]["fr"]
    assert client.post(f"{BASE}/self-checks", json={"answers": ANSWERS}, headers=baya_headers).status_code == 201
    again = client.post(f"{BASE}/self-checks", json={"answers": ANSWERS}, headers=baya_headers)
    assert again.status_code == 409 and again.json()["detail"]["code"] == "too_soon"
    now = utcnow()
    assert growth.self_check_due(session, "baya", now + timedelta(days=13)) is False
    assert growth.self_check_due(session, "baya", now + timedelta(days=14, minutes=1)) is True
    growth.save_self_check(session, "baya", ANSWERS, now + timedelta(days=15))


@pytest.mark.parametrize("answers", [{"plan_big_expense": 6, "new_decision_alone": 2, "unexpected_expense": 4},
                                     {"plan_big_expense": 3, "new_decision_alone": 2},
                                     {**ANSWERS, "other": 1}])
def test_self_check_validation(client, baya_headers, answers):
    start(client, baya_headers)
    assert client.post(f"{BASE}/self-checks", json={"answers": answers}, headers=baya_headers).status_code == 422


def test_self_checks_are_per_user(client, baya_headers, amine_headers):
    start(client, baya_headers)
    client.post(f"{BASE}/self-checks", json={"answers": ANSWERS}, headers=baya_headers)
    assert client.get(f"{BASE}/self-checks", headers=amine_headers).json()["entries"] == []


def test_journey_season_block(client, baya_headers):
    j = client.get(f"{BASE}/journey", headers=baya_headers).json()
    assert j["rule_version"] == "journey-v2"
    assert j["season"] == {"season_id": "baya_season", "status": "not_started", "run_id": None}
    run_id = start(client, baya_headers).json()["run_id"]
    j = client.get(f"{BASE}/journey", headers=baya_headers).json()
    assert j["season"] == {"season_id": "baya_season", "status": "in_progress", "run_id": run_id}
    play_all(client, baya_headers, run_id)
    nxt = client.get(f"{BASE}/journey", headers=baya_headers).json()["season"]
    assert nxt == {"season_id": "amine_workshop", "status": "not_started", "run_id": None}


def test_journey_offers_independent_season_after_guided_ones_and_apply(client, baya_headers, session, monkeypatch):
    from autonomy import journey

    for season_id in ("baya_season", "amine_workshop"):
        from autonomy.content import get_season

        rid = client.post(f"{BASE}/seasons/{season_id}/runs", headers=baya_headers).json()["run_id"]
        for m, d in enumerate(get_season(season_id).check_paths["safe"], start=1):
            client.post(f"{BASE}/season-runs/{rid}/months/{m}",
                        json={"option_id": d["option_id"], "set_aside": f"{d['set_aside'] / 1000:.3f}"},
                        headers=baya_headers)
    j = client.get(f"{BASE}/journey", headers=baya_headers).json()
    assert j["season"]["season_id"] == "amine_workshop" and j["season"]["status"] == "completed"
    stages = {d: "apply" for d in ("knowledge", "decision_making", "planning", "risk_awareness",
                                   "confidence_independence")}
    assert journey._season_step(session, "baya", stages)["season_id"] == "mabrouka_season"
