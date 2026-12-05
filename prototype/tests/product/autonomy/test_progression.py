from datetime import timedelta

import pytest


@pytest.fixture
def make_attempt(session):
    from autonomy.models import Attempt

    def _make(content_id="harvest_income", kind="simulation", **kw):
        a = Attempt(user_id=kw.pop("user_id", "baya"), kind=kind, content_id=content_id, status="submitted", **kw)
        session.add(a)
        session.commit()
        return a

    return _make


def ev(session, attempt, dimension="planning", layer="application", passed=True, independent=True, hints=0, score=1.0):
    from autonomy.evidence import record_evidence

    return record_evidence(session, user_id=attempt.user_id, attempt_id=attempt.id, content_id=attempt.content_id,
                           dimension=dimension, layer=layer, passed=passed, score=score,
                           independent=independent, hints_used=hints)


def stage(session, dim="planning", user="baya"):
    from autonomy.progression import current_stages

    return current_stages(session, user)[dim]


def test_no_evidence_is_none(session):
    assert stage(session) == "none"


def test_knowledge_pass_gives_discover(session, make_attempt):
    ev(session, make_attempt("budget_irregular_income", kind="lesson_check"), layer="knowledge")
    assert stage(session) == "discover"


def test_failed_knowledge_stays_none(session, make_attempt):
    ev(session, make_attempt("budget_irregular_income", kind="lesson_check"), layer="knowledge", passed=False)
    assert stage(session) == "none"


def test_application_without_discover_is_not_apply(session, make_attempt):
    ev(session, make_attempt("harvest_income"))
    ev(session, make_attempt("reach_my_goal"))
    assert stage(session) == "none"


def test_one_scenario_twice_is_not_apply(session, make_attempt):
    ev(session, make_attempt("budget_irregular_income", kind="lesson_check"), layer="knowledge")
    ev(session, make_attempt("harvest_income"))
    ev(session, make_attempt("harvest_income"))
    assert stage(session) == "discover"


def test_two_scenarios_gives_apply(session, make_attempt):
    ev(session, make_attempt("budget_irregular_income", kind="lesson_check"), layer="knowledge")
    ev(session, make_attempt("harvest_income"), hints=1, independent=False)
    ev(session, make_attempt("reach_my_goal"))
    assert stage(session) == "apply"


def test_two_hints_do_not_count_for_apply(session, make_attempt):
    ev(session, make_attempt("budget_irregular_income", kind="lesson_check"), layer="knowledge")
    ev(session, make_attempt("harvest_income"), hints=2, independent=False)
    ev(session, make_attempt("reach_my_goal"))
    assert stage(session) == "discover"


def _to_apply(session, make_attempt):
    ev(session, make_attempt("budget_irregular_income", kind="lesson_check"), layer="knowledge")
    ev(session, make_attempt("harvest_income"))
    ev(session, make_attempt("reach_my_goal"))


def test_transfer_assisted_not_master(session, make_attempt):
    _to_apply(session, make_attempt)
    ev(session, make_attempt("olive_season_transfer"), layer="transfer", independent=False)
    assert stage(session) == "apply"


def test_transfer_independent_gives_master(session, make_attempt):
    _to_apply(session, make_attempt)
    ev(session, make_attempt("olive_season_transfer"), layer="transfer")
    assert stage(session) == "master"


def test_stage_never_decreases(session, make_attempt):
    _to_apply(session, make_attempt)
    ev(session, make_attempt("budget_irregular_income", kind="lesson_check"), layer="knowledge", passed=False)
    assert stage(session) == "apply"


def test_stage_change_stores_rule_and_evidence_ids(session, make_attempt):
    from sqlalchemy import select

    from autonomy.models import StageChange

    e = ev(session, make_attempt("budget_irregular_income", kind="lesson_check"), layer="knowledge")
    row = session.scalar(select(StageChange).where(StageChange.user_id == "baya"))
    assert row.rule_version == "progression-v2"
    assert row.from_stage == "none" and row.to_stage == "discover"
    assert row.evidence_ids == [e.id]


def test_compute_stage_is_pure():
    from types import SimpleNamespace

    from autonomy.progression import compute_stage

    def e(layer, content, passed=True, independent=True, hints=0):
        return SimpleNamespace(layer=layer, content_id=content, passed=passed, independent=independent,
                               hints_used=hints, id=f"{layer}-{content}")

    evidence = [e("knowledge", "l1"), e("application", "s1"), e("application", "s2"), e("transfer", "t1")]
    assert compute_stage(evidence)[0] == "master"


def test_progress_baseline_vs_latest(client, baya_headers, session, make_attempt):
    from autonomy.models import utcnow

    pct = lambda p: {d: {"correct": 0, "total": 2, "pct": p} for d in  # noqa: E731
                     ("knowledge", "decision_making", "planning", "risk_awareness", "confidence_independence")}
    make_attempt("baseline_a", kind="assessment", assessment_form="baseline_a", result={"by_dimension": pct(50)},
                 submitted_at=utcnow() - timedelta(days=20))
    make_attempt("baseline_b", kind="assessment", assessment_form="baseline_b", result={"by_dimension": pct(100)},
                 submitted_at=utcnow())
    body = client.get("/api/v1/autonomy/progress", headers=baya_headers).json()
    assert body["baseline"]["planning"] == 50
    assert body["latest"]["planning"] == 100
    assert "assessment_disclaimer" in body
    assert set(body["evidence_counts"]["planning"]) == {"assisted", "independent"}


def test_progress_is_per_user(client, amine_headers, session, make_attempt):
    _to_apply(session, make_attempt)
    body = client.get("/api/v1/autonomy/progress", headers=amine_headers).json()
    assert body["stages"]["planning"] == "none" and body["baseline"] is None
