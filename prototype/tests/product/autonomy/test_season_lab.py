"""Lab season replay: change month N onward, see both timelines; nothing is saved."""
from __future__ import annotations

from test_season_api import BASE, count, path, play, play_all, start


def replay(client, headers, run_id, from_month, decisions):
    return client.post(f"{BASE}/lab/season-replay", json={"run_id": run_id, "from_month": from_month,
                                                          "decisions": decisions}, headers=headers)


def test_replay_keeps_months_before_n(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    play_all(client, baya_headers, run_id, "learning")
    out = replay(client, baya_headers, run_id, 5, path("safe")[4:])
    assert out.status_code == 200, out.json()
    body = out.json()
    assert body["saved"] is False and body["from_month"] == 5
    orig, new = body["original"]["months"], body["replay"]["months"]
    assert len(orig) == 12 and len(new) == 12
    strip = lambda rows: [{k: v for k, v in r.items() if k not in ("tags", "flags")} for r in rows]  # noqa: E731
    assert strip(orig[:4]) == strip(new[:4])
    assert new[4]["option_id"] == "buy_used" and orig[4]["option_id"] == "phone_instalments"
    hl = body["highlight"]
    assert hl["metric"] == "lowest_balance" and hl["goal"] == "max"
    assert hl["values"] == [body["original"]["summary"]["lowest_balance"], body["replay"]["summary"]["lowest_balance"]]


def test_replay_may_cover_only_some_months(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    play_all(client, baya_headers, run_id, "safe", upto=6)
    body = replay(client, baya_headers, run_id, 3, path("learning")[2:4]).json()
    assert len(body["original"]["months"]) == 6 and len(body["replay"]["months"]) == 4


def test_replay_saves_nothing(client, baya_headers):
    from autonomy.models import Attempt, CapabilityEvidence, Prediction, SeasonRun

    run_id = start(client, baya_headers).json()["run_id"]
    play_all(client, baya_headers, run_id, "safe", upto=4)
    before = [count(m) for m in (Attempt, CapabilityEvidence, Prediction, SeasonRun)]
    view = client.get(f"{BASE}/season-runs/{run_id}", headers=baya_headers).json()
    replay(client, baya_headers, run_id, 2, path("learning")[1:4])
    assert [count(m) for m in (Attempt, CapabilityEvidence, Prediction, SeasonRun)] == before
    assert client.get(f"{BASE}/season-runs/{run_id}", headers=baya_headers).json() == view


def test_replay_refused_on_independent(client, baya_headers, monkeypatch):
    from autonomy.content import get_season

    monkeypatch.setattr(get_season("baya_season"), "independent", True)
    run_id = start(client, baya_headers).json()["run_id"]
    play(client, baya_headers, run_id, 1, path("safe")[0])
    r = replay(client, baya_headers, run_id, 1, path("safe")[:1])
    assert r.status_code == 403 and r.json()["detail"]["code"] == "independent_challenge"


def test_replay_other_user_404(client, baya_headers, amine_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    play(client, baya_headers, run_id, 1, path("safe")[0])
    assert replay(client, amine_headers, run_id, 1, path("safe")[:1]).status_code == 404


def test_replay_from_unplayed_month_422(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    play(client, baya_headers, run_id, 1, path("safe")[0])
    r = replay(client, baya_headers, run_id, 2, path("safe")[1:3])
    assert r.status_code == 422 and r.json()["detail"]["code"] == "invalid_month"


def test_replay_bad_decisions_422(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    play_all(client, baya_headers, run_id, "safe", upto=2)
    r = replay(client, baya_headers, run_id, 1, [{"option_id": "nope", "set_aside": "0"}])
    assert r.status_code == 422 and r.json()["detail"]["code"] == "invalid_decision"
    r = replay(client, baya_headers, run_id, 1, [{"option_id": "wait_door", "set_aside": "-5"}])
    assert r.status_code == 422 and r.json()["detail"]["code"] == "invalid_amount"
    too_many = path("safe") + [path("safe")[0]]
    assert replay(client, baya_headers, run_id, 1, too_many).status_code == 422
