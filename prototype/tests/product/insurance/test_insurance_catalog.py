"""F1 — protection catalog (specs/features/fit-insurance-discovery.md §1b, §4, §7)."""
import json

import pytest

from product_services.insurance.catalog import (
    CatalogError,
    get_product,
    list_products,
    load_catalog,
)
from product_services.insurance.rules import DEFAULT_RULES

TEXT_FIELDS = ("title", "covers", "excludes", "designed_for", "how_it_works", "how_to_ask")


def test_catalog_has_eight_cards():
    assert len(load_catalog()) == 8


def test_every_card_is_simulated_and_has_fr_and_ar_text():
    for p in load_catalog():
        assert p.simulated is True
        for field in TEXT_FIELDS:
            text = getattr(p, field)
            assert text["fr"].strip() and text["ar"].strip(), (p.id, field)


def test_every_card_has_a_sources_list():
    for p in load_catalog():
        assert isinstance(p.sources, list)


def test_every_rule_points_to_a_card_in_the_catalog():
    ids = {p.id for p in load_catalog()}
    for rule in DEFAULT_RULES:
        assert rule.product_type in ids, rule.rule_id


def test_health_card_exists_for_browsing():
    assert get_product("health") is not None


def test_no_card_mentions_a_price():
    for p in load_catalog():
        for field in TEXT_FIELDS:
            for text in getattr(p, field).values():
                assert " DT" not in text and "TND" not in text and "prime" not in text.lower(), (p.id, field)


def test_list_in_one_language_returns_plain_strings():
    cards = list_products(lang="ar")
    assert all(isinstance(c["title"], str) for c in cards)
    assert all(c["simulated"] is True for c in cards)


def test_list_filtered_by_type():
    cards = list_products(type_="agricultural", lang="fr")
    assert [c["id"] for c in cards] == ["agricultural"]


def test_unknown_language_is_refused():
    with pytest.raises(ValueError):
        list_products(lang="en")


def test_unknown_product_returns_none():
    assert get_product("does-not-exist") is None


# --- the loader refuses bad catalog files ----------------------------------

def _write(tmp_path, cards):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(cards, ensure_ascii=False), encoding="utf-8")
    return path


def _valid_card(**overrides):
    card = {"id": "x", "simulated": True, "sources": []}
    card.update({f: {"fr": "texte", "ar": "نص"} for f in TEXT_FIELDS})
    card.update(overrides)
    return card


def test_loader_refuses_a_card_not_marked_simulated(tmp_path):
    with pytest.raises(CatalogError):
        load_catalog(_write(tmp_path, [_valid_card(simulated=False)]))


def test_loader_refuses_missing_arabic(tmp_path):
    with pytest.raises(CatalogError):
        load_catalog(_write(tmp_path, [_valid_card(covers={"fr": "texte"})]))


def test_loader_refuses_duplicate_ids(tmp_path):
    with pytest.raises(CatalogError):
        load_catalog(_write(tmp_path, [_valid_card(), _valid_card()]))


def test_loader_refuses_price_fields(tmp_path):
    with pytest.raises(CatalogError):
        load_catalog(_write(tmp_path, [_valid_card(price=12)]))
