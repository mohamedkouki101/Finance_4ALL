"""I1: two requests racing on the same attempt record evidence once.

The racer is a second DB session that loaded the attempt while it was still open (what a concurrent
request sees), then submits after the first request already committed.
"""
from sqlalchemy import func, select

BASE = "/api/v1/autonomy"


def evidence_count(_session=None):
    """Counted in a fresh session: a long-lived one can hold an older SQLite read snapshot."""
    from autonomy.db import session_scope
    from autonomy.models import CapabilityEvidence

    with session_scope() as fresh:
        return fresh.scalar(select(func.count()).select_from(CapabilityEvidence))


def test_stale_simulation_submit_replays(client, baya_headers, session):
    from autonomy.db import session_scope
    from autonomy.models import Attempt, SimulationSession
    from autonomy.simulation.service import submit_simulation

    sim = client.post(f"{BASE}/simulations", json={"scenario_id": "harvest_income"}, headers=baya_headers).json()
    body = {"decisions": {"monthly_spend": "150.000"}, "reason_ids": []}
    with session_scope() as racer:
        stale = racer.get(SimulationSession, sim["simulation_id"])
        held = racer.get(Attempt, stale.attempt_id)  # loaded while open (held: the identity map is weak)
        assert held.status == "open"
        first = client.post(f"{BASE}/simulations/{sim['simulation_id']}/submit", json=body,
                            headers=baya_headers | {"Idempotency-Key": "k-sim"})
        assert first.status_code == 200
        second = submit_simulation(racer, "baya", sim["simulation_id"], body["decisions"], [], "k-sim")
    assert second == first.json()
    assert evidence_count(session) == 2  # planning + awareness, once


def test_stale_assessment_submit_replays(client, baya_headers, session):
    from autonomy.assessment import submit_assessment
    from autonomy.content import get_form, get_item
    from autonomy.db import session_scope
    from autonomy.models import Attempt

    a = client.post(f"{BASE}/assessments", json={"form": "baseline_a"}, headers=baya_headers).json()
    answers = {i: get_item(i).answer for i in get_form("baseline_a").item_ids}
    with session_scope() as racer:
        held = racer.get(Attempt, a["attempt_id"])  # noqa: F841 — keeps the stale copy in the identity map
        first = client.post(f"{BASE}/assessments/{a['attempt_id']}/submit", json={"answers": answers},
                            headers=baya_headers | {"Idempotency-Key": "k-as"})
        assert first.status_code == 200
        second = submit_assessment(racer, "baya", a["attempt_id"], answers, "k-as")
    assert second == first.json()
    assert evidence_count(session) == 5


def test_stale_submit_with_other_key_is_409(client, baya_headers, session):
    import pytest
    from fastapi import HTTPException

    from autonomy.assessment import submit_assessment
    from autonomy.content import get_form, get_item
    from autonomy.db import session_scope
    from autonomy.models import Attempt

    a = client.post(f"{BASE}/assessments", json={"form": "baseline_a"}, headers=baya_headers).json()
    answers = {i: get_item(i).answer for i in get_form("baseline_a").item_ids}
    with session_scope() as racer:
        held = racer.get(Attempt, a["attempt_id"])  # noqa: F841 — keeps the stale copy in the identity map
        client.post(f"{BASE}/assessments/{a['attempt_id']}/submit", json={"answers": answers}, headers=baya_headers)
        with pytest.raises(HTTPException) as exc:
            submit_assessment(racer, "baya", a["attempt_id"], answers, "k-other")
    assert exc.value.status_code == 409
    assert evidence_count(session) == 5


def test_lesson_check_racing_same_key_replays(client, baya_headers, session, monkeypatch):
    """Both requests miss the key lookup; the unique key then decides, and the loser replays."""
    from autonomy import learning
    from autonomy.content import get_item, get_lesson
    from autonomy.db import session_scope

    lesson = get_lesson("budget_irregular_income")
    answers = {i: get_item(i).answer for i in lesson.check_item_ids}
    first = client.post(f"{BASE}/lessons/{lesson.id}/check", json={"answers": answers},
                        headers=baya_headers | {"Idempotency-Key": "k-lc"})
    assert first.status_code == 200
    before = evidence_count(session)

    real = learning._previous_check
    misses = iter([True])
    monkeypatch.setattr(learning, "_previous_check",
                        lambda s, u, k: None if next(misses, False) else real(s, u, k))
    with session_scope() as racer:
        second = learning.submit_lesson_check(racer, "baya", lesson.id, answers, "k-lc")
    assert second == first.json()
    assert evidence_count(session) == before
