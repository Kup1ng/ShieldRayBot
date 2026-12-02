"""«قیمت‌های من» on the shop bot: this month's standing and the price of each plan, read-only.

A shop sets its sale prices in the web panel (an FSM price form would repeat the web page); here
staff with the ``my_prices`` permission read the wallet, the discount standing and what each plan
costs and sells for. The shop always comes from the actor on this bot, never from callback data,
and a platform Owner (who has no shop) is refused.
"""
from __future__ import annotations

import html
from typing import Any

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.feature_staff import resolve_feature_staff
from app.bot.hub_entries import MY_PRICES_CALLBACK
from app.bot.marketing_panels import WEB_BUTTON_LABEL, panel_page_url
from app.bot.nav_inline import with_inline_back
from app.bot.reseller_hub_groups import back_callback_for
from app.bot.tg_utils import safe_edit_text
from app.config import get_settings
from app.db.models import BotUser
from app.services import bot_feedback_texts as feedback
from app.services.formatting import format_message, format_number, format_toman, info_block, kv_line
from app.services.reseller_terms import my_prices_view
from app.services.shop_scope import shop_owner_id
from app.services.users import get_all_settings

router = Router(name="reseller_my_prices")

PERMISSION = "my_prices"
PAGE_SIZE = 6
WEB_PATH = "/my-prices"
SCREEN_TITLE = "🏷 قیمت‌های من"
EMPTY_PLANS = "مالک هنوز پلنی برای فروش شما انتخاب نکرده است."
SHOP_ACTION = "res_my_prices"


def standing_lines(standing: dict[str, Any], *, currency: str) -> list[str]:
    """The discount standing as card rows: the percent now, and what is left to the next level."""
    if standing["mode"] == "fixed":
        return [kv_line("🎯", "تخفیف ثابت", f"{format_number(standing['percent'])}٪")]
    level = html.escape(standing["level_title"]) if standing["level_title"] else "هنوز سطحی نرسیده‌اید"
    lines = [kv_line("🎯", "تخفیف فعلی", f"{format_number(standing['percent'])}٪ — {level}")]
    next_min = standing["next_level_min"]
    if next_min is None:
        lines.append("✅ به بالاترین سطح رسیده‌اید.")
    else:
        left = max(0, int(next_min) - int(standing["monthly_total"]))
        lines.append(
            kv_line("⬆️", "تا سطح بعدی", f"{format_toman(left, currency)} ({format_number(standing['next_level_percent'])}٪)")
        )
    return lines


def plan_line(plan: dict[str, Any], *, currency: str) -> str:
    volume = "نامحدود" if not plan["data_limit_gb"] else f"{format_number(plan['data_limit_gb'])} گیگ"
    mark = " ✏️" if plan["is_custom_price"] else ""
    return (
        f"• <b>{html.escape(plan['name'])}</b> — {format_number(plan['duration_days'])} روز · {volume}\n"
        f"   مالک {format_toman(plan['owner_price'], currency)} · هزینهٔ من {format_toman(plan['my_cost'], currency)}"
        f" · فروش من {format_toman(plan['sale_price'], currency)}{mark}"
    )


def prices_screen(
    view: dict[str, Any], *, page: int, ui: dict, currency: str, web_url: str | None
) -> tuple[str, InlineKeyboardMarkup]:
    """The card and keyboard for one page of the plan list."""
    plans = view["plans"]
    last_page = max(0, (len(plans) - 1) // PAGE_SIZE)
    page = min(max(page, 0), last_page)
    standing = view["standing"]
    head = [
        kv_line("💰", "موجودی کیف پول", format_toman(view["wallet_balance"], currency)),
        kv_line("🛒", "خرید این ماه شمسی", format_toman(standing["monthly_total"], currency)),
        *standing_lines(standing, currency=currency),
    ]
    shown = plans[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
    body = "\n\n".join(plan_line(plan, currency=currency) for plan in shown) or EMPTY_PLANS
    text = format_message(SCREEN_TITLE, f"{info_block(head)}\n\n{body}")
    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️ قبل", callback_data=f"mpr:v:{page - 1}"))
    if page < last_page:
        nav.append(InlineKeyboardButton(text="بعد ▶️", callback_data=f"mpr:v:{page + 1}"))
    rows = [nav] if nav else []
    if web_url:
        rows.append([InlineKeyboardButton(text=WEB_BUTTON_LABEL, url=web_url)])
    return text, with_inline_back(InlineKeyboardMarkup(inline_keyboard=rows), ui, back_callback_for(SHOP_ACTION))


async def _shop_id(
    session: AsyncSession, db_user: BotUser, *, is_reseller_bot: bool, reseller_owner_id: int | None
) -> int | None:
    """The actor's own shop when it holds ``my_prices``; the platform Owner has no shop and gets ``None``."""
    staff = await resolve_feature_staff(
        session, db_user, PERMISSION, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    return shop_owner_id(staff)


@router.callback_query(F.data.regexp(r"^mpr:v:(\d{1,3})$"))
async def show_my_prices(
    callback: CallbackQuery, session: AsyncSession, db_user: BotUser,
    is_reseller_bot: bool = False, reseller_owner_id: int | None = None,
) -> None:
    shop_id = await _shop_id(session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id)
    if shop_id is None:
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    try:
        view = await my_prices_view(session, shop_id)
    except LookupError:
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    await callback.answer()
    page = int((callback.data or MY_PRICES_CALLBACK).split(":")[2])
    ui = await get_all_settings(session)
    text, markup = prices_screen(
        view, page=page, ui=ui, currency=get_settings().currency, web_url=panel_page_url(WEB_PATH)
    )
    if callback.message:
        await safe_edit_text(callback.message, text, reply_markup=markup)
