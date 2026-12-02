"""One group message of a tenant's history as JSON: its result, why people were not reached, and a resend.

Ported from upstream PGClockBot (MIT); upstream renders a page, ShieldRay's React group-message page reads
this and shows it in a sheet. The resend is a form post (``panel_fetch`` reads its redirect as JSON).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.broadcast_pages import API_PREFIX, BroadcastPage, history_row, redirect, staff_actor
from app.services.broadcast_failures import FAILURE_KINDS, KIND_UNKNOWN, BroadcastReport, broadcast_report
from app.services.broadcast_retry import RetryOffer, queue_retry, retry_offer
from app.services.redact import user_safe_error


def _retry_payload(offer: RetryOffer | None) -> dict[str, Any] | None:
    if offer is None:
        return None
    return {"failed": int(offer.failed), "with_unknown": int(offer.with_unknown), "existing_id": offer.existing_id}


def report_payload(report: BroadcastReport, offer: RetryOffer | None) -> dict[str, Any]:
    """The history row, each reason (label, one-line hint, count), the failures recorded before reasons and the resend."""
    unknown = FAILURE_KINDS[KIND_UNKNOWN]
    return {
        **history_row(report.log),
        "reasons": [
            {"kind": reason.kind.key, "label": reason.kind.label, "hint": reason.kind.hint, "count": reason.count}
            for reason in report.reasons
        ],
        "unrecorded": int(report.unrecorded),
        "unknown_hint": unknown.hint,
        # None while the message is still sending; existing_id once its one resend is queued.
        "retry": _retry_payload(offer),
    }


def register_broadcast_detail_routes(
    app: FastAPI,
    *,
    path: str,
    resolve: Callable[[dict], BroadcastPage],
    guard: Callable,
    get_db: Callable,
) -> None:
    """The detail JSON and the resend of one broadcast; it must belong to the tenant ``resolve`` picks, else 404."""

    @app.get(f"{API_PREFIX}{path}/history/{{log_id}}")
    async def broadcast_detail(
        log_id: int, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)
    ) -> JSONResponse:
        page = resolve(staff)
        report = await broadcast_report(session, log_id, shop_id=page.shop_id)
        if report is None:
            raise HTTPException(404, "این پیام پیدا نشد")
        payload = report_payload(report, await retry_offer(session, report.log))
        return JSONResponse(payload, headers={"Cache-Control": "no-store"})

    @app.post(f"{path}/history/{{log_id}}/retry")
    async def broadcast_retry(
        log_id: int, request: Request, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)
    ) -> Response:
        page = resolve(staff)
        form = await request.form()
        try:
            resend = await queue_retry(
                session,
                log_id,
                shop_id=page.shop_id,
                include_unknown=form.get("include_unknown") == "1",
                created_by=staff_actor(staff),
            )
        except ValueError as exc:
            await session.rollback()
            return redirect(page, err=user_safe_error(exc))
        return redirect(page, ok=f"ارسال دوباره در صف قرار گرفت: {resend.total} مخاطب")
