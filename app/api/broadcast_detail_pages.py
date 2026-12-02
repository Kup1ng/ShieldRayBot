"""One group message of a tenant's history as JSON: its result and why people were not reached.

Ported from upstream PGClockBot (MIT); upstream renders a page, ShieldRay's React group-message page reads
this and shows it in a sheet.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.broadcast_pages import API_PREFIX, BroadcastPage, history_row
from app.services.broadcast_failures import FAILURE_KINDS, KIND_UNKNOWN, BroadcastReport, broadcast_report


def report_payload(report: BroadcastReport) -> dict[str, Any]:
    """The history row plus each reason (label, one-line hint, count) and the failures recorded before reasons."""
    unknown = FAILURE_KINDS[KIND_UNKNOWN]
    return {
        **history_row(report.log),
        "reasons": [
            {"kind": reason.kind.key, "label": reason.kind.label, "hint": reason.kind.hint, "count": reason.count}
            for reason in report.reasons
        ],
        "unrecorded": int(report.unrecorded),
        "unknown_hint": unknown.hint,
    }


def register_broadcast_detail_routes(
    app: FastAPI,
    *,
    path: str,
    resolve: Callable[[dict], BroadcastPage],
    guard: Callable,
    get_db: Callable,
) -> None:
    """``GET /api/panel{path}/history/{id}``: the broadcast must belong to the tenant ``resolve`` picks, else 404."""

    @app.get(f"{API_PREFIX}{path}/history/{{log_id}}")
    async def broadcast_detail(
        log_id: int, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)
    ) -> JSONResponse:
        page = resolve(staff)
        report = await broadcast_report(session, log_id, shop_id=page.shop_id)
        if report is None:
            raise HTTPException(404, "این پیام پیدا نشد")
        return JSONResponse(report_payload(report), headers={"Cache-Control": "no-store"})
