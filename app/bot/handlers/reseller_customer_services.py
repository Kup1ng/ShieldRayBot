"""Shop-bot staff: live service info, link and removal for a shop customer.

Every step is shop-scoped: shop from the bot the update arrived on (never from callback
data), ``customer_services`` permission, ``is_shop_customer``, and
``get_owned_service(..., shop_id=owner)``. A shop never renews or tops up a service for free;
its customer buys a renewal or an add-on. Panel timeouts stay fail-closed where the service
layer already does; handlers roll the session back and tell staff not to tap again when the
outcome is uncertain.
"""

from __future__ import annotations

import asyncio
import html
import logging
from dataclasses import dataclass

import httpx
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import keyboards as kb
from app.bot.handlers.action_reason import ask_reason, take_reason
from app.services.action_reasons import bot_actor
from app.services.customer_action_notices import NoticeTarget, log_and_notify
from app.bot.tg_utils import safe_edit_text
from app.db.models import BotUser, ResellerProfile, UserService
from app.services import bot_feedback_texts as feedback
from app.services.bot_user_admin import (
    CUSTOMER_SERVICES_PERMISSION,
    admin_delete_service,
    get_owned_service,
    list_service_snapshots,
    service_snapshot,
    snapshot_telegram_lines,
)
from app.services.chat_records import keep_sent
from app.services.db_safe import rollback_quiet
from app.services.pasarguard import PasarGuardError
from app.services.redact import user_safe_error
from app.services.reseller_access import load_reseller_actor, shop_panel_staff
from app.services.resellers import has_bot_perm
from app.services.service_import import admin_delete_pg_flag, is_external_service
from app.services.shop_membership import is_shop_customer
from app.services.staff_cards import (
    SERVICE_BUTTON_LIMIT,
    format_services_list,
    format_services_list_header,
)

logger = logging.getLogger(__name__)
router = Router(name="reseller_customer_services")

PERMISSION = CUSTOMER_SERVICES_PERMISSION
PREFIX = "res"
UNKNOWN_OUTCOME = (
    "وضعیت نامشخص است — ممکن است اعمال شده باشد. دوباره نزنید؛ "
    "جزئیات سرویس را باز کنید و وضعیت را ببینید."
)
PANEL_UNCERTAIN = (asyncio.TimeoutError, PasarGuardError, httpx.HTTPError)


@dataclass(frozen=True, slots=True)
class ShopServiceTarget:
    owner_id: int
    profile: ResellerProfile
    user_id: int
    service_id: int | None = None


def services_button(user_id: int) -> InlineKeyboardButton:
    return InlineKeyboardButton(
        text="📦 اطلاعات و ویرایش سرویس",
        callback_data=f"{PREFIX}:svcs:{int(user_id)}",
    )


def manage_service_button(user_id: int, service_id: int) -> InlineKeyboardButton:
    return InlineKeyboardButton(
        text="⚙️ مدیریت سرویس",
        callback_data=f"{PREFIX}:svc:{int(user_id)}:{int(service_id)}",
    )


def may_manage_customer_services(profile: ResellerProfile | None) -> bool:
    return has_bot_perm(profile, PERMISSION)


def _services_keyboard(user_id: int, service_ids: list[int]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"سرویس #{sid}", callback_data=f"{PREFIX}:svc:{user_id}:{sid}")]
        for sid in service_ids[:SERVICE_BUTTON_LIMIT]
    ]
    rows.append([kb.back_button(None, f"{PREFIX}:user:{user_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _service_actions(user_id: int, service_id: int) -> InlineKeyboardMarkup:
    ids = f"{user_id}:{service_id}"
    # No free renewal or volume/time change: a shop's customer gets those only by buying.
    actions = [
        InlineKeyboardButton(text="🔗 لینک سرویس", callback_data=f"{PREFIX}:svclink:{ids}"),
        InlineKeyboardButton(text="🗑 حذف سرویس", callback_data=f"{PREFIX}:svcdelask:{ids}"),
    ]
    rows = kb.chunk_buttons(actions, cols=2)
    rows.append([kb.back_button(None, f"{PREFIX}:svcs:{user_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _delete_confirm(user_id: int, service_id: int, *, external: bool) -> InlineKeyboardMarkup:
    cancel = InlineKeyboardButton(text="انصراف", callback_data=f"{PREFIX}:svc:{user_id}:{service_id}")
    if external:
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🔗 فقط جدا شود (حساب پنل می‌ماند)",
                        callback_data=f"{PREFIX}:svcdel:{user_id}:{service_id}",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="🗑 حذف همراه حساب پاسارگارد",
                        callback_data=f"{PREFIX}:svcdel:{user_id}:{service_id}:pg",
                    )
                ],
                [cancel],
            ]
        )
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🗑 بله، حذف شود",
                    callback_data=f"{PREFIX}:svcdel:{user_id}:{service_id}",
                ),
                cancel,
            ]
        ]
    )


