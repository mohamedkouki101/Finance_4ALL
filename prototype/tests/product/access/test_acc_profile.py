"""Access preferences + context-aware profile: user choice wins, hints are explained and never stored."""
from __future__ import annotations

URL = "/api/v1/access"


def test_auth_required(client):
    assert client.get(f"{URL}/preferences").status_code == 401
    assert client.get(f"{URL}/profile").status_code == 401


def test_defaults_patch_and_reset(client, numbers):
    h = numbers.h["baya"]
    first = client.get(f"{URL}/preferences", headers=h).json()
    assert first["is_default"] is True and first["interface_mode"] == "standard" and first["low_data"] == "auto"
    r = client.patch(f"{URL}/preferences", headers=h, json={"interface_mode": "simplified", "text_size": "large"})
    assert r.status_code == 200 and r.json()["text_size"] == "large" and r.json()["is_default"] is False
    assert client.patch(f"{URL}/preferences", headers=h, json={"text_size": "huge"}).status_code == 422
    assert client.patch(f"{URL}/preferences", headers=h, json={"user_id": "sami"}).status_code == 422
    assert client.get(f"{URL}/preferences", headers=numbers.h["sami"]).json()["is_default"] is True  # scoped
    assert client.delete(f"{URL}/preferences", headers=h).status_code == 204
    assert client.get(f"{URL}/preferences", headers=h).json()["is_default"] is True


def test_profile_slow_network_suggests_lite_and_ussd(client, numbers):
    prof = client.get(f"{URL}/profile", headers={**numbers.h["nour"], "ECT": "2g"}).json()
    assert prof["lite_mode"] is True and prof["ussd"]["suggested"] is True and prof["ussd"]["simulated"] is True
    codes = [r["code"] for r in prof["reasons"]]
    assert "lite_slow_network" in codes and "ussd_suggested" in codes and "language_default" in codes
    assert all(r["fr"] and r["ar"] for r in prof["reasons"])
    assert prof["hints_used"] == {"save_data": False, "ect": "2g", "stored": False}


def test_user_choice_beats_hints(client, numbers):
    h = numbers.h["baya"]
    client.patch(f"{URL}/preferences", headers=h, json={"low_data": "off", "interface_mode": "simplified"})
    prof = client.get(f"{URL}/profile", headers={**h, "Save-Data": "on"}).json()
    assert prof["lite_mode"] is False and prof["guided_help"] is True
    assert [r["code"] for r in prof["reasons"]][:2] == ["lite_user_off", "simplified_user"]


def test_providers_language_and_ussd_status(client, numbers):
    import access

    access.hooks.set_language_provider(lambda uid: "ar")
    access.hooks.set_ussd_status_provider(lambda uid: "active")
    prof = client.get(f"{URL}/profile", headers={**numbers.h["baya"], "ECT": "slow-2g"}).json()
    assert prof["language"] == "ar" and prof["language_source"] == "app_preferences"
    assert prof["ussd"] == {"suggested": False, "status": "active", "service_code": "*123#", "simulated": True}


def test_wire_reads_the_real_ussd_link(client, numbers):
    import access

    wired = access.hooks.wire()
    assert wired["ussd"] is True
    access.hooks.set_language_provider(None)  # dimension 4's DB isn't configured in this test
    assert client.get(f"{URL}/profile", headers=numbers.h["baya"]).json()["ussd"]["status"] == "active"
    assert client.get(f"{URL}/profile", headers=numbers.h["nour"]).json()["ussd"]["status"] == "not_linked"
