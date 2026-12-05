"""Mistake tags from Lab play, and reco-v3: a pattern seen in >= 2 distinct Lab attempts among the last 10."""
from __future__ import annotations

from test_season_api import BASE, path, play, play_all, start


def recos(client, headers):
    return client.get(f"{BASE}/recommendations", headers=headers).json()


def pattern_recos(client, headers):
    return [r for r in recos(client, headers) if r["reason_code"] == "mistake_pattern"]


def submit_harvest(client, headers, reasons):
    sim = client.post(f"{BASE}/simulations", json={"scenario_id": "harvest_income"}, headers=headers).json()
    return client.post(f"{BASE}/simulations/{sim['simulation_id']}/submit",
                       json={"decisions": {"monthly_spend": "150.000"}, "reason_ids": reasons}, headers=headers).json()


def learning_run(client, headers):
    run_id = start(client, headers).json()["run_id"]
    play_all(client, headers, run_id, "learning")
    return run_id


def test_catalogue_integrity():
    from autonomy.content import load_content

    bundle = load_content()
    for m in bundle.mistakes.values():
        assert m.rule_lesson_id in bundle.lessons and m.replay_scenario_id in bundle.scenarios
        assert m.text.fr and m.text.ar and "{months}" in m.observed.fr


def test_simulation_result_carries_reason_tags(client, baya_headers):
    result = submit_harvest(client, baya_headers, ["spend_while_have"])
    assert result["mistake_tags"] == [{"tag": "good_month_illusion", "months": []}]
    assert submit_harvest(client, baya_headers, [])["mistake_tags"] == []


def test_reco_fires_at_two_distinct_attempts(client, baya_headers):
    submit_harvest(client, baya_headers, ["spend_while_have"])
    assert pattern_recos(client, baya_headers) == []
    submit_harvest(client, baya_headers, ["spend_while_have"])
    rows = pattern_recos(client, baya_headers)
    assert [(r["kind"], r["target_id"]) for r in rows] == [("lesson", "budget_irregular_income"),
                                                           ("scenario", "harvest_income")]
    assert len(rows[0]["trigger_ids"]) == 2 and rows[0]["detail"]["fr"] and rows[0]["detail"]["ar"]
    assert rows[0]["rule_version"] == "reco-v3"


def test_reco_not_at_one_attempt(client, baya_headers):
    learning_run(client, baya_headers)
    assert pattern_recos(client, baya_headers) == []


def test_two_runs_fire_and_name_months(client, baya_headers):
    learning_run(client, baya_headers)
    learning_run(client, baya_headers)
    rows = pattern_recos(client, baya_headers)
    assert rows and rows[0]["kind"] == "lesson"
    detail = rows[0]["detail"]
    assert any(month in detail["fr"].lower() for month in ("juin", "juillet", "août", "septembre", "octobre",
                                                          "novembre", "décembre", "janvier", "février", "mars",
                                                          "avril", "mai"))


def test_one_run_counts_once_even_with_many_months(client, baya_headers, session):
    from autonomy.mistakes import mistake_patterns

    learning_run(client, baya_headers)
    patterns = {p["tag"]: p for p in mistake_patterns(session, "baya")}
    assert patterns["empty_reserve_at_event"]["attempts"] == 1
    assert len(patterns["empty_reserve_at_event"]["months"]) == 6


def test_in_progress_runs_and_previews_do_not_count(client, baya_headers):
    learning_run(client, baya_headers)
    run_id = start(client, baya_headers).json()["run_id"]
    play_all(client, baya_headers, run_id, "learning", upto=11)
    client.post(f"{BASE}/lab/season-replay", json={"run_id": run_id, "from_month": 1,
                                                   "decisions": path("learning")[:11]}, headers=baya_headers)
    client.post(f"{BASE}/lab/preview", json={"scenario_id": "harvest_income",
                                             "decisions": {"monthly_spend": "300.000"}}, headers=baya_headers)
    assert pattern_recos(client, baya_headers) == []


def test_only_last_10_lab_attempts(client, baya_headers):
    for _ in range(2):
        submit_harvest(client, baya_headers, ["spend_while_have"])
    for _ in range(9):
        submit_harvest(client, baya_headers, [])
    assert pattern_recos(client, baya_headers) == []


def _tags_at(client, headers, decisions, month):
    run_id = start(client, headers).json()["run_id"]
    for m, body in enumerate(decisions, start=1):
        play(client, headers, run_id, m, body)
    view = client.get(f"{BASE}/season-runs/{run_id}", headers=headers).json()
    return view["past"][month - 1]["tags"]


def test_family_option_tagged_only_when_essentials_uncovered(client, baya_headers):
    learning = path("learning")[:6]
    assert "help_not_planned" in _tags_at(client, baya_headers, learning, 3)
    safe = path("safe")[:6]
    safe[2] = {"option_id": "give_asked", "set_aside": "200.000"}
    assert _tags_at(client, baya_headers, safe, 3) == []


def test_why_names_months_not_person(client, baya_headers):
    learning_run(client, baya_headers)
    learning_run(client, baya_headers)
    for r in pattern_recos(client, baya_headers):
        text = r["detail"]["fr"].lower()
        assert "vous êtes" not in text and "tu es" not in text and "mauvais" not in text


def test_observed_text_formats_months():
    from autonomy.mistakes import observed_text

    text = observed_text("empty_reserve_at_event", "baya_season", [4, 9])
    assert "septembre et février" in text.fr and "سبتمبر" in text.ar
    plain = observed_text("good_month_illusion", None, [])
    assert "{months}" not in plain.fr and "{months}" not in plain.ar
