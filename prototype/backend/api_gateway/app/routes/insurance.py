"""Fit feature endpoints (spec §7). Catalog: public, no personal data. Suggestions/feedback: auth + consent.
All offers are SIMULATED information, never real offers or prices."""
from fastapi import APIRouter, Depends, Header, Query, Request

from product_services.insurance.activity import ActivityUnavailable
from product_services.insurance.catalog import get_product, list_products
from product_services.insurance.service import ConsentRequired, UnknownProduct

from ..middleware.auth import current_user
from ..middleware.errors import ApiError
from ..middleware.idempotency import idempotent
from ..schemas.insurance import Comparison, FeedbackIn, Lang, ProductCard, ProductPage

router = APIRouter(prefix="/api/v1/insurance", tags=["insurance"])


@router.get("/products", response_model=ProductPage)
def products(
    lang: Lang = "fr",
    type: str | None = None,
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
):
    cards = list_products(type_=type, lang=lang)
    return ProductPage(items=cards[offset:offset + limit], total=len(cards), limit=limit, offset=offset)


@router.get("/products/{product_id}", response_model=ProductCard)
def product(product_id: str, lang: Lang = "fr"):
    found = get_product(product_id)
    if found is None:
        raise ApiError(404, f"Unknown product: {product_id}")
    return found.in_lang(lang)


@router.get("/compare", response_model=Comparison)
def compare(ids: str = Query(..., description="2 or 3 product ids, comma separated"), lang: Lang = "fr"):
    wanted = [i.strip() for i in ids.split(",") if i.strip()]
    if not 2 <= len(wanted) <= 3:
        raise ApiError(422, "Compare needs 2 or 3 product ids")
    cards = []
    for pid in wanted:
        found = get_product(pid)
        if found is None:
            raise ApiError(404, f"Unknown product: {pid}")
        cards.append(found.in_lang(lang))
    return Comparison(items=cards)


@router.get("/suggestions")
def suggestions(request: Request, lang: Lang = "fr", user_id: str = Depends(current_user)) -> dict:
    try:
        return request.app.state.fit.suggestions_for(user_id, lang)
    except ActivityUnavailable:
        raise ApiError(503, "Personal suggestions are not available right now. The catalog still works.")


@router.post("/feedback")
def feedback(
    body: FeedbackIn,
    request: Request,
    user_id: str = Depends(current_user),
    idempotency_key: str | None = Header(default=None),
) -> dict:
    fit = request.app.state.fit
    try:
        return idempotent(request, user_id, idempotency_key, body.model_dump(),
                          lambda: fit.give_feedback(user_id, body.product_type, body.value))
    except ConsentRequired:
        raise ApiError(403, "Turn on personal suggestions first", code="consent_required")
    except UnknownProduct:
        raise ApiError(404, f"Unknown product: {body.product_type}")


@router.get("/feedback")
def my_feedback(request: Request, user_id: str = Depends(current_user)) -> dict:
    """The user's own answers, so Settings can undo "Not for me"."""
    rows = request.app.state.fit.feedback.for_user(user_id)
    return {"items": [{"product_type": p, "value": f.value, "given_on": f.given_on.isoformat()} for p, f in sorted(rows.items())]}
