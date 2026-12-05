"""HTTP contract: auth, ownership, validation, idempotency, pagination."""
from __future__ import annotations


def _event(ev, **kw):
    return ev(**kw).model_dump(mode="json")


def test_requires_auth(client):
    assert client.get("/api/v1/notifications").status_code == 401
    assert client.get("/api/v1/notifications", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_dev_tokens_disabled_outside_dev(client, hdr, monkeypatch):
    from notifications import config

    monkeypatch.setenv("FINFORALL_ENV", "production")
    config.get_settings.cache_clear()
    assert client.get("/api/v1/notifications", headers=hdr["baya"]).status_code == 401


def test_gateway_identity_is_used(client, ev, hdr, monkeypatch):
    """After the merge, the gateway auth middleware sets request.state.user_id."""
    from notifications import config

    monkeypatch.setenv("FINFORALL_ENV", "production")  # dev tokens off
    config.get_settings.cache_clear()

    @client.app.middleware("http")
    async def fake_gateway_auth(request, call_next):
        request.state.user_id = "amine"
        return await call_next(request)

    client.post("/api/v1/internal/transaction-events", headers=hdr["internal"], json=_event(ev, user_id="amine"))
    r = client.get("/api/v1/notifications", headers=hdr["baya"])  # header ignored: identity comes from gateway
    assert r.status_code == 200 and r.json()["total"] == 1


def test_internal_endpoint_requires_token(client, ev, hdr):
    body = _event(ev)
    assert client.post("/api/v1/internal/transaction-events", json=body).status_code == 403
    r = client.post("/api/v1/internal/transaction-events", json=body, headers=hdr["internal"])
    assert r.status_code == 202 and r.json()["status"] == "processed"
    r = client.post("/api/v1/internal/transaction-events", json=body, headers=hdr["internal"])
    assert r.json()["status"] == "duplicate"


def test_event_validation(client, ev, hdr):
    bad = _event(ev)
    bad["amount"] = "1.2345"  # > 3 decimals
    assert client.post("/api/v1/internal/transaction-events", json=bad, headers=hdr["internal"]).status_code == 422
    bad = _event(ev)
    bad["currency"] = "EUR"
    assert client.post("/api/v1/internal/transaction-events", json=bad, headers=hdr["internal"]).status_code == 422
    bad = _event(ev)
    bad["occurred_at"] = "2026-12-02T10:00:00"  # no timezone
    assert client.post("/api/v1/internal/transaction-events", json=bad, headers=hdr["internal"]).status_code == 422


def test_threshold_crud_and_ownership(client, hdr):
    r = client.post("/api/v1/spending-thresholds", headers=hdr["baya"],
                    json={"kind": "period_total", "period": "week", "amount": "150.000", "warn_at_percent": 80,
                          "category": "groceries", "label": "Courses"})
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["amount"] == "150.000" and t["amount_display"] == "150.000 DT" and t["currency"] == "TND"

    # another user can neither see nor modify it
    assert client.get("/api/v1/spending-thresholds", headers=hdr["amine"]).json() == []
    assert client.patch(f"/api/v1/spending-thresholds/{t['id']}", headers=hdr["amine"], json={"amount": "1"}).status_code == 404
    assert client.delete(f"/api/v1/spending-thresholds/{t['id']}", headers=hdr["amine"]).status_code == 404

    r = client.patch(f"/api/v1/spending-thresholds/{t['id']}", headers=hdr["baya"], json={"amount": "200"})
    assert r.json()["amount"] == "200.000"
    assert client.delete(f"/api/v1/spending-thresholds/{t['id']}", headers=hdr["baya"]).status_code == 204
    assert client.get("/api/v1/spending-thresholds", headers=hdr["baya"]).json() == []
    assert len(client.get("/api/v1/spending-thresholds?include_inactive=true", headers=hdr["baya"]).json()) == 1


def test_threshold_validation(client, hdr):
    post = lambda body: client.post("/api/v1/spending-thresholds", headers=hdr["baya"], json=body).status_code
    assert post({"kind": "period_total", "amount": "10"}) == 422  # missing period
    assert post({"kind": "single_transaction", "amount": "10", "period": "day"}) == 422
    assert post({"kind": "single_transaction", "amount": "0"}) == 422
    assert post({"kind": "single_transaction", "amount": "10", "user_id": "amine"}) == 422  # no client user id


def test_threshold_idempotency_key(client, hdr):
    h = {**hdr["baya"], "Idempotency-Key": "k-1"}
    body = {"kind": "single_transaction", "amount": "50"}
    a = client.post("/api/v1/spending-thresholds", headers=h, json=body)
    b = client.post("/api/v1/spending-thresholds", headers=h, json=body)
    assert a.json()["id"] == b.json()["id"] and b.headers.get("Idempotent-Replayed") == "true"
    assert len(client.get("/api/v1/spending-thresholds", headers=hdr["baya"]).json()) == 1
    c = client.post("/api/v1/spending-thresholds", headers=h, json={**body, "amount": "60"})
    assert c.status_code == 409


def test_end_to_end_alert_status_and_read(client, ev, hdr):
    client.post("/api/v1/spending-thresholds", headers=hdr["baya"],
                json={"kind": "period_total", "period": "month", "amount": "100", "warn_at_percent": 80})
    client.post("/api/v1/internal/transaction-events", headers=hdr["internal"],
                json=_event(ev, amount="90.000", occurred_at="2026-12-02T10:00:00+01:00"))

    page = client.get("/api/v1/notifications", headers=hdr["baya"]).json()
    assert page["total"] == 2 and page["unread"] == 2
    assert {n["type"] for n in page["items"]} == {"transaction_receipt", "threshold_warning"}
    assert client.get("/api/v1/notifications", headers=hdr["amine"]).json()["total"] == 0

    nid = page["items"][0]["id"]
    assert client.post(f"/api/v1/notifications/{nid}/read", headers=hdr["amine"]).status_code == 404
    assert client.post(f"/api/v1/notifications/{nid}/read", headers=hdr["baya"]).json()["read_at"]
    assert client.get("/api/v1/notifications?unread_only=true", headers=hdr["baya"]).json()["total"] == 1

    p1 = client.get("/api/v1/notifications?page=1&page_size=1", headers=hdr["baya"]).json()
    p2 = client.get("/api/v1/notifications?page=2&page_size=1", headers=hdr["baya"]).json()
    assert len(p1["items"]) == len(p2["items"]) == 1 and p1["items"][0]["id"] != p2["items"][0]["id"]

    status = client.get("/api/v1/spending-thresholds/status", headers=hdr["baya"]).json()
    assert status[0]["threshold"]["period"] == "month" and "source of truth" in status[0]["data_note"]


def test_preferences_partial_update(client, hdr):
    assert client.get("/api/v1/notifications/preferences", headers=hdr["baya"]).json()["language"] == "fr"
    r = client.post("/api/v1/notifications/preferences", headers=hdr["baya"], json={"language": "ar", "sms_simulated": True})
    p = r.json()
    assert p["language"] == "ar" and p["sms_simulated"] is True and p["push_simulated"] is True
    assert "SIMULATED" in p["channels_note"]
    assert client.post("/api/v1/notifications/preferences", headers=hdr["baya"], json={"language": "en"}).status_code == 422
