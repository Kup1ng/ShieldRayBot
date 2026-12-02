"""Channel pages: the platform owner's (``/channels``) and a shop's (``/shop-channels``), one set of routes.

The owner's page is guarded by ``require_admin``; a shop's by the ``channel_posts`` permission and the shop
resolved from the session, never from a form field. The page lists the tenant's channels, publishes a post with
buttons, puts buttons under a post already in a channel, and lists recent posts with their counts; each channel
and each post has a detail page (``channel_detail_pages``). Telegram is called through the tenant's own bot, after
the database work of the request is committed.

Ported from upstream PGClockBot (MIT); upstream renders Jinja pages, ShieldRay serves the React page
(``spa_response``) and its JSON under ``/api/panel<path>``, and every form post answers with a redirect that
``panel_fetch`` reads as ok/err.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from aiogram import Bot
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile

from app.api.broadcast_pages import API_PREFIX, MAX_BODY_BYTES, MEDIA_FIELD, TOO_LARGE, staff_actor
from app.api.spa_pages import spa_response
from app.db.models import ChannelPost, ShopChannel
from app.services.authz import authz_from_staff, can_shop
from app.services.broadcast_media import CAPTION_MAX, MAX_UPLOAD_BYTES, delete_upload, media_label, write_upload
from app.services.broadcast_schedule import day_choices, schedule_label, send_time_from_form
from app.services.broadcast_test_send import checked_test_media, tenant_bot
from app.services.channel_post_stats import EMPTY_STATS, PostStats, list_posts, post_stats
from app.services.channel_posts import (
    ERROR_MESSAGES,
    ERROR_UNKNOWN,
    KIND_LABELS,
    STATUS_REVIEW,
    STATUS_SCHEDULED,
    PostMedia,
    PublishRequest,
    attach_buttons,
    clean_post_text,
    effective_status,
    new_request_key,
    publish_post,
)
from app.services.channel_posts import STATUS_LABELS as POST_STATUS_LABELS
from app.services.marketing_nav import PLATFORM_CHANNELS_PATH, SHOP_CHANNELS_PATH, group_message_page
from app.services.message_buttons import broadcast_buttons, buttons_form_context, form_inputs, stored_inputs
from app.services.redact import user_safe_error
from app.services.rich_text import visible_text
from app.services.security_policy import content_length_ok
from app.services.shop_broadcast import SHOP_NO_BOT_MESSAGE
from app.services.shop_channels import (
    CHANNEL_PERMISSION,
    LINK_NOT_UNDERSTOOD,
    MODE_HINTS,
    MODE_LABELS,
    STATUS_LABELS,
    channel_link,
    link_matches,
    list_channels,
    parse_post_link,
    post_link,
)
from app.services.shop_scope import ShopScopeError, resolve_shop_scope_id
from app.services.ux20 import resolve_shop_bot_username

HISTORY_SHOWN = 30
SNIPPET_LENGTH = 120
# Telegram shows no premium emoji in a post a bot sends to a channel; staff are told so after publishing.
PREMIUM_EMOJI_TAG = "<tg-emoji"
NOT_A_CHANNEL_LINK = "این لینک مال هیچ‌کدام از کانال‌های متصل نیست"
PUBLISHED = "پست با دکمه‌هایش در کانال منتشر شد"
SCHEDULED = "پست زمان‌بندی شد و در زمان انتخاب‌شده منتشر می‌شود"
ATTACHED = "دکمه‌ها زیر پست قرار گرفتند"
PREMIUM_EMOJI_LOST = (
    "؛ ایموجی‌های پریمیوم در کانال نمایش داده نمی‌شوند (برای حفظشان از ربات با «ارسال با فوروارد» منتشر کنید)"
)
# Shown beside the web compose form: only a post forwarded from the bot keeps its premium emoji.
PREMIUM_EMOJI_NOTE = (
    "تلگرام ایموجی پریمیوم پستی را که ربات در کانال می‌فرستد نمایش نمی‌دهد. برای حفظ ایموجی‌های پریمیوم، "
    "پست را از داخل ربات («📣 کانال‌ها ← پست جدید») با «ارسال با فوروارد» منتشر کنید."
)

BotOpener = Callable[[AsyncSession, int | None], AbstractAsyncContextManager[Bot | None]]


@dataclass(frozen=True, slots=True)
class ChannelPage:
    """Which tenant a request works in (``shop_id`` None = the platform) and the page path."""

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


def platform_channel_page(_staff: dict) -> ChannelPage:
    """The owner always works in the platform tenant; ``require_admin`` has already checked the owner."""
    return ChannelPage(None, PLATFORM_CHANNELS_PATH)


def shop_channel_page(staff: dict) -> ChannelPage:
    """``channel_posts`` permission plus a concrete shop id, the same rule as the marketing list entry."""
    if not can_shop(authz_from_staff(staff), CHANNEL_PERMISSION):
        raise HTTPException(403)
    try:
        scope = resolve_shop_scope_id(staff)
    except ShopScopeError as exc:
        raise HTTPException(403) from exc
    if scope is None:
        raise HTTPException(403)
    return ChannelPage(int(scope), SHOP_CHANNELS_PATH)


def redirect(target: str, *, ok: str = "", err: str = "") -> RedirectResponse:
    key, text = ("ok", ok) if ok else ("err", err)
    query = f"?{key}={quote(text, safe='')}" if text else ""
    return RedirectResponse(target + query, status_code=303)


@asynccontextmanager
async def opened_bot(session: AsyncSession, page: ChannelPage, open_bot: BotOpener) -> AsyncIterator[Bot | None]:
    """The tenant's bot, with the reads that found it committed so no transaction waits on Telegram."""
    async with open_bot(session, page.shop_id) as bot:
        await session.commit()
        yield bot


