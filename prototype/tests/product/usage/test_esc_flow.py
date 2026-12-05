"""Protected purchase (escrow): happy paths, handshake, handover code, permissions, history."""
from __future__ import annotations

import pytest


def fund(act, o, user="baya", amount=None, ref=None):
    return act(o["id"], user, "fund", confirm_amount=amount or o["amount"], confirm_reference=ref or o["reference"])


def test_full_happy_path_with_history(client, u, order, act, outbox):
    o = order()
    assert o["my_role"] == "buyer" and o["state"] == "CREATED" and o["allowed_actions"] == ["fund", "cancel"]
    assert o["invite_code"] is None  # only the creator sees it
    r = fund(act, o)
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "FUNDED" and r.json()["hold_reference"].startswith("SIM-HOLD-")
    assert r.json()["handover_code"] and r.json()["deadlines"]["deliver_by"]
    seller_view = client.get(f"/api/v1/escrow/{o['id']}", headers=u.h["amine"]).json()
    assert seller_view["handover_code"] is None and seller_view["allowed_actions"] == ["mark_delivered", "refund"]
    assert act(o["id"], "amine", "mark_delivered").json()["state"] == "DELIVERED"
    done = act(o["id"], "baya", "confirm_receipt").json()
    assert done["state"] == "RELEASED" and done["settlement_reference"].startswith("SIM-RELEASE-")
    assert [h["action"] for h in done["history"]] == [
        "create", "join", "fund", "mark_delivered", "confirm_receipt", "release"]
    assert done["history"][-1]["actor_role"] == "system"
    assert all("actor_id" not in h for h in done["history"])  # never leak the other party's id
    assert "Simulation" in done["disclaimer"]
    # The other party is told at each step, never the actor themselves
    assert {(n["user"], n["key"].split(":")[2]) for n in outbox if n["type"] == "escrow_update"} >= {
        ("amine", "joined"), ("amine", "FUNDED"), ("baya", "DELIVERED"), ("amine", "RELEASED"), ("baya", "RELEASED")}


def test_handover_code_confirms_at_the_door(client, u, order, act):
    o = order()
    code = fund(act, o).json()["handover_code"]
    bad = "000000" if code != "000000" else "111111"
    r = act(o["id"], "amine", "mark_delivered", handover_code=bad)
    assert r.status_code == 422 and r.json()["detail"]["code"] == "wrong_handover_code"
    assert client.get(f"/api/v1/escrow/{o['id']}", headers=u.h["baya"]).json()["state"] == "FUNDED"
    r = act(o["id"], "amine", "mark_delivered", handover_code=code)
    assert r.json()["state"] == "RELEASED"
    assert [h["action"] for h in r.json()["history"]][-3:] == ["mark_delivered", "confirm_by_code", "release"]


def test_handover_code_locks_after_too_many_attempts(client, u, order, act, monkeypatch):
    monkeypatch.setenv("ESCROW_MAX_CODE_ATTEMPTS", "2")
    from escrow import config
    config.get_settings.cache_clear()
    o = order()
    code = fund(act, o).json()["handover_code"]
    bad = "000000" if code != "000000" else "111111"
    for _ in range(2):
        assert act(o["id"], "amine", "mark_delivered", handover_code=bad).status_code == 422
    r = act(o["id"], "amine", "mark_delivered", handover_code=code)
    assert r.status_code == 423  # buyer must now confirm in the app
    assert act(o["id"], "amine", "mark_delivered").json()["state"] == "DELIVERED"


@pytest.mark.parametrize("field,value", [("amount", "319.000"), ("ref", "ESC-ABCDEF")])
def test_handshake_rejects_mismatched_terms(order, act, field, value):
    o = order()
    r = fund(act, o, **{field: value})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "confirmation_mismatch"


def test_cannot_fund_before_counterparty_joins(client, u, order, act):
    r = client.post("/api/v1/escrow", headers=u.h["baya"], json={
        "creator_role": "buyer", "title": "Téléphone (synthetic)", "amount": "450.000",
        "seller_label": "Vendeur en ligne (synthetic)"})
    o = r.json()
    assert o["my_role"] == "buyer" and o["invite_code"] and o["share_payload"].startswith("finall://escrow/join")
    assert "fund" not in o["allowed_actions"]
    assert fund(act, o).json()["detail"]["code"] == "counterparty_missing"
    j = client.post("/api/v1/escrow/join", headers=u.h["amine"],
                    json={"reference": o["reference"], "invite_code": o["invite_code"]})
    assert j.json()["my_role"] == "seller"
    assert fund(act, o).json()["state"] == "FUNDED"


@pytest.mark.parametrize("user,action,code", [
    ("amine", "confirm_receipt", 403),   # seller can't confirm for the buyer
    ("baya", "mark_delivered", 403),     # buyer can't mark delivered
    ("baya", "refund", 403),             # only the seller refunds voluntarily
    ("amine", "open_dispute", 403),
])
def test_actor_permissions(order, act, user, action, code):
    o = order()
    fund(act, o)
    extra = {"reason": "not_received"} if action == "open_dispute" else {}
    r = act(o["id"], user, action, **extra)
    assert r.status_code == code and r.json()["detail"]["code"] == "forbidden_action"


@pytest.mark.parametrize("action", ["confirm_receipt", "mark_delivered", "refund"])
def test_invalid_transitions_from_created(order, act, action):
    o = order()
    user = "baya" if action == "confirm_receipt" else "amine"
    r = act(o["id"], user, action)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "invalid_transition"


def test_terminal_state_is_final(order, act):
    o = order()
    assert act(o["id"], "amine", "cancel").json()["state"] == "CANCELLED"
    for user, action in (("baya", "cancel"), ("amine", "mark_delivered")):
        assert act(o["id"], user, action).status_code == 409
    assert fund(act, o).status_code == 409


def test_seller_can_refund_and_buyer_dispute(client, u, order, act, outbox):
    o = order()
    fund(act, o)
    r = act(o["id"], "baya", "open_dispute", reason="not_received", note="Rien reçu")
    assert r.json()["state"] == "DISPUTE" and r.json()["dispute_reason"] == "not_received"
    assert r.json()["allowed_actions"] == []
    seller = client.get(f"/api/v1/escrow/{o['id']}", headers=u.h["amine"]).json()
    assert seller["allowed_actions"] == ["refund"]
    assert act(o["id"], "amine", "refund").json()["settlement_reference"].startswith("SIM-REFUND-")
    assert any(n["user"] == "baya" and n["key"].endswith("REFUNDED:buyer") for n in outbox)


def test_dispute_requires_reason():
    from escrow.schemas import TransitionIn
    with pytest.raises(ValueError):
        TransitionIn(action="open_dispute")
