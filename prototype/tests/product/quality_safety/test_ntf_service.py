"""Core behaviour: receipts, thresholds, idempotency, failure isolation."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select


def _notifs(session, user="baya"):
    from notifications.models import Notification

    session.expire_all()
    return session.scalars(
        select(Notification).where(Notification.user_id == user).order_by(Notification.created_at)
    ).all()


def _add_threshold(session, **kw):
    from notifications.models import SpendingThreshold

    t = SpendingThreshold(user_id=kw.pop("user_id", "baya"), active=True, **kw)
    session.add(t)
    session.commit()
    return t


def test_completed_debit_creates_receipt_in_french(session, ev):
    from notifications import handle_transaction_event

    res = handle_transaction_event(ev(amount=Decimal("12.500")), session)
    assert res.status == "processed" and res.notifications_created == 1
    (n,) = _notifs(session)
    assert n.type == "transaction_receipt"
    assert "12.500 DT" in n.body and "Ce n'est pas vous" in n.body
    assert n.rule_version == "thresholds-v1" and n.simulated is True and n.source_txn_id
    channels = {d.channel: d.status for d in n.deliveries}
    assert channels == {"in_app": "sent", "push_simulated": "sent"}


def test_duplicate_event_and_duplicate_txn_do_not_duplicate(session, ev):
    from notifications import handle_transaction_event
    from notifications.models import ObservedSpending

    e = ev()
    assert handle_transaction_event(e, session).status == "processed"
    assert handle_transaction_event(e, session).status == "duplicate"
    # same transaction re-emitted under a new event id
    handle_transaction_event(ev(txn_id=e.txn_id, event_id="evt-replay"), session)
    assert len(_notifs(session)) == 1
    assert len(session.scalars(select(ObservedSpending)).all()) == 1


def test_pending_is_silent_failed_says_nothing_debited(session, ev):
    from notifications import handle_transaction_event

    handle_transaction_event(ev(status="pending"), session)
    assert _notifs(session) == []
    handle_transaction_event(ev(status="failed"), session)
    (n,) = _notifs(session)
    assert n.type == "transaction_failed" and "Aucun montant n'a été débité" in n.body


def test_single_transaction_threshold(session, ev):
    from notifications import handle_transaction_event

    _add_threshold(session, kind="single_transaction", amount_millimes=50_000)
    handle_transaction_event(ev(amount=Decimal("49.999")), session)
    handle_transaction_event(ev(amount=Decimal("80.000")), session)
    types = [n.type for n in _notifs(session)]
    assert types.count("threshold_reached") == 1
    alert = [n for n in _notifs(session) if n.type == "threshold_reached"][0]
    assert "80.000 DT" in alert.body and "50.000 DT" in alert.body


def test_weekly_threshold_warns_then_reaches_once(session, ev):
    from notifications import handle_transaction_event

    t = _add_threshold(session, kind="period_total", period="week", amount_millimes=100_000, warn_at_percent=80)
    handle_transaction_event(ev(amount=Decimal("50")), session)  # 50%
    handle_transaction_event(ev(amount=Decimal("35")), session)  # 85% -> warning
    handle_transaction_event(ev(amount=Decimal("5")), session)  # 90% -> no new warning
    handle_transaction_event(ev(amount=Decimal("20")), session)  # 110% -> reached
    handle_transaction_event(ev(amount=Decimal("20")), session)  # still reached, no repeat
    alerts = [(n.type, n.data["percent_used"]) for n in _notifs(session) if n.threshold_id == t.id]
    assert alerts == [("threshold_warning", 85), ("threshold_reached", 110)]
    reached = [n for n in _notifs(session) if n.type == "threshold_reached"][0]
    assert "aucune opération n'est bloquée" in reached.body
    assert reached.data["basis"] == "observed_transactions"


def test_new_week_resets_period(session, ev):
    from notifications import handle_transaction_event

    _add_threshold(session, kind="period_total", period="week", amount_millimes=10_000)
    handle_transaction_event(ev(amount=Decimal("15")), session)
    # Monday 2026-12-07 00:30 Tunis == Sunday 23:30 UTC: belongs to the NEW local week
    handle_transaction_event(ev(amount=Decimal("15"), occurred_at=datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc)), session)
    reached = [n for n in _notifs(session) if n.type == "threshold_reached"]
    assert len(reached) == 2
    assert reached[0].data["period_start"] != reached[1].data["period_start"]


def test_category_threshold_ignores_other_categories(session, ev):
    from notifications import handle_transaction_event

    _add_threshold(session, kind="period_total", period="month", amount_millimes=20_000, category="transport")
    handle_transaction_event(ev(amount=Decimal("30"), category="groceries"), session)
    assert not [n for n in _notifs(session) if n.type.startswith("threshold")]
    handle_transaction_event(ev(amount=Decimal("25"), category="transport"), session)
    assert [n.type for n in _notifs(session) if n.type.startswith("threshold")] == ["threshold_reached"]


def test_reversal_excluded_from_totals(session, ev):
    from notifications import handle_transaction_event

    t = _add_threshold(session, kind="period_total", period="week", amount_millimes=100_000)
    first = ev(amount=Decimal("60"))
    handle_transaction_event(first, session)
    handle_transaction_event(ev(txn_id=first.txn_id, status="reversed", amount=Decimal("60")), session)
    handle_transaction_event(ev(amount=Decimal("60")), session)  # 60, not 120
    assert not [n for n in _notifs(session) if n.threshold_id == t.id]
    assert "transaction_reversed" in [n.type for n in _notifs(session)]


def test_credit_never_counts_as_spending(session, ev):
    from notifications import handle_transaction_event

    _add_threshold(session, kind="period_total", period="day", amount_millimes=1_000)
    handle_transaction_event(ev(direction="credit", txn_type="deposit", amount=Decimal("500")), session)
    (n,) = _notifs(session)
    assert n.type == "transaction_receipt" and "Vous avez reçu" in n.body


def test_arabic_and_preferences_respected(session, ev):
    from notifications import handle_transaction_event
    from notifications.models import NotificationPreference

    session.add(NotificationPreference(user_id="baya", language="ar", transaction_receipts=False,
                                       threshold_alerts=True, push_simulated=False, sms_simulated=True))
    session.commit()
    _add_threshold(session, kind="single_transaction", amount_millimes=5_000)
    handle_transaction_event(ev(amount=Decimal("7")), session)
    (n,) = _notifs(session)  # receipts disabled -> only the threshold alert
    assert n.language == "ar" and "تتجاوز" in n.body
    assert {d.channel for d in n.deliveries} == {"in_app", "sms_simulated"}


def test_channel_failure_never_fails_event_and_is_retryable(session, ev, monkeypatch):
    from notifications import channels, handle_transaction_event, retry_failed_deliveries

    def boom(*_):
        raise ConnectionError("push provider down")

    monkeypatch.setitem(channels.CHANNELS, "push_simulated", boom)
    res = handle_transaction_event(ev(), session)
    assert res.status == "processed"
    (n,) = _notifs(session)
    push = [d for d in n.deliveries if d.channel == "push_simulated"][0]
    assert push.status == "failed" and push.last_error == "ConnectionError"

    monkeypatch.setitem(channels.CHANNELS, "push_simulated", lambda *_: None)
    assert retry_failed_deliveries(session) == {"retried": 1, "sent": 1, "still_failed": 0}


def test_handler_never_raises_and_event_can_be_reprocessed(session, ev, monkeypatch):
    from notifications import handle_transaction_event, process_pending_events, service
    from notifications.models import InboxEvent

    original = service._apply_event
    monkeypatch.setattr(service, "_apply_event", lambda *a: (_ for _ in ()).throw(RuntimeError("db hiccup")))
    e = ev()
    assert handle_transaction_event(e, session).status == "failed"  # no exception reaches the payment flow
    assert session.get(InboxEvent, e.event_id).status == "failed"

    monkeypatch.setattr(service, "_apply_event", original)
    (res,) = process_pending_events(session)
    assert res.status == "processed" and len(_notifs(session)) == 1


def test_handler_survives_total_db_failure(ev, monkeypatch):
    from notifications import handle_transaction_event, service

    monkeypatch.setattr(service, "session_scope", lambda: (_ for _ in ()).throw(OSError("db down")))
    assert handle_transaction_event(ev()).status == "error"
