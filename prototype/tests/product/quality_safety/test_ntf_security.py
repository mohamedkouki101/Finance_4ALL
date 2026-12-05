"""Security engine, lock-screen privacy, quiet hours, reports, trusted contacts, history, metrics."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select

T0 = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)


def _history(handle, ev, n=5, amounts=(20, 25, 30, 25, 20), **kw):
    """Past completed payments, one per day, so no velocity/duplicate rule fires."""
    for i in range(n):
        handle(ev(amount=Decimal(amounts[i % len(amounts)]), occurred_at=T0 - timedelta(days=i + 1),
                  counterparty_label=f"Shop {i}", **kw))


def _assessment(session, txn_id):
    from notifications.models import RiskAssessment

    session.expire_all()
    return session.scalar(select(RiskAssessment).where(RiskAssessment.txn_id == txn_id))


def _types(session, user="baya"):
    from notifications.models import Notification

    session.expire_all()
    return [n.type for n in session.scalars(select(Notification).where(Notification.user_id == user)
                                            .order_by(Notification.created_at)).all()]


def _consent(session, **extra):
    from notifications.models import NotificationPreference

    session.add(NotificationPreference(user_id="baya", language="fr", transaction_receipts=True, threshold_alerts=True,
                                       push_simulated=True, sms_simulated=False, lock_screen_details=False,
                                       security_signals_consent=True, **extra))
    session.commit()


# ------------------------------------------------------------------ rules
def test_short_history_is_never_a_penalty(session, ev):
    from notifications import handle_transaction_event as h

    e = ev(amount=Decimal("500"))
    h(e, session)
    a = _assessment(session, e.txn_id)
    assert a.risk_level == "none"
    amount_check = next(c for c in a.checks if c["code"] == "amount_deviation")
    assert amount_check["result"] == "skipped" and "never counted" in amount_check["note"]
    assert "security_alert" not in _types(session)


def test_unusual_amount_gives_explainable_medium_alert(session, ev):
    from notifications import handle_transaction_event as h
    from notifications.models import Notification

    _history(lambda e: h(e, session), ev)
    e = ev(amount=Decimal("100"))
    h(e, session)
    a = _assessment(session, e.txn_id)
    assert (a.risk_level, a.risk_score) == ("medium", 35)
    assert a.reasons[0]["code"] == "amount_deviation" and "4.0×" in a.reasons[0]["detail"]
    assert a.recommended_action == "ask_user_to_confirm" and a.rule_version == "risk-rules-v1"
    alert = session.scalar(select(Notification).where(Notification.type == "security_alert"))
    assert "Était-ce vous" in alert.body and "Aucune opération n'a été bloquée" in alert.body
    assert alert.data["provider_verification"] == "suggested_not_supported_simulated"


def test_small_amount_never_flagged_even_if_ratio_high(session, ev):
    from notifications import handle_transaction_event as h

    _history(lambda e: h(e, session), ev, amounts=(2, 3, 2, 3, 2))
    e = ev(amount=Decimal("25"))  # 10x the median but under the 100 DT floor
    h(e, session)
    assert _assessment(session, e.txn_id).risk_level == "none"


def test_pdf_example_amount_plus_unfamiliar_region_device_known(session, ev):
    """Brief example: 'Medium risk: unusually high amount and unfamiliar location; no new device detected.'"""
    from notifications import handle_transaction_event as h
    from notifications.risk import explanation

    _consent(session)
    _history(lambda e: h(e, session), ev, device_id="phone-A", location_region="Kairouan")
    e = ev(amount=Decimal("120"), device_id="phone-A", location_region="Sfax")
    h(e, session)
    a = _assessment(session, e.txn_id)
    assert (a.risk_level, a.risk_score) == ("medium", 55)
    assert {r["code"] for r in a.reasons} == {"amount_deviation", "new_region"}
    text = explanation("fr", a.risk_level, a.reasons, a.checks)
    assert text.startswith("Moyen") and "région inhabituelle" in text and "appareil" in text.split("Sans anomalie")[1]


def test_high_risk_alerts_trusted_contact_without_amounts(session, ev, client, hdr):
    from notifications import handle_transaction_event as h
    from notifications.models import TrustedContactAlert

    _consent(session)
    client.post("/api/v1/security/trusted-contacts", headers=hdr["baya"],
                json={"display_name": "Sœur", "phone": "+21698123456", "user_alias": "Baya"})
    _history(lambda e: h(e, session), ev, device_id="phone-A", location_region="Kairouan")
    e = ev(amount=Decimal("300"), device_id="phone-NEW", location_region="Tunis")
    h(e, session)
    a = _assessment(session, e.txn_id)
    assert a.risk_level == "high" and a.risk_score == 85
    alerts = session.scalars(select(TrustedContactAlert)).all()
    assert len(alerts) == 1 and "Baya" in alerts[0].rendered_text
    assert "300" not in alerts[0].rendered_text and "aucun accès" in alerts[0].rendered_text
    h(e, session)  # replay: no second assessment, no second contact alert
    assert len(session.scalars(select(TrustedContactAlert)).all()) == 1


def test_signals_ignored_and_not_stored_without_consent(session, ev):
    from notifications import handle_transaction_event as h
    from notifications.models import InboxEvent, SecurityBaseline

    e = ev(device_id="phone-A", location_region="Kairouan")
    h(e, session)
    a = _assessment(session, e.txn_id)
    assert {c["code"]: c["result"] for c in a.checks}["new_device"] == "skipped"
    payload = session.get(InboxEvent, e.event_id).payload
    assert payload["device_id"] is None and payload["location_region"] is None
    assert session.scalars(select(SecurityBaseline)).all() == []


def test_signals_hashed_with_consent(session, ev):
    from notifications import handle_transaction_event as h
    from notifications.models import InboxEvent

    _consent(session)
    e = ev(device_id="phone-A", location_region="Kairouan")
    h(e, session)
    payload = session.get(InboxEvent, e.event_id).payload
    assert payload["device_id"].startswith("sha256:") and "phone-A" not in str(payload)


def test_velocity(session, ev):
    from notifications import handle_transaction_event as h

    for i in range(4):
        e = ev(amount=Decimal("5"), occurred_at=T0 + timedelta(minutes=2 * i), counterparty_label=f"M{i}")
        h(e, session)
    a = _assessment(session, e.txn_id)
    assert [r["code"] for r in a.reasons] == ["velocity"] and a.risk_level == "medium"


def test_repeated_failures_recorded_as_low_without_alert(session, ev):
    from notifications import handle_transaction_event as h

    for i in range(3):
        e = ev(status="failed", occurred_at=T0 + timedelta(minutes=i))
        h(e, session)
    a = _assessment(session, e.txn_id)
    assert [r["code"] for r in a.reasons] == ["repeated_failures"] and a.risk_level == "low"
    assert a.recommended_action == "record_only" and "security_alert" not in _types(session)


def test_possible_duplicate(session, ev):
    from notifications import handle_transaction_event as h

    h(ev(amount=Decimal("42"), counterparty_label="Pharmacie"), session)
    e = ev(amount=Decimal("42"), counterparty_label="Pharmacie", occurred_at=T0 + timedelta(minutes=2))
    h(e, session)
    a = _assessment(session, e.txn_id)
    assert [r["code"] for r in a.reasons] == ["possible_duplicate"] and "security_alert" in _types(session)


def test_failed_auth_signal(session, ev):
    from notifications import handle_transaction_event as h

    e = ev(auth_failed_attempts=3)
    h(e, session)
    assert [r["code"] for r in _assessment(session, e.txn_id).reasons] == ["failed_auth"]


# ------------------------------------------------- lock screen / quiet hours
def test_lock_screen_hides_details_by_default(session, ev):
    from notifications import handle_transaction_event as h
    from notifications.models import Delivery

    h(ev(amount=Decimal("12.500")), session)
    push = session.scalar(select(Delivery).where(Delivery.channel == "push_simulated"))
    assert "12.500" not in push.rendered_text and "Ouvrez l'application" in push.rendered_text


def test_lock_screen_details_when_opted_in(session, ev):
    from notifications import handle_transaction_event as h
    from notifications.models import Delivery, NotificationPreference

    session.add(NotificationPreference(user_id="baya", language="fr", transaction_receipts=True, threshold_alerts=True,
                                       push_simulated=True, sms_simulated=True, lock_screen_details=True,
                                       security_signals_consent=False))
    session.commit()
    h(ev(amount=Decimal("12.500")), session)
    sms = session.scalar(select(Delivery).where(Delivery.channel == "sms_simulated"))
    assert "12.500 DT" in sms.rendered_text and len(sms.rendered_text) <= 160


def test_quiet_hours_suppress_receipts_but_not_security_alerts(session, ev, monkeypatch):
    from notifications import handle_transaction_event as h, service
    from notifications.models import Delivery, Notification

    _consent(session, quiet_hours_start="22:00", quiet_hours_end="07:00")
    monkeypatch.setattr(service, "utcnow", lambda: datetime(2026, 12, 2, 23, 0, tzinfo=timezone.utc))  # 00:00 Tunis
    h(ev(auth_failed_attempts=5, amount=Decimal("1")), session)  # failed_auth 25 + ... -> low only
    _history(lambda e: h(e, session), ev)
    h(ev(amount=Decimal("100")), session)  # medium -> security alert
    rows = session.execute(select(Notification.type, Delivery.status).join(Delivery)
                           .where(Delivery.channel == "push_simulated")).all()
    statuses = {}
    for t, s in rows:
        statuses.setdefault(t, set()).add(s)
    assert statuses["transaction_receipt"] == {"suppressed"}
    assert statuses["security_alert"] == {"sent"}


# ------------------------------------------------------------------- API
def _medium_alert(client, ev, hdr, user="baya"):
    for i in range(5):
        client.post("/api/v1/internal/transaction-events", headers=hdr["internal"],
                    json=ev(user_id=user, amount=Decimal("20"), occurred_at=T0 - timedelta(days=i + 1),
                            counterparty_label=f"S{i}").model_dump(mode="json"))
    big = ev(user_id=user, amount=Decimal("100"))
    client.post("/api/v1/internal/transaction-events", headers=hdr["internal"], json=big.model_dump(mode="json"))
    return big


def test_alerts_api_and_ownership(client, ev, hdr):
    big = _medium_alert(client, ev, hdr)
    page = client.get("/api/v1/security/alerts", headers=hdr["baya"]).json()
    assert page["total"] == 1 and page["items"][0]["txn_id"] == big.txn_id
    item = page["items"][0]
    assert "not a fraud verdict" in item["disclaimer"] and item["explanation"].startswith("Moyen")
    assert client.get(f"/api/v1/security/alerts/{item['id']}", headers=hdr["amine"]).status_code == 404
    assert client.get("/api/v1/security/alerts?min_level=high", headers=hdr["baya"]).json()["total"] == 0


def test_feedback_recognized_and_not_recognized(client, ev, hdr):
    _medium_alert(client, ev, hdr)
    aid = client.get("/api/v1/security/alerts", headers=hdr["baya"]).json()["items"][0]["id"]
    assert client.post(f"/api/v1/security/alerts/{aid}/feedback", headers=hdr["amine"],
                       json={"recognized": False}).status_code == 404
    r = client.post(f"/api/v1/security/alerts/{aid}/feedback", headers=hdr["baya"],
                    json={"recognized": False, "request_freeze": True}).json()
    assert r["alert"]["user_feedback"] == "not_recognized"
    rep = r["report"]
    assert rep["reference"].startswith("FIN-") and rep["reason"] == "not_me"
    assert rep["freeze"] == {"requested": True, "supported": False, "message": rep["freeze"]["message"]}
    assert "ne peut pas geler" in rep["freeze"]["message"] and rep["simulated"] is True
    again = client.post(f"/api/v1/security/alerts/{aid}/feedback", headers=hdr["baya"], json={"recognized": True}).json()
    assert again["alert"]["user_feedback"] == "not_recognized" and again["report"]["id"] == rep["id"]  # first answer wins
    types = [n["type"] for n in client.get("/api/v1/notifications", headers=hdr["baya"]).json()["items"]]
    assert "fraud_report_received" in types


def test_reports_api(client, ev, hdr):
    e = ev()
    client.post("/api/v1/internal/transaction-events", headers=hdr["internal"], json=e.model_dump(mode="json"))
    assert client.post("/api/v1/security/reports", headers=hdr["amine"],
                       json={"reason": "not_me", "txn_id": e.txn_id}).status_code == 404  # not their txn
    h = {**hdr["baya"], "Idempotency-Key": "rep-1"}
    body = {"reason": "suspicious_message", "description": "SMS demandant mon code"}
    a = client.post("/api/v1/security/reports", headers=h, json=body)
    b = client.post("/api/v1/security/reports", headers=h, json=body)
    assert a.status_code == 201 and a.json()["id"] == b.json()["id"]
    assert len(client.get("/api/v1/security/reports", headers=hdr["baya"]).json()) == 1
    assert client.get("/api/v1/security/reports", headers=hdr["amine"]).json() == []
    assert client.get(f"/api/v1/security/reports/{a.json()['id']}", headers=hdr["amine"]).status_code == 404


def test_trusted_contacts_api(client, hdr):
    post = lambda body, who="baya": client.post("/api/v1/security/trusted-contacts", headers=hdr[who], json=body)
    assert post({"display_name": "X", "phone": "98123456"}).status_code == 422  # must be +216XXXXXXXX
    c = post({"display_name": "Sœur", "phone": "+21698123456"}).json()
    assert c["phone_masked"] == "+216 ** *** 456" and "no account access" in c["access_note"]
    post({"display_name": "Frère", "phone": "+21622333444"})
    assert post({"display_name": "3e", "phone": "+21622333445"}).status_code == 422  # max 2
    assert client.delete(f"/api/v1/security/trusted-contacts/{c['id']}", headers=hdr["amine"]).status_code == 404
    assert client.delete(f"/api/v1/security/trusted-contacts/{c['id']}", headers=hdr["baya"]).status_code == 204
    assert len(client.get("/api/v1/security/trusted-contacts", headers=hdr["baya"]).json()) == 1


def test_transparent_transaction_history(client, ev, hdr):
    e = ev(amount=Decimal("30"), fee=Decimal("0.500"), balance_after=Decimal("120.250"), category=None)
    client.post("/api/v1/internal/transaction-events", headers=hdr["internal"], json=e.model_dump(mode="json"))
    rev = ev(txn_id=e.txn_id, status="reversed", amount=Decimal("30"), occurred_at=T0 + timedelta(hours=1), category=None)
    client.post("/api/v1/internal/transaction-events", headers=hdr["internal"], json=rev.model_dump(mode="json"))
    r = client.get(f"/api/v1/security/transactions/{e.txn_id}", headers=hdr["baya"]).json()
    assert r["current_status"] == "reversed" and "restitué" in r["status_meaning"]
    assert [s["status"] for s in r["timeline"]] == ["completed", "reversed"]
    assert r["fee_display"] == "0.500 DT" and r["balance_after_display"] == "120.250 DT"
    assert "not a live balance" in r["balance_note"] and r["missing_fields"] == ["category"]
    assert client.get(f"/api/v1/security/transactions/{e.txn_id}", headers=hdr["amine"]).status_code == 404


def test_metrics_internal(client, ev, hdr):
    e = ev()
    for _ in range(3):
        client.post("/api/v1/internal/transaction-events", headers=hdr["internal"], json=e.model_dump(mode="json"))
    assert client.get("/api/v1/internal/security/metrics").status_code == 403
    m = client.get("/api/v1/internal/security/metrics", headers=hdr["internal"]).json()
    assert m["events_received"] == 1 and m["duplicate_events_ignored"] == 2
    assert "not real-world" in m["label"]


def test_preferences_new_fields(client, hdr):
    r = client.post("/api/v1/notifications/preferences", headers=hdr["baya"],
                    json={"quiet_hours_start": "22:00", "quiet_hours_end": "07:00", "security_signals_consent": True}).json()
    assert r["quiet_hours_start"] == "22:00" and r["security_signals_consent"] is True and r["lock_screen_details"] is False
    r = client.post("/api/v1/notifications/preferences", headers=hdr["baya"], json={"quiet_hours_start": None}).json()
    assert r["quiet_hours_start"] is None and r["security_signals_consent"] is True
    assert client.post("/api/v1/notifications/preferences", headers=hdr["baya"],
                       json={"quiet_hours_start": "25:00"}).status_code == 422


def test_everyday_amount_not_flagged(session, ev):
    from notifications import handle_transaction_event as h

    _history(lambda e: h(e, session), ev)  # median 25 DT
    e = ev(amount=Decimal("85"))  # 3.4x but a normal shopping trip
    h(e, session)
    assert _assessment(session, e.txn_id).risk_level == "none"


def test_risk_decision_is_audited_without_amounts(session, ev):
    from notifications import handle_transaction_event as h
    from notifications.models import AuditEvent

    _history(lambda e: h(e, session), ev)
    h(ev(amount=Decimal("100")), session)
    (a,) = session.scalars(select(AuditEvent).where(AuditEvent.action == "risk.flagged")).all()
    assert a.actor == "system" and a.details == {"level": "medium", "reasons": ["amount_deviation"]}
