"""Detail pages of the channel pages: one channel (the bot's rights, approval, automatic buttons, button mode, its
posts, removal) and one post (what it brought, its buttons, cancelling or forgetting it).

Every route reads the channel or post within the tenant ``resolve`` gives, so another tenant's id is a 404 (the
page itself sends the browser back to the list). Telegram is called through the tenant's own bot; reads and claims
are committed before the call. Ported from upstream PGClockBot (MIT); ShieldRay serves the React pages and JSON.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from typing import Any

from aiogram.exceptions import TelegramAPIError
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.broadcast_pages import API_PREFIX
from app.api.channel_pages import (
    BotOpener,
    ChannelPage,
    button_rows,
    channel_json,
    history_rows,
    mode_options,
    opened_bot,
    post_row,
    redirect,
)
from app.api.spa_pages import spa_response
from app.db.models import ChannelPost, ShopChannel
from app.services.broadcast_test_send import tenant_bot
from app.services.channel_post_schedule import cancel_scheduled
from app.services.channel_post_stats import forget_post, post_stats
from app.services.channel_posts import STATUS_SCHEDULED, change_post_buttons, get_post
from app.services.message_buttons import broadcast_buttons, buttons_form_context, form_inputs
from app.services.redact import user_safe_error
from app.services.rich_text import visible_text
from app.services.shop_broadcast import SHOP_NO_BOT_MESSAGE
from app.services.shop_channels import (
    MODE_LABELS,
    STATUS_ACTIVE,
    apply_rights,
    channel_info,
    get_channel,
    list_channels,
    read_bot_rights,
    remove_channel,
    set_auto_buttons,
    set_button_mode,
)

logger = logging.getLogger(__name__)

TELEGRAM_BUSY = "پاسخ تلگرام نرسید؛ چند لحظه بعد دوباره امتحان کنید"
CHANNEL_MISSING = "کانال پیدا نشد"
POST_MISSING = "پست پیدا نشد"
NOT_QUEUED = "این پست دیگر در صف نیست؛ یا منتشر شده یا قبلاً لغو شده است"
PICK_A_BUTTON = "دست‌کم یک دکمه انتخاب کنید؛ برای برداشتن همه از «⋯» استفاده کنید"


async def _channel_or_404(session: AsyncSession, page: ChannelPage, channel_id: int) -> ShopChannel:
    channel = await get_channel(session, page.shop_id, channel_id)
    if channel is None:
        raise HTTPException(404, CHANNEL_MISSING)
    return channel


async def _post_or_404(session: AsyncSession, page: ChannelPage, post_id: int) -> ChannelPost:
    post = await get_post(session, page.shop_id, post_id)
    if post is None:
        raise HTTPException(404, POST_MISSING)
    return post


async def recheck_channel(session: AsyncSession, page: ChannelPage, channel_id: int, open_bot: BotOpener) -> Response:
    """Read the bot's rights again; staff asking here also approve a channel waiting for approval."""
    channel = await _channel_or_404(session, page, channel_id)
    back, chat_id = f"{page.path}/{channel.id}", int(channel.chat_id)
    async with opened_bot(session, page, open_bot) as bot:
        if bot is None:
            return redirect(back, err=SHOP_NO_BOT_MESSAGE)
        try:
            rights = await read_bot_rights(bot, chat_id)
            chat = await bot.get_chat(chat_id) if rights.is_admin else None
        except TelegramAPIError:
            logger.warning("channel %s rights not read", chat_id, exc_info=True)
            return redirect(back, err=TELEGRAM_BUSY)
    try:
        await apply_rights(session, channel, rights, approve=True, info=channel_info(chat) if chat else None)
    except ValueError as exc:
        return redirect(back, err=user_safe_error(exc))
    return redirect(back, ok="دسترسی ربات به‌روز شد و کانال فعال است")


async def save_auto_buttons(session: AsyncSession, page: ChannelPage, channel_id: int, form: Mapping) -> Response:
    channel = await _channel_or_404(session, page, channel_id)
    back = f"{page.path}/{channel.id}"
    enabled = str(form.get("auto_enabled") or "") in {"1", "on", "true"}
    try:
        buttons = await broadcast_buttons(session, form_inputs(form), shop_id=page.shop_id)
        await set_auto_buttons(session, page.shop_id, int(channel.id), enabled=enabled, buttons=buttons)
    except ValueError as exc:
        await session.rollback()
        return redirect(back, err=user_safe_error(exc))
    return redirect(back, ok="دکمهٔ خودکار ذخیره شد" if enabled else "دکمهٔ خودکار خاموش است")


