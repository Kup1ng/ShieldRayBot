"""The «ابزار و پاکسازی» area: its list page and the JSON the React page reads."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse

from app.api.spa_pages import spa_response
from app.services.tools_nav import TOOLS_LIST_HREF, tool_groups, tool_sections

TOOLS_API_PATH = "/api/panel" + TOOLS_LIST_HREF
NO_TOOLS = "دسترسی به ابزار و پاکسازی ندارید"
NO_STORE = {"Cache-Control": "private, no-store"}


def _allowed_sections(staff: dict):
    # Same visibility as the sidebar: a tool shows only when its own route would admit this staff member.
    sections = tool_sections(staff)
    if not sections:
        raise HTTPException(status_code=403, detail=NO_TOOLS)
    return sections


def register_tools_pages(app: FastAPI, *, require_staff: Callable) -> None:
    @app.get(TOOLS_LIST_HREF, response_class=HTMLResponse)
    async def tools_list(staff: dict = Depends(require_staff)) -> HTMLResponse:
        _allowed_sections(staff)
        return spa_response("tools")

    @app.get(TOOLS_API_PATH)
    async def tools_list_data(staff: dict = Depends(require_staff)) -> JSONResponse:
        return JSONResponse({"sections": tool_groups(_allowed_sections(staff))}, headers=NO_STORE)
