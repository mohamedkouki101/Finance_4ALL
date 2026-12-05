"""Protected purchase: access control, invite codes, idempotency, timeouts, mediator, limits."""
from __future__ import annotations

from datetime import timedelta


def test_auth_and_ownership(client, u, order):
    o = order()
    assert client.get(f"/api/v1/escrow/{o['id']}").status_code == 401
    assert client.get(f"/api/v1/escrow/{o['id']}", headers=u.h["sami"]).status_code == 404  # outsider
    r = client.post(f"/api/v1/escrow/{o['id']}/transition", headers=u.h["sami"], json={"action": "cancel"})
    assert r.status_code == 404
    assert client.get("/api/v1/escrow", headers=u.h["sami"]).json()["total"] == 0
    mine = client.get("/api/v1/escrow?role=seller", headers=u.h["amine"]).json()
    assert mine["total"] == 1 and mine["items"][0]["my_role"] == "seller"


def test_join_does_not_reveal_which_part_is_wrong(client, u, order):
    o = order(join=False)
    wrong = "000000" if o["invite_code"] != "000000" else "111111"
    a = client.post("/api/v1/escrow/join", headers=u.h["baya"], json={"reference": o["reference"], "invite_code": wrong})
    b = client.post("/api/v1/escrow/join", headers=u.h["baya"], json={"reference": "ESC-ZZZZZZ", "invite_code": wrong})
    assert a.status_code == b.status_code == 404 and a.json() == b.json()


def test_join_locks_after_wrong_codes_and_rejects_self_and_third_party(client, u, order, monkeypatch):
    o = order(join=False)
    own = client.post("/api/v1/escrow/join", headers=u.h["amine"],
                      json={"reference": o["reference"], "invite_code": o["invite_code"]})
    assert own.status_code == 409 and own.json()["detail"]["code"] == "own_order"
    ok = client.post("/api/v1/escrow/join", headers=u.h["baya"],
                     json={"reference": o["reference"], "invite_code": o["invite_code"]})
    assert ok.status_code == 200
    third = client.post("/api/v1/escrow/join", headers=u.h["sami"],
                        json={"reference": o["reference"], "invite_code": o["invite_code"]})
    assert third.status_code == 409 and third.json()["detail"]["code"] == "already_joined"

    o2 = order(join=False)
    wrong = "000000" if o2["invite_code"] != "000000" else "111111"
    for _ in range(5):
        client.post("/api/v1/escrow/join", headers=u.h["sami"], json={"reference": o2["reference"], "invite_code": wrong})
    r = client.post("/api/v1/escrow/join", headers=u.h["baya"],
                    json={"reference": o2["reference"], "invite_code": o2["invite_code"]})
    assert r.status_code == 423


def test_idempotent_create_and_transition(client, u, order):
    body = {"creator_role": "seller", "title": "Tapis (synthetic)", "amount": "90.000", "seller_label": "Souk (synthetic)"}
    k = {**u.h["amine"], "Idempotency-Key": "create-1"}
    a, b = client.post("/api/v1/escrow", headers=k, json=body), client.post("/api/v1/escrow", headers=k, json=body)
    assert a.json()["id"] == b.json()["id"]
    assert client.get("/api/v1/escrow", headers=u.h["amine"]).json()["total"] == 1
    assert client.post("/api/v1/escrow", headers=k, json={**body, "amount": "91.000"}).status_code == 409

    o = order()
    fund = {"action": "fund", "confirm_amount": o["amount"], "confirm_reference": o["reference"]}
    kb = {**u.h["baya"], "Idempotency-Key": "fund-1"}
    r1 = client.post(f"/api/v1/escrow/{o['id']}/transition", headers=kb, json=fund)
    r2 = client.post(f"/api/v1/escrow/{o['id']}/transition", headers=kb, json=fund)  # network retry
    assert r1.status_code == r2.status_code == 200 and r2.json()["hold_reference"] == r1.json()["hold_reference"]
    # Without a key a second fund is simply an invalid transition: never a double hold
    r3 = client.post(f"/api/v1/escrow/{o['id']}/transition", headers=u.h["baya"], json=fund)
    assert r3.status_code == 409


def test_amount_limit_and_validation(client, u):
    base = {"creator_role": "seller", "title": "Moto (synthetic)", "seller_label": "Garage (synthetic)"}
    r = client.post("/api/v1/escrow", headers=u.h["amine"], json={**base, "amount": "2000.001"})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "amount_too_high"
    assert client.post("/api/v1/escrow", headers=u.h["amine"], json={**base, "amount": "10.0001"}).status_code == 422
    assert client.post("/api/v1/escrow", headers=u.h["amine"], json={**base, "amount": "-5"}).status_code == 422


