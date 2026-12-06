"""The one FastAPI app serves every dimension: one identity, one error format, modules wired together."""
from __future__ import annotations

import pytest

TOKENS = {"tok-baya": "baya", "tok-sami": "sami", "tok-amine": "amine", "tok-nour": "nour"}
H = {u: {"Authorization": f"Bearer tok-{u}"} for u in ("baya", "sami", "amine", "nour")}


@pytest.fixture
def gateway(tmp_path, monkeypatch):
    yield from _gateway(tmp_path, monkeypatch)


@pytest.fixture
def demo_gateway(tmp_path, monkeypatch):
    """The demo backend as run for the app: FINFORALL_DEMO_ALERTS=1 seeds baya's synthetic alerts."""
    yield from _gateway(tmp_path, monkeypatch, demo_alerts=True)


def _gateway(tmp_path, monkeypatch, **overrides):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("FINFORALL_ENV", "dev")
    monkeypatch.setenv("FINFORALL_DEV_TOKENS", "")  # identity comes from the gateway only
    monkeypatch.setenv("USSD_GATEWAY_TOKEN", "gw-test")
    monkeypatch.setenv("AUTONOMY_SKIP_DOTENV", "1")
    from api_gateway.app.config import Settings
    from api_gateway.app.main import create_app

    settings = Settings(demo_tokens=TOKENS, mount_modules=True, env="dev",
                        modules_database_url=f"sqlite:///{tmp_path / 'gateway.db'}", **overrides)
    _clear_caches()
    import ussd

    ussd.set_ledger(ussd.SimulatedLedger())
    app = create_app(settings)
    yield TestClient(app)
    import access
    import autonomy
    import escrow
    import notifications
    import rewards

    for m in (escrow, rewards, ussd, access):
        m.hooks.reset()
    from autonomy import context

    context.set_provider("c2", None)
    for m in (notifications, escrow, rewards, ussd, access, autonomy):
        m.db.get_engine().dispose()
    ussd.set_ledger(ussd.SimulatedLedger())
    _clear_caches()


def _clear_caches():
    import importlib
    import sys

    from api_gateway.app.modules import PRODUCT_SERVICES

    if str(PRODUCT_SERVICES) not in sys.path:
        sys.path.insert(0, str(PRODUCT_SERVICES))
    for name in ("notifications", "escrow", "rewards", "ussd", "access", "autonomy"):
        cfg = importlib.import_module(f"{name}.config")
        if hasattr(cfg.get_settings, "cache_clear"):
            cfg.get_settings.cache_clear()


def test_every_module_is_mounted_behind_one_identity(gateway):
    assert gateway.app.state.modules == ["notifications", "escrow", "rewards", "ussd", "access", "autonomy"]
    for path in ("/api/v1/notifications", "/api/v1/escrow", "/api/v1/rewards", "/api/v1/ussd/receipts",
                 "/api/v1/access/profile", "/api/v1/autonomy/me", "/api/v1/consents"):
        assert gateway.get(path, headers=H["baya"]).status_code == 200, path
        r = gateway.get(path)
        assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized", path


def test_module_errors_keep_their_code_in_the_gateway_format(gateway):
    r = gateway.get("/api/v1/escrow/does-not-exist", headers=H["baya"])
    assert r.status_code == 404
    assert set(r.json()) == {"error"} and r.json()["error"]["code"] != "error"
    assert gateway.get("/api/v1/ussd/me", headers=H["nour"]).json()["error"]["code"] == "not_linked"  # no USSD phone


def test_ussd_transfer_reaches_dimension4_through_the_gateway(gateway):
    form = {"sessionId": "gw1", "serviceCode": "*123#", "phoneNumber": "+21698123456",
            "text": "2*50111222*12*1*1357"}
    r = gateway.post("/api/v1/ussd", headers={"X-USSD-Gateway-Token": "gw-test"}, data=form)
    assert r.status_code == 200 and r.text.startswith("END Envoy"), r.text
    items = gateway.get("/api/v1/notifications", headers=H["sami"]).json()["items"]
    assert [n["type"] for n in items] == ["transaction_receipt"]
    assert gateway.get("/ussd-simulator").status_code == 200  # dev-only demo phone


def test_protected_purchase_and_rewards_are_wired(gateway):
    r = gateway.post("/api/v1/escrow", headers=H["amine"], json={
        "creator_role": "seller", "title": "Sac (synthetic)", "amount": "50.000",
        "seller_label": "Boutique (synthetic)", "delivery_days": 3})
    assert r.status_code == 201, r.text
    o = r.json()
    j = gateway.post("/api/v1/escrow/join", headers=H["baya"],
                     json={"reference": o["reference"], "invite_code": o["invite_code"]})
    assert j.status_code == 200, j.text
    oid = o["id"]
    act = lambda user, action, **kw: gateway.post(f"/api/v1/escrow/{oid}/transition", headers=H[user],  # noqa: E731
                                                  json={"action": action, **kw})
    assert act("baya", "fund", confirm_amount="50.000", confirm_reference=o["reference"]).status_code == 200
    assert act("amine", "mark_delivered").status_code == 200
    assert act("baya", "confirm_receipt").status_code == 200
    assert gateway.get("/api/v1/rewards", headers=H["baya"]).json()["points"] > 0
    types = {n["type"] for n in gateway.get("/api/v1/notifications", headers=H["baya"]).json()["items"]}
    assert {"escrow_update", "reward_earned"} <= types


def test_demo_alerts_fill_baya_inbox_only(demo_gateway):
    body = demo_gateway.get("/api/v1/notifications", headers=H["baya"]).json()
    items = body["items"] if isinstance(body, dict) else body
    assert items, "baya's Alertes tab must not be empty on the demo backend"
    assert all(n["simulated"] for n in items)
    nour = demo_gateway.get("/api/v1/notifications", headers=H["nour"]).json()
    assert not (nour["items"] if isinstance(nour, dict) else nour)  # other users keep their empty state


def test_demo_alerts_are_off_by_default(gateway):
    body = gateway.get("/api/v1/notifications", headers=H["baya"]).json()
    assert not (body["items"] if isinstance(body, dict) else body)