async def save_button_mode(session: AsyncSession, page: ChannelPage, channel_id: int, form: Mapping) -> Response:
    channel = await _channel_or_404(session, page, channel_id)
    back = f"{page.path}/{channel.id}"
    mode = str(form.get("button_mode") or "")
    try:
        await set_button_mode(session, page.shop_id, int(channel.id), mode)
    except ValueError as exc:
        return redirect(back, err=user_safe_error(exc))
    return redirect(back, ok=f"حالت دکمه‌ها: {MODE_LABELS[mode]}؛ برای پست‌های بعدی")


async def remove_and_leave(session: AsyncSession, page: ChannelPage, channel_id: int, open_bot: BotOpener) -> Response:
    chat_id = await remove_channel(session, page.shop_id, channel_id)
    if chat_id is None:
        raise HTTPException(404, CHANNEL_MISSING)
    async with opened_bot(session, page, open_bot) as bot:
        if bot is not None:
            try:
                await bot.leave_chat(chat_id)
            except TelegramAPIError:
                logger.info("bot did not leave channel %s", chat_id, exc_info=True)
    return redirect(page.path, ok="کانال حذف شد و ربات از آن خارج شد")


async def change_buttons(
    session: AsyncSession, page: ChannelPage, post_id: int, buttons: str | None, open_bot: BotOpener
) -> Response:
    back = f"{page.path}/posts/{post_id}"
    async with opened_bot(session, page, open_bot) as bot:
        if bot is None:
            return redirect(back, err=SHOP_NO_BOT_MESSAGE)
        try:
            await change_post_buttons(session, bot, shop_id=page.shop_id, post_id=post_id, buttons=buttons)
        except ValueError as exc:
            await session.rollback()
            return redirect(back, err=user_safe_error(exc))
    return redirect(back, ok="دکمه‌های پست عوض شد" if buttons else "دکمه‌ها از پست برداشته شد")


async def save_post_buttons(
    session: AsyncSession, page: ChannelPage, post_id: int, form: Mapping, open_bot: BotOpener
) -> Response:
    post = await _post_or_404(session, page, post_id)
    back = f"{page.path}/posts/{post.id}"
    try:
        buttons = await broadcast_buttons(session, form_inputs(form), shop_id=page.shop_id)
    except ValueError as exc:
        return redirect(back, err=user_safe_error(exc))
    if not buttons:
        return redirect(back, err=PICK_A_BUTTON)
    return await change_buttons(session, page, int(post.id), buttons, open_bot)


async def channel_payload(session: AsyncSession, page: ChannelPage, channel_id: int) -> dict[str, Any]:
    """One channel: its state, the button mode choices, the automatic buttons and the channel's own posts."""
    channel = await _channel_or_404(session, page, channel_id)
    channels = await list_channels(session, page.shop_id)
    return {
        **(await buttons_form_context(session, page.shop_id)),
        "page_path": page.path,
        "channel": channel_json(channel),
        "mode_options": mode_options(),
        # The saved rows; a save posts its rows with the switch, so switching off with them keeps them for later.
        "auto_buttons": button_rows(channel.auto_buttons),
        "history": await history_rows(session, page, channels, channel_id=int(channel.id)),
    }


async def post_payload(session: AsyncSession, page: ChannelPage, post_id: int) -> dict[str, Any]:
    """One post: its result, its buttons and which actions it allows now."""
    post = await _post_or_404(session, page, post_id)
    channels = {int(c.id): c for c in await list_channels(session, page.shop_id)}
    counts = await post_stats(session, page.shop_id, [int(post.id)])
    row = post_row(post, channels, counts)
    channel = channels.get(int(post.channel_id))
    may_edit = bool(post.message_id) and channel is not None and channel.status == STATUS_ACTIVE
    return {
        **(await buttons_form_context(session, page.shop_id)),
        "page_path": page.path,
        "post": {
            **row,
            "text": visible_text(post.text),
            "buttons": button_rows(post.buttons),
            "can_edit_buttons": may_edit,
            "can_clear_buttons": may_edit and bool(post.buttons),
            "can_cancel": row["status"] == STATUS_SCHEDULED,
        },
    }


def _json(payload: dict[str, Any]) -> JSONResponse:
    return JSONResponse(payload, headers={"Cache-Control": "no-store"})


