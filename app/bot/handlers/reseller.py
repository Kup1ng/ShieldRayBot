from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import keyboards as kb
from app.config import get_settings
from app.db.models import (
    BotUser,
    Order,
    Payment,
    PaymentStatus,
    Role,
    Ticket,
    TicketStatus,
)
from app.services.chat_records import keep_sent
from app.services.automation_review import count_review_queue
from app.services.color_tags import tag_mark
from app.bot.message_button_picker import ask_for_buttons, register_flow
from app.services.customer_marks import marks_for, marks_of
from app.bot.handlers.reseller_customer_tools import customer_tool_rows
from app.services.customer_service_lines import service_lines
from app.services.staff_rich_screens import finance_report_rich, shop_dashboard_rich
from app.services.home_overview import reseller_shop_summary
from app.services.formatting import (
    bot_user_panel_label,
    format_user_label,
    format_number,
    format_toman,
    order_status_fa,
)
from app.services.reseller_access import load_reseller_actor
from app.services.shop_membership import is_shop_customer
from app.services.resellers import get_reseller_panel_base_url, has_bot_perm
from app.bot.handlers.automation_review import review_button
from app.bot.handlers.cancellation_review import show_card as show_cancellation_card
from app.bot.handlers import stuck_orders
from app.bot.handlers.subscription_lookup import ASK_CALLBACK
from app.bot.reseller_hub_groups import back_callback_for
from app.bot.tg_utils import safe_edit_text, send_with_flood_wait
from app.services.users import get_all_settings
from app.services.redact import user_safe_error
from app.services import bot_feedback_texts as feedback
import logging

logger = logging.getLogger(__name__)

def _user_card_back(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[kb.back_button(None, f"res:user:{int(user_id)}")]])


def _group_back(action: str) -> InlineKeyboardMarkup:
    """«بازگشت» from a shop panel screen to the group it was opened from."""
    return InlineKeyboardMarkup(inline_keyboard=[[kb.back_button(None, back_callback_for(action))]])

router = Router(name="reseller")
SHOP_DM_FLOW = "shop_dm"


class ResellerStates(StatesGroup):
    user_message = State()


