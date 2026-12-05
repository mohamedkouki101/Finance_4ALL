"""AUTONOMY contracts (C1 shared dev tokens, C2 language, C5 notify_user) + signed intake, audit, consent erasure."""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select


def _nudge(**kw):
    from notifications import UserNotification

    data = {"user_id": "baya", "type": "learning_suggestion", "title": "Revenu saisonnier",
            "body": "Une leçon de 90 secondes pour répartir un revenu de récolte.",
            "dedupe_key": "aut:rec:r1", "data": {"recommendation_id": "r1", "deep_link": "autonomy/rec/r1"},
            "rule_version": "aut-reco-v1"}
    data.update(kw)
    return UserNotification(**data)


def _opt_in(client, hdr, **extra):
    r = client.post("/api/v1/notifications/preferences", headers=hdr["baya"], json={"learning_suggestions": True, **extra})
    assert r.status_code == 200 and r.json()["learning_suggestions"] is True


# ---------------------------------------------------------------- C5
def test_notify_user_is_opt_in(session):
    from notifications import notify_user

    assert notify_user(_nudge(), session).status == "suppressed_by_preference"


def test_notify_user_created_then_duplicate(client, hdr, session):
    from notifications import notify_user

    _opt_in(client, hdr)
    r = notify_user(_nudge(), session)
    assert r.status == "created" and r.notification_id
    assert notify_user(_nudge(), session).status == "duplicate"
    items = client.get("/api/v1/notifications", headers=hdr["baya"]).json()["items"]
    (n,) = items
    assert n["type"] == "learning_suggestion" and n["rule_version"] == "aut-reco-v1"
    assert n["data"]["deep_link"] == "autonomy/rec/r1"
    push = next(d for d in n["deliveries"] if d["channel"] == "push_simulated")
    assert "Revenu" not in push["rendered_text"]  # lock-screen privacy applies to nudges too


def test_notify_user_dedupe_is_namespaced(client, hdr, session, ev):
    """A caller can't block this module's own alerts by reusing one of its dedupe keys."""
    from notifications import handle_transaction_event, notify_user

    _opt_in(client, hdr)
    e = ev()
    assert notify_user(_nudge(dedupe_key=f"txn:{e.txn_id}:completed"), session).status == "created"
    assert handle_transaction_event(e, session).notifications_created == 1  # receipt still created


def test_notify_user_respects_quiet_hours(client, hdr, session, monkeypatch):
    from notifications import notify_user, service
    from notifications.models import Delivery

    _opt_in(client, hdr, quiet_hours_start="21:00", quiet_hours_end="08:00")
    monkeypatch.setattr(service, "utcnow", lambda: datetime(2026, 12, 2, 22, 0, tzinfo=timezone.utc))  # 23:00 Tunis
    notify_user(_nudge(), session)
    push = session.scalar(select(Delivery).where(Delivery.channel == "push_simulated"))
    assert push.status == "suppressed"


def test_notify_user_never_raises(monkeypatch):
    from notifications import notify_user, service

    monkeypatch.setattr(service, "session_scope", lambda: (_ for _ in ()).throw(OSError("db down")))
    assert notify_user(_nudge()).status == "error"


def test_notify_user_validation():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        _nudge(type="security_alert")  # only allowlisted types
    with pytest.raises(ValidationError):
        _nudge(title="x" * 121)


# ---------------------------------------------------------------- C2 / C1
def test_get_user_language(client, hdr, session):
    from notifications import get_user_language

    assert get_user_language("baya", session) is None
    client.post("/api/v1/notifications/preferences", headers=hdr["baya"], json={"language": "ar"})
    assert get_user_language("baya", session) == "ar"
    assert get_user_language("baya") == "ar"  # own session


def test_shared_dev_tokens_variable(client, monkeypatch):
    from notifications import config

    monkeypatch.setenv("FINFORALL_DEV_TOKENS", "shared-tok:leila")
    config.get_settings.cache_clear()
    assert client.get("/api/v1/notifications", headers={"Authorization": "Bearer shared-tok"}).status_code == 200


# ---------------------------------------------------------- signed intake
@pytest.fixture
def signed(monkeypatch):
    from notifications import config

    monkeypatch.setenv("NOTIFICATIONS_WEBHOOK_SECRET", "whsec-test")
    config.get_settings.cache_clear()
    return "whsec-test"


def _post_raw(client, hdr, body: bytes, extra: dict):
    return client.post("/api/v1/internal/transaction-events", content=body,
                       headers={**hdr["internal"], "Content-Type": "application/json", **extra})


def test_signed_event_accepted(client, hdr, ev, signed):
    from notifications.auth import sign_event

    body = json.dumps(ev().model_dump(mode="json")).encode()
    r = _post_raw(client, hdr, body, sign_event(signed, body))
    assert r.status_code == 202 and r.json()["status"] == "processed"


def test_unsigned_tampered_or_stale_rejected(client, hdr, ev, signed):
    from notifications.auth import sign_event

    body = json.dumps(ev().model_dump(mode="json")).encode()
    assert _post_raw(client, hdr, body, {}).status_code == 401
    tampered = body.replace(b'"10.000"', b'"1.000"')
    assert _post_raw(client, hdr, tampered, sign_event(signed, body)).json()["detail"]["code"] == "bad_signature"
    old = sign_event(signed, body, timestamp=int(time.time()) - 3600)
    assert _post_raw(client, hdr, body, old).json()["detail"]["code"] == "stale_timestamp"


