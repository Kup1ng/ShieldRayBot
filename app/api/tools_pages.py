"""The «ابزار و پاکسازی» area: its list page, the owner's «سلامت سیستم» page with its re-run buttons, and the
JSON the React pages read."""

from __future__ import annotations

from collections.abc import Callable
from urllib.parse import quote

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.spa_pages import spa_response
from app.services.stuck_work import RERUN_PATH, request_rerun, stuck_group
from app.services.system_health import collect_health, groups_payload
from app.services.tools_nav import HEALTH_HREF, TOOLS_LIST_HREF, ToolSection, tool_groups, tool_sections

API_PREFIX = "/api/panel"
NO_TOOLS = "دسترسی به ابزار و پاکسازی ندارید"
NO_STORE = {"Cache-Control": "private, no-store"}


def _allowed_sections(staff: dict) -> tuple[ToolSection, ...]:
    # Same visibility as the sidebar: a tool shows only when its own route would admit this staff member.
    sections = tool_sections(staff)
    if not sections:
        raise HTTPException(status_code=403, detail=NO_TOOLS)
    return sections


def register_tools_pages(app: FastAPI, *, require_staff: Callable, require_admin: Callable, get_db: Callable) -> None:
    @app.get(TOOLS_LIST_HREF, response_class=HTMLResponse)
    async def tools_list(staff: dict = Depends(require_staff)) -> HTMLResponse:
        _allowed_sections(staff)
        return spa_response("tools")

    @app.get(API_PREFIX + TOOLS_LIST_HREF)
    async def tools_list_data(staff: dict = Depends(require_staff)) -> JSONResponse:
        return JSONResponse({"sections": tool_groups(_allowed_sections(staff))}, headers=NO_STORE)

    _register_health(app, require_admin=require_admin, get_db=get_db)


def _register_health(app: FastAPI, *, require_admin: Callable, get_db: Callable) -> None:
    @app.get(HEALTH_HREF, response_class=HTMLResponse)
    async def system_health_page(staff: dict = Depends(require_admin)) -> HTMLResponse:
        return spa_response("tools/health")

    @app.get(API_PREFIX + HEALTH_HREF)
    async def system_health_data(
        staff: dict = Depends(require_admin), session: AsyncSession = Depends(get_db)
    ) -> JSONResponse:
        groups = (*await collect_health(session), await stuck_group(session))
        return JSONResponse({"groups": groups_payload(groups)}, headers=NO_STORE)

    @app.post(RERUN_PATH + "/{key}")
    async def system_health_rerun(
        key: str, staff: dict = Depends(require_admin), session: AsyncSession = Depends(get_db)
    ) -> RedirectResponse:
        try:
            kind = await request_rerun(session, staff, key)
        except ValueError as exc:
            return RedirectResponse(f"{HEALTH_HREF}?err={quote(str(exc))}", status_code=303)
        done = f"«{kind.label}» همین حالا دوباره اجرا می‌شود؛ چند ثانیهٔ دیگر صفحه را تازه کنید"
        return RedirectResponse(f"{HEALTH_HREF}?ok={quote(done)}", status_code=303)
