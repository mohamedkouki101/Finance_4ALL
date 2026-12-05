"""The vision's five dimensions, migration aut_003 and progression-v2 (prediction route to DISCOVER)."""
from __future__ import annotations

import re
from pathlib import Path

NEW = ("knowledge", "decision_making", "planning", "risk_awareness", "confidence_independence")
OLD = ("awareness", "risk_management", "independent_judgment")
MIGRATION = Path(__file__).resolve().parents[3] / "database" / "migrations" / "aut_003_season.sql"


def test_dimensions_are_the_vision_five():
    from autonomy.models import DIMENSIONS

    assert DIMENSIONS == NEW


def test_content_uses_only_new_ids():
    from autonomy.content import load_content

    bundle = load_content()
    used = set()
    for lesson in bundle.lessons.values():
        used |= set(lesson.dimensions)
    for item in bundle.items.values():
        used.add(item.dimension)
    for scenario in bundle.scenarios.values():
        used |= set(scenario.dimensions)
    for season in bundle.seasons.values():
        used |= set(season.dimensions)
    assert used <= set(NEW)


def test_ui_labels_use_new_ids():
    core = (Path(__file__).resolve().parents[3] / "backend" / "product_services" / "autonomy" / "web" / "js"
            / "core.js").read_text(encoding="utf-8")
    assert all(d in core for d in NEW)
    assert not any(re.search(r"(?<![\w])" + d + ":", core) for d in OLD)


def _evidence(session, layer: str, passed: bool = True, dimension: str = "planning", content_id: str = "x"):
    from autonomy.evidence import record_evidence
    from autonomy.models import Attempt

    attempt = Attempt(user_id="baya", kind="season", content_id=content_id, status="open")
    session.add(attempt)
    session.commit()
    return record_evidence(session, user_id="baya", attempt_id=attempt.id, content_id=content_id,
                           dimension=dimension, layer=layer, passed=passed, score=1.0 if passed else 0.0,
                           independent=True, hints_used=0)


def test_prediction_evidence_reaches_discover(session):
    from autonomy.progression import current_stages, get_progress

    _evidence(session, "prediction")
    assert current_stages(session, "baya")["planning"] == "discover"
    assert get_progress(session, "baya")["history"][0]["rule_version"] == "progression-v2"


def test_failed_prediction_does_not_discover(session):
    from autonomy.progression import current_stages

    _evidence(session, "prediction", passed=False)
    assert current_stages(session, "baya")["planning"] == "none"


def test_prediction_does_not_count_for_apply(session):
    from autonomy.progression import current_stages

    _evidence(session, "prediction")
    _evidence(session, "prediction", content_id="y")
    _evidence(session, "application", content_id="z")
    assert current_stages(session, "baya")["planning"] == "discover"


def test_migration_003_mentions_every_new_table_and_rename():
    sql = MIGRATION.read_text(encoding="utf-8")
    for table in ("aut_season_runs", "aut_predictions", "aut_self_checks"):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in sql
    assert "ADD COLUMN IF NOT EXISTS detail" in sql
    for old, new in zip(OLD, ("knowledge", "risk_awareness", "confidence_independence")):
        assert f"'{old}'" in sql and f"'{new}'" in sql
        assert f'"{old}"' in sql  # by_dimension keys inside attempt results
    for table in ("aut_capability_evidence", "aut_capability_stage_history", "aut_recommendations"):
        assert f"UPDATE {table}" in sql


def test_new_tables_exist(session):
    from autonomy.models import Prediction, Recommendation, SeasonRun, SelfCheck

    assert SeasonRun.__tablename__ == "aut_season_runs"
    assert Prediction.__tablename__ == "aut_predictions"
    assert SelfCheck.__tablename__ == "aut_self_checks"
    assert "detail" in Recommendation.__table__.c
