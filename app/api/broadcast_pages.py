"""Group-message pages: one set of routes for the platform owner and for a shop.

The platform page (``/broadcast``) is the owner's; a shop page (``/shop-broadcast``) is a shop's staff with the
``broadcast`` permission, scoped to the shop resolved from the session, never from a form field. The page is the
React panel's (``frontend/src/panel/pages/marketing/GroupMessagePage.tsx``): it reads ``/api/panel<path>`` for the
composer (segments, filters, buttons, saved sets) and the history, asks ``<path>/audience`` how many people an
audience reaches, and posts the form back to ``<path>``. Sending queues the message (broadcast_queue); a
background worker delivers it.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile

from app.api.spa_pages import spa_response
from app.db.models import BroadcastLog
from app.services.broadcast import clear_broadcast_history, delete_broadcast_log, list_broadcast_history
from app.services.broadcast_audience import (
    DAYS_MAX,
    DAYS_MIN,
    GROUPS,
    checked_spec,
    count_audience,
    plan_choices,
    segments_for,
    spec_from_form,
    stored_label,
    takes_filters,
)
from app.services.broadcast_media import CAPTION_MAX, MAX_UPLOAD_BYTES, BroadcastMedia, delete_upload, media_label, write_upload
from app.services.broadcast_queue import (
    ACTIVE_STATUSES,
    MAX_TEXT_LENGTH,
    STATUS_LABELS,
    STATUS_QUEUED,
    BroadcastRequest,
    new_request_token,
    queue_broadcast,
)
from app.services.broadcast_schedule import day_choices, schedule_label, send_time_from_form
from app.services.campaigns import RECIPIENT_LIMIT
from app.services.marketing_nav import can_open_campaigns, channels_page
from app.services.message_buttons import broadcast_buttons, buttons_form_context, form_inputs
from app.services.redact import user_safe_error
from app.services.security_policy import content_length_ok
from app.services.shop_broadcast import MAX_SHOP_TEXT_UTF16, queue_shop_broadcast

PLATFORM_PATH = "/broadcast"
SHOP_PATH = "/shop-broadcast"
CAMPAIGNS_PATH = "/campaigns"
API_PREFIX = "/api/panel"
HISTORY_LIMIT = 40
SNIPPET_LENGTH = 120
MEDIA_FIELD = "media"
SHARE_FIELD = "share_buttons"
# Room for the text, buttons and filters next to the largest media file.
MAX_BODY_BYTES = MAX_UPLOAD_BYTES + 256 * 1024
TOO_LARGE = "حجم فایل بیش از حد مجاز است"


@dataclass(frozen=True, slots=True)
class BroadcastPage:
    """Which tenant a request works in: the platform (``shop_id`` None) or one shop, and the page path."""

    shop_id: int | None
    path: str

    @property
    def is_platform(self) -> bool:
        return self.shop_id is None

    @property
    def api_path(self) -> str:
        return f"{API_PREFIX}{self.path}"

    @property
    def spa_page(self) -> str:
        return self.path.strip("/")


def redirect(page: BroadcastPage, *, ok: str = "", err: str = "") -> RedirectResponse:
    key, text = ("ok", ok) if ok else ("err", err)
    query = f"?{key}={quote(text, safe='')}" if text else ""
    return RedirectResponse(page.path + query, status_code=303)


def _segment_groups(page: BroadcastPage) -> list[dict[str, object]]:
    """Segment cards grouped for the picker; a group with no segment for this tenant is left out."""
    segments = segments_for(page.shop_id)
    groups = []
    for key, label in GROUPS:
        cards = [
            {"key": s.key, "label": s.label, "hint": s.hint, "days": s.days, "filters": takes_filters(s)}
            for s in segments
            if s.group == key
        ]
        if cards:
            groups.append({"key": key, "label": label, "segments": cards})
    return groups


def queued_message(log: BroadcastLog) -> str:
    """The confirmation after a submit: when it goes out and how many people it reaches."""
    if log.send_after is not None:
        return f"زمان‌بندی شد برای {schedule_label(log.send_after)}: حدود {log.total} مخاطب. پیشرفت را در تاریخچه ببینید."
    return f"در صف ارسال قرار گرفت: {log.total} مخاطب. پیشرفت را در تاریخچه ببینید."


def history_row(row: BroadcastLog) -> dict[str, Any]:
    """One sent or queued message as the history table shows it; the text is plain data, never HTML."""
    text = row.text or ""
    return {
        "id": int(row.id),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "audience_label": stored_label(row.audience_spec, row.audience, shop_id=row.shop_id),
        "text_snippet": text[:SNIPPET_LENGTH],
        "text_truncated": len(text) > SNIPPET_LENGTH,
        "has_buttons": bool(row.buttons),
        # Its screen and plan buttons went out as bot links that survive a forward.
        "share_buttons": bool(row.share_buttons),
        "media_label": media_label(row.media_kind) if row.media_kind else "",
        "total": int(row.total or 0),
        "ok_count": int(row.ok_count or 0),
        "fail_count": int(row.fail_count or 0),
        "review_count": int(row.review_count or 0),
        "status": row.status,
        "status_label": STATUS_LABELS.get(row.status, row.status),
        "created_by": row.created_by or "",
        "is_active": row.status in ACTIVE_STATUSES,
        # «۵ آذر، ساعت ۰۹:۳۰» while a scheduled message waits; "" otherwise.
        "scheduled_for": schedule_label(row.send_after)
        if row.send_after is not None and row.status == STATUS_QUEUED
        else "",
    }


def _choices(pairs: list[tuple[int, str]]) -> list[dict[str, object]]:
    return [{"id": int(plan_id), "name": name} for plan_id, name in pairs]


async def page_data(session: AsyncSession, page: BroadcastPage, staff: Mapping[str, Any]) -> dict[str, Any]:
    """Everything the composer and the history table need, for this tenant only."""
    history = await list_broadcast_history(session, limit=HISTORY_LIMIT, shop_id=page.shop_id)
    return {
        **(await buttons_form_context(session, page.shop_id)),
        "is_platform": page.is_platform,
        "page_path": page.path,
        "segment_groups": _segment_groups(page),
        "days_min": DAYS_MIN,
        "days_max": DAYS_MAX,
        "audience_plans": _choices(await plan_choices(session, shop_id=page.shop_id)),
        # Only the owner may reach customers who turned promotional messages off (a service notice).
        "notice_allowed": page.is_platform,
        "recipient_limit": None if page.is_platform else RECIPIENT_LIMIT,
        "max_text": MAX_TEXT_LENGTH if page.is_platform else MAX_SHOP_TEXT_UTF16,
        "campaigns_href": CAMPAIGNS_PATH if can_open_campaigns(staff) else "",
        # The channel page (the owner's or this shop's) when the staff member may open it, else "".
        "channels_href": channels_page(staff) or "",
        "history": [history_row(row) for row in history],
        # A photo or video caption is shorter than a text message (Telegram's limit).
        "caption_max": CAPTION_MAX,
        # «زمان ارسال»: today and the next days (Tehran), each with its offset and label.
        "send_days": [{"offset": int(day.offset), "label": day.label} for day in day_choices()],
        # One per page load: a repeated submit of the same form queues one message.
        "request_token": new_request_token(),
    }


async def audience_count(session: AsyncSession, page: BroadcastPage, params: Mapping) -> JSONResponse:
    """How many people the audience in ``params`` reaches now; a rule violation is a 400 with a safe message."""
    try:
        spec = await checked_spec(session, spec_from_form(params, shop_id=page.shop_id), shop_id=page.shop_id)
    except ValueError as exc:
        return JSONResponse({"error": user_safe_error(exc)}, status_code=400)
    return JSONResponse({"count": await count_audience(session, spec, shop_id=page.shop_id), "label": spec.label})


async def media_from_form(form: Mapping, page: BroadcastPage) -> BroadcastMedia | None:
    """Store the photo or video chosen in the form, if any; raises ``ValueError`` with a safe reason."""
    upload = form.get(MEDIA_FIELD)
    if not isinstance(upload, UploadFile) or not upload.filename:
        return None
    data = await upload.read(MAX_UPLOAD_BYTES + 1)
    if not data:
        return None
    return await asyncio.to_thread(write_upload, data, shop_id=page.shop_id)


async def queue_from_form(
    session: AsyncSession, page: BroadcastPage, form: Mapping, *, actor: str, media: BroadcastMedia | None = None
) -> BroadcastLog:
    """Queue the composed message once (the request token makes a repeated submit return the same row)."""
    spec = spec_from_form(form, shop_id=page.shop_id)
    send_after = send_time_from_form(form)
    buttons = await broadcast_buttons(session, form_inputs(form), shop_id=page.shop_id)
    share = shares_buttons(form)
    if page.is_platform:
        return await queue_broadcast(
            session,
            text=str(form.get("text") or ""),
            audience=spec,
            created_by=actor,
            request=BroadcastRequest(
                form.get("request_token"), buttons, send_after=send_after, media=media, share_buttons=share
            ),
        )
    return await queue_shop_broadcast(
        session,
        shop_id=int(page.shop_id),
        text=form.get("text"),
        created_by=actor,
        request_key=form.get("request_token"),
        buttons=buttons,
        audience=spec,
        send_after=send_after,
        media=media,
        share_buttons=share,
    )


async def submit_form(session: AsyncSession, page: BroadcastPage, form: Mapping, *, actor: str) -> BroadcastLog:
    """Store the media, then queue; a rejected message leaves no stored file behind."""
    media = await media_from_form(form, page)
    try:
        return await queue_from_form(session, page, form, actor=actor, media=media)
    except ValueError:
        if media is not None:
            await asyncio.to_thread(delete_upload, media.file_name, shop_id=page.shop_id)
        raise


def shares_buttons(form: Mapping) -> bool:
    """The compose form asked for buttons that keep working when the message is forwarded."""
    return str(form.get(SHARE_FIELD) or "") in {"1", "on", "true"}


def staff_actor(staff: Mapping) -> str:
    return str(staff.get("username") or staff.get("bot_user_id") or "staff")[:128]


def register_broadcast_routes(
    app: FastAPI,
    *,
    path: str,
    resolve: Callable[[dict], BroadcastPage],
    guard: Callable,
    get_db: Callable,
) -> None:
    """The routes of one group-message page; ``guard`` authenticates and ``resolve`` picks the tenant (or 403)."""

    @app.get(path)
    async def broadcast_page(staff: dict = Depends(guard)) -> Response:
        return spa_response(resolve(staff).spa_page)

    @app.get(f"{API_PREFIX}{path}")
    async def broadcast_page_data(staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)) -> JSONResponse:
        page = resolve(staff)
        return JSONResponse(await page_data(session, page, staff), headers={"Cache-Control": "no-store"})

    @app.get(f"{path}/audience")
    async def broadcast_audience(request: Request, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)) -> Response:
        return await audience_count(session, resolve(staff), request.query_params)

    @app.post(path)
    async def broadcast_send(request: Request, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)) -> Response:
        page = resolve(staff)
        if not content_length_ok(request.headers.get("content-length"), MAX_BODY_BYTES):
            return redirect(page, err=TOO_LARGE)
        try:
            log = await submit_form(session, page, await request.form(), actor=staff_actor(staff))
        except ValueError as exc:
            await session.rollback()
            return redirect(page, err=user_safe_error(exc))
        return redirect(page, ok=queued_message(log))

    @app.post(f"{path}/history/clear")
    async def broadcast_history_clear(staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)) -> Response:
        page = resolve(staff)
        removed = await clear_broadcast_history(session, shop_id=page.shop_id)
        return redirect(page, ok=f"{removed} رکورد تاریخچه حذف شد")

    @app.post(f"{path}/history/{{log_id}}/delete")
    async def broadcast_history_delete(
        log_id: int, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)
    ) -> Response:
        page = resolve(staff)
        if not await delete_broadcast_log(session, log_id, shop_id=page.shop_id):
            return redirect(page, err="رکورد یافت نشد")
        return redirect(page, ok="رکورد حذف شد")
