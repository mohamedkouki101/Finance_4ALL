"""Fixes from the whole-branch review (each reproduces a finding first)."""
from __future__ import annotations

from test_season_api import BASE, path, play, play_all, start


def test_completed_run_debrief_stable_after_content_edit(client, baya_headers, monkeypatch):
    """Finding 1: a completed run is read from what was stored, never re-run on edited content."""
    from autonomy.content import get_season

    run_id = start(client, baya_headers).json()["run_id"]
    stored = play_all(client, baya_headers, run_id, "learning")["debrief"]
    season = get_season("baya_season")
    monkeypatch.setattr(season, "version", season.version + 1)
    monkeypatch.setattr(season.months[4], "essentials", 0)
    renamed = season.months[0].event.options[0]
    monkeypatch.setattr(renamed, "id", "renamed_option")
    r = client.get(f"{BASE}/season-runs/{run_id}", headers=baya_headers)
    assert r.status_code == 200, r.text
    assert r.json()["debrief"] == stored


def test_good_month_illusion_needs_cash_left_and_no_shortfall():
    """Finding 2: a month that was itself short, or whose cash all went to repaying family, is not flagged."""
    from autonomy.simulation.engines import season

    def month(income, fixed, ess=0):
        return {"income": income, "fixed_costs": fixed, "essentials": ess,
                "event": {"id": "e", "moment": False, "options": [{"id": "none"}]}}

    dec = lambda n: {"months": [{"option_id": "none", "set_aside": 0}] * n}  # noqa: E731
    # m1 short (40), m2 income 100 all goes to repaying family (balance 0), m3 short again.
    p = {"opening_balance": 0, "opening_reserve": 0,
         "months": [month(0, 40), month(100, 60), month(0, 30)]}
    out = season.run(p, dec(3))
    assert out["months"][1]["family_repaid"] == 40 and out["months"][1]["balance"] == 0
    assert "good_month_illusion" not in out["months"][1]["flags"]
    # a month with its own shortfall is never a "good month"
    p2 = {"opening_balance": 0, "opening_reserve": 0, "months": [month(50, 80), month(0, 30)]}
    assert "good_month_illusion" not in season.run(p2, dec(2))["months"][0]["flags"]
    # still fires when cash was left and nothing was set aside
    p3 = {"opening_balance": 0, "opening_reserve": 0, "months": [month(150, 100), month(0, 100)]}
    assert season.run(p3, dec(2))["months"][0]["flags"] == ["good_month_illusion"]


def test_mentor_on_a_played_month_does_not_mark_the_next(client, baya_headers):
    """Finding 3: reflecting on the month just played must not mark the unseen next month as assisted."""
    run_id = start(client, baya_headers).json()["run_id"]
    play(client, baya_headers, run_id, 1, path("safe")[0])
    r = client.post(f"{BASE}/mentor/chat", json={"message": "pourquoi ?", "mode": "reflect", "season_run_id": run_id,
                                                 "season_month": 1}, headers=baya_headers)
    assert r.status_code == 200, r.text
    assert client.get(f"{BASE}/season-runs/{run_id}", headers=baya_headers).json()["assisted_months"] == []
    client.post(f"{BASE}/mentor/chat", json={"message": "aide", "season_run_id": run_id, "season_month": 2},
                headers=baya_headers)
    assert client.get(f"{BASE}/season-runs/{run_id}", headers=baya_headers).json()["assisted_months"] == [2]


def test_ui_sends_the_month_it_shows():
    from pathlib import Path

    web = Path(__file__).resolve().parents[3] / "backend" / "product_services" / "autonomy" / "web" / "js"
    assert "season_month" in (web / "mentor.js").read_text(encoding="utf-8")
    assert "shownMonth" in (web / "season.js").read_text(encoding="utf-8")


def test_lab_ui_asks_scenario_prediction_before_preview():
    """Finding 4: the Lab must ask the scenario's prediction and send prediction_answer with the submit."""
    import re
    from pathlib import Path

    web = Path(__file__).resolve().parents[3] / "backend" / "product_services" / "autonomy" / "web" / "js"
    lab = (web / "lab.js").read_text(encoding="utf-8")
    assert "prediction_answer" in lab and "sim.prediction" in lab and "previewAfterPredict" in lab
    core = (web / "core.js").read_text(encoding="utf-8")
    for key in ("previewAfterPredict", "predLock", "predMonth"):
        assert len(re.findall(rf"\b{key}:", core)) >= 2, key


def _legacy_attempt(session, content_id="purchase_phone"):
    from autonomy.models import Attempt, utcnow

    a = Attempt(user_id="baya", kind="simulation", content_id=content_id, status="submitted", submitted_at=utcnow(),
                result={"scenario_id": content_id, "reasons_score": 1, "passed": False, "outputs": {}})
    session.add(a)
    session.commit()
    return a


def test_report_survives_attempts_on_removed_content(client, baya_headers, session):
    """Finding 5: history migrated by aut_003 may point at removed scenarios; the report must not 500."""
    _legacy_attempt(session)
    r = client.get(f"{BASE}/report", headers=baya_headers)
    assert r.status_code == 200, r.text


def test_recent_results_skip_removed_content(session):
    from autonomy import results

    _legacy_attempt(session)
    assert results.recent_results(session, "baya", "any", 3, "fr") == []


def test_migration_expires_recommendations_to_removed_content():
    from pathlib import Path

    sql = (Path(__file__).resolve().parents[3] / "database" / "migrations" / "aut_003_season.sql").read_text(encoding="utf-8")
    assert "SET status = 'expired'" in sql
    for old in ("purchase_phone", "phone_seller_offer_transfer", "budget_irregular_income", "saving_goals"):
        assert f"'{old}'" in sql, old
