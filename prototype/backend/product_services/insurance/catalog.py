"""Fit feature — simulated protection catalog (spec: specs/features/fit-insurance-discovery.md).

Cards are written by the team in plain words: no insurer names, no prices, every card simulated.
The loader refuses any file that breaks those rules, so a bad edit fails at startup, not in the demo.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "data" / "synthetic" / "insurance_catalog.json"
LANGS = ("fr", "ar")
TEXT_FIELDS = ("title", "covers", "excludes", "designed_for", "how_it_works", "how_to_ask")
FORBIDDEN_KEYS = frozenset({"price", "prix", "premium", "prime", "cost", "tarif"})


class CatalogError(ValueError):
    pass


@dataclass(frozen=True)
class Product:
    id: str
    simulated: bool
    title: dict[str, str]
    covers: dict[str, str]
    excludes: dict[str, str]
    designed_for: dict[str, str]
    how_it_works: dict[str, str]
    how_to_ask: dict[str, str]
    sources: list[str] = field(default_factory=list)

    def in_lang(self, lang: str) -> dict:
        card = {"id": self.id, "simulated": self.simulated, "sources": list(self.sources)}
        card.update({f: getattr(self, f)[lang] for f in TEXT_FIELDS})
        return card


def load_catalog(path: Path | str | None = None) -> list[Product]:
    if path is None:
        return list(_default_catalog())
    return _load(Path(path))


@lru_cache(maxsize=1)
def _default_catalog() -> tuple[Product, ...]:
    return tuple(_load(DEFAULT_PATH))


def _load(path: Path) -> list[Product]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    products, seen = [], set()
    for card in raw:
        pid = card.get("id")
        if not pid or pid in seen:
            raise CatalogError(f"missing or duplicate id: {pid!r}")
        seen.add(pid)
        if card.get("simulated") is not True:
            raise CatalogError(f"{pid}: every card must be simulated")
        if FORBIDDEN_KEYS & set(card):
            raise CatalogError(f"{pid}: prices are not allowed in the catalog")
        for f in TEXT_FIELDS:
            text = card.get(f) or {}
            if not all(isinstance(text.get(lang), str) and text[lang].strip() for lang in LANGS):
                raise CatalogError(f"{pid}.{f}: needs non-empty fr and ar text")
        if not isinstance(card.get("sources", []), list):
            raise CatalogError(f"{pid}: sources must be a list")
        products.append(Product(
            id=pid, simulated=True, sources=list(card.get("sources", [])),
            **{f: dict(card[f]) for f in TEXT_FIELDS},
        ))
    return products


def list_products(type_: str | None = None, lang: str = "fr") -> list[dict]:
    if lang not in LANGS:
        raise ValueError(f"lang must be one of {LANGS}")
    return [p.in_lang(lang) for p in load_catalog() if type_ is None or p.id == type_]


def get_product(product_id: str) -> Product | None:
    return next((p for p in load_catalog() if p.id == product_id), None)
