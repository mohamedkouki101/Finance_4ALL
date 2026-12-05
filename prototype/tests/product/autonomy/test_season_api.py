"""Season runs API: start, play months in order, hints, completion evidence, idempotency, ownership."""
from __future__ import annotations

import pytest
from sqlalchemy import func, select

BASE = "/api/v1/autonomy"
SEASON = "baya_season"


def dt(millimes: int) -> str:
    return f"{millimes / 1000:.3f}"


def path(name: str) -> list[dict]:
    from autonomy.content import get_season

    return [{"option_id": d["option_id"], "set_aside": dt(d["set_aside"])} for d in get_season(SEASON).check_paths[name]]


def start(client, headers, key: str | None = None):
    h = headers | ({"Idempotency-Key": key} if key else {})
    return client.post(f"{BASE}/seasons/{SEASON}/runs", headers=h)


def play(client, headers, run_id: str, month: int, body: dict, key: str | None = None):
    h = headers | ({"Idempotency-Key": key} if key else {})
    return client.post(f"{BASE}/season-runs/{run_id}/months/{month}", json=body, headers=h)


def play_all(client, headers, run_id: str, name: str = "safe", upto: int = 12):
    last = None
    for m, body in enumerate(path(name)[:upto], start=1):
        last = play(client, headers, run_id, m, body, key=f"{run_id}-{m}")
        assert last.status_code == 200, last.json()
    return last.json()


def count(model) -> int:
    from autonomy.db import session_scope

    with session_scope() as fresh:
        return fresh.scalar(select(func.count()).select_from(model))


def test_list_seasons_labelled_fictional(client, baya_headers):
    rows = client.get(f"{BASE}/seasons", headers=baya_headers).json()
    baya = next(r for r in rows if r["id"] == SEASON)
    assert baya["data_label"] == "fictional" and baya["months"] == 12 and baya["independent"] is False
    assert baya["title"]["fr"] and baya["title"]["ar"] and "check_paths" not in baya


def test_start_run_idempotent(client, baya_headers):
    first = start(client, baya_headers, "k-start")
    assert first.status_code == 201
    again = start(client, baya_headers, "k-start")
    assert again.status_code == 200 and again.json()["run_id"] == first.json()["run_id"]
    view = first.json()
    assert view["status"] == "in_progress" and view["current_month"] == 1 and view["data_label"] == "fictional"
    card = view["current_card"]
    assert card["balance"] == 100_000 and card["reserve"] == 0 and len(card["event"]["options"]) == 2
    assert "check_paths" not in str(view)


