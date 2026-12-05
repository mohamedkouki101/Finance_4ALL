"""App side of the USSD channel: enrollment + activation from the phone, status, block, unlink, receipts."""
from __future__ import annotations

from datetime import timedelta

NOUR = "+21655666777"


def _enroll(client, numbers, phone=NOUR, user="nour", name="Nour"):
    return client.post("/api/v1/ussd/enrollments", headers=numbers.h[user],
                       json={"phone": phone, "display_name": name})


def test_app_endpoints_need_auth(client):
    assert client.get("/api/v1/ussd/me").status_code == 401
    assert client.post("/api/v1/ussd/enrollments", json={"phone": NOUR, "display_name": "Nour"}).status_code == 401
    assert client.get("/api/v1/ussd/receipts", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_enroll_then_activate_from_the_phone(client, numbers, phone):
    r = _enroll(client, numbers)
    assert r.status_code == 201, r.text
    body = r.json()
    code = body["activation_code"]
    assert len(code) == 6 and body["status"] == "pending" and body["phone_masked"] == "+216 55 *** 777"
    assert body["simulated"] is True and "*123#" in body["instructions"]["fr"]
    p = phone(NOUR)
    assert "Code d'activation" in p.dial()
    assert p.press(code) == "CON Choisissez votre PIN (4 chiffres):"
    assert p.press("1234").startswith("CON PIN trop simple")
    assert p.press("8023") == "CON Confirmez le nouveau PIN:"
    assert p.press("8023") == "END USSD activé. Composez *123# pour commencer."
    assert p.post("*".join([code, "1234", "8023", "8023"])).text.startswith("END USSD activé")  # retry
    me = client.get("/api/v1/ussd/me", headers=numbers.h["nour"]).json()
    assert me["status"] == "active" and me["daily_left"] == "500.000"
    q = phone(NOUR)
    assert q.dial().startswith("CON FINFORALL")
    q.press("1")
    assert q.press("8023") == "END Solde: 0.000 DT\n(données simulées)"
    # Baya can now send to Nour, who is shown by the name she chose
    b = phone(numbers.baya)
    b.dial()
    assert "à Nour" in b.press("2", "55666777", "15")


def test_wrong_activation_code_three_times_cancels(client, numbers, phone):
    code = _enroll(client, numbers).json()["activation_code"]
    wrong = "000000" if code != "000000" else "111111"
    p = phone(NOUR)
    p.dial()
    assert p.press(wrong).startswith("CON Code incorrect. Essais restants: 2")
    p.press(wrong)
    assert p.press(wrong) == "END Activation annulée. Recommencez depuis l'application."
    q = phone(NOUR)
    q.dial()
    assert q.press(code) == "END Activation annulée. Recommencez depuis l'application."


def test_activation_code_expires(client, numbers, phone):
    import ussd
    from ussd.models import PhoneLink

    code = _enroll(client, numbers).json()["activation_code"]
    with ussd.session_scope() as s:
        link = s.get(PhoneLink, NOUR)
        link.activation_expires_at -= timedelta(minutes=16)
        s.commit()
    p = phone(NOUR)
    p.dial()
    assert p.press(code) == "END Code expiré. Recommencez depuis l'application."


def test_enrollment_conflicts_and_validation(client, numbers):
    assert _enroll(client, numbers, phone=numbers.sami).status_code == 409  # someone else's phone
    assert _enroll(client, numbers, phone="0655666777").status_code == 422
    assert _enroll(client, numbers, name="<script>").status_code == 422
    assert _enroll(client, numbers).status_code == 201
    r = _enroll(client, numbers, phone="+21655666778")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "already_linked"


def test_reenroll_same_phone_resets_pin(client, numbers, phone):
    r = _enroll(client, numbers, phone=numbers.baya, user="baya", name="Baya")
    assert r.status_code == 201
    p = phone(numbers.baya)
    assert "Code d'activation" in p.dial()  # forgot-PIN path: old PIN no longer works


def test_block_from_app_and_unlink(client, numbers, phone):
    me = client.put("/api/v1/ussd/me/transfers-block", headers=numbers.h["baya"], json={"blocked": True}).json()
    assert me["transfers_blocked"] is True
    p = phone(numbers.baya)
    p.dial()
    assert p.press("2").startswith("END Vos envois USSD sont bloqués")
    assert client.delete("/api/v1/ussd/me", headers=numbers.h["baya"]).status_code == 204
    assert client.get("/api/v1/ussd/me", headers=numbers.h["baya"]).status_code == 404
    assert phone(numbers.baya).dial() == "END Numéro non inscrit.\nرقم غير مسجل."
    # Baya can no longer receive by USSD either
    s = phone(numbers.sami)
    s.dial()
    assert s.press("2", "98123456") == "END Destinataire introuvable. Vérifiez le numéro."


def test_receipts_are_scoped_and_paginated(client, numbers, phone):
    for amount in ("1", "2", "3"):
        p = phone(numbers.baya)
        p.dial()
        p.press("2", "50111222", amount, "1", numbers.pin)
    page = client.get("/api/v1/ussd/receipts?limit=2", headers=numbers.h["baya"]).json()
    assert page["total"] == 3 and [i["amount"] for i in page["items"]] == ["3.000", "2.000"]
    assert page["items"][0]["direction"] == "sent" and page["items"][0]["ledger_kind"] == "simulated"
    assert page["items"][0]["ledger_txn_id"].startswith("SIM-TXN-")
    assert client.get("/api/v1/ussd/receipts", headers=numbers.h["nour"]).json()["total"] == 0
    me = client.get("/api/v1/ussd/me", headers=numbers.h["baya"]).json()
    assert me["sent_today"] == "6.000" and me["daily_left"] == "494.000"


def test_simulator_is_dev_only(client, monkeypatch):
    import ussd.config

    assert client.get("/ussd-simulator").status_code == 200
    phones = client.get("/ussd-simulator/phones").json()
    assert {p["label"] for p in phones} >= {"Baya", "Sami", "Amine"}
    r = client.post("/ussd-simulator/send", json={"sessionId": "SIM-1", "phoneNumber": "+21698123456", "text": ""})
    assert r.json()["reply"].startswith("CON FINFORALL")
    monkeypatch.setenv("FINFORALL_ENV", "production")
    ussd.config.get_settings.cache_clear()
    assert client.get("/ussd-simulator").status_code == 404
    assert client.post("/ussd-simulator/send", json={"sessionId": "SIM-2", "phoneNumber": "+21698123456"}).status_code == 404