def _iso(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


def button_rows(stored: str | None) -> list[dict[str, str]]:
    """Saved buttons as the rows the web button editor starts with."""
    return [
        {"target": i.target, "label": i.label, "url": i.url, "style": i.style, "plan": i.plan} for i in stored_inputs(stored)
    ]


def channel_json(channel: ShopChannel) -> dict[str, Any]:
    """One channel as the list and the detail page show it; titles are plain data, never HTML."""
    return {
        "id": int(channel.id),
        "title": channel.title or "",
        "username": channel.username or "",
        # The public t.me link; "" for a private channel.
        "url": channel_link(channel) or "",
        "status": channel.status,
        "status_label": STATUS_LABELS.get(channel.status, channel.status),
        "can_post": bool(channel.can_post),
        "can_edit": bool(channel.can_edit),
        "auto_enabled": bool(channel.auto_enabled),
        "auto_count": len(stored_inputs(channel.auto_buttons)) if channel.auto_enabled else 0,
        "button_mode": channel.button_mode,
        "button_mode_label": MODE_LABELS.get(channel.button_mode, channel.button_mode),
        "checked_at": _iso(channel.checked_at),
        "created_at": _iso(channel.created_at),
    }


def stats_json(numbers: PostStats) -> dict[str, int]:
    return {
        "visitors": numbers.visitors,
        "new_people": numbers.new_people,
        "buyers": numbers.buyers,
        "orders": numbers.orders,
        "taps": numbers.taps,
        "tappers": numbers.tappers,
    }


def _error_code(post: ChannelPost, status: str) -> str:
    if status == STATUS_REVIEW:
        return post.error or ERROR_UNKNOWN
    return post.error or ""


def post_row(post: ChannelPost, channels: Mapping[int, ShopChannel], counts: Mapping[int, PostStats]) -> dict[str, Any]:
    """What one history row shows; the post text is reduced to the plain text it shows."""
    channel = channels.get(int(post.channel_id))
    status = effective_status(post)
    text = visible_text(post.text)
    return {
        "id": int(post.id),
        "channel_id": int(post.channel_id),
        "channel_title": channel.title if channel else "",
        "kind": post.kind,
        "kind_label": KIND_LABELS.get(post.kind, post.kind),
        "status": status,
        "status_label": POST_STATUS_LABELS.get(status, status),
        # A fixed safe reason (failed or unknown send, buttons missing under a forward); "" otherwise.
        "error_message": ERROR_MESSAGES.get(_error_code(post, status), ""),
        # Sent by forwarding the staff member's own message from the bot chat.
        "forwarded": bool(post.source_message_id),
        "text_snippet": text[:SNIPPET_LENGTH],
        "text_truncated": len(text) > SNIPPET_LENGTH,
        "media_label": media_label(post.media_kind) if post.media_kind else "",
        "button_count": len(stored_inputs(post.buttons)),
        "button_mode": post.button_mode,
        "message_id": int(post.message_id) if post.message_id else None,
        "link": (post_link(channel, post.message_id) if channel else None) or "",
        "created_at": _iso(post.created_at),
        "sent_at": _iso(post.sent_at),
        "scheduled_for": schedule_label(post.send_after) if status == STATUS_SCHEDULED and post.send_after else "",
        "stats": stats_json(counts.get(int(post.id), EMPTY_STATS)),
    }


async def history_rows(
    session: AsyncSession, page: ChannelPage, channels: list[ShopChannel], *, channel_id: int | None = None
) -> list[dict[str, Any]]:
    posts = await list_posts(session, page.shop_id, channel_id=channel_id, limit=HISTORY_SHOWN)
    counts = await post_stats(session, page.shop_id, [int(p.id) for p in posts])
    by_id = {int(c.id): c for c in channels}
    return [post_row(p, by_id, counts) for p in posts]


def mode_options() -> list[dict[str, str]]:
    """«قابل فوروارد» and «آمار دقیق لمس», each with its one-line hint."""
    return [{"value": value, "label": label, "hint": MODE_HINTS[value]} for value, label in MODE_LABELS.items()]


async def page_data(session: AsyncSession, page: ChannelPage, staff: Mapping[str, Any]) -> dict[str, Any]:
    """The list page: channels, the publish form's choices and the recent posts, for this tenant only."""
    channels = await list_channels(session, page.shop_id)
    return {
        **(await buttons_form_context(session, page.shop_id)),
        "is_platform": page.is_platform,
        "page_path": page.path,
        "channels": [channel_json(c) for c in channels],
        "history": await history_rows(session, page, channels),
        # Staff connect a channel from this bot (its «کانال‌ها» screen); "" when it has no username.
        "bot_username": await resolve_shop_bot_username(session, shop_owner_id=page.shop_id) or "",
        "group_message_href": group_message_page(staff) or "",
        "mode_options": mode_options(),
        "caption_max": CAPTION_MAX,
        "premium_emoji_note": PREMIUM_EMOJI_NOTE,
        "send_days": [{"offset": int(day.offset), "label": day.label} for day in day_choices()],
        # One per page load: a repeated submit of the same form publishes one post.
        "request_token": new_request_key(),
    }


async def media_from_form(form: Mapping, page: ChannelPage, *, keep: bool) -> PostMedia | None:
    """The chosen photo or video, checked; kept in memory for a post sent now, stored on disk (``keep``) for a
    scheduled one. ``None`` when none is chosen."""
    upload = form.get(MEDIA_FIELD)
    if not isinstance(upload, UploadFile) or not upload.filename:
        return None
    data = await upload.read(MAX_UPLOAD_BYTES + 1)
    if not data:
        return None
    media = checked_test_media(data)
    if keep:
        stored = await asyncio.to_thread(write_upload, data, shop_id=page.shop_id)
        return PostMedia(kind=stored.kind, file_name=stored.file_name)
    return PostMedia(kind=media.kind, data=media.data, extension=media.extension)


def form_channel_id(form: Mapping) -> int:
    raw = str(form.get("channel_id") or "").strip()
    if not raw.isdigit() or len(raw) > 12:
        raise ValueError("کانال را انتخاب کنید")
    return int(raw)


async def publish_from_form(
    session: AsyncSession, page: ChannelPage, form: Mapping, *, actor: str, open_bot: BotOpener
) -> ChannelPost:
    send_after = send_time_from_form(form)
    media = await media_from_form(form, page, keep=send_after is not None)
    try:
        request = PublishRequest(
            channel_id=form_channel_id(form),
            text=clean_post_text(form.get("text"), with_media=media is not None),
            buttons=await broadcast_buttons(session, form_inputs(form), shop_id=page.shop_id),
            media=media,
            request_key=str(form.get("request_token") or ""),
            created_by=actor,
            send_after=send_after,
        )
        async with opened_bot(session, page, open_bot) as bot:
            if bot is None:
                raise ValueError(SHOP_NO_BOT_MESSAGE)
            return await publish_post(session, bot, shop_id=page.shop_id, request=request)
    except ValueError:
        if media is not None and media.file_name:
            await asyncio.to_thread(delete_upload, media.file_name, shop_id=page.shop_id)
        raise


async def attach_from_form(
    session: AsyncSession, page: ChannelPage, form: Mapping, *, actor: str, open_bot: BotOpener
) -> ChannelPost:
    ref = parse_post_link(str(form.get("post_link") or ""))
    if ref is None:
        raise ValueError(LINK_NOT_UNDERSTOOD)
    channel = next((c for c in await list_channels(session, page.shop_id) if link_matches(c, ref)), None)
    if channel is None:
        raise ValueError(NOT_A_CHANNEL_LINK)
    buttons = await broadcast_buttons(session, form_inputs(form), shop_id=page.shop_id)
    async with opened_bot(session, page, open_bot) as bot:
        if bot is None:
            raise ValueError(SHOP_NO_BOT_MESSAGE)
        return await attach_buttons(
            session, bot, shop_id=page.shop_id, channel_id=int(channel.id), message_id=ref.message_id, buttons=buttons,
            created_by=actor,
        )


def register_channel_routes(
    app: FastAPI,
    *,
    resolve: Callable[[dict], ChannelPage],
    path: str,
    guard: Callable,
    get_db: Callable,
    open_bot: BotOpener = tenant_bot,
) -> None:
    """The list page, its JSON and its two forms for one tenant kind; ``guard`` authenticates, ``resolve`` scopes."""

    @app.get(path)
    async def channels_page(staff: dict = Depends(guard)) -> Response:
        return spa_response(resolve(staff).spa_page)

    @app.get(f"{API_PREFIX}{path}")
    async def channels_page_data(staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)) -> JSONResponse:
        page = resolve(staff)
        return JSONResponse(await page_data(session, page, staff), headers={"Cache-Control": "no-store"})

    @app.post(f"{path}/publish")
    async def channels_publish(request: Request, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)) -> Response:
        page = resolve(staff)
        if not content_length_ok(request.headers.get("content-length"), MAX_BODY_BYTES):
            return redirect(page.path, err=TOO_LARGE)
        try:
            post = await publish_from_form(session, page, await request.form(), actor=staff_actor(staff), open_bot=open_bot)
        except ValueError as exc:
            await session.rollback()
            return redirect(page.path, err=user_safe_error(exc))
        done = SCHEDULED if post.status == STATUS_SCHEDULED else PUBLISHED
        if PREMIUM_EMOJI_TAG in (post.text or ""):
            done += PREMIUM_EMOJI_LOST
        return redirect(f"{page.path}/posts/{post.id}", ok=done)

    @app.post(f"{path}/attach")
    async def channels_attach(request: Request, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)) -> Response:
        page = resolve(staff)
        try:
            post = await attach_from_form(session, page, await request.form(), actor=staff_actor(staff), open_bot=open_bot)
        except ValueError as exc:
            await session.rollback()
            return redirect(page.path, err=user_safe_error(exc))
        return redirect(f"{page.path}/posts/{post.id}", ok=ATTACHED)
