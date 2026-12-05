from typing import Literal

from pydantic import BaseModel

Lang = Literal["fr", "ar"]


class ProductCard(BaseModel):
    id: str
    simulated: bool
    title: str
    covers: str
    excludes: str
    designed_for: str
    how_it_works: str
    how_to_ask: str
    sources: list[str]


class ProductPage(BaseModel):
    items: list[ProductCard]
    total: int
    limit: int
    offset: int
    simulated: bool = True


class Comparison(BaseModel):
    items: list[ProductCard]
    simulated: bool = True


class FeedbackIn(BaseModel):
    product_type: str
    value: Literal["useful", "not_for_me", "reset"]