# ----------------------------------------------------- audit + consent
def test_consent_withdrawal_erases_signals_and_is_audited(client, hdr, ev, session):
    from notifications.models import SecurityBaseline

    client.post("/api/v1/notifications/preferences", headers=hdr["baya"], json={"security_signals_consent": True})
    client.post("/api/v1/internal/transaction-events", headers=hdr["internal"],
                json=ev(device_id="phone-A", location_region="Kairouan").model_dump(mode="json"))
    assert len(session.scalars(select(SecurityBaseline)).all()) == 2
    client.post("/api/v1/notifications/preferences", headers=hdr["baya"], json={"security_signals_consent": False})
    session.expire_all()
    assert session.scalars(select(SecurityBaseline)).all() == []
    log = client.get("/api/v1/security/audit", headers=hdr["baya"]).json()["items"]
    actions = [i["action"] for i in log]
    assert actions[:2] == ["consent.security_signals.withdrawn", "consent.security_signals.granted"]
    assert log[0]["details"] == {"baseline_hashes_deleted": 2}


def test_audit_log_covers_settings_and_system_decisions(client, hdr, ev):
    t = client.post("/api/v1/spending-thresholds", headers=hdr["baya"],
                    json={"kind": "single_transaction", "amount": "50"}).json()
    client.patch(f"/api/v1/spending-thresholds/{t['id']}", headers=hdr["baya"], json={"amount": "60"})
    client.delete(f"/api/v1/spending-thresholds/{t['id']}", headers=hdr["baya"])
    client.post("/api/v1/security/trusted-contacts", headers=hdr["baya"],
                json={"display_name": "Sœur", "phone": "+21698123456"})
    client.post("/api/v1/internal/transaction-events", headers=hdr["internal"],
                json=ev(auth_failed_attempts=3, amount=Decimal("1"),
                        occurred_at=datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc) + timedelta(minutes=1),
                        ).model_dump(mode="json"))
    client.post("/api/v1/internal/transaction-events", headers=hdr["internal"],
                json=ev(amount=Decimal("1"), counterparty_label="Dup", auth_failed_attempts=3).model_dump(mode="json"))
    log = client.get("/api/v1/security/audit?page_size=50", headers=hdr["baya"]).json()
    actions = {i["action"] for i in log["items"]}
    assert {"threshold.created", "threshold.updated", "threshold.deleted", "trusted_contact.added"} <= actions
    assert client.get("/api/v1/security/audit", headers=hdr["amine"]).json()["total"] == 0
    assert "+216" not in json.dumps(log)  # no phone numbers in the log


# ---------------------------------------------------------------- dimension 2 (escrow, rewards, reminders)
@pytest.mark.parametrize("ntype", ["escrow_update", "reward_earned", "payment_reminder"])
def test_dimension2_types_are_not_gated_by_learning_opt_in(session, ntype):
    from notifications import notify_user

    r = notify_user(_nudge(type=ntype, dedupe_key=f"esc:o1:{ntype}", rule_version="escrow-v1"), session)
    assert r.status == "created"  # learning_suggestions is still off
    assert notify_user(_nudge(type=ntype, dedupe_key=f"esc:o1:{ntype}", rule_version="escrow-v1"),
                       session).status == "duplicate"


# ---------------------------------------------------------------- dimension 1 (USSD)
def test_account_security_not_gated_and_ignores_quiet_hours(client, hdr, session, monkeypatch):
    from notifications import notify_user, service
    from notifications.models import Delivery

    client.post("/api/v1/notifications/preferences", headers=hdr["baya"],
                json={"quiet_hours_start": "21:00", "quiet_hours_end": "08:00"})
    monkeypatch.setattr(service, "utcnow", lambda: datetime(2026, 12, 2, 22, 0, tzinfo=timezone.utc))  # 23:00 Tunis
    req = _nudge(type="account_security", title="Code PIN USSD bloqué",
                 body="3 essais incorrects. Accès USSD bloqué 15 min.", dedupe_key="ussd:pin_locked:a1",
                 data={"action": "pin_locked"}, rule_version="ussd-v1")
    assert notify_user(req, session).status == "created"  # learning_suggestions is off: not gated
    push = session.scalar(select(Delivery).where(Delivery.channel == "push_simulated"))
    assert push.status != "suppressed"
    assert notify_user(req, session).status == "duplicate"


def test_set_user_language_syncs_and_is_audited(client, hdr, session):
    from notifications import get_user_language, set_user_language

    assert set_user_language("baya", "ar", via="ussd", session=session) is True
    assert get_user_language("baya", session) == "ar"
    assert client.get("/api/v1/notifications/preferences", headers=hdr["baya"]).json()["language"] == "ar"
    log = client.get("/api/v1/security/audit", headers=hdr["baya"]).json()["items"]
    assert log[0]["action"] == "preferences.updated" and log[0]["details"] == {"fields": ["language"], "via": "ussd"}
    assert set_user_language("baya", "ar", via="ussd", session=session) is True  # no change, no new audit row
    assert client.get("/api/v1/security/audit", headers=hdr["baya"]).json()["total"] == 1
    assert set_user_language("baya", "en", via="ussd", session=session) is False
    assert set_user_language("baya", "fr", via="bad via!", session=session) is False
    assert get_user_language("baya", session) == "ar"


def test_set_user_language_never_raises(monkeypatch):
    from notifications import service

    def boom(*a, **k):
        raise RuntimeError("db down")
    monkeypatch.setattr(service, "get_preferences", boom)
    assert service.set_user_language("baya", "fr", via="ussd") is False
