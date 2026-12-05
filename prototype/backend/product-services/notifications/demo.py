"""Demo scenario for dimension 4, using SYNTHETIC data only (persona: Baya, seasonal farm worker).

Run from ``prototype/backend/product-services``::

    python -m notifications.demo            # French
    python -m notifications.demo --lang ar  # Arabic

It writes to ``DATABASE_URL`` (default: local SQLite file) and prints the
notifications Baya would see. No real money, no real SMS/push.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import delete, select

from . import db, handle_transaction_event
from .models import (
    Delivery,
    InboxEvent,
    Notification,
    NotificationPreference,
    ObservedSpending,
    SpendingThreshold,
)
from .periods import TUNIS
from .schemas import TransactionEvent

USER = "demo-baya"


def _reset(session) -> None:
    ids = select(Notification.id).where(Notification.user_id == USER)
    session.execute(delete(Delivery).where(Delivery.notification_id.in_(ids)))
    for model in (Notification, InboxEvent, ObservedSpending, SpendingThreshold, NotificationPreference):
        session.execute(delete(model).where(model.user_id == USER))
    session.commit()


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--lang", choices=["fr", "ar"], default="fr")
    args = parser.parse_args(argv)

    db.init_db()
    with db.session_scope() as s:
        _reset(s)
        s.add(NotificationPreference(user_id=USER, language=args.lang, transaction_receipts=True,
                                     threshold_alerts=True, push_simulated=True, sms_simulated=True))
        # Limits Baya chose herself
        s.add(SpendingThreshold(user_id=USER, kind="period_total", period="week", amount_millimes=60_000,
                                warn_at_percent=80, label="Semaine", active=True))
        s.add(SpendingThreshold(user_id=USER, kind="single_transaction", amount_millimes=100_000,
                                label="Grosse dépense", active=True))
        s.commit()

        monday = datetime.now(TUNIS).replace(hour=9, minute=0, second=0, microsecond=0)
        monday -= timedelta(days=monday.weekday())
        story = [
            ("credit", "deposit", "180.000", "completed", None, "Coopérative (synthetic)", 0),
            ("debit", "merchant_payment", "22.500", "completed", "groceries", "Épicerie (synthetic)", 1),
            ("debit", "transfer", "15.000", "failed", "family", "Famille (synthetic)", 1),
            ("debit", "merchant_payment", "27.000", "completed", "transport", "Louage (synthetic)", 2),
            ("debit", "merchant_payment", "120.000", "completed", "agri_inputs", "Semences (synthetic)", 3),
        ]
        for i, (direction, ttype, amount, status, cat, cp, day) in enumerate(story, 1):
            event = TransactionEvent(
                event_id=f"demo-evt-{i}", txn_id=f"demo-txn-{i}", user_id=USER, direction=direction,
                txn_type=ttype, amount=Decimal(amount), status=status,
                occurred_at=(monday + timedelta(days=day, hours=i)).astimezone(timezone.utc),
                category=cat, counterparty_label=cp, source="synthetic", simulated=True,
            )
            handle_transaction_event(event, s)

        # Replaying an event must not duplicate anything
        handle_transaction_event(TransactionEvent(**{**event.model_dump(), "event_id": "demo-evt-5"}), s)

        rows = s.scalars(select(Notification).where(Notification.user_id == USER)
                         .order_by(Notification.created_at)).all()
        print(f"\n=== FINFORALL · notifications for {USER} (SYNTHETIC DATA, SMS/PUSH SIMULATED) ===\n")
        for n in rows:
            chans = ", ".join(f"{d.channel}:{d.status}" for d in n.deliveries)
            print(f"[{n.type}] {n.title}\n  {n.body}\n  channels: {chans}\n")


if __name__ == "__main__":
    main()