async def _resolve_target(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    *,
    is_reseller_bot: bool,
    reseller_owner_id: int | None,
    need_service: bool,
) -> ShopServiceTarget | None:
    """Authz + shop scope + customer (+ optional service id). Answers the callback on deny."""
    owner_id, profile = await load_reseller_actor(
        session,
        db_user,
        is_reseller_bot=is_reseller_bot,
        reseller_owner_id=reseller_owner_id,
    )
    if not owner_id or not profile or not has_bot_perm(profile, PERMISSION):
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return None
    parts = (callback.data or "").split(":")
    try:
        if need_service:
            if len(parts) < 4:
                raise ValueError
            user_id = int(parts[2])
            service_id = int(parts[3])
        else:
            user_id = int(parts[-1])
            service_id = None
    except ValueError:
        await callback.answer(feedback.INVALID, show_alert=True)
        return None
    user = await session.get(BotUser, int(user_id))
    if not user or not await is_shop_customer(session, user, int(owner_id)):
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return None
    return ShopServiceTarget(
        owner_id=int(owner_id),
        profile=profile,
        user_id=int(user_id),
        service_id=service_id,
    )


async def _panel_staff(callback: CallbackQuery, target: ShopServiceTarget) -> dict | None:
    """The shop's panel role for a service change; answers the callback when it is missing."""
    staff = shop_panel_staff(target.profile)
    if staff is None:
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
    return staff


async def _fail_uncertain(callback: CallbackQuery, session: AsyncSession, *, sid: int, op: str) -> None:
    await rollback_quiet(session)
    logger.warning("shop service %s uncertain sid=%s", op, sid, exc_info=True)
    await callback.answer(UNKNOWN_OUTCOME, show_alert=True)


async def _fail_known(callback: CallbackQuery, session: AsyncSession, exc: Exception) -> None:
    await rollback_quiet(session)
    await callback.answer(user_safe_error(exc, limit=160), show_alert=True)


@router.callback_query(F.data.startswith(f"{PREFIX}:svcs:"))
async def res_user_services(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
) -> None:
    target = await _resolve_target(
        callback,
        session,
        db_user,
        is_reseller_bot=is_reseller_bot,
        reseller_owner_id=reseller_owner_id,
        need_service=False,
    )
    if target is None:
        return
    await callback.answer()
    snaps = await list_service_snapshots(session, target.user_id, shop_id=target.owner_id)
    if not snaps:
        if callback.message:
            await safe_edit_text(
                callback.message,
                "این مشتری هنوز سرویسی در فروشگاه شما ندارد.",
                reply_markup=_services_keyboard(target.user_id, []),
            )
        return
    text = format_services_list(
        format_services_list_header(target.user_id),
        [snapshot_telegram_lines(snap, with_link=False) for snap in snaps[:SERVICE_BUTTON_LIMIT]],
        without_button=max(0, len(snaps) - SERVICE_BUTTON_LIMIT),
    )
    if callback.message:
        await safe_edit_text(
            callback.message,
            text,
            reply_markup=_services_keyboard(target.user_id, [s.service.id for s in snaps]),
        )


@router.callback_query(F.data.regexp(rf"^{PREFIX}:svc:\d+:\d+$"))
async def res_user_service_one(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
) -> None:
    target = await _resolve_target(
        callback,
        session,
        db_user,
        is_reseller_bot=is_reseller_bot,
        reseller_owner_id=reseller_owner_id,
        need_service=True,
    )
    if target is None or target.service_id is None:
        return
    try:
        svc = await get_owned_service(
            session,
            bot_user_id=target.user_id,
            service_id=target.service_id,
            shop_id=target.owner_id,
        )
    except ValueError as exc:
        await _fail_known(callback, session, exc)
        return
    await callback.answer()
    snap = await service_snapshot(session, svc)
    await session.commit()
    if callback.message:
        await safe_edit_text(
            callback.message,
            snapshot_telegram_lines(snap),
            reply_markup=_service_actions(target.user_id, target.service_id),
        )


@router.callback_query(F.data.startswith(f"{PREFIX}:svclink:"))
async def res_user_service_link(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
) -> None:
    target = await _resolve_target(
        callback,
        session,
        db_user,
        is_reseller_bot=is_reseller_bot,
        reseller_owner_id=reseller_owner_id,
        need_service=True,
    )
    if target is None or target.service_id is None:
        return
    try:
        svc = await get_owned_service(
            session,
            bot_user_id=target.user_id,
            service_id=target.service_id,
            shop_id=target.owner_id,
        )
        snap = await service_snapshot(session, svc)
        await session.commit()
    except ValueError as exc:
        await _fail_known(callback, session, exc)
        return
    except PANEL_UNCERTAIN:
        await _fail_uncertain(callback, session, sid=target.service_id, op="link")
        return
    url = snap.subscription_url
    if not url:
        await callback.answer("لینک اشتراک برای این سرویس موجود نیست", show_alert=True)
        return
    await callback.answer()
    if callback.message:
        with keep_sent():
            await callback.message.answer(
                f"🔗 لینک سرویس #{target.service_id}:\n<code>{html.escape(url)}</code>"
            )


