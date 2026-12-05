"""Smart payment reminders (brief, pillar 2). The user sets the due dates; FinALL only
reminds. Nothing is paid automatically: no recurring debit without wallet rails.
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import hooks
from .models import PaymentReminder
from .schemas import ReminderOut
from .util import amount_str, display, local_day, utcnow

MSG = {
    "fr": ("Rappel : {label}", "À payer le {date}{amount}. Aucun paiement n'est fait automatiquement : "
                               "marquez-le comme payé une fois réglé."),
    "ar": ("تذكير: {label}", "موعد الدفع {date}{amount}. لا يتم أي دفع تلقائيًا: "
                             "ضع علامة «مدفوع» بعد الدفع."),
}


def today() -> date:
    return local_day(utcnow())


def _monthly(year: int, month: int, dom: int) -> date:
    return date(year, month, min(dom, calendar.monthrange(year, month)[1]))  # 31 -> last day of short months


def next_due(r: PaymentReminder, on: date) -> date | None:
    """Next due date on/after ``on`` that is not already marked paid."""
    if not r.active:
        return None
    if r.schedule == "once":
        return r.due_date if r.due_date >= on and r.last_paid_due != r.due_date else None
    if r.schedule == "weekly":
        d = on + timedelta(days=(r.weekday - on.weekday()) % 7)
        return d + timedelta(days=7) if d == r.last_paid_due else d
    y, m = on.year, on.month
    d = _monthly(y, m, r.day_of_month)
    while d < on or d == r.last_paid_due:  # at most two steps
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        d = _monthly(y, m, r.day_of_month)
    return d


def reminder_out(r: PaymentReminder, on: date | None = None) -> ReminderOut:
    on = on or today()
    due = next_due(r, on)
    return ReminderOut(id=r.id, label=r.label, schedule=r.schedule, day_of_month=r.day_of_month, weekday=r.weekday,
                       due_date=r.due_date, remind_days_before=r.remind_days_before, active=r.active,
                       expected_amount=amount_str(r.expected_amount_millimes) if r.expected_amount_millimes else None,
                       next_due=due, days_left=(due - on).days if due else None, last_paid_due=r.last_paid_due)


def mark_paid(r: PaymentReminder, on: date | None = None) -> None:
    due = next_due(r, on or today())
    if due:
        r.last_paid_due = due
        if r.schedule == "once":
            r.active = False


def run_due(session: Session, on: date | None = None) -> int:
    """Scheduled job (daily). Idempotent: one reminder per due date."""
    on = on or today()
    sent = 0
    for r in session.scalars(select(PaymentReminder).where(PaymentReminder.active.is_(True))).all():
        due = next_due(r, on)
        if due is None or (due - on).days > r.remind_days_before or r.last_notified_due == due:
            continue
        lang = hooks.language_of(r.user_id)
        title, body = MSG[lang]
        amount = f" ({display(r.expected_amount_millimes)})" if r.expected_amount_millimes else ""
        hooks.notify(r.user_id, "payment_reminder", title.format(label=r.label),
                     body.format(date=due.strftime("%d/%m/%Y"), amount=amount),
                     f"reminder:{r.id}:{due.isoformat()}", {"reminder_id": r.id, "due": due.isoformat()})
        r.last_notified_due = due
        sent += 1
    session.commit()
    return sent
