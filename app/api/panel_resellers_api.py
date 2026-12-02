"""JSON data endpoints of the React web panel: Resellers and shops: list, edit, applications, shop review.

Read endpoints only; actions keep posting the existing form handlers (see app/api/panel_fetch.py).
Every endpoint repeats the permission and shop-scope checks of the page it feeds. Only the Owner
manages shops.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.id_params import DbId
from app.api.reseller_pages import MINIAPP_STATUS_TEXT
from app.services.reseller_panel_edit import edit_payload, load_shop
from app.services.reseller_panel_list import (
    ListQuery,
    applications_payload,
    color_tag_payload,
    create_options_payload,
    list_payload,
    panel_settings_payload,
)
from app.services.service_shop_review import review_payload

MISSING_SHOP = "نماینده یافت نشد"
NO_STORE = {"Cache-Control": "private, no-store"}
LIST_PATH = "/resellers"


def _json(payload: dict[str, Any]) -> JSONResponse:
    return JSONResponse(payload, headers=NO_STORE)


def _back_to_list_with_error(message: str) -> JSONResponse:
    """The data endpoints' form of the old redirect: the page follows it to the list."""
    return _json({"redirect": f"{LIST_PATH}?err={quote(message, safe='')}"})


def register_panel_resellers_api(
    app: FastAPI,
    *,
    require_admin: Callable[..., Any],
    get_db: Callable[..., Any],
) -> None:
    """Register this domain's ``/api/panel/...`` endpoints."""

    @app.get("/api/panel/resellers")
    async def resellers_list(
        color: str | None = None,
        q: str | None = None,
        page: str | None = None,
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ) -> JSONResponse:
        return _json(await list_payload(session, ListQuery.parse(color, q, page), staff=staff))

    @app.get("/api/panel/resellers/create-options")
    async def reseller_create_options(staff: dict = Depends(require_admin)) -> JSONResponse:
        return _json(create_options_payload())

    @app.get("/api/panel/resellers/settings")
    async def reseller_panel_settings(
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ) -> JSONResponse:
        return _json(await panel_settings_payload(session))

    @app.get("/api/panel/resellers/applications")
    async def reseller_applications(
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ) -> JSONResponse:
        return _json(await applications_payload(session))

    @app.get("/api/panel/resellers/{user_id}/edit")
    async def reseller_edit(
        user_id: DbId,
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ) -> JSONResponse:
        payload = await edit_payload(session, user_id, miniapp_status_text=MINIAPP_STATUS_TEXT, staff=staff)
        return _back_to_list_with_error(MISSING_SHOP) if payload is None else _json(payload)

    @app.get("/api/panel/resellers/{user_id}/color-tag")
    async def reseller_color_tag(
        user_id: DbId,
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ) -> JSONResponse:
        loaded = await load_shop(session, user_id)
        if loaded is None:
            return _back_to_list_with_error(MISSING_SHOP)
        return _json(await color_tag_payload(loaded[0]))

    @app.get("/api/panel/service-shop-review")
    async def service_shop_review(
        staff: dict = Depends(require_admin),
        session: AsyncSession = Depends(get_db),
    ) -> JSONResponse:
        return _json(await review_payload(session))