async def _actor(
    session: AsyncSession,
    db_user: BotUser,
    *,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    return await load_reseller_actor(
        session,
        db_user,
        is_reseller_bot=is_reseller_bot,
        reseller_owner_id=reseller_owner_id,
    )


@router.callback_query(F.data == "res:creds")
async def res_creds(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    """Credentials / deep-link card — shop owner on their shop bot or the platform bot."""
    from app.services.reseller_access import is_shop_profile_owner
    from app.services.resellers import format_reseller_access_card, get_reseller_profile

    if is_reseller_bot:
        owner_id, profile = await _actor(
            session,
            db_user,
            is_reseller_bot=is_reseller_bot,
            reseller_owner_id=reseller_owner_id,
        )
        # Assistants keep the manage hub; only the shop owner sees login secrets.
        if not owner_id or not profile or not is_shop_profile_owner(db_user, owner_id):
            await callback.answer(feedback.RESELLERS_ONLY, show_alert=True)
            return
        await callback.answer()
        from app.bot.nav_inline import reseller_access_card_keyboard

        text = await format_reseller_access_card(session, profile)
        if callback.message:
            await safe_edit_text(
                callback.message,
                text,
                reply_markup=reseller_access_card_keyboard(
                    profile, await get_all_settings(session)
                ),
            )
        return
    if db_user.role != Role.RESELLER.value:
        await callback.answer(feedback.RESELLERS_ONLY, show_alert=True)
        return
    profile = await get_reseller_profile(session, db_user.id)
    if not profile or not profile.is_active:
        await callback.answer("حساب نمایندگی شما پیدا نشد؛ با پشتیبانی تماس بگیرید", show_alert=True)
        return
    await callback.answer()
    from app.bot.nav_inline import reseller_access_card_keyboard

    text = await format_reseller_access_card(session, profile)
    if callback.message:
        await safe_edit_text(
            callback.message,
            text,
            reply_markup=reseller_access_card_keyboard(
                profile, await get_all_settings(session)
            ),
        )


@router.callback_query(F.data == "res:home")
async def res_home(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    state: FSMContext,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    """Option B: open inline manage hub (same as ``nv:res:home``).

    Full manage panel only on the dedicated shop bot — main bot redirects to
    credentials (shop isolation).
    """
    from app.bot.handlers.reply_nav import open_reseller_home

    # Main bot: never open the shop manage hub — credentials card only.
    if not is_reseller_bot:
        await res_creds(
            callback,
            session,
            db_user,
            is_reseller_bot=False,
            reseller_owner_id=None,
        )
        return
    await callback.answer()
    if not callback.message:
        return
    await open_reseller_home(
        callback.message,
        session,
        db_user,
        state,
        is_reseller_bot=True,
        reseller_owner_id=reseller_owner_id,
        push=False,
    )


@router.callback_query(F.data == "res:dash")
async def res_dash(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    owner_id, profile = await _actor(
        session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if not owner_id or not profile:
        await callback.answer(feedback.RESELLERS_ONLY, show_alert=True)
        return
    if not has_bot_perm(profile, "dashboard"):
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    await callback.answer()
    summary = await reseller_shop_summary(
        session, int(owner_id), ticket_statuses=(TicketStatus.OPEN.value, TicketStatus.ANSWERED.value),
    )
    users_n, orders_n = summary["users"], summary["orders"]
    pending_pay, open_tickets = summary["pending"], summary["tickets"]
    text = (
        "🏠 <b>خانه نماینده</b>\n\n"
        f"👥 مشتریان: {users_n}\n"
        f"🛒 سفارش‌ها: {orders_n}\n"
        f"🧾 رسید در انتظار: {pending_pay}\n"
        f"🎫 تیکت باز: {open_tickets}"
    )
    if callback.message:
        await safe_edit_text(
            callback.message, text, reply_markup=_group_back("res_dash"), rich_message=shop_dashboard_rich(summary)
        )


RES_USERS_PAGE = 10


@router.callback_query(F.data.startswith("res:users:"))
async def res_users_list(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    owner_id, profile = await _actor(
        session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if not owner_id or not profile:
        await callback.answer(feedback.RESELLERS_ONLY, show_alert=True)
        return
    if not has_bot_perm(profile, "dashboard"):
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    try:
        page = int((callback.data or "").rsplit(":", 1)[-1])
    except ValueError:
        page = 0
    page = max(0, page)
    await callback.answer()
    from app.services.users_ops import (
        bot_user_alert_flags,
        build_user_ops_row,
        load_services_by_user_ids,
        scoped_users_where,
    )

    total = (
        await session.scalar(
            select(func.count())
            .select_from(BotUser)
            .where(scoped_users_where(int(owner_id)))
        )
        or 0
    )
    result = await session.execute(
        select(BotUser)
        .where(scoped_users_where(int(owner_id)))
        .order_by(BotUser.id.desc())
        .offset(page * RES_USERS_PAGE)
        .limit(RES_USERS_PAGE)
    )
    users = list(result.scalars().all())
    by_svc = await load_services_by_user_ids(session, [int(u.id) for u in users], shop_id=int(owner_id))
    marks = await marks_for(session, int(owner_id), [int(u.id) for u in users])
    buttons: list[InlineKeyboardButton] = []
    for u in users:
        ops = build_user_ops_row(u, by_svc.get(int(u.id), []))
        name = (u.full_name or u.username or str(u.telegram_id))[:16]
        flag = tag_mark(marks[int(u.id)].tag) + bot_user_alert_flags(ops)
        buttons.append(
            InlineKeyboardButton(
                text=f"{flag} {name}",
                callback_data=f"res:user:{u.id}",
            )
        )
    rows: list[list[InlineKeyboardButton]] = kb.chunk_buttons(buttons, cols=2)
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️ قبل", callback_data=f"res:users:{page - 1}"))
    if (page + 1) * RES_USERS_PAGE < total:
        nav.append(InlineKeyboardButton(text="بعد ▶️", callback_data=f"res:users:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([InlineKeyboardButton(text="🔎 جستجو", callback_data=ASK_CALLBACK)])
    rows.extend(_group_back("res_users").inline_keyboard)
    text = (
        f"👥 <b>مشتریان من</b>\n"
        f"صفحه {page + 1} از {max(1, (total + RES_USERS_PAGE - 1) // RES_USERS_PAGE)}"
        f" · {total} نفر\n"
        f"<i>🔔 اعلان · ⏰ انقضا · 📉 حجم کم</i>"
    )
    if not users:
        text += "\n\nهنوز مشتری ثبت‌شده‌ای ندارید. لینک ربات فروشگاه را برای مشتری‌ها بفرستید."
    if callback.message:
        await safe_edit_text(
            callback.message,
            text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )


@router.callback_query(F.data.startswith("res:user:"))
async def res_user_view(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    owner_id, profile = await _actor(
        session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if not owner_id or not profile:
        await callback.answer(feedback.RESELLERS_ONLY, show_alert=True)
        return
    if not has_bot_perm(profile, "dashboard"):
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    try:
        uid = int((callback.data or "").rsplit(":", 1)[-1])
    except ValueError:
        await callback.answer(feedback.INVALID, show_alert=True)
        return
    user = await session.get(BotUser, uid)
    if not user or not await is_shop_customer(session, user, int(owner_id)):
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    await callback.answer()
    from app.bot.handlers.reseller_customer_services import (
        may_manage_customer_services,
        services_button,
    )
    from app.services.loyalty import points_balance
    from app.services.staff_cards import format_staff_customer_card
    from app.services.users_ops import (
        bot_user_alert_flags,
        build_user_ops_row,
        load_services_by_user_ids,
    )
    from app.services.wallet import get_wallet_balance

    by = await load_services_by_user_ids(session, [int(user.id)], shop_id=int(owner_id))
    ops = build_user_ops_row(user, by.get(int(user.id), []))
    flags = tag_mark((await marks_of(session, int(owner_id), user)).tag) + bot_user_alert_flags(ops)
    alert_line = ""
    if ops.has_alert:
        bits = []
        if ops.expiring:
            bits.append(f"انقضا {ops.expire_text}")
        if ops.low_volume:
            bits.append(f"حجم {ops.volume_text}")
        if bits:
            alert_line = "🔔 " + " · ".join(bits)
    shop_bal = await get_wallet_balance(session, user, shop_id=owner_id)
    shop_pts = await points_balance(session, user, int(owner_id))
    text = format_staff_customer_card(
        flags=flags,
        display_name=user.full_name or user.username or "—",
        telegram_id=int(user.telegram_id),
        username=user.username,
        wallet_text=format_toman(shop_bal, get_settings().currency),
        points_text=format_number(shop_pts),
        service_count=int(ops.service_count),
        is_blocked=bool(user.is_blocked),
        wallet_label="کیف پول فروشگاه",
        alert_line=alert_line,
        service_summary=service_lines(by.get(int(user.id), [])),
    )
    rows_kb: list[list[InlineKeyboardButton]] = []
    if not user.is_blocked:
        rows_kb.append(
            [InlineKeyboardButton(text="✉️ پیام", callback_data=f"res:usermsg:{user.id}")]
        )
    if ops.service_count > 0 and may_manage_customer_services(profile):
        rows_kb.append([services_button(int(user.id))])
    if ops.service_count > 0:
        rows_kb.append(
            [
                InlineKeyboardButton(
                    text="🔄 تمدید سریع", callback_data=f"res:userrenew:{user.id}"
                )
            ]
        )
    rows_kb.extend(customer_tool_rows(profile, db_user, int(user.id)))
    rows_kb.append([kb.back_button(None, "res:users:0")])
    if callback.message:
        await safe_edit_text(callback.message, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows_kb))


@router.callback_query(F.data.startswith("res:usermsg:"))
async def res_user_message_start(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    owner_id, profile = await _actor(
        session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if not owner_id or not profile:
        await callback.answer(feedback.RESELLERS_ONLY, show_alert=True)
        return
    if not has_bot_perm(profile, "dashboard"):
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    try:
        uid = int((callback.data or "").rsplit(":", 1)[-1])
    except ValueError:
        await callback.answer(feedback.INVALID, show_alert=True)
        return
    user = await session.get(BotUser, uid)
    if not user or not await is_shop_customer(session, user, int(owner_id)):
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    await callback.answer()
    await state.update_data(msg_user_id=int(user.id))
    from app.bot.nav_input import ask_text

    await ask_text(
        callback,
        state,
        prompt=(
            f"✉️ متن پیام برای <b>{html.escape(user.full_name or user.username or str(user.telegram_id))}</b>:"
        ),
        cancel_code="rs_msg",
        return_to=f"res:user:{uid}",
        fsm_state=ResellerStates.user_message,
        edit=True,
    )


@router.message(ResellerStates.user_message)
async def res_user_message_send(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    owner_id, profile = await _actor(
        session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if not owner_id or not profile:
        await state.clear()
        return
    if not has_bot_perm(profile, "dashboard"):
        await state.clear()
        await message.answer(feedback.NO_ACCESS_REPLY)
        return
    if kb.is_cancel_text(message.text):
        from app.bot.nav_input import try_legacy_cancel

        if await try_legacy_cancel(
            message,
            state,
            session,
            db_user,
            is_reseller_bot=is_reseller_bot,
            reseller_owner_id=reseller_owner_id,
        ):
            return
        await state.clear()
        await message.answer(feedback.CANCELLED)
        return
    data = await state.get_data()
    uid = int(data.get("msg_user_id") or 0)
    user = await session.get(BotUser, uid) if uid else None
    if not user or not await is_shop_customer(session, user, int(owner_id)):
        await state.clear()
        await message.answer(feedback.NO_ACCESS_REPLY)
        return
    await state.update_data(msg_text=message.text or "")
    await ask_for_buttons(message, state, flow=SHOP_DM_FLOW, shop_id=int(owner_id), renew=True)


async def _send_shop_dm(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    db_user: BotUser,
    buttons: list,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
    **_: object,
) -> None:
    """After the buttons step: the shop and the customer are checked again, then the message is sent."""
    message = callback.message
    data = await state.get_data()
    await state.clear()
    owner_id, profile = await _actor(session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id)
    uid = int(data.get("msg_user_id") or 0)
    user = await session.get(BotUser, uid) if uid else None
    if not isinstance(message, Message):
        return
    if not owner_id or not has_bot_perm(profile, "dashboard") or not user or not await is_shop_customer(session, user, int(owner_id)):
        await message.answer(feedback.NO_ACCESS_REPLY)
        return
    from app.services.users_quick import send_staff_dm

    try:
        await send_staff_dm(
            session,
            user,
            str(data.get("msg_text") or ""),
            buttons=buttons,
            shop_id=int(owner_id),
            actor=bot_user_panel_label(db_user),
            sender_tg=int(db_user.telegram_id or 0),
        )
        await session.commit()
        await message.answer(feedback.MESSAGE_SENT, reply_markup=_user_card_back(uid))
    except ValueError as e:
        await message.answer(user_safe_error(e), reply_markup=_user_card_back(uid))
    except Exception as e:
        await message.answer(f"خطا: {user_safe_error(e)}", reply_markup=_user_card_back(uid))


register_flow(SHOP_DM_FLOW, _send_shop_dm)


@router.callback_query(F.data.startswith("res:userrenew:"))
async def res_user_quick_renew(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    owner_id, profile = await _actor(
        session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if not owner_id or not profile:
        await callback.answer(feedback.RESELLERS_ONLY, show_alert=True)
        return
    if not has_bot_perm(profile, "dashboard"):
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    try:
        uid = int((callback.data or "").rsplit(":", 1)[-1])
    except ValueError:
        await callback.answer(feedback.INVALID, show_alert=True)
        return
    user = await session.get(BotUser, uid)
    if not user or not await is_shop_customer(session, user, int(owner_id)):
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    from app.services.users_quick import quick_renew_user

    try:
        _svc, label = await quick_renew_user(session, user, shop_id=int(owner_id))
        await session.commit()
        await callback.answer(f"تمدید شد: {label}"[:180], show_alert=True)
    except ValueError as e:
        await callback.answer(user_safe_error(e, limit=160), show_alert=True)
    except Exception as e:
        await callback.answer(user_safe_error(e, limit=160), show_alert=True)


@router.callback_query(F.data.startswith("res:reports"))
async def res_reports(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    """Shop-scoped finance report — same metrics as /finance?tab=reports."""
    owner_id, profile = await _actor(
        session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if not owner_id or not profile:
        await callback.answer(feedback.RESELLERS_ONLY, show_alert=True)
        return
    if not (
        has_bot_perm(profile, "orders") or has_bot_perm(profile, "payments")
    ):
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    raw = (callback.data or "res:reports:week").split(":")
    period = raw[-1] if len(raw) >= 3 else "week"
    if period not in {"day", "week", "month"}:
        period = "week"
    await callback.answer()
    from app.services.finance_reports import (
        PERIOD_LABELS_FA,
        build_finance_report,
        format_finance_report_telegram,
    )

    report = await build_finance_report(
        session, reseller_id=int(owner_id), period=period
    )
    text = format_finance_report_telegram(
        report, currency=get_settings().currency
    )
    text += "\n\n<i>جزئیات وب: /finance?tab=reports</i>"
    rows = []
    period_row = []
    for key, fa in PERIOD_LABELS_FA.items():
        mark = "✓ " if key == period else ""
        period_row.append(
            InlineKeyboardButton(
                text=f"{mark}{fa}",
                callback_data=f"res:reports:{key}",
            )
        )
    rows.append(period_row)
    rows.extend(_group_back("res_reports").inline_keyboard)
    if callback.message:
        await safe_edit_text(
            callback.message,
            text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
            rich_message=finance_report_rich(
                report, currency=get_settings().currency, panel_url=await get_reseller_panel_base_url(session)
            ),
        )


@router.callback_query(F.data == "res:stats")
async def res_stats(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    owner_id, profile = await _actor(
        session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if not owner_id or not profile:
        await callback.answer(feedback.RESELLERS_ONLY, show_alert=True)
        return
    if not has_bot_perm(profile, "stats"):
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    await callback.answer()
    text = (
        "📊 <b>آمار</b>\n\n"
        f"تأیید رسید: {'بله' if has_bot_perm(profile, 'payments') else 'خیر'}\n"
        f"وب‌پنل: <code>{profile.web_username or '—'}</code>\n"
        f"ربات: <code>{('@' + profile.bot_username) if profile.bot_username else '—'}</code>"
    )
    if callback.message:
        await safe_edit_text(callback.message, text, reply_markup=_group_back("res_stats"))


@router.callback_query(F.data == "res:orders")
async def res_orders(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    owner_id, profile = await _actor(
        session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if not owner_id or not profile:
        await callback.answer(feedback.RESELLERS_ONLY, show_alert=True)
        return
    if not has_bot_perm(profile, "orders"):
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    await callback.answer()
    result = await session.execute(
        select(Order)
        .where(Order.reseller_id == owner_id)
        .order_by(Order.id.desc())
        .limit(15)
    )
    orders = list(result.scalars().all())
    if not orders:
        if callback.message:
            await safe_edit_text(
                callback.message,
                "هنوز سفارشی از مشتریان شما ثبت نشده است.",
                reply_markup=_group_back("res_orders"),
            )
        return
    lines = ["🛒 <b>آخرین سفارش‌های مشتریان</b>\n"]
    for o in orders:
        lines.append(
            f"#{o.id} — {format_toman(o.amount, get_settings().currency)} — "
            f"{order_status_fa(o.status)}"
        )
    markup = _group_back("res_orders")
    if has_bot_perm(profile, "payment_void"):
        void_row = [InlineKeyboardButton(text="↩️ ابطال پرداخت تأییدشده", callback_data="payvoid:list")]
        markup = InlineKeyboardMarkup(inline_keyboard=[void_row, *markup.inline_keyboard])
    if await count_review_queue(session, shop_id=int(owner_id)):
        markup = InlineKeyboardMarkup(inline_keyboard=[[review_button()], *markup.inline_keyboard])
    if stuck_count := await stuck_orders.queue_count(session, int(owner_id)):
        markup = InlineKeyboardMarkup(inline_keyboard=[stuck_orders.entry_row(stuck_count), *markup.inline_keyboard])
    if callback.message:
        await safe_edit_text(callback.message, "\n".join(lines), reply_markup=markup)


async def present_reseller_tickets_list(
    message: Message,
    session: AsyncSession,
    db_user: BotUser,
    *,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
    edit: bool = False,
) -> bool:
    """Render shop ticket list; returns False when actor/ACL fails."""
    from app.bot.nav_inline import with_inline_back
    from app.services.users import get_all_settings

    owner_id, profile = await _actor(
        session,
        db_user,
        is_reseller_bot=is_reseller_bot,
        reseller_owner_id=reseller_owner_id,
    )
    if not owner_id or not profile or not has_bot_perm(profile, "tickets"):
        return False
    result = await session.execute(
        select(Ticket, BotUser)
        .join(BotUser, BotUser.id == Ticket.user_id)
        .where(
            Ticket.status.in_([TicketStatus.OPEN.value, TicketStatus.ANSWERED.value]),
            Ticket.reseller_id == owner_id,
        )
        .order_by(Ticket.id.desc())
        .limit(15)
    )
    rows = result.all()
    ui = await get_all_settings(session)
    if not rows:
        markup = with_inline_back(None, ui, back_callback_for("res_tickets"))
        text = "تیکت بازی از مشتریان ندارید."
    else:
        lines = ["🎫 <b>تیکت‌های مشتریان</b>\n"]
        rows_kb: list[list[InlineKeyboardButton]] = []
        from app.services.formatting import bot_user_ticket_who

        for t, u in rows:
            who = html.escape(bot_user_ticket_who(u, fallback_id=int(t.user_id)))
            lines.append(f"#{t.id} — {html.escape((t.subject or '')[:40])} — {who}")
            rows_kb.append(
                [
                    InlineKeyboardButton(
                        text=f"💬 #{t.id}",
                        callback_data=f"tkt:reply:{t.id}",
                    ),
                    InlineKeyboardButton(
                        text=f"🗃 بستن #{t.id}",
                        callback_data=f"tkt:close:{t.id}",
                    ),
                ]
            )
        lines.append("\nروی دکمه پاسخ بزنید یا تیکت را ببندید.")
        text = "\n".join(lines)
        markup = with_inline_back(
            InlineKeyboardMarkup(inline_keyboard=rows_kb), ui, back_callback_for("res_tickets")
        )
    if edit:
        await safe_edit_text(message, text, reply_markup=markup)
    else:
        from app.bot.nav_inline import present_inline_only

        await present_inline_only(message, text=text, inline=markup)
    return True


@router.callback_query(F.data == "res:tickets")
async def res_tickets(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    owner_id, profile = await _actor(
        session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if not owner_id or not profile:
        await callback.answer(feedback.RESELLERS_ONLY, show_alert=True)
        return
    if not has_bot_perm(profile, "tickets"):
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    await callback.answer()
    if callback.message:
        ok = await present_reseller_tickets_list(
            callback.message,
            session,
            db_user,
            is_reseller_bot=is_reseller_bot,
            reseller_owner_id=reseller_owner_id,
            edit=True,
        )
        if not ok:
            await callback.answer(feedback.NO_ACCESS, show_alert=True)


@router.callback_query(F.data == "res:cancellations")
async def res_cancellations(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    owner_id, profile = await _actor(
        session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if not owner_id or not profile:
        await callback.answer(feedback.RESELLERS_ONLY, show_alert=True)
        return
    if not has_bot_perm(profile, "orders"):
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    await callback.answer()
    from app.bot.nav_inline import with_inline_back
    from app.services.service_cancellations import (
        OPEN_OPERATOR_STATUSES,
        STATUS_LABELS,
        list_cancellation_requests,
    )

    rows, _next = await list_cancellation_requests(session, int(owner_id), limit=40)
    rows = [(r, u) for r, u in rows if r.status in OPEN_OPERATOR_STATUSES][:20]
    ui = await get_all_settings(session)
    if not rows:
        markup = with_inline_back(None, ui, back_callback_for("res_cancellations"))
        if callback.message:
            await safe_edit_text(
                callback.message, feedback.NO_PENDING_CANCELLATION, reply_markup=markup
            )
        return
    lines = ["📝 <b>درخواست‌های لغو</b>\n"]
    kb_rows: list[list[InlineKeyboardButton]] = []
    for row, pg_user in rows:
        st = STATUS_LABELS.get(row.status, row.status)
        who = f" ({html.escape(str(pg_user))})" if pg_user else ""
        lines.append(f"#{row.id} — سرویس {row.service_id}{who} — {st}")
        kb_rows.append(
            [
                InlineKeyboardButton(
                    text=f"#{row.id}",
                    callback_data=f"res:cancel:view:{row.id}",
                )
            ]
        )
    lines.append("\n<i>یکی را برای تأیید یا رد انتخاب کنید.</i>")
    markup = with_inline_back(
        InlineKeyboardMarkup(inline_keyboard=kb_rows), ui, back_callback_for("res_cancellations")
    )
    if callback.message:
        await safe_edit_text(callback.message, "\n".join(lines), reply_markup=markup)


@router.callback_query(F.data.regexp(r"^res:cancel:view:\d+$"))
async def res_cancellation_view(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    await show_cancellation_card(
        callback, session, db_user, int((callback.data or "").rsplit(":", 1)[-1]),
        is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id,
    )


@router.callback_query(F.data == "res:payments")
async def res_payments(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    owner_id, profile = await _actor(
        session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if not owner_id or not profile:
        await callback.answer(feedback.RESELLERS_ONLY, show_alert=True)
        return
    if not has_bot_perm(profile, "payments"):
        await callback.answer("اجازهٔ تأیید رسید را ندارید", show_alert=True)
        return
    await callback.answer()
    result = await session.execute(
        select(Payment, BotUser)
        .join(BotUser, BotUser.id == Payment.user_id)
        .outerjoin(Order, Order.id == Payment.order_id)
        .where(
            # The payment's own shop: a wallet top-up's purse or the order's shop, not the payer's attribution.
            or_(
                (Payment.is_wallet_topup.is_(True)) & (Payment.wallet_shop_id == owner_id),
                (Payment.is_wallet_topup.is_(False)) & (Order.reseller_id == owner_id),
            ),
            Payment.status == PaymentStatus.PENDING.value,
            Payment.receipt_file_id.is_not(None),
        )
        .order_by(Payment.id.desc())
        .limit(20)
    )
    rows = result.all()
    if not rows:
        if callback.message:
            await safe_edit_text(callback.message, feedback.NO_PENDING_RECEIPT, reply_markup=_group_back("res_payments"))
        return
    for payment, user in rows:
        caption = (
            f"رسید #{payment.id}\nکاربر: {format_user_label(user)}\n"
            f"مبلغ: {format_toman(payment.amount, get_settings().currency)}"
        )
        try:
            if payment.receipt_file_id:
                with keep_sent():  # a notice or review item, never a temporary panel
                    await send_with_flood_wait(lambda p=payment, c=caption: callback.bot.send_photo(
                        db_user.telegram_id,
                        photo=p.receipt_file_id,
                        caption=c,
                        reply_markup=kb.payment_review(p.id),
                    ))
            else:
                with keep_sent():  # a notice or review item, never a temporary panel
                    await send_with_flood_wait(lambda p=payment, c=caption: callback.bot.send_message(
                        db_user.telegram_id,
                        c,
                        reply_markup=kb.payment_review(p.id),
                    ))
        except Exception:
            # Staff must know a receipt did not arrive; it stays pending for the next request.
            logger.warning("res_payments: receipt %s not sent", payment.id, exc_info=True)
    if callback.message:
        await safe_edit_text(callback.message, "✅ رسیدهای در انتظار برایتان فرستاده شد. هر کدام را تأیید یا رد کنید.", reply_markup=_group_back("res_payments"))
