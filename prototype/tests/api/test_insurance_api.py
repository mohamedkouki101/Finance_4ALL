"""F1 / F5 — catalog and comparison endpoints (spec §7)."""
import pytest
from fastapi.testclient import TestClient

from api_gateway.app.config import Settings
from api_gateway.app.main import create_app


@pytest.fixture
def client():
    return TestClient(create_app(Settings(demo_tokens={})))


def test_list_products_in_french_is_paginated_and_simulated(client):
    r = client.get("/api/v1/insurance/products?lang=fr")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 8
    assert len(body["items"]) == 8
    assert all(item["simulated"] is True for item in body["items"])
    assert body["simulated"] is True


def test_list_products_in_arabic(client):
    items = client.get("/api/v1/insurance/products?lang=ar").json()["items"]
    assert any("تأمين" in i["title"] for i in items)


def test_list_products_pagination(client):
    body = client.get("/api/v1/insurance/products?limit=3&offset=6").json()
    assert body["total"] == 8
    assert len(body["items"]) == 2
    assert (body["limit"], body["offset"]) == (3, 6)


def test_list_products_filter_by_type(client):
    items = client.get("/api/v1/insurance/products?type=livestock").json()["items"]
    assert [i["id"] for i in items] == ["livestock"]


def test_unsupported_language_is_a_422_in_the_error_envelope(client):
    r = client.get("/api/v1/insurance/products?lang=en")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_get_one_product(client):
    r = client.get("/api/v1/insurance/products/agricultural?lang=fr")
    assert r.status_code == 200
    assert r.json()["id"] == "agricultural"


def test_unknown_product_is_404(client):
    r = client.get("/api/v1/insurance/products/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_compare_two_products_side_by_side(client):
    r = client.get("/api/v1/insurance/compare?ids=agricultural,livestock&lang=fr")
    assert r.status_code == 200
    items = r.json()["items"]
    assert [i["id"] for i in items] == ["agricultural", "livestock"]
    assert set(items[0]) == set(items[1])


@pytest.mark.parametrize("ids", ["agricultural", "a,b,c,d", ""])
def test_compare_needs_two_or_three_ids(client, ids):
    r = client.get(f"/api/v1/insurance/compare?ids={ids}")
    assert r.status_code == 422


def test_compare_with_unknown_id_is_404(client):
    assert client.get("/api/v1/insurance/compare?ids=agricultural,nope").status_code == 404
