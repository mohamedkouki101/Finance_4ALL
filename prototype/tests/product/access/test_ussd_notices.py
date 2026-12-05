"""Security notices and language sync through dimension 4 (faked here; real wiring in the integration test)."""
from __future__ import annotations

import pytest


@pytest.fixture
def notices():
    import ussd

    got: list[dict] = []
    ussd.hooks.set_security_notifier(lambda uid, title, body, key, data: got.append(
        {"user": uid, "title": title, "body": body, "key": key, "action": data["action"]}))
    return got


def test_pin_lock_sends_one_notice_even_on_retry(phone, numbers, notices):
    p = phone(numbers.baya)
    p.dial()
    p.press("1", "0000", "1111", "2222")
    p.post("1*0000*1111*2222")  # aggregator retry of the locking request
    assert [n["action"] for n in notices] == ["pin_locked"]
    n = notices[0]
    assert n["user"] == "baya" and n["title"] == "Code PIN USSD bloqué" and "15 min" in n["body"]
    assert "+216 98 *** 456" in n["body"] and numbers.baya not in n["body"]
    assert n["key"].startswith("ussd:pin_locked:")


def test_block_unblock_and_pin_change_send_notices(phone, numbers, notices, client):
    p = phone(numbers.baya)
    p.dial()
    p.press("5", "1")
    q = phone(numbers.baya)
    q.dial()
    q.press("5", "1", numbers.pin)
    r = phone(numbers.baya)
    r.dial()
    r.press("5", "2", numbers.pin, "2468", "2468")
    client.put("/api/v1/ussd/me/transfers-block", headers=numbers.h["baya"], json={"blocked": True})
    client.put("/api/v1/ussd/me/transfers-block", headers=numbers.h["baya"], json={"blocked": True})  # no change
    assert [n["action"] for n in notices] == ["transfers_blocked", "transfers_unblocked", "pin_changed",
                                              "transfers_blocked"]
    assert all("2468" not in n["body"] and numbers.pin not in n["body"] for n in notices)


def test_activation_notices(client, numbers, phone, notices):
    phone_nb = "+21655666777"
    code = client.post("/api/v1/ussd/enrollments", headers=numbers.h["nour"],
                       json={"phone": phone_nb, "display_name": "Nour"}).json()["activation_code"]
    p = phone(phone_nb)
    p.dial()
    p.press(code, "8023", "8023")
    p.post("*".join([code, "8023", "8023"]))  # retry: no second notice
    assert [(n["user"], n["action"]) for n in notices] == [("nour", "activated")]
    client.post("/api/v1/ussd/enrollments", headers=numbers.h["nour"], json={"phone": phone_nb, "display_name": "Nour"})
    q = phone(phone_nb)
    q.dial()
    q.press("000000", "000000", "000000") if code != "000000" else q.press("111111", "111111", "111111")
    assert notices[-1]["action"] == "activation_failed"


def test_notice_in_the_users_language(phone, numbers, notices):
    p = phone(numbers.baya)
    p.dial()
    p.press("0", "2")  # Arabic, no app-language writer: kept on the USSD link
    q = phone(numbers.baya)
    q.dial()
    q.press("5", "1")
    assert notices[-1]["title"] == "تم قفل الإرسال عبر USSD"


def test_notifier_failure_never_breaks_the_menu(phone, numbers):
    import ussd

    ussd.hooks.set_security_notifier(lambda *a: 1 / 0)
    p = phone(numbers.baya)
    p.dial()
    assert p.press("5", "1").startswith("END Envois USSD bloqués.")


def test_language_chosen_on_ussd_becomes_the_app_language(phone, numbers):
    import ussd
    from ussd.models import PhoneLink

    app_lang: dict[str, str] = {}
    ussd.hooks.set_language_writer(lambda uid, lang: app_lang.__setitem__(uid, lang) or True)
    ussd.hooks.set_language_provider(app_lang.get)
    p = phone(numbers.baya)
    p.dial()
    assert p.press("0", "2") == "END تم حفظ اللغة."
    assert app_lang == {"baya": "ar"}
    with ussd.session_scope() as s:
        assert s.get(PhoneLink, numbers.baya).language is None  # the app language governs both
    assert phone(numbers.baya).dial().startswith("CON (محاكاة)")
    app_lang["baya"] = "fr"  # changed later in the app: USSD follows
    assert phone(numbers.baya).dial().startswith("CON FINFORALL")


def test_language_writer_failure_keeps_a_ussd_only_choice(phone, numbers):
    import ussd

    ussd.hooks.set_language_writer(lambda uid, lang: False)
    p = phone(numbers.baya)
    p.dial()
    p.press("0", "2")
    assert phone(numbers.baya).dial().startswith("CON (محاكاة)")


def test_every_notice_fits_dimension4_limits():
    from ussd import texts

    for lang, table in texts.NOTICES.items():
        for action in table:
            title, body = texts.notice(lang, action, phone="+216 98 *** 456", minutes=15)
            assert 0 < len(title) <= 120 and 0 < len(body) <= 500, (lang, action)
    assert set(texts.NOTICES["fr"]) == set(texts.NOTICES["ar"])
