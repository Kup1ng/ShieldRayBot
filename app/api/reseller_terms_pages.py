"""Pages of the discount model: the Owner's levels and charges to decide, and a shop's «قیمت‌های من».

The pages are the React panel's (``frontend/src/panel/pages/resellers``); they read the JSON
endpoints of ``reseller_terms_api``. The Owner pages need the Owner; «قیمت‌های من» needs the
``my_prices`` feature permission and a shop of its own, so the Owner never sees a shop's page.
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from app.api.reseller_terms_api import MY_PRICES_PERMISSION, NOT_A_SHOP
from app.api.spa_pages import spa_response
from app.services.shop_scope import shop_owner_id


def register_reseller_terms_pages(
    app: FastAPI,
    *,
    require_admin: Callable[..., object],
    require_perm: Callable[[str], Callable[..., object]],
) -> None:
    """Register the three page routes; each returns the exported React page."""
    require_my_prices = require_perm(MY_PRICES_PERMISSION)

    @app.get("/resellers/levels", response_class=HTMLResponse)
    async def reseller_levels_page(staff: dict = Depends(require_admin)) -> HTMLResponse:
        return spa_response("resellers/levels")

    @app.get("/resellers/charges", response_class=HTMLResponse)
    async def reseller_charges_page(staff: dict = Depends(require_admin)) -> HTMLResponse:
        return spa_response("resellers/charges")

    @app.get("/my-prices", response_class=HTMLResponse)
    async def my_prices_page(staff: dict = Depends(require_my_prices)) -> HTMLResponse:
        if shop_owner_id(staff) is None:
            raise HTTPException(403, NOT_A_SHOP)
        return spa_response("my-prices")
