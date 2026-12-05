"""Smart payment reminders: schedules, mark paid, idempotent daily job, ownership."""
from __future__ import annotations

from datetime import date

import pytest


def _r(**kw):
    from rewards.models import PaymentReminder
    base = dict(user_id="baya", label="Loyer", schedule="monthly", remind_days_before=2, active=True)
    return PaymentReminder(**(base | kw))


@pytest.mark.parametrize("kw,on,expected", [
    ({"day_of_month": 5}, date(2026, 12, 2), date(2026, 12, 5)),
    ({"day_of_month": 5}, date(2026, 12, 6), date(2027, 1, 5)),
    ({"day_of_month": 31}, date(2027, 2, 1), date(2027, 2, 28)),  # short month
    ({"schedule": "weekly", "weekday": 4}, date(2026, 12, 2), date(2026, 12, 4)),
    ({"schedule": "once", "due_date": date(2026, 12, 1)}, date(2026, 12, 2), None),
])
def test_next_due(kw, on, expected):
    from rewards.reminders import next_due
    assert next_due(_r(**kw), on) == expected


def test_paid_skips_to_next_cycle():
    from rewards.reminders import mark_paid, next_due
    r = _r(day_of_month=5)
    mark_paid(r, date(2026, 12, 2))
    assert next_due(r, date(2026, 12, 2)) == date(2027, 1, 5)
    once = _r(schedule="once", due_date=date(2026, 12, 10))
    mark_paid(once, date(2026, 12, 2))
    assert once.active is False and next_due(once, date(2026, 12, 2)) is None


def test_api_crud_and_validation(client, u):
    url = "/api/v1/payment-reminders"
    assert client.post(url, headers=u.h["baya"], json={"label": "Eau", "schedule": "monthly"}).status_code == 422
    assert client.post(url, headers=u.h["baya"],
                       json={"label": "Eau", "schedule": "weekly", "weekday": 1, "day_of_month": 3}).status_code == 422
    r = client.post(url, headers={**u.h["baya"], "Idempotency-Key": "r1"},
                    json={"label": "Électricité", "schedule": "monthly", "day_of_month": 10, "expected_amount": "45.500"})
    assert r.status_code == 201 and r.json()["expected_amount"] == "45.500" and r.json()["next_due"]
    rid = r.json()["id"]
    again = client.post(url, headers={**u.h["baya"], "Idempotency-Key": "r1"},
                        json={"label": "Électricité", "schedule": "monthly", "day_of_month": 10, "expected_amount": "45.500"})
    assert again.json()["id"] == rid and len(client.get(url, headers=u.h["baya"]).json()) == 1
    assert client.patch(f"{url}/{rid}", headers=u.h["amine"], json={"label": "Autre"}).status_code == 404  # not owner
    assert client.patch(f"{url}/{rid}", headers=u.h["baya"], json={"remind_days_before": 5}).json()["remind_days_before"] == 5
    paid = client.post(f"{url}/{rid}/paid", headers=u.h["baya"]).json()
    assert paid["last_paid_due"] is not None
    assert client.delete(f"{url}/{rid}", headers=u.h["baya"]).status_code == 204
    assert client.get(url, headers=u.h["baya"]).json() == []


def test_daily_job_sends_once_per_due_date(client, u, outbox):
    from rewards.db import session_scope
    from rewards.reminders import run_due
    client.post("/api/v1/payment-reminders", headers=u.h["baya"],
                json={"label": "Loyer", "schedule": "monthly", "day_of_month": 5, "remind_days_before": 3})
    with session_scope() as s:
        assert run_due(s, date(2026, 12, 1)) == 0   # 4 days before: too early
        assert run_due(s, date(2026, 12, 2)) == 1
        assert run_due(s, date(2026, 12, 3)) == 0   # already reminded for the 5th
    msg = outbox[-1]
    assert msg["type"] == "payment_reminder" and msg["key"].endswith("2026-12-05")
    assert "Aucun paiement n'est fait automatiquement" in msg["body"]
    assert client.post("/api/v1/internal/payment-reminders/run").status_code == 403