def test_play_full_safe_path_completes_with_debrief(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    last = play_all(client, baya_headers, run_id)
    assert last["completed"] is True
    debrief = last["debrief"]
    assert debrief["shortfall_months"] == [] and debrief["reserve_end"] == 550_000
    assert debrief["events_absorbed"] == 12 and debrief["patterns"] == []
    view = client.get(f"{BASE}/season-runs/{run_id}", headers=baya_headers).json()
    assert view["status"] == "completed" and view["current_month"] is None and len(view["past"]) == 12
    assert view["past"][0]["why"]["fr"]


def test_learning_path_debrief_names_patterns_neutrally(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    debrief = play_all(client, baya_headers, run_id, "learning")["debrief"]
    assert debrief["shortfall_months"] and debrief["weakest_month"] == debrief["shortfall_months"][0]
    assert 1 <= len(debrief["patterns"]) <= 2
    for p in debrief["patterns"]:
        assert p["text"]["fr"] and p["rule_lesson_id"] and p["months"]


def test_months_in_order(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    r = play(client, baya_headers, run_id, 2, path("safe")[1])
    assert r.status_code == 409 and r.json()["detail"]["code"] == "month_out_of_order"


def test_month_play_idempotent(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    body = path("safe")[0]
    first = play(client, baya_headers, run_id, 1, body, key="m1")
    again = play(client, baya_headers, run_id, 1, body, key="m1")
    assert again.status_code == 200 and again.json() == first.json()
    other = play(client, baya_headers, run_id, 1, {**body, "set_aside": "1.000"}, key="m1")
    assert other.status_code == 409 and other.json()["detail"]["code"] == "idempotency_conflict"
    nokey = play(client, baya_headers, run_id, 1, body)
    assert nokey.status_code == 409 and nokey.json()["detail"]["code"] == "month_already_played"
    reused = play(client, baya_headers, run_id, 2, path("safe")[1], key="m1")
    assert reused.status_code == 409 and reused.json()["detail"]["code"] == "idempotency_conflict"


def test_concurrent_month_play_one_wins(client, baya_headers):
    from autonomy.db import session_scope
    from autonomy.models import SeasonRun
    from autonomy.seasons import play_month

    run_id = start(client, baya_headers).json()["run_id"]
    body = path("safe")[0]
    with session_scope() as racer:
        held = racer.get(SeasonRun, run_id)
        assert held.months_played == 0
        first = play(client, baya_headers, run_id, 1, body, key="race")
        assert first.status_code == 200
        second = play_month(racer, "baya", run_id, 1, body["option_id"], body["set_aside"], "race")
    assert second == first.json()
    with session_scope() as racer:
        held = racer.get(SeasonRun, run_id)
        held.months_played = 0  # stale copy, never flushed
        racer.expire_all()
        from fastapi import HTTPException

        with pytest.raises(HTTPException) as exc:
            play_month(racer, "baya", run_id, 1, body["option_id"], body["set_aside"], None)
        assert exc.value.status_code == 409
    assert client.get(f"{BASE}/season-runs/{run_id}", headers=baya_headers).json()["months_played"] == 1


@pytest.mark.parametrize("value,status", [("50", 200), ("50.5", 200), ("-1", 422), ("1.2345", 422),
                                          ("abc", 422)])
def test_set_aside_amounts(client, baya_headers, value, status):
    run_id = start(client, baya_headers).json()["run_id"]
    r = play(client, baya_headers, run_id, 1, {"option_id": "wait_door", "set_aside": value})
    assert r.status_code == status, r.json()
    if status == 422:
        assert r.json()["detail"]["code"] == "invalid_amount"


def test_set_aside_above_cash_is_capped(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    state = play(client, baya_headers, run_id, 1, {"option_id": "wait_door", "set_aside": "99999"}).json()["state"]
    assert state["set_aside_applied"] == 680_000 and state["balance"] == 0


def test_unknown_option_is_422(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    r = play(client, baya_headers, run_id, 1, {"option_id": "nope", "set_aside": "0"})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "invalid_decision"


def test_unknown_season_is_404(client, baya_headers):
    assert client.post(f"{BASE}/seasons/nope/runs", headers=baya_headers).status_code == 404


def test_other_user_run_is_404(client, baya_headers, amine_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    assert client.get(f"{BASE}/season-runs/{run_id}", headers=amine_headers).status_code == 404
    assert play(client, amine_headers, run_id, 1, path("safe")[0]).status_code == 404
    assert client.post(f"{BASE}/season-runs/{run_id}/hint", headers=amine_headers).status_code == 404


def test_completed_run_read_only(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    play_all(client, baya_headers, run_id)
    r = play(client, baya_headers, run_id, 12, path("safe")[11])
    assert r.status_code == 409 and r.json()["detail"]["code"] == "run_completed"
    h = client.post(f"{BASE}/season-runs/{run_id}/hint", headers=baya_headers)
    assert h.status_code == 409 and h.json()["detail"]["code"] == "run_completed"


def test_evidence_recorded_once_per_dimension(client, baya_headers):
    from autonomy.models import Attempt, CapabilityEvidence

    run_id = start(client, baya_headers).json()["run_id"]
    for m, body in enumerate(path("safe")[:11], start=1):
        play(client, baya_headers, run_id, m, body)
    assert count(CapabilityEvidence) == 0
    final = play(client, baya_headers, run_id, 12, path("safe")[11], key="last")
    assert count(CapabilityEvidence) == 4  # no predictions answered -> no knowledge row
    assert play(client, baya_headers, run_id, 12, path("safe")[11], key="last").json() == final.json()
    assert count(CapabilityEvidence) == 4
    from autonomy.db import session_scope

    with session_scope() as s:
        rows = list(s.scalars(select(CapabilityEvidence)))
        attempt = s.scalars(select(Attempt).where(Attempt.kind == "season")).one()
        assert attempt.status == "submitted" and attempt.result["season_id"] == SEASON
        assert {r.dimension for r in rows} == {"planning", "risk_awareness", "decision_making",
                                               "confidence_independence"}
        assert all(r.passed and r.layer == "application" and r.content_id == SEASON and r.independent for r in rows)


def test_learning_path_evidence_fails_neutrally(client, baya_headers):
    from autonomy.db import session_scope
    from autonomy.models import CapabilityEvidence

    run_id = start(client, baya_headers).json()["run_id"]
    play_all(client, baya_headers, run_id, "learning")
    with session_scope() as s:
        rows = {r.dimension: r for r in s.scalars(select(CapabilityEvidence))}
    assert not rows["planning"].passed and not rows["risk_awareness"].passed
    assert not rows["decision_making"].passed and rows["confidence_independence"].passed


def _states(shortfalls=(), option_tag_months=(), absorbed=12, scam=False):
    states = []
    for m in range(1, 13):
        tags = ["monthly_vs_total"] if m in option_tag_months else []
        states.append({"month": m, "short_by": 1 if m in shortfalls else 0, "tags": tags, "flags": []})
    summary = {"shortfall_months": list(shortfalls), "reserve_end": 10_000, "events_absorbed": absorbed,
               "scam_chosen": scam, "option_tag_count": len(option_tag_months)}
    return summary, states


def test_pass_rules():
    from autonomy.seasons import season_evidence

    dims = ["knowledge", "decision_making", "planning", "risk_awareness", "confidence_independence"]
    summary, states = _states(option_tag_months=[3])
    rows = {r["dimension"]: r for r in season_evidence(summary, states, assisted_months=[1, 2, 3], total_hints=4,
                                                       predictions=[True, True, False], independent_season=False,
                                                       dimensions=dims)}
    assert rows["planning"]["passed"] and rows["decision_making"]["passed"]
    assert rows["knowledge"]["passed"] and rows["knowledge"]["score"] == pytest.approx(2 / 3)
    assert rows["confidence_independence"]["passed"] and rows["confidence_independence"]["score"] == 0.75
    assert all(r["hints_used"] == 1 and r["independent"] is False and r["layer"] == "application"
               for r in rows.values())
    rows = {r["dimension"]: r for r in season_evidence(summary, states, assisted_months=[1, 2, 3, 4], total_hints=5,
                                                       predictions=[True], independent_season=True,
                                                       dimensions=dims)}
    assert "knowledge" not in rows and not rows["confidence_independence"]["passed"]
    assert all(r["hints_used"] == 2 and r["layer"] == "transfer" for r in rows.values())


def test_pass_rules_risk_and_decision():
    from autonomy.seasons import season_evidence

    dims = ["decision_making", "planning", "risk_awareness"]
    summary, states = _states(shortfalls=[4, 9, 10, 11], option_tag_months=[2, 5], absorbed=8)
    rows = {r["dimension"]: r for r in season_evidence(summary, states, [], 0, [], False, dims)}
    assert not rows["planning"]["passed"] and rows["planning"]["score"] == pytest.approx(8 / 12)
    assert not rows["risk_awareness"]["passed"] and not rows["decision_making"]["passed"]
    summary, states = _states(shortfalls=[4, 9, 10], absorbed=9, scam=True)
    rows = {r["dimension"]: r for r in season_evidence(summary, states, [], 0, [], False, dims)}
    assert not rows["risk_awareness"]["passed"] and rows["risk_awareness"]["score"] == 0
    assert rows["decision_making"]["passed"] and rows["decision_making"]["independent"] is True


def test_hint_marks_month_assisted(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    h = client.post(f"{BASE}/season-runs/{run_id}/hint", headers=baya_headers)
    assert h.status_code == 200 and h.json()["hints_used"] == 1 and h.json()["hint"]["fr"]
    again = client.post(f"{BASE}/season-runs/{run_id}/hint", headers=baya_headers)
    assert again.status_code == 409 and again.json()["detail"]["code"] == "no_more_hints"
    view = client.get(f"{BASE}/season-runs/{run_id}", headers=baya_headers).json()
    assert view["assisted_months"] == [1] and view["current_card"]["hints_available"] == 0


def test_independent_run_refuses_hints_and_mentor(client, baya_headers, monkeypatch, session):
    from autonomy.content import get_season
    from autonomy.seasons import mark_month_assisted
    from fastapi import HTTPException

    monkeypatch.setattr(get_season(SEASON), "independent", True)
    run = start(client, baya_headers).json()
    assert run["current_card"]["mentor_allowed"] is False and run["current_card"]["hints_available"] == 0
    h = client.post(f"{BASE}/season-runs/{run['run_id']}/hint", headers=baya_headers)
    assert h.status_code == 403 and h.json()["detail"]["code"] == "independent_challenge"
    with pytest.raises(HTTPException) as exc:
        mark_month_assisted(session, "baya", run["run_id"])
    assert exc.value.status_code == 403


def test_mentor_marks_open_month_assisted(client, baya_headers, session):
    from autonomy.seasons import mark_month_assisted

    run_id = start(client, baya_headers).json()["run_id"]
    play(client, baya_headers, run_id, 1, path("safe")[0])
    mark_month_assisted(session, "baya", run_id)
    assert client.get(f"{BASE}/season-runs/{run_id}", headers=baya_headers).json()["assisted_months"] == [2]


def test_season_updated_conflict(client, baya_headers, monkeypatch):
    from autonomy.content import get_season

    run_id = start(client, baya_headers).json()["run_id"]
    monkeypatch.setattr(get_season(SEASON), "version", get_season(SEASON).version + 1)
    r = play(client, baya_headers, run_id, 1, path("safe")[0])
    assert r.status_code == 409 and r.json()["detail"]["code"] == "season_updated"
    assert client.get(f"{BASE}/season-runs/{run_id}", headers=baya_headers).status_code == 200


def test_current_card_carries_balance_and_instalments(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    play(client, baya_headers, run_id, 1, {"option_id": "wait_door", "set_aside": "0"})
    card = play(client, baya_headers, run_id, 2, {"option_id": "seller_instalments", "set_aside": "0"}).json()
    card = card["run"]["current_card"]
    assert card["month"] == 3 and card["scheduled_due"] == 230_000 and card["balance"] == 1_260_000
