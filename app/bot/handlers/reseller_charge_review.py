"""Owner-only queue «هزینه‌های منتظر تصمیم»: shop sales whose panel outcome is unknown (web «/resellers/charges»).

List -> one charge -> a decision with a confirmation that says the money effect. «اعمال شده» settles
the charge (the shop keeps paying it); «اعمال نشده» refunds it to the shop's wallet. The service
claims the charge atomically, so a second tap, or a charge decided elsewhere, is refused.
"""
from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.auth import is_bot_owner
from app.bot.hub_entries import CHARGE_REVIEW_CALLBACK
from app.bot.marketing_panels import WEB_BUTTON_LABEL, panel_page_url
from app.bot.nav_inline import with_inline_back
from app.bot.tg_utils import safe_edit_text
from app.config import get_settings
from app.db.models import BotUser
from app.services import bot_feedback_texts as feedback
from app.services.formatting import format_message, format_number, format_toman, info_block, kv_line
from app.services.reseller_charges import ReviewChargeView, resolve_review_charge, review_charge_views
from app.services.users import get_all_settings

router = Router(name="reseller_charge_review")

PAGE_SIZE = 8
BACK_CALLBACK = "nv:adm:resellers"
WEB_PATH = "/resellers/charges"
SCREEN_TITLE = "⏳ هزینه‌های منتظر تصمیم"
KIND_LABELS = {"new": "خرید", "renew": "تمدید", "addon": "بستهٔ افزودنی"}
NO_LONGER_OPEN = "این هزینه دیگر منتظر تصمیم نیست"
DECISIONS = {"a": True, "n": False}
ID = r"(\d{1,12})"


def _label(view: ReviewChargeView, currency: str) -> str:
    charge = view.charge
    order = f"#{charge.order_id}" if charge.order_id is not None else f"هزینه {charge.id}"
    return f"{order} · {view.shop_name} · {format_toman(int(charge.charged_amount), currency)}"[:64]


def _card(view: ReviewChargeView, currency: str) -> str:
    charge = view.charge
    lines = [
        kv_line("🏬", "فروشگاه", html.escape(view.shop_name)),
        kv_line("🧾", "سفارش", str(charge.order_id) if charge.order_id is not None else "—"),
        kv_line("📦", "نوع", KIND_LABELS.get(charge.kind, charge.kind)),
        kv_line("💵", "قیمت مالک", format_toman(int(charge.list_amount), currency)),
        kv_line("🎯", "تخفیف", f"{format_number(int(charge.percent))}٪"),
        kv_line("💰", "کسرشده از کیف پول", format_toman(int(charge.charged_amount), currency)),
    ]
    return info_block(lines)


async def _owner_only(callback: CallbackQuery, db_user: BotUser, is_reseller_bot: bool) -> bool:
    if is_bot_owner(db_user, is_reseller_bot=is_reseller_bot):
        return True
    await callback.answer(feedback.NO_ACCESS, show_alert=True)
    return False


async def _edit(callback: CallbackQuery, session: AsyncSession, text: str, rows: list, back: str) -> None:
    ui = await get_all_settings(session)
    markup = with_inline_back(InlineKeyboardMarkup(inline_keyboard=rows), ui, back)
    if callback.message:
        await safe_edit_text(callback.message, text, reply_markup=markup)


