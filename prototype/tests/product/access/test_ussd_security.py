"""PIN handling, lockout, idempotency, self-block, logs and screen lengths."""
from __future__ import annotations

import logging
import re


def test_pin_never_stored_in_clear(numbers):
    import ussd
    from ussd.models import PhoneLink

    with ussd.session_scope() as s:
        link = s.get(PhoneLink, numbers.baya)
        assert link.pin_hash and numbers.pin not in link.pin_hash and len(link.pin_salt) == 32


def test_wrong_pin_counts_down_then_locks_across_sessions(phone, numbers):
    p = phone(numbers.baya)
    p.dial()
    p.press("1")
    assert p.press("0000") == "CON PIN incorrect. Essais restants: 2\nEntrez votre PIN:"
    assert p.press("1111").endswith("Essais restants: 1\nEntrez votre PIN:")
    assert p.press("2222") == "END PIN bloqué après 3 essais. Réessayez dans 15 min."
    q = phone(numbers.baya)  # a new session does not reset the lock
    q.dial()
    assert q.press("1") == "END Accès bloqué. Réessayez dans 15 min."


def test_retried_request_does_not_count_twice(phone, numbers):
    p = phone(numbers.baya)
    p.dial()
    p.press("1", "0000")
    for _ in range(3):  # aggregator retries the very same text
        assert p.post("1*0000").text.endswith("Essais restants: 2\nEntrez votre PIN:")
    assert p.press(numbers.pin).startswith("END Solde")


def test_success_resets_the_counter(phone, numbers):
    p = phone(numbers.baya)
    p.dial()
    p.press("1", "0000", "1111")
    assert p.press(numbers.pin).startswith("END Solde")
    q = phone(numbers.baya)
    q.dial()
    q.press("1", "0000")
    assert q.press("1111").endswith("Essais restants: 1\nEntrez votre PIN:")


def test_transfer_is_idempotent_on_retry(phone, numbers, events, client):
    p = phone(numbers.baya)
    p.dial()
    first = p.press("2", "50111222", "30", "1", numbers.pin)
    again = p.post("2*50111222*30*1*" + numbers.pin).text
    assert first == again and "FF-1001" in first
    assert client.get("/api/v1/ussd/receipts", headers=numbers.h["baya"]).json()["total"] == 1
    assert len(events) == 2
    q = phone(numbers.baya)
    q.dial()
    q.press("1")
    assert "382.500 DT" in q.press(numbers.pin)  # debited once


def test_alert_failure_never_fails_the_transfer(phone, numbers):
    import ussd

    def broken(event):
        raise RuntimeError("notifications down")
    ussd.hooks.set_event_sink(broken)
    ussd.hooks.subscribe(lambda t: 1 / 0)
    p = phone(numbers.baya)
    p.dial()
    assert p.press("2", "50111222", "5", "1", numbers.pin).startswith("END Envoyé")


def test_ledger_down_means_no_transfer(phone, numbers, client):
    import ussd
    from ussd.ledger import LedgerUnavailable

    class Down(ussd.SimulatedLedger):
        def transfer(self, *a, **k):
            raise LedgerUnavailable("down")

    led = Down()
    led.open_account("SIM-ACC-BAYA", 100_000)
    ussd.set_ledger(led)
    p = phone(numbers.baya)
    p.dial()
    assert p.press("2", "50111222", "5", "1", numbers.pin) == "END Service indisponible. Aucun envoi. Réessayez plus tard."
    assert client.get("/api/v1/ussd/receipts", headers=numbers.h["baya"]).json()["total"] == 0


def test_self_block_without_pin_unblock_with_pin(phone, numbers, client):
    p = phone(numbers.baya)
    p.dial()
    assert p.press("5") == "CON Sécurité\n1 Bloquer mes envois\n2 Changer mon PIN"
    assert p.press("1").startswith("END Envois USSD bloqués.")
    q = phone(numbers.baya)
    q.dial()
    assert q.press("2").startswith("END Vos envois USSD sont bloqués")
    r = phone(numbers.baya)
    r.dial()
    assert "1 Débloquer mes envois" in r.press("5")
    r.press("1")
    assert r.press(numbers.pin) == "END Envois USSD débloqués."
    acts = [a["action"] for a in client.get("/api/v1/ussd/me", headers=numbers.h["baya"]).json()["recent_activity"]]
    assert acts[:2] == ["transfers_unblocked", "transfers_blocked"]


def test_change_pin_rejects_weak_and_mismatch(phone, numbers):
    p = phone(numbers.baya)
    p.dial()
    p.press("5", "2", numbers.pin)
    assert p.press("1234").startswith("CON PIN trop simple")
    assert p.press("4444").startswith("CON PIN trop simple")
    assert p.press("2468") == "CON Confirmez le nouveau PIN:"
    assert p.press("2469") == "END Les PIN ne correspondent pas. Rien n'a été modifié."
    q = phone(numbers.baya)
    q.dial()
    q.press("5", "2", numbers.pin, "2468")
    assert q.press("2468") == "END PIN modifié."
    r = phone(numbers.baya)
    r.dial()
    r.press("1")
    assert r.press("2468").startswith("END Solde")


def test_logs_never_contain_pin_or_text(phone, numbers, caplog):
    caplog.set_level(logging.DEBUG)
    p = phone(numbers.baya)
    p.dial()
    p.press("1", "0864", numbers.pin)
    p2 = phone(numbers.baya)
    p2.dial()
    p2.press("2", "50111222", "12", "1", numbers.pin)
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "ussd session=" in logged
    assert numbers.pin not in logged and "0864" not in logged and "50111222" not in logged
    assert numbers.baya not in logged  # phone numbers are masked


def test_every_screen_fits_the_network_limit():
    from ussd import texts

    sample = dict(brand="FINFORALL", left=2, max="200.000 DT", minutes=15, amount="200.000 DT",
                  name="Abderrahmen.", phone="50 *** 222", ref="FF-10001", balance="12345.678 DT",
                  inc="9999.999 DT", out="9999.999 DT", n=12, toggle="", code="*123#")
    for lang, table in texts.TEXTS.items():
        for key in table:
            params = dict(sample, toggle=texts.t(lang, "toggle_unblock"))
            body = texts.t(lang, key, **params)
            assert texts.fits(body), (lang, key, len(body), texts.limit_for(body))
    assert texts.fits(texts.UNKNOWN_NUMBER)
    # French screens stay in GSM-7 (182 chars); Arabic ones are held to the UCS-2 limit (80)
    assert texts.limit_for(texts.t("fr", "menu", brand="FINFORALL")) == 182
    assert texts.limit_for(texts.t("ar", "menu", brand="FINFORALL")) == 80


def test_rendered_flows_fit(phone, numbers):
    import ussd
    from ussd import texts

    ussd.get_ledger().open_account("SIM-ACC-BAYA", 412_500, [
        ("transfer_in", 199_999, 1), ("merchant_payment", 150_250, 2), ("withdrawal", 100_000, 3)])
    for lang_pick in ("1", "2"):
        p = phone(numbers.baya)
        p.dial()
        p.press("0", lang_pick)
        screens = []
        for path in (["1", numbers.pin], ["2", "50111222", "199.999", "1", numbers.pin], ["3", numbers.pin],
                     ["4", numbers.pin], ["5"], ["6"], ["0"]):
            q = phone(numbers.baya)
            screens.append(q.dial())
            for step in path:
                screens.append(q.press(step))
        for s in screens:
            body = re.sub(r"^(CON|END) ", "", s)
            assert texts.fits(body) and not body.endswith("..."), (lang_pick, s)
