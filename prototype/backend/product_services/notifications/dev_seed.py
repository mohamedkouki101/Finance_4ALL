"""Dev-only demo alerts for the gateway's demo users. SYNTHETIC data, idempotent.

The app's "Alertes" tab reads ``GET /api/v1/notifications`` for the token's user (``baya`` with
``Bearer demo-baya``). A fresh demo backend has no activity, so that inbox is empty. With
``FINFORALL_ENV=dev`` and ``FINFORALL_DEMO_ALERTS=1`` the gateway calls :func:`seed_dev_alerts`
at start-up. For each listed user, it replays the dimension-4 demo scenario (see ``demo.py``)
once, through the real event pipeline:

- a short history that builds the security baseline;
- today's receipts;
- the weekly-budget threshold (warning, then exceeded);
- the "large single expense" threshold;
- a failed transfer;
- a pending "Was this you?" security signal, left unanswered so the tester can answer it in the app.

Nothing leaves the PC (SMS/push are simulated), nothing is blocked, and no money moves.

Idempotent: each user is seeded once. The event ids are deterministic (``dev-seed-<user>-<n>``),
and a user who already has them is skipped, so a restart never duplicates an alert. Activity the
user already has (e.g. protected purchases made while testing) is kept; the scenario adds to it.

The first seed turns on security-signal consent for the synthetic persona, as ``demo.py`` does,
so the "Was this you?" signal can appear. The tester can turn it off in Paramètres; a later
restart doesn't turn it back on.
"""
from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import InboxEvent, NotificationPreference, SpendingThreshold
from .periods import TUNIS
from .schemas import TransactionEvent
from .service import handle_transaction_event

DEFAULT_USERS = ("baya",)
SOURCE_PREFIX = "dev-seed"


def seed_dev_alerts(session: Session, users: Iterable[str] = DEFAULT_USERS, now: datetime | None = None) -> int:
    """Seed the demo alerts once per user. Returns how many users were seeded by this call."""
    seeded = 0
    for user in users:
        marker = select(InboxEvent.event_id).where(InboxEvent.event_id.like(f"{SOURCE_PREFIX}-{user}-%")).limit(1)
        if session.scalar(marker) is not None:
            continue  # already seeded (an earlier start-up)
        _seed_user(session, user, (now or datetime.now(TUNIS)).replace(microsecond=0))
        seeded += 1
    session.commit()
    return seeded


def _seed_user(session: Session, user: str, now: datetime) -> None:
    prefs = session.get(NotificationPreference, user)
    if prefs is None:
        session.add(NotificationPreference(user_id=user, language="fr", transaction_receipts=True,
                                           threshold_alerts=True, push_simulated=True, sms_simulated=True,
                                           lock_screen_details=False, security_signals_consent=True))
    else:  # first seed only (see the module docstring); every other choice of the user is kept
        prefs.security_signals_consent = True
    if session.scalar(select(SpendingThreshold.id).where(SpendingThreshold.user_id == user).limit(1)) is None:
        session.add(SpendingThreshold(user_id=user, kind="period_total", period="week", amount_millimes=150_000,
                                      warn_at_percent=80, label="Semaine", active=True))
        session.add(SpendingThreshold(user_id=user, kind="single_transaction", amount_millimes=250_000,
                                      label="Grosse dépense", active=True))
    session.flush()

    phone, n = f"phone-{user}", 0

    def send(direction: str, txn_type: str, amount: str, status: str, category: str, counterparty: str,
             at: datetime, device: str = phone, region: str = "Kairouan", fee: str | None = None) -> None:
        nonlocal n
        n += 1
        handle_transaction_event(TransactionEvent(
            event_id=f"{SOURCE_PREFIX}-{user}-{n}", txn_id=f"{SOURCE_PREFIX}-{user}-txn-{n}", user_id=user,
            direction=direction, txn_type=txn_type, amount=Decimal(amount), status=status,
            occurred_at=at.astimezone(timezone.utc), category=category, counterparty_label=counterparty,
            source="synthetic", simulated=True, device_id=device, location_region=region,
            fee=Decimal(fee) if fee else None,
        ), session)

    # Older, usual purchases on her own phone in Kairouan: the baseline the security check compares to.
    for i, amount in enumerate(["22.000", "35.000", "18.500", "40.000", "27.000", "30.000"]):
        send("debit", "merchant_payment", amount, "completed", "groceries", f"Épicerie {i + 1} (synthétique)",
             now - timedelta(days=20 - i * 2))
    # Today, oldest first, all in the past.
    start = now - timedelta(hours=6)
    send("credit", "deposit", "1200.000", "completed", "income", "Coopérative agricole (synthétique)", start)
    send("debit", "merchant_payment", "85.000", "completed", "groceries", "Supermarché (synthétique)",
         start + timedelta(hours=1))
    send("debit", "merchant_payment", "15.000", "completed", "transport", "Louage (synthétique)",
         start + timedelta(hours=2))
    send("debit", "merchant_payment", "320.000", "completed", "shopping_online", "Boutique en ligne (synthétique)",
         start + timedelta(hours=3), device="unknown-phone", region="Tunis", fee="1.500")
    send("debit", "merchant_payment", "45.000", "completed", "restaurants", "Restaurant (synthétique)",
         start + timedelta(hours=4))
    send("debit", "transfer", "50.000", "failed", "family", "Famille (synthétique)", start + timedelta(hours=5))