async def _show_queue(callback: CallbackQuery, session: AsyncSession, page: int) -> None:
    currency = get_settings().currency
    views = await review_charge_views(session)
    web_url = panel_page_url(WEB_PATH)
    footer = [[InlineKeyboardButton(text=WEB_BUTTON_LABEL, url=web_url)]] if web_url else []
    if not views:
        await _edit(callback, session, format_message(SCREEN_TITLE, "هزینه‌ای منتظر تصمیم نیست. ✅"), footer, BACK_CALLBACK)
        return
    last_page = (len(views) - 1) // PAGE_SIZE
    page = min(page, last_page)
    rows = [
        [InlineKeyboardButton(text=_label(view, currency), callback_data=f"rch:v:{view.charge.id}")]
        for view in views[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
    ]
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️ قبل", callback_data=f"rch:l:{page - 1}"))
    if page < last_page:
        nav.append(InlineKeyboardButton(text="بعد ▶️", callback_data=f"rch:l:{page + 1}"))
    if nav:
        rows.append(nav)
    body = f"{len(views)} فروش منتظر تصمیم شماست؛ نتیجهٔ آن‌ها در پنل معلوم نشد. یکی را انتخاب کنید."
    await _edit(callback, session, format_message(SCREEN_TITLE, body), [*rows, *footer], BACK_CALLBACK)


async def _find(session: AsyncSession, charge_id: int) -> ReviewChargeView | None:
    return next((view for view in await review_charge_views(session) if int(view.charge.id) == charge_id), None)


@router.callback_query(F.data.regexp(r"^rch:l:(\d{1,4})$"))
async def show_list(callback: CallbackQuery, session: AsyncSession, db_user: BotUser, is_reseller_bot: bool = False) -> None:
    if not await _owner_only(callback, db_user, is_reseller_bot):
        return
    await callback.answer()
    await _show_queue(callback, session, int((callback.data or CHARGE_REVIEW_CALLBACK).split(":")[2]))


@router.callback_query(F.data.regexp(rf"^rch:v:{ID}$"))
async def show_charge(callback: CallbackQuery, session: AsyncSession, db_user: BotUser, is_reseller_bot: bool = False) -> None:
    if not await _owner_only(callback, db_user, is_reseller_bot):
        return
    charge_id = int((callback.data or "").split(":")[2])
    view = await _find(session, charge_id)
    if view is None:
        await callback.answer(NO_LONGER_OPEN, show_alert=True)
        return
    await callback.answer()
    rows = [
        [InlineKeyboardButton(text="✅ سرویس در پنل اعمال شده", callback_data=f"rch:a:{charge_id}")],
        [InlineKeyboardButton(text="↩️ اعمال نشده؛ برگشت به کیف پول", callback_data=f"rch:n:{charge_id}")],
    ]
    text = format_message(SCREEN_TITLE, _card(view, get_settings().currency))
    await _edit(callback, session, text, rows, CHARGE_REVIEW_CALLBACK)


def _confirmation(view: ReviewChargeView, *, applied: bool, currency: str) -> str:
    amount = format_toman(int(view.charge.charged_amount), currency)
    shop = html.escape(view.shop_name)
    if applied:
        body = (
            f"تأیید می‌کنید که تغییر در پنل اعمال شده است؟ {amount} که از کیف پول «{shop}» کم شده، "
            "قطعی می‌ماند و در خرید ماهانهٔ او حساب می‌شود."
        )
    else:
        body = (
            f"تأیید می‌کنید که تغییر در پنل اعمال نشده است؟ {amount} به کیف پول «{shop}» برمی‌گردد و این فروش "
            "در خرید ماهانه حساب نمی‌شود. فقط وقتی بزنید که در پنل بررسی کرده‌اید."
        )
    return format_message("⚠️ تأیید تصمیم", f"{_card(view, currency)}\n\n{body}")


@router.callback_query(F.data.regexp(rf"^rch:(a|n):{ID}$"))
async def confirm_decision(callback: CallbackQuery, session: AsyncSession, db_user: BotUser, is_reseller_bot: bool = False) -> None:
    if not await _owner_only(callback, db_user, is_reseller_bot):
        return
    _, choice, raw_id = (callback.data or "").split(":")
    charge_id = int(raw_id)
    view = await _find(session, charge_id)
    if view is None:
        await callback.answer(NO_LONGER_OPEN, show_alert=True)
        return
    await callback.answer()
    label = "✅ تأیید: قطعی شود" if DECISIONS[choice] else "✅ تأیید: برگشت به کیف پول"
    rows = [[InlineKeyboardButton(text=label, callback_data=f"rch:x:{choice}:{charge_id}")]]
    text = _confirmation(view, applied=DECISIONS[choice], currency=get_settings().currency)
    await _edit(callback, session, text, rows, f"rch:v:{charge_id}")


@router.callback_query(F.data.regexp(rf"^rch:x:(a|n):{ID}$"))
async def run_decision(callback: CallbackQuery, session: AsyncSession, db_user: BotUser, is_reseller_bot: bool = False) -> None:
    if not await _owner_only(callback, db_user, is_reseller_bot):
        return
    _, _, choice, raw_id = (callback.data or "").split(":")
    resolved = await resolve_review_charge(session, int(raw_id), applied=DECISIONS[choice])
    await callback.answer(
        ("هزینه قطعی شد ✅" if DECISIONS[choice] else "هزینه به کیف پول فروشگاه برگشت ✅") if resolved else NO_LONGER_OPEN,
        show_alert=True,
    )
    await _show_queue(callback, session, 0)
