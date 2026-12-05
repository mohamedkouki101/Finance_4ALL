from decimal import Decimal

import pytest


def test_no_token_is_401(client):
    r = client.get("/api/v1/autonomy/me")
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "unauthorized"


def test_dev_token_resolves_user(client, baya_headers):
    r = client.get("/api/v1/autonomy/me", headers=baya_headers)
    assert r.status_code == 200
    assert r.json()["user_id"] == "baya"


def test_dev_tokens_ignored_outside_dev(client, baya_headers, monkeypatch):
    from autonomy import config

    monkeypatch.setenv("FINFORALL_ENV", "prod")
    config.get_settings.cache_clear()
    assert client.get("/api/v1/autonomy/me", headers=baya_headers).status_code == 401


def test_request_state_wins(app):
    from fastapi.testclient import TestClient

    @app.middleware("http")
    async def gateway(request, call_next):
        request.state.user_id = "gw-user"
        return await call_next(request)

    r = TestClient(app).get("/api/v1/autonomy/me")
    assert r.json()["user_id"] == "gw-user"


def test_money_roundtrip():
    from autonomy.money import amount_str, display, to_millimes

    assert to_millimes(Decimal("12.5")) == 12500
    assert amount_str(12500) == "12.500"
    assert display(12500) == "12.500 DT"
    with pytest.raises(ValueError):
        to_millimes(Decimal("1.0001"))


@pytest.mark.parametrize("raw", ["1e30", "-1e30", "1e-30", "99999999999999999999"])
def test_money_rejects_out_of_range_as_value_error(raw):
    """I3: huge or tiny exponents must be a ValueError (422), never decimal.InvalidOperation (500)."""
    from autonomy.money import to_millimes

    with pytest.raises(ValueError):
        to_millimes(raw)
