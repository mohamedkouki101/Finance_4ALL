"""Demo scenario for dimension 4 (Quality & security), SYNTHETIC data only.

Persona: Baya (seasonal farm worker, Kairouan). Uses the brief's demo
transactions (supermarket -85, income +1,200, transport -15, online purchase
-320, restaurant -45) on top of a short synthetic history.

Run from ``prototype/backend/product_services``::

    python -m notifications.demo            # French
    python -m notifications.demo --lang ar  # Arabic

No real money, no real SMS/push, no real wallet freeze.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import delete, select

from . import db, handle_transaction_event, security
from .models import (
    Delivery,
    FraudReport,
    InboxEvent,
    Notification,
    NotificationPreference,
    ObservedSpending,
    RiskAssessment,
    SecurityBaseline,
    SpendingThreshold,
    TrustedContact,
    TrustedContactAlert,
)
from .periods import TUNIS
from .schemas import TransactionEvent

USER = "demo-baya"


def _reset(session) -> None:
    ids = select(Notification.id).where(Notification.user_id == USER)
    session.execute(delete(Delivery).where(Delivery.notification_id.in_(ids)))
    for model in (TrustedContactAlert, Notification, InboxEvent, ObservedSpending, SpendingThreshold,
                  NotificationPreference, RiskAssessment, SecurityBaseline, FraudReport, TrustedContact):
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
                                     threshold_alerts=True, push_simulated=True, sms_simulated=True,
                                     lock_screen_details=False, security_signals_consent=True))
        s.add(SpendingThreshold(user_id=USER, kind="period_total", period="week", amount_millimes=150_000,
                                warn_at_percent=80, label="Semaine", active=True))
        s.add(SpendingThreshold(user_id=USER, kind="single_transaction", amount_millimes=250_000,
                                label="Grosse dépense", active=True))
        s.add(TrustedContact(user_id=USER, display_name="Sœur (synthetic)", phone="+21600000000",
                             user_alias="Baya", language=args.lang, events=["security_alert_high", "fraud_report"]))
        s.commit()

        n = 0

        def send(direction, ttype, amount, status, cat, cp, at, **extra):
            nonlocal n
            n += 1
            e = TransactionEvent(event_id=f"demo-evt-{n}", txn_id=f"demo-txn-{n}", user_id=USER,
                                 direction=direction, txn_type=ttype, amount=Decimal(amount), status=status,
                                 occurred_at=at.astimezone(timezone.utc), category=cat, counterparty_label=cp,
                                 source="synthetic", simulated=True, **extra)
            handle_transaction_event(e, s)
            return e

        today = datetime.now(TUNIS).replace(hour=8, minute=0, second=0, microsecond=0)
        # Short synthetic history on her usual phone, in Kairouan (builds the baseline)
        for i, amt in enumerate(["22.000", "35.000", "18.500", "40.000", "27.000", "30.000"]):
            send("debit", "merchant_payment", amt, "completed", "groceries", f"Épicerie {i} (synthetic)",
                 today - timedelta(days=20 - i * 2), device_id="phone-baya", location_region="Kairouan")
        hist_ids = {f"demo-txn-{i}" for i in range(1, n + 1)}

        # Brief's demo scenario (today)
        send("credit", "deposit", "1200.000", "completed", "income", "Coopérative agricole (synthetic)",
             today, device_id="phone-baya", location_region="Kairouan")
        send("debit", "merchant_payment", "85.000", "completed", "groceries", "Supermarché (synthetic)",
             today + timedelta(hours=1), device_id="phone-baya", location_region="Kairouan")
        send("debit", "merchant_payment", "15.000", "completed", "transport", "Louage (synthetic)",
             today + timedelta(hours=2), device_id="phone-baya", location_region="Kairouan")
        online = send("debit", "merchant_payment", "320.000", "completed", "shopping_online",
                      "Boutique en ligne (synthetic)", today + timedelta(hours=3),
                      device_id="unknown-phone", location_region="Tunis", fee=Decimal("1.500"))
        send("debit", "merchant_payment", "45.000", "completed", "restaurants", "Restaurant (synthetic)",
             today + timedelta(hours=4), device_id="phone-baya", location_region="Kairouan")
        send("debit", "transfer", "50.000", "failed", "family", "Famille (synthetic)", today + timedelta(hours=5),
             device_id="phone-baya", location_region="Kairouan")
        # Replay of an event: must not duplicate anything
        handle_transaction_event(online, s)

        # Baya answers "Was this you?" -> No -> fraud report + freeze request (simulated)
        a = s.scalar(select(RiskAssessment).where(RiskAssessment.txn_id == online.txn_id))
        prefs = s.get(NotificationPreference, USER)
        security.record_feedback(s, a, recognized=False)
        report = security.create_report(s, user_id=USER, prefs=prefs, reason="not_me", txn_id=online.txn_id,
                                        description=None, request_freeze=True, assessment_id=a.id)
        s.commit()

        rows = s.scalars(select(Notification).where(Notification.user_id == USER, Notification.source_txn_id
                                                    .not_in(hist_ids) | Notification.source_txn_id.is_(None))
                         .order_by(Notification.created_at)).all()
        print(f"\n=== FinALL · {USER} (SYNTHETIC DATA · SMS/PUSH SIMULATED · NOTHING BLOCKED) ===\n")
        for nt in rows:
            push = next((d for d in nt.deliveries if d.channel == "push_simulated"), None)
            print(f"[{nt.type}] {nt.title}\n  {nt.body}")
            if push:
                print(f"  lock-screen push: {push.rendered_text}")
            print()

        print("--- Security assessment of the online purchase ---")
        out = security.assessment_out(a, args.lang)
        print(f"  level={out.risk_level} score={out.risk_score} action={out.recommended_action}")
        print(f"  {out.explanation}")
        print(f"  provider verification: {out.provider_verification}\n")
        print(f"--- Report {report.reference}: freeze requested, supported=False (FinALL cannot freeze a wallet) ---")
        for t in s.scalars(select(TrustedContactAlert).where(TrustedContactAlert.user_id == USER)).all():
            print(f"--- Trusted contact SMS (simulated): {t.rendered_text}")
        print()


if __name__ == "__main__":
    main()