async def _log_and_tell_customer(
    session: AsyncSession,
    db_user: BotUser,
    target: ShopServiceTarget,
    svc: UserService,
    *,
    action: str,
    reason: str,
    notice_action: str | None = None,
) -> None:
    """Staff log record plus the customer notice for a finished reasoned operation."""
    customer = await session.get(BotUser, int(target.user_id))
    notice = [NoticeTarget(int(target.user_id), int(customer.telegram_id or 0), target.owner_id, svc.pg_username or "")]
    await log_and_notify(
        session,
        bot_actor(db_user, shop_id=target.owner_id),
        action=action,
        target_type="service",
        target_id=int(target.service_id or 0),
        reason=reason,
        targets=notice,
        notice_action=notice_action,
    )


@router.callback_query(F.data.startswith(f"{PREFIX}:svcdelask:"))
async def res_user_service_delete_ask(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
) -> None:
    target = await _resolve_target(
        callback,
        session,
        db_user,
        is_reseller_bot=is_reseller_bot,
        reseller_owner_id=reseller_owner_id,
        need_service=True,
    )
    if target is None or target.service_id is None:
        return
    try:
        svc = await get_owned_service(
            session,
            bot_user_id=target.user_id,
            service_id=target.service_id,
            shop_id=target.owner_id,
        )
    except ValueError as exc:
        await _fail_known(callback, session, exc)
        return
    await callback.answer()
    label = svc.pg_username or f"#{target.service_id}"
    external = is_external_service(svc)
    text = (
        f"⚠️ <b>حذف سرویس #{target.service_id}</b>\n\n"
        f"سرویس <code>{html.escape(str(label))}</code> از بیرون ربات اضافه شده است.\n"
        "«جدا شود» فقط آن را از لیست مشتری برمی‌دارد و حساب VPN در پاسارگارد می‌ماند. "
        "«حذف همراه حساب» حساب پاسارگارد را هم برای همیشه حذف می‌کند و برگشت‌ناپذیر است."
        if external
        else (
            f"⚠️ <b>حذف سرویس #{target.service_id}</b>\n\n"
            f"سرویس <code>{html.escape(str(label))}</code> و کاربر پاسارگارد مرتبط "
            f"برای همیشه حذف شوند؟\nاین عمل برگشت‌ناپذیر است."
        )
    )
    if callback.message:
        await safe_edit_text(
            callback.message,
            text,
            reply_markup=_delete_confirm(target.user_id, target.service_id, external=external),
        )


@router.callback_query(F.data.regexp(rf"^{PREFIX}:svcdel:\d+:\d+(:pg)?$"))
async def res_user_service_delete(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
    state: FSMContext | None = None,
) -> None:
    target = await _resolve_target(
        callback,
        session,
        db_user,
        is_reseller_bot=is_reseller_bot,
        reseller_owner_id=reseller_owner_id,
        need_service=True,
    )
    if target is None or target.service_id is None:
        return
    parts = (callback.data or "").split(":")
    explicit_pg = len(parts) > 4 and parts[4] == "pg"
    reason = await take_reason(state, callback)
    if reason is None:
        await ask_reason(callback, state, label="علت حذف سرویس")
        return
    try:
        svc = await get_owned_service(
            session,
            bot_user_id=target.user_id,
            service_id=target.service_id,
            shop_id=target.owner_id,
        )
        detach_only = is_external_service(svc) and not explicit_pg
        staff = await _panel_staff(callback, target)
        if staff is None:
            return
        await admin_delete_service(
            session, svc, delete_pg=admin_delete_pg_flag(svc, explicit=explicit_pg), staff=staff
        )
    except ValueError as exc:
        await _fail_known(callback, session, exc)
        return
    except PANEL_UNCERTAIN:
        await _fail_uncertain(callback, session, sid=target.service_id, op="delete")
        return
    except Exception as exc:
        await rollback_quiet(session)
        logger.warning("shop service delete failed sid=%s", target.service_id, exc_info=True)
        await callback.answer(user_safe_error(exc, limit=160), show_alert=True)
        return
    done = (
        f"سرویس #{target.service_id} از لیست مشتری جدا شد؛ حساب پاسارگارد حفظ شد."
        if detach_only
        else f"سرویس #{target.service_id} حذف شد."
    )
    await _log_and_tell_customer(
        session, db_user, target, svc, action="service_delete", reason=reason,
        notice_action="service_detach" if detach_only else "service_delete",
    )
    await callback.answer(done, show_alert=True)
    if callback.message:
        await safe_edit_text(
            callback.message,
            f"✅ {done}",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[kb.back_button(None, f"{PREFIX}:svcs:{target.user_id}")]]
            ),
        )
