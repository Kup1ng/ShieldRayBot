"""The marketing area's list page: every marketing section the staff member may open, grouped by topic.

The page is the React export; ``/api/panel/marketing/hub`` feeds it the groups and rows.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse

from app.api.spa_pages import spa_response
from app.services.marketing_nav import MarketingSection, marketing_hub_sections, marketing_sections
from app.services.panel_nav import MARKETING_LIST_HREF

HUB_API_PATH = "/api/panel/marketing/hub"
NO_MARKETING_ACCESS = "دسترسی به بازاریابی ندارید"


def _visible_sections(staff: dict[str, Any]) -> tuple[MarketingSection, ...]:
    """Same visibility as the sidebar: a section shows only when its own route would admit this staff member."""
    sections = marketing_sections(staff)
    if not sections:
        raise HTTPException(status_code=403, detail=NO_MARKETING_ACCESS)
    return sections


def register_marketing_pages(app: FastAPI, *, require_staff: Callable[..., Any]) -> None:
    @app.get(MARKETING_LIST_HREF, response_class=HTMLResponse)
    async def marketing_list(staff: dict = Depends(require_staff)) -> HTMLResponse:
        _visible_sections(staff)
        return spa_response("marketing")

    @app.get(HUB_API_PATH)
    async def marketing_hub(staff: dict = Depends(require_staff)) -> JSONResponse:
        groups = [asdict(group) for group in marketing_hub_sections(_visible_sections(staff))]
        return JSONResponse({"groups": groups}, headers={"Cache-Control": "no-store"})
