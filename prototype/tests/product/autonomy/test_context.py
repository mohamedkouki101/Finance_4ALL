from datetime import datetime, timedelta, timezone

import pytest

GOALS = "aut.personalize.savings_goals"


@pytest.fixture
def c4_on(monkeypatch):
    from autonomy import config

    monkeypatch.setenv("AUTONOMY_ENABLE_CONTEXT_C4", "true")
    config.get_settings.cache_clear()


@pytest.fixture
def consented(session):
    from autonomy.consent import grant_consent

    grant_consent(session, "baya", GOALS)


def _goal(**overrides):
    goal = {"goal_id": "g1", "label": "Machine", "target_amount": "900.000", "saved_amount": "240.000",
            "saved_amount_kind": "estimate", "as_of": datetime.now(timezone.utc).isoformat(),
            "source": "savings_goals", "simulated": True}
    goal.update(overrides)
    return goal


def test_no_consent_raises_no_consent(session, c4_on):
    from autonomy.context import ContextUnavailable, get_goal_context

    with pytest.raises(ContextUnavailable) as exc:
        get_goal_context(session, "baya", None)
    assert exc.value.reason == "no_consent"


def test_flag_off_raises_not_implemented(session, consented):
    from autonomy.context import ContextUnavailable, get_goal_context

    with pytest.raises(ContextUnavailable) as exc:
        get_goal_context(session, "baya", None)
    assert exc.value.reason == "not_implemented"


def test_provider_missing_raises_not_implemented(session, consented, c4_on):
    from autonomy.context import ContextUnavailable, get_goal_context, set_provider

    set_provider("c4", None)
    with pytest.raises(ContextUnavailable) as exc:
        get_goal_context(session, "baya", None)
    assert exc.value.reason == "not_implemented"


def test_provider_values_labelled_platform(session, consented, c4_on):
    from autonomy.context import get_goal_context, set_provider

    set_provider("c4", lambda user_id: [_goal()])
    ctx = get_goal_context(session, "baya", None)
    assert ctx["target"].value == 900000 and ctx["target"].origin == "platform"
    assert ctx["saved"].source == "savings_goals" and ctx["saved"].stale is False
    set_provider("c4", None)


def test_provider_null_saved_amount_stays_none(session, consented, c4_on):
    from autonomy.context import get_goal_context, set_provider

    set_provider("c4", lambda user_id: [_goal(saved_amount=None)])
    assert get_goal_context(session, "baya", None)["saved"].value is None
    set_provider("c4", None)


def test_stale_as_of_flagged(session, consented, c4_on):
    from autonomy.context import get_goal_context, set_provider

    old = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()
    set_provider("c4", lambda user_id: [_goal(as_of=old)])
    assert get_goal_context(session, "baya", None)["target"].stale is True
    set_provider("c4", None)


def test_empty_goal_list_is_no_data(session, consented, c4_on):
    from autonomy.context import ContextUnavailable, get_goal_context, set_provider

    set_provider("c4", lambda user_id: [])
    with pytest.raises(ContextUnavailable) as exc:
        get_goal_context(session, "baya", None)
    assert exc.value.reason == "no_data"
    set_provider("c4", None)


def test_provider_exception_becomes_unavailable(session, consented, c4_on):
    from autonomy.context import ContextUnavailable, get_goal_context, set_provider

    def boom(user_id):
        raise ConnectionError("down")

    set_provider("c4", boom)
    with pytest.raises(ContextUnavailable) as exc:
        get_goal_context(session, "baya", None)
    assert exc.value.reason == "unavailable"
    set_provider("c4", None)


def test_user_entered_and_fictional_helpers():
    from autonomy.context import fictional, user_entered

    assert user_entered(5).origin == "user_entered"
    assert fictional(5).origin == "fictional" and fictional(5).source is None
