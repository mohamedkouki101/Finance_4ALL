"""Dev-only demo alerts (notifications.dev_seed): synthetic, idempotent, never on top of real activity."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select

NOW = datetime.fromisoformat("2026-12-06T12:00:00+01:00")


def _notifications(session, user):
    from notifications.models import Notification

    return session.scalars(select(Notification).where(Notification.user_id == user)).all()


def test_seed_fills_the_inbox_through_the_real_rules(session):
    from notifications.dev_seed import seed_dev_alerts
    from notifications.models import RiskAssessment

    assert seed_dev_alerts(session, ["baya"], now=NOW) == 1

    notes = _notifications(session, "baya")
    types = {n.type for n in notes}
    assert "threshold_reached" in types          # weekly budget and the large single expense
    assert "security_alert" in types             # the purchase from an unknown phone, unanswered
    assert all(n.simulated for n in notes)
    assert all((n.source_txn_id or "").startswith("dev-seed-baya-") for n in notes if n.source_txn_id)
    pending = session.scalars(select(RiskAssessment).where(RiskAssessment.user_id == "baya")).all()
    assert any(a.risk_level in ("medium", "high") for a in pending)


def test_every_alert_is_in_the_past(session):
    from notifications.dev_seed import seed_dev_alerts
    from notifications.models import ObservedSpending

    seed_dev_alerts(session, ["baya"], now=NOW)
    events = session.scalars(select(ObservedSpending).where(ObservedSpending.user_id == "baya")).all()
    now_utc = NOW.astimezone(timezone.utc).replace(tzinfo=None)  # stored naive, in UTC
    assert events and all(e.occurred_at <= now_utc for e in events)


def test_seeding_twice_adds_nothing(session):
    from notifications.dev_seed import seed_dev_alerts
    from notifications.models import Notification

    seed_dev_alerts(session, ["baya"], now=NOW)
    first = session.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == "baya"))
    assert seed_dev_alerts(session, ["baya"], now=NOW) == 0
    again = session.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == "baya"))
    assert first == again and first > 0


def test_never_seeds_a_user_who_already_has_activity(session, ev):
    from notifications import handle_transaction_event
    from notifications.dev_seed import seed_dev_alerts

    handle_transaction_event(ev(user_id="amine"), session)
    before = len(_notifications(session, "amine"))
    assert seed_dev_alerts(session, ["amine"], now=NOW) == 0
    assert len(_notifications(session, "amine")) == before
