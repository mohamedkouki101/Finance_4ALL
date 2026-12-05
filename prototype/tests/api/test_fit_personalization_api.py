"""A3–A5 — consents, suggestions and feedback through the API (spec §4b, §4d, §7)."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from api_gateway.app.config import Settings
from api_gateway.app.main import create_app
from product_services.insurance.activity import ActivityUnavailable

TOKENS = {"tok-baya": "baya", "tok-producer": "producer", "tok-new": "newuser"}
BAYA = {"Authorization": "Bearer tok-baya"}
PRODUCER = {"Authorization": "Bearer tok-producer"}
CONSENT = "insurance_personalization"


class BrokenSource:
    def categorized_txns(self, user_id, today):
        raise ActivityUnavailable("down")


@pytest.fixture
def client():
    return TestClient(create_app(Settings(demo_tokens=TOKENS), today=lambda: date(2026, 12, 5)))


def consent(client, headers, granted, key=None):
    extra = {"Idempotency-Key": key} if key else {}
    return client.post("/api/v1/consents", json={"purpose": CONSENT, "granted": granted}, headers={**headers, **extra})


# --- consents -------------------------------------------------------------------

def test_consents_need_auth(client):
    assert client.get("/api/v1/consents").status_code == 401


def test_nothing_is_consented_by_default(client):
    items = client.get("/api/v1/consents", headers=BAYA).json()["items"]
    assert {i["purpose"]: i["granted"] for i in items} == {CONSENT: False, "cashflow_headsup": False}


def test_grant_then_withdraw_consent(client):
    assert consent(client, BAYA, True).json()["granted"] is True
    assert consent(client, BAYA, False).json()["granted"] is False


def test_consent_of_one_user_does_not_affect_another(client):
    consent(client, BAYA, True)
    items = client.get("/api/v1/consents", headers=PRODUCER).json()["items"]
    assert all(i["granted"] is False for i in items)


def test_unknown_consent_purpose_is_rejected(client):
    r = client.post("/api/v1/consents", json={"purpose": "sell_my_data", "granted": True}, headers=BAYA)
    assert r.status_code == 422


def test_same_idempotency_key_with_a_different_body_is_a_conflict(client):
    consent(client, BAYA, True, key="k1")
    r = consent(client, BAYA, False, key="k1")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "conflict"


# --- suggestions ----------------------------------------------------------------

def test_suggestions_need_auth(client):
    assert client.get("/api/v1/insurance/suggestions").status_code == 401


def test_without_consent_suggestions_ask_for_consent(client):
    body = client.get("/api/v1/insurance/suggestions", headers=BAYA).json()
    assert body["consent_required"] is True
    assert "suggestions" not in body


def test_with_consent_baya_gets_explained_suggestions(client):
    consent(client, BAYA, True)
    body = client.get("/api/v1/insurance/suggestions?lang=fr", headers=BAYA).json()
    assert body["consent_required"] is False
    assert body["simulated"] is True
    first = body["suggestions"][0]
    assert first["product_type"] == "accident_travel"
    assert "transport" in first["reason"] and "pas une offre" in first["reason"]
    assert first["title"] == "Assurance accident et déplacement"
    assert first["rule_version"].startswith("fit-rules-v1")


def test_suggestions_in_arabic(client):
    consent(client, BAYA, True)
    first = client.get("/api/v1/insurance/suggestions?lang=ar", headers=BAYA).json()["suggestions"][0]
    assert "ليست عرضاً" in first["reason"]


def test_new_user_gets_insufficient_data_not_an_error(client):
    new = {"Authorization": "Bearer tok-new"}
    consent(client, new, True)
    body = client.get("/api/v1/insurance/suggestions", headers=new).json()
    assert body["insufficient_data"] is True
    assert body["suggestions"] == []


def test_activity_source_down_is_503_and_catalog_still_works():
    c = TestClient(create_app(Settings(demo_tokens=TOKENS), activity=BrokenSource()))
    consent(c, BAYA, True)
    r = c.get("/api/v1/insurance/suggestions", headers=BAYA)
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "unavailable"
    assert c.get("/api/v1/insurance/products").status_code == 200


def test_suggestions_are_recorded_with_provenance(client):
    consent(client, BAYA, True)
    client.get("/api/v1/insurance/suggestions", headers=BAYA)
    records = client.app.state.fit.suggestions.for_user("baya")
    assert records and records[0].rule_id == "transport"
    assert records[0].source_txn_ids  # persona txn ids behind the count


# --- feedback -------------------------------------------------------------------

def feedback(client, headers, product_type, value):
    return client.post("/api/v1/insurance/feedback", json={"product_type": product_type, "value": value}, headers=headers)


def test_feedback_without_consent_is_refused(client):
    r = feedback(client, BAYA, "accident_travel", "not_for_me")
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "consent_required"


def test_not_for_me_hides_the_card_from_suggestions_but_not_from_the_catalog(client):
    consent(client, BAYA, True)
    assert feedback(client, BAYA, "accident_travel", "not_for_me").status_code == 200
    types = [s["product_type"] for s in client.get("/api/v1/insurance/suggestions", headers=BAYA).json()["suggestions"]]
    assert "accident_travel" not in types
    assert client.get("/api/v1/insurance/products/accident_travel").status_code == 200


def test_reset_brings_the_card_back(client):
    consent(client, BAYA, True)
    feedback(client, BAYA, "accident_travel", "not_for_me")
    feedback(client, BAYA, "accident_travel", "reset")
    types = [s["product_type"] for s in client.get("/api/v1/insurance/suggestions", headers=BAYA).json()["suggestions"]]
    assert types[0] == "accident_travel"


def test_hidden_card_comes_back_after_90_days():
    today = {"d": date(2026, 12, 5)}
    c = TestClient(create_app(Settings(demo_tokens=TOKENS), today=lambda: today["d"]))
    consent(c, BAYA, True)
    feedback(c, BAYA, "accident_travel", "not_for_me")
    today["d"] = date(2027, 3, 6)
    types = [s["product_type"] for s in c.get("/api/v1/insurance/suggestions", headers=BAYA).json()["suggestions"]]
    assert "accident_travel" in types


def test_feedback_on_unknown_card_is_404(client):
    consent(client, BAYA, True)
    assert feedback(client, BAYA, "nope", "useful").status_code == 404


def test_withdrawing_consent_deletes_suggestions_and_feedback(client):
    consent(client, BAYA, True)
    client.get("/api/v1/insurance/suggestions", headers=BAYA)
    feedback(client, BAYA, "accident_travel", "not_for_me")
    consent(client, BAYA, False)
    fit = client.app.state.fit
    assert fit.suggestions.for_user("baya") == []
    assert fit.feedback.for_user("baya") == {}
    assert client.get("/api/v1/insurance/suggestions", headers=BAYA).json()["consent_required"] is True


def test_list_my_feedback_for_the_settings_screen(client):
    consent(client, BAYA, True)
    feedback(client, BAYA, "accident_travel", "not_for_me")
    items = client.get("/api/v1/insurance/feedback", headers=BAYA).json()["items"]
    assert items == [{"product_type": "accident_travel", "value": "not_for_me", "given_on": "2026-12-05"}]


def test_demo_web_page_is_served_and_labelled_simulated(client):
    r = client.get("/demo/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "Simulé" in r.text
