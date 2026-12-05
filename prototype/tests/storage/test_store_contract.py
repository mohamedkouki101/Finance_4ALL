"""B1 — every store behaves the same in memory and in PostgreSQL.

PostgreSQL tests run when FINFORALL_TEST_DATABASE_URL is set (CI sets it); otherwise they are skipped.
They wipe the FINFORALL tables, so never point this at a database you care about.
"""
import os
from datetime import date, datetime, timezone

import pytest

from api_gateway.app.middleware.idempotency import IdempotencyConflict, IdempotencyStore
from product_services.consents.store import INSURANCE_PERSONALIZATION, ConsentStore
from product_services.insurance.store import FeedbackStore, SuggestionRecord, SuggestionStore

PG_URL = os.environ.get("FINFORALL_TEST_DATABASE_URL")


def _pg_stores():
    from storage.db import Database
    from storage.migrate import migrate
    from storage.pg import PgConsentStore, PgFeedbackStore, PgIdempotencyStore, PgSuggestionStore

    db = Database(PG_URL)
    migrate(db)
    db.wipe_app_tables()
    return PgConsentStore(db), PgSuggestionStore(db), PgFeedbackStore(db), PgIdempotencyStore(db)


@pytest.fixture(params=["memory", "postgres"])
def stores(request):
    if request.param == "memory":
        return ConsentStore(), SuggestionStore(), FeedbackStore(), IdempotencyStore()
    if not PG_URL:
        pytest.skip("FINFORALL_TEST_DATABASE_URL not set")
    return _pg_stores()


def record(user="baya", product="accident_travel"):
    return SuggestionRecord(user, product, "transport", "fit-rules-v1+x", 5, 60, ("t1", "t2"),
                            datetime(2026, 12, 5, tzinfo=timezone.utc))


# --- consents ---------------------------------------------------------------------

def test_consent_defaults_to_not_granted(stores):
    consents = stores[0]
    assert consents.is_granted("baya", INSURANCE_PERSONALIZATION) is False
    assert [c.granted for c in consents.list("baya")] == [False, False]


def test_grant_and_withdraw_keep_timestamps(stores):
    consents = stores[0]
    granted = consents.set("baya", INSURANCE_PERSONALIZATION, True)
    assert granted.granted and granted.granted_at is not None
    withdrawn = consents.set("baya", INSURANCE_PERSONALIZATION, False)
    assert not withdrawn.granted and withdrawn.withdrawn_at is not None
    assert withdrawn.granted_at == granted.granted_at


def test_withdraw_calls_the_listeners(stores):
    consents, calls = stores[0], []
    consents.on_withdraw(INSURANCE_PERSONALIZATION, calls.append)
    consents.set("baya", INSURANCE_PERSONALIZATION, True)
    consents.set("baya", INSURANCE_PERSONALIZATION, False)
    assert calls == ["baya"]


def test_consents_are_per_user(stores):
    consents = stores[0]
    consents.set("baya", INSURANCE_PERSONALIZATION, True)
    assert consents.is_granted("producer", INSURANCE_PERSONALIZATION) is False


# --- suggestions --------------------------------------------------------------------

def test_suggestions_round_trip_and_delete_per_user(stores):
    suggestions = stores[1]
    suggestions.add(record("baya"))
    suggestions.add(record("producer", "agricultural"))
    got = suggestions.for_user("baya")
    assert got == [record("baya")]
    suggestions.delete_user("baya")
    assert suggestions.for_user("baya") == []
    assert len(suggestions.for_user("producer")) == 1


# --- feedback -----------------------------------------------------------------------

def test_feedback_set_replace_reset_delete(stores):
    feedback = stores[2]
    feedback.set("baya", "accident_travel", "useful", date(2026, 12, 1))
    feedback.set("baya", "accident_travel", "not_for_me", date(2026, 12, 5))
    assert feedback.for_user("baya")["accident_travel"].value == "not_for_me"
    assert feedback.for_user("baya")["accident_travel"].given_on == date(2026, 12, 5)
    feedback.set("baya", "device", "useful", date(2026, 12, 5))
    feedback.reset("baya", "device")
    assert set(feedback.for_user("baya")) == {"accident_travel"}
    feedback.delete_user("baya")
    assert feedback.for_user("baya") == {}


# --- idempotency --------------------------------------------------------------------

def test_idempotency_runs_once_and_detects_conflicts(stores):
    idem, calls = stores[3], []
    run = lambda: calls.append(1) or {"n": len(calls)}
    assert idem.run("baya", "k", {"a": 1}, run) == {"n": 1}
    assert idem.run("baya", "k", {"a": 1}, run) == {"n": 1}
    assert len(calls) == 1
    with pytest.raises(IdempotencyConflict):
        idem.run("baya", "k", {"a": 2}, run)
    assert idem.run("producer", "k", {"a": 2}, run) == {"n": 2}