def register_channel_detail_routes(
    app: FastAPI,
    *,
    resolve: Callable[[dict], ChannelPage],
    path: str,
    guard: Callable,
    get_db: Callable,
    open_bot: BotOpener = tenant_bot,
) -> None:
    _register_channel_routes(app, resolve=resolve, path=path, guard=guard, get_db=get_db, open_bot=open_bot)
    _register_post_routes(app, resolve=resolve, path=path, guard=guard, get_db=get_db, open_bot=open_bot)


def _register_channel_routes(
    app: FastAPI, *, resolve: Callable[[dict], ChannelPage], path: str, guard: Callable, get_db: Callable,
    open_bot: BotOpener,
) -> None:
    @app.get(f"{path}/{{channel_id:int}}")
    async def channel_detail_page(
        channel_id: int, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)
    ) -> Response:
        page = resolve(staff)
        if await get_channel(session, page.shop_id, channel_id) is None:
            return redirect(page.path, err=CHANNEL_MISSING)
        return spa_response(f"{page.spa_page}/detail")

    @app.get(f"{API_PREFIX}{path}/{{channel_id:int}}")
    async def channel_detail_data(
        channel_id: int, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)
    ) -> JSONResponse:
        return _json(await channel_payload(session, resolve(staff), channel_id))

    @app.post(f"{path}/{{channel_id:int}}/recheck")
    async def channel_recheck(channel_id: int, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)) -> Response:
        return await recheck_channel(session, resolve(staff), channel_id, open_bot)

    @app.post(f"{path}/{{channel_id:int}}/auto")
    async def channel_auto(
        request: Request, channel_id: int, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)
    ) -> Response:
        page = resolve(staff)
        return await save_auto_buttons(session, page, channel_id, await request.form())

    @app.post(f"{path}/{{channel_id:int}}/mode")
    async def channel_mode(
        request: Request, channel_id: int, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)
    ) -> Response:
        page = resolve(staff)
        return await save_button_mode(session, page, channel_id, await request.form())

    @app.post(f"{path}/{{channel_id:int}}/remove")
    async def channel_remove(channel_id: int, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)) -> Response:
        return await remove_and_leave(session, resolve(staff), channel_id, open_bot)


def _register_post_routes(
    app: FastAPI, *, resolve: Callable[[dict], ChannelPage], path: str, guard: Callable, get_db: Callable,
    open_bot: BotOpener,
) -> None:
    @app.get(f"{path}/posts/{{post_id:int}}")
    async def channel_post_page(
        post_id: int, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)
    ) -> Response:
        page = resolve(staff)
        if await get_post(session, page.shop_id, post_id) is None:
            return redirect(page.path, err=POST_MISSING)
        return spa_response(f"{page.spa_page}/post")

    @app.get(f"{API_PREFIX}{path}/posts/{{post_id:int}}")
    async def channel_post_data(
        post_id: int, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)
    ) -> JSONResponse:
        return _json(await post_payload(session, resolve(staff), post_id))

    @app.post(f"{path}/posts/{{post_id:int}}/buttons")
    async def channel_post_buttons(
        request: Request, post_id: int, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)
    ) -> Response:
        page = resolve(staff)
        return await save_post_buttons(session, page, post_id, await request.form(), open_bot)

    @app.post(f"{path}/posts/{{post_id:int}}/clear")
    async def channel_post_clear(post_id: int, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)) -> Response:
        page = resolve(staff)
        post = await _post_or_404(session, page, post_id)
        return await change_buttons(session, page, int(post.id), None, open_bot)

    @app.post(f"{path}/posts/{{post_id:int}}/cancel")
    async def channel_post_cancel(post_id: int, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)) -> Response:
        page = resolve(staff)
        post = await _post_or_404(session, page, post_id)
        back = f"{page.path}/posts/{post.id}"
        if not await cancel_scheduled(session, page.shop_id, int(post.id)):
            return redirect(back, err=NOT_QUEUED)
        return redirect(back, ok="انتشار این پست لغو شد")

    @app.post(f"{path}/posts/{{post_id:int}}/forget")
    async def channel_post_forget(post_id: int, staff: dict = Depends(guard), session: AsyncSession = Depends(get_db)) -> Response:
        page = resolve(staff)
        if not await forget_post(session, page.shop_id, post_id):
            raise HTTPException(404, POST_MISSING)
        return redirect(page.path, ok="از تاریخچه حذف شد؛ پست در کانال همان‌طور می‌ماند")