def _timeouts(after):
    from escrow import process_timeouts
    from escrow.db import session_scope
    from escrow.util import utcnow
    with session_scope() as s:
        return process_timeouts(s, utcnow() + after)


def test_timeouts_protect_both_sides(client, u, order, act, outbox):
    unpaid = order()                                   # never funded -> expires
    undelivered = order(delivery_days=3)               # funded, never delivered -> buyer refunded
    act(undelivered["id"], "baya", "fund", confirm_amount=undelivered["amount"],
        confirm_reference=undelivered["reference"])
    silent = order()                                   # delivered, buyer silent -> seller paid
    act(silent["id"], "baya", "fund", confirm_amount=silent["amount"], confirm_reference=silent["reference"])
    act(silent["id"], "amine", "mark_delivered")
    assert _timeouts(timedelta(hours=1)) == {"expired": 0, "refunded": 0, "auto_released": 0}
    assert _timeouts(timedelta(days=4)) == {"expired": 1, "refunded": 1, "auto_released": 1}
    assert _timeouts(timedelta(days=5)) == {"expired": 0, "refunded": 0, "auto_released": 0}  # idempotent
    get = lambda o: client.get(f"/api/v1/escrow/{o['id']}", headers=u.h["baya"]).json()  # noqa: E731
    assert get(unpaid)["state"] == "EXPIRED"
    assert get(undelivered)["state"] == "REFUNDED" and get(undelivered)["history"][-1]["actor_role"] == "system"
    assert [h["action"] for h in get(silent)["history"]][-2:] == ["auto_confirm", "release"]
    # System actions notify both parties
    assert {n["user"] for n in outbox if n["key"] == f"esc:{undelivered['id']}:REFUNDED:buyer"} == {"baya"}
    assert any(n["key"] == f"esc:{undelivered['id']}:REFUNDED:seller" for n in outbox)


def test_mediator_resolves_dispute(client, u, order, act):
    o = order()
    act(o["id"], "baya", "fund", confirm_amount=o["amount"], confirm_reference=o["reference"])
    act(o["id"], "amine", "mark_delivered")
    act(o["id"], "baya", "open_dispute", reason="not_as_described")
    url = f"/api/v1/internal/escrow/{o['id']}/resolve"
    assert client.post(url, json={"outcome": "release_to_seller"}).status_code == 403
    r = client.post(url, headers=u.internal, json={"outcome": "release_to_seller", "note": "Photos conformes"})
    assert r.status_code == 200 and r.json()["state"] == "RELEASED"
    again = client.post(url, headers=u.internal, json={"outcome": "refund_buyer"})
    assert again.status_code == 409  # already settled
    hist = client.get(f"/api/v1/escrow/{o['id']}", headers=u.h["baya"]).json()["history"]
    assert hist[-1]["actor_role"] == "mediator" and hist[-1]["note"] == "Photos conformes"


def test_internal_endpoints_need_token(client, monkeypatch):
    assert client.post("/api/v1/internal/escrow/process-timeouts").status_code == 403
    monkeypatch.delenv("ESCROW_INTERNAL_TOKEN")
    from escrow import config
    config.get_settings.cache_clear()
    assert client.post("/api/v1/internal/escrow/process-timeouts").status_code == 503


def test_codes_are_derived_not_stored(order):
    from sqlalchemy import inspect

    from escrow.db import get_engine
    cols = {c["name"] for c in inspect(get_engine()).get_columns("esc_orders")}
    assert not {"invite_code", "handover_code"} & cols


def test_concurrent_transition_is_rejected(order):
    """Optimistic locking: a stale copy of the order can't overwrite a newer transition."""
    import pytest
    from sqlalchemy.orm.exc import StaleDataError

    from escrow import service
    from escrow.db import session_scope
    from escrow.models import EscrowOrder
    from escrow.schemas import TransitionIn
    o = order()
    with session_scope() as s1, session_scope() as s2:
        a, b = s1.get(EscrowOrder, o["id"]), s2.get(EscrowOrder, o["id"])
        service.apply_action(s1, a, "amine", TransitionIn(action="cancel"))
        s1.commit()
        with pytest.raises(StaleDataError):  # raised at autoflush or commit; the router maps it to 409
            service.apply_action(s2, b, "baya", TransitionIn(action="cancel"))
            s2.commit()


def test_production_requires_code_secret(monkeypatch):
    import pytest

    from escrow import config, db
    monkeypatch.setenv("FINFORALL_ENV", "prod")
    monkeypatch.delenv("ESCROW_CODE_SECRET", raising=False)
    config.get_settings.cache_clear()
    with pytest.raises(RuntimeError):
        db.configure("sqlite://")
