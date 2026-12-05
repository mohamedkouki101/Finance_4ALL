"""USSD menu paths end to end through POST /api/v1/ussd (simulated aggregator)."""
from __future__ import annotations

from datetime import timedelta


def test_gateway_token_required(phone, numbers):
    p = phone(numbers.baya)
    assert p.post("", token=None).status_code == 401
    assert p.post("", token="wrong").status_code == 401
    assert p.post("").status_code == 200


def test_malformed_requests_are_400(client, numbers):
    h = {"X-USSD-Gateway-Token": numbers.gateway}
    assert client.post("/api/v1/ussd", headers=h, data={"sessionId": "s1", "serviceCode": "*123#",
                                                         "phoneNumber": "98123456"}).status_code == 400
    assert client.post("/api/v1/ussd", headers=h, data={"serviceCode": "*123#",
                                                         "phoneNumber": numbers.baya}).status_code == 400
    r = client.post("/api/v1/ussd", headers=h, data={"sessionId": "s1", "serviceCode": "*123#",
                                                      "phoneNumber": numbers.baya, "text": "1*abc"})
    assert r.status_code == 200 and r.text.startswith("END")


def test_main_menu_is_labelled_simulated(phone, numbers):
    menu = phone(numbers.baya).dial()
    assert menu.startswith("CON FINFORALL (SIMULATION)")
    for item in ("1 Solde", "2 Envoyer", "3 Derniers mouvements", "4 Bilan du jour", "5 Sécurité", "6 Aide",
                 "0 Langue"):
        assert item in menu


def test_unknown_number_reveals_nothing(phone):
    assert phone("+21611111111").dial() == "END Numéro non inscrit.\nرقم غير مسجل."


def test_wrong_service_code(client, numbers):
    r = client.post("/api/v1/ussd", headers={"X-USSD-Gateway-Token": numbers.gateway}, data={
        "sessionId": "s9", "serviceCode": "*999#", "phoneNumber": numbers.baya, "text": ""})
    assert r.text == "END Code de service inconnu."


def test_balance_needs_pin(phone, numbers):
    p = phone(numbers.baya)
    p.dial()
    assert p.press("1").startswith("CON Entrez votre PIN")
    assert p.press(numbers.pin) == "END Solde: 412.500 DT\n(données simulées)"


def test_send_money_full_flow_and_receipt(phone, numbers, events, client):
    p = phone(numbers.baya)
    p.dial()
    assert "destinataire" in p.press("2")
    assert p.press("50111222") == "CON Montant en DT (max 200.000 DT):"
    assert p.press("50,5") == "CON Envoyer 50.500 DT à Sami (50 *** 222)?\n1 Oui\n2 Non"
    assert p.press("1").startswith("CON Entrez votre PIN")
    done = p.press(numbers.pin)
    assert done.startswith("END Envoyé: 50.500 DT à Sami.\nRéf. FF-1001\nSolde: 362.000 DT")
    # recipient sees the money and the receipt from the app
    q = phone(numbers.sami)
    q.dial()
    q.press("1")
    assert "1330.500 DT" in q.press(numbers.pin)
    page = client.get("/api/v1/ussd/receipts", headers=numbers.h["sami"]).json()
    assert page["total"] == 1 and page["items"][0]["direction"] == "received"
    assert page["items"][0]["counterparty_label"] == "Baya" and page["items"][0]["simulated"] is True
    # exactly two alert events (debit + credit), dimension 4 shape
    assert [(e["user_id"], e["direction"], e["source"]) for e in events] == [
        ("baya", "debit", "ussd_simulator"), ("sami", "credit", "ussd_simulator")]
    assert str(events[0]["amount"]) == "50.500" and events[0]["counterparty_label"] == "Sami"


def test_send_refusals(phone, numbers):
    def attempt(*inputs):
        p = phone(numbers.baya)
        p.dial()
        return p.press("2", *inputs)

    assert attempt("12345678") == "END Destinataire introuvable. Vérifiez le numéro."
    assert attempt("5011") == "END Destinataire introuvable. Vérifiez le numéro."
    assert attempt("98123456") == "END Vous ne pouvez pas vous envoyer de l'argent."
    for bad in ("0", "-5", "abc", "1.2345", "0,000"):
        assert attempt("50111222", bad) in ("END Montant invalide.", "END Choix invalide."), bad
    assert attempt("50111222", "200.001").startswith("END Montant au-dessus de la limite")
    assert attempt("50111222", "20", "2") == "END Opération annulée. Aucun envoi."


