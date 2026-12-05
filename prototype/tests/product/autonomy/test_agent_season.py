"""Mentor beside the Season: user-scoped season tools, mistake patterns, what_if on a season, assisted months."""
from __future__ import annotations

from test_season_api import BASE, path, play, play_all, start


def tools_by_name(session, user_id, ctx=None):
    from autonomy.agent.tools import build_tools

    return {t.name: t for t in build_tools(session, user_id, ctx if ctx is not None else {})}


def test_tools_allowlist_includes_season_tools(session):
    names = set(tools_by_name(session, "baya"))
    assert {"get_season_run", "get_my_mistake_patterns"} <= names


def test_get_season_run_user_scoped(client, session, baya_headers, amine_headers):
    run_id = start(client, amine_headers).json()["run_id"]
    out = tools_by_name(session, "baya")["get_season_run"].invoke({"run_id": run_id})
    assert "not_found" in str(out) and "Baya" not in str(out)


def test_get_season_run_humanises_and_hides_answers(client, session, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    play(client, baya_headers, run_id, 1, path("safe")[0])
    out = tools_by_name(session, "baya")["get_season_run"].invoke({"run_id": run_id})
    assert out["past"][0]["balance"] == "230.000 DT" and out["past"][0]["reserve"] == "450.000 DT"
    assert out["current_card"]["income"] == "900.000 DT" and out["data_label"] == "fictional"
    assert "check_paths" not in str(out) and "hints" not in out["current_card"]
    assert "Le Ramadan" not in str(out)  # unplayed months' content is never sent to the model


def test_get_my_mistake_patterns(client, session, baya_headers):
    for _ in range(2):
        run_id = start(client, baya_headers).json()["run_id"]
        play_all(client, baya_headers, run_id, "learning")
    out = tools_by_name(session, "baya")["get_my_mistake_patterns"].invoke({})
    first = out["patterns"][0]
    assert first["attempts"] == 2 and first["rule_lesson_id"] and first["text"]
    assert all(isinstance(m, str) for m in first["months"])  # month names, not numbers to compute with


def test_what_if_season_matches_replay(client, session, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    play_all(client, baya_headers, run_id, "learning", upto=6)
    tool = tools_by_name(session, "baya")["what_if"]
    out = tool.invoke({"scenario_id": "baya_season", "season_run_id": run_id, "from_month": 5,
                       "decisions": {"months": path("safe")[4:6]}})
    replay = client.post(f"{BASE}/lab/season-replay", json={"run_id": run_id, "from_month": 5,
                                                            "decisions": path("safe")[4:6]},
                         headers=baya_headers).json()
    assert out["saved"] is False
    assert out["replay"]["summary"]["lowest_balance"] == f"{replay['replay']['summary']['lowest_balance'] / 1000:.3f} DT"
    assert out["original"]["summary"]["shortfall_months"] == replay["original"]["summary"]["shortfall_months"]


def test_what_if_season_other_user_refused(client, session, amine_headers):
    run_id = start(client, amine_headers).json()["run_id"]
    play(client, amine_headers, run_id, 1, path("safe")[0])
    out = tools_by_name(session, "baya")["what_if"].invoke({"scenario_id": "baya_season", "season_run_id": run_id,
                                                            "from_month": 1, "decisions": {"months": path("safe")[:1]}})
    assert "not_found" in str(out)


def test_mentor_marks_month_assisted(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    r = client.post(f"{BASE}/mentor/chat", json={"message": "aide", "season_run_id": run_id}, headers=baya_headers)
    assert r.status_code == 200, r.text
    assert client.get(f"{BASE}/season-runs/{run_id}", headers=baya_headers).json()["assisted_months"] == [1]


def test_mentor_on_other_users_run_404(client, baya_headers, amine_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    r = client.post(f"{BASE}/mentor/chat", json={"message": "aide", "season_run_id": run_id}, headers=amine_headers)
    assert r.status_code == 404


def test_mentor_refused_on_independent_run_403(client, baya_headers, monkeypatch):
    from autonomy.content import get_season

    monkeypatch.setattr(get_season("baya_season"), "independent", True)
    run_id = start(client, baya_headers).json()["run_id"]
    r = client.post(f"{BASE}/mentor/chat", json={"message": "aide", "season_run_id": run_id}, headers=baya_headers)
    assert r.status_code == 403 and r.json()["detail"]["code"] == "independent_challenge"


def test_prompt_has_pattern_and_no_bad_choice_rules():
    from autonomy.agent.prompts import system_prompt

    p = system_prompt("fr", "reflect", season_run_id="r-1")
    assert "get_my_mistake_patterns" in p and "get_season_run" in p and "r-1" in p
    assert "never call a choice bad" in p.lower() and "family" in p.lower()


def test_season_plays_fully_without_mentor(client, baya_headers):
    run_id = start(client, baya_headers).json()["run_id"]
    assert play_all(client, baya_headers, run_id)["completed"] is True
    r = client.post(f"{BASE}/mentor/chat", json={"message": "explique", "mode": "reflect", "season_run_id": run_id},
                    headers=baya_headers)
    assert r.status_code == 200 and r.json()["text"]