def test_insufficient_balance_checked_after_pin(phone, numbers):
    import ussd

    ussd.get_ledger().open_account("SIM-ACC-BAYA", 10_000)
    p = phone(numbers.baya)
    p.dial()
    p.press("2", "50111222", "20", "1")
    assert p.press(numbers.pin) == "END Solde insuffisant. Aucun envoi."


def test_daily_limit(phone, numbers):
    for i in range(2):
        p = phone(numbers.sami)
        p.dial()
        assert p.press("2", "98123456", "200", "1", numbers.pin).startswith("END Envoy")
    p = phone(numbers.sami)
    p.dial()
    assert p.press("2", "98123456", "150") == "END Limite du jour atteinte. Reste aujourd'hui: 100.000 DT."


def test_recent_activity_and_today(phone, numbers):
    import ussd

    ussd.get_ledger().open_account("SIM-ACC-BAYA", 412_500, [("deposit", 150_000, 400), ("withdrawal", 5_000, 300)])
    p = phone(numbers.baya)
    p.dial()
    p.press("2", "50111222", "10", "1", numbers.pin)
    p = phone(numbers.baya)
    p.dial()
    recent = p.press("3", numbers.pin)
    lines = recent.split("\n")
    assert lines[0] == "END Derniers mouvements (DT):" and len(lines) == 4
    assert lines[1].startswith("-10.000 Transfert sortant")
    p = phone(numbers.baya)
    p.dial()
    today = p.press("4", numbers.pin)
    assert today.startswith("END Aujourd'hui (simulation):") and "Sorties 10.000 DT" in today


def test_daily_summary_provider_wins(phone, numbers):
    import ussd

    ussd.hooks.set_daily_summary_provider(lambda uid, lang: f"Bilan de {uid} ({lang})")
    p = phone(numbers.baya)
    p.dial()
    assert p.press("4", numbers.pin) == "END Bilan de baya (fr)"


def test_language_switch_to_arabic(phone, numbers):
    p = phone(numbers.baya)
    p.dial()
    assert p.press("0") == "CON 1 Français\n2 العربية"
    assert p.press("2") == "END تم حفظ اللغة."
    q = phone(numbers.baya)
    menu = q.dial()
    assert menu.startswith("CON (محاكاة)") and "1 الرصيد" in menu
    q.press("1")
    assert q.press(numbers.pin).startswith("END الرصيد: 412.500 DT")


def test_app_language_used_until_chosen_on_ussd(phone, numbers):
    import ussd

    ussd.hooks.set_language_provider(lambda uid: "ar" if uid == "sami" else None)
    assert phone(numbers.sami).dial().startswith("CON (محاكاة)")
    assert phone(numbers.baya).dial().startswith("CON FINFORALL")


def test_back_to_menu_with_00(phone, numbers):
    p = phone(numbers.baya)
    p.dial()
    p.press("2", "50111222")
    assert p.press("00").startswith("CON FINFORALL (SIMULATION)")
    p.press("1")
    assert p.press(numbers.pin).startswith("END Solde:")


def test_help_needs_no_pin(phone, numbers):
    p = phone(numbers.baya)
    p.dial()
    assert "Ne partagez jamais votre PIN" in p.press("6")


def test_session_ttl_restarts_from_menu(phone, numbers):
    import ussd
    from ussd.models import UssdSession

    p = phone(numbers.baya)
    p.dial()
    p.press("2", "50111222")
    with ussd.session_scope() as s:
        row = s.get(UssdSession, p.session_id)
        row.started_at -= timedelta(seconds=181)
        s.commit()
    assert p.press("20").startswith("CON FINFORALL (SIMULATION)")  # old inputs ignored
    assert p.press("1").startswith("CON Entrez votre PIN")
