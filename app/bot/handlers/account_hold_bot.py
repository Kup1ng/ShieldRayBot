"""Bot: turn a customer or a shop off with all its services, or back on.

The same service as the web panel does the work, with the same checks. Who acts comes from the
bot the update arrived on: on the main bot the Owner (``ADMIN_IDS``); otherwise the shop the
person works for, with ``accounts_disable``. The customer or shop id in the callback is
re-checked by the service against the acting scope on every step.
"""

from __future__ import annotations

import html
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import keyboards as kb
from app.bot.auth import owner_bot_staff
from app.bot.handlers.reseller_customer_tools import shop_bot_staff
from app.bot.tg_utils import safe_edit_text
from app.db.models import BotUser
from app.services import bot_feedback_texts as feedback
from app.services.account_hold_actions import (
    HoldPanel,
    customer_hold_panel,
    disable_customer,
    disable_shop,
    enable_customer,
    enable_shop,
    shop_hold_panel,
)
from app.services.account_hold_payload import OP_DISABLE, OP_ENABLE, panel_hold_payload
from app.services.db_safe import rollback_quiet
from app.services.platform_identity import is_explicit_owner_staff
from app.services.reseller_access import load_reseller_actor

logger = logging.getLogger(__name__)
router = Router(name="account_hold_bot")

PREFIX = kb.ACCOUNT_HOLD_PREFIX
KIND_CUSTOMER = "c"
KIND_SHOP = "s"
TARGET_DIGITS_MAX = 12
STATUS_TEXT = {
    "applying": "⏳ در حال خاموش کردن سرویس‌ها",
    "held": "⛔ غیرفعال",
    "releasing": "⏳ در حال فعال‌سازی دوباره",
}
FAILED = "انجام نشد؛ کمی بعد دوباره تلاش کنید"
ASK_REASON = "⛔ علت غیرفعال‌سازی را بفرستید (حداقل ۳ حرف)."
DISABLED_DONE = "⛔ غیرفعال شد؛ سرویس‌ها در حال خاموش شدن هستند."
ENABLE_DONE = "✅ در حال فعال‌سازی دوباره؛ آنچه خاموش شده بود روشن می‌شود."


class AccountHoldStates(StatesGroup):
    reason = State()


async def _actor(session: AsyncSession, db_user: BotUser, *, is_reseller_bot: bool,
                 reseller_owner_id: int | None) -> dict[str, Any] | None:
    """Staff dict of the person acting on this bot, or None when they may not act here."""
    owner = owner_bot_staff(db_user, is_reseller_bot=is_reseller_bot)
    if owner is not None:
        return owner
    owner_id, profile = await load_reseller_actor(
        session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    return shop_bot_staff(profile, db_user) if owner_id and profile else None


def _parse(data: str | None) -> tuple[str, int] | None:
    """``ahb:<kind>[d|e]:<id>`` -> (kind, id); None for anything else."""
    parts = (data or "").split(":")
    if len(parts) != 3 or not parts[1] or parts[1][0] not in (KIND_CUSTOMER, KIND_SHOP):
        return None
    if not parts[2].isdigit() or len(parts[2]) > TARGET_DIGITS_MAX:
        return None
    return parts[1][0], int(parts[2])


def _back(kind: str, target: int, staff: dict[str, Any] | None) -> InlineKeyboardButton:
    """Back to the card this screen was opened from: the Owner's cards, or the shop's customer card."""
    if kind == KIND_SHOP:
        return kb.back_button(None, f"adm:resellers:view:{target}")
    owner = is_explicit_owner_staff(staff)
    return kb.back_button(None, f"adm:users:view:{target}" if owner else f"res:user:{target}")


async def _panel(session: AsyncSession, staff: dict[str, Any], kind: str, target: int) -> HoldPanel | None:
    if kind == KIND_SHOP:
        return await shop_hold_panel(session, staff, target)
    return await customer_hold_panel(session, staff, target)


def _panel_text(kind: str, panel: HoldPanel) -> str:
    noun = "این نماینده، ربات فروشگاهش و همهٔ سرویس‌هایی که فروخته" if kind == KIND_SHOP else "این حساب و همهٔ سرویس‌هایش"
    section = panel_hold_payload(panel) or {}
    hold = section.get("hold")
    if hold is None:
        return f"{noun} فعال است.\nبا غیرفعال‌سازی، همه خاموش می‌شوند و با فعال‌سازی دوباره فقط همان‌ها روشن می‌شوند."
    lines = [STATUS_TEXT.get(hold["status"], hold["status"]), f"خاموش‌شده با این کار: {hold['turned_off']}",
             f"از قبل خاموش (روشن نمی‌شود): {hold['already_off']}"]
    if hold["reason"]:
        lines.append(f"علت: {html.escape(hold['reason'])}")
    if not hold["releasable"]:
        lines.append("این غیرفعال‌سازی را مالک یا فروشگاه دیگری انجام داده است.")
    return "\n".join(lines)


def _panel_markup(kind: str, target: int, panel: HoldPanel, staff: dict[str, Any]) -> InlineKeyboardMarkup:
    ops = (panel_hold_payload(panel) or {}).get("ops", [])
    rows: list[list[InlineKeyboardButton]] = []
    if OP_DISABLE in ops:
        rows.append([InlineKeyboardButton(text="⛔ غیرفعال کن", callback_data=f"{PREFIX}:{kind}d:{target}")])
    if OP_ENABLE in ops:
        rows.append([InlineKeyboardButton(text="✅ فعال‌سازی دوباره", callback_data=f"{PREFIX}:{kind}e:{target}")])
    rows.append([_back(kind, target, staff)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data.regexp(rf"^{PREFIX}:[{KIND_CUSTOMER}{KIND_SHOP}]:\d+$"))
async def ahb_show(callback: CallbackQuery, session: AsyncSession, db_user: BotUser,
                   is_reseller_bot: bool = False, reseller_owner_id: int | None = None) -> None:
    parsed = _parse(callback.data)
    staff = await _actor(session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id)
    panel = await _panel(session, staff, *parsed) if staff and parsed else None
    if panel is None:
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    await callback.answer()
    kind, target = parsed
    await safe_edit_text(callback.message, _panel_text(kind, panel),
                         reply_markup=_panel_markup(kind, target, panel, staff))


@router.callback_query(F.data.regexp(rf"^{PREFIX}:[{KIND_CUSTOMER}{KIND_SHOP}]d:\d+$"))
async def ahb_ask_reason(callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: BotUser,
                         is_reseller_bot: bool = False, reseller_owner_id: int | None = None) -> None:
    parsed = _parse(callback.data)
    staff = await _actor(session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id)
    if staff is None or parsed is None or await _panel(session, staff, *parsed) is None:
        await callback.answer(feedback.NO_ACCESS, show_alert=True)
        return
    await callback.answer()
    kind, target = parsed
    await state.set_state(AccountHoldStates.reason)
    await state.update_data(ahb_kind=kind, ahb_target=target)
    markup = InlineKeyboardMarkup(inline_keyboard=[[_back(kind, target, staff)]])
    await safe_edit_text(callback.message, ASK_REASON, reply_markup=markup)


@router.message(AccountHoldStates.reason, F.text)
async def ahb_disable(message: Message, state: FSMContext, session: AsyncSession, db_user: BotUser,
                      is_reseller_bot: bool = False, reseller_owner_id: int | None = None) -> None:
    data = await state.get_data()
    await state.clear()
    kind, target = str(data.get("ahb_kind") or ""), int(data.get("ahb_target") or 0)
    action = disable_shop if kind == KIND_SHOP else disable_customer
    await _run(message, session, db_user, kind, target, lambda staff: action(session, staff, target, message.text),
               DISABLED_DONE, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id)


@router.callback_query(F.data.regexp(rf"^{PREFIX}:[{KIND_CUSTOMER}{KIND_SHOP}]e:\d+$"))
async def ahb_enable(callback: CallbackQuery, session: AsyncSession, db_user: BotUser,
                     is_reseller_bot: bool = False, reseller_owner_id: int | None = None) -> None:
    parsed = _parse(callback.data)
    await callback.answer()
    if parsed is None or callback.message is None:
        return
    kind, target = parsed
    action = enable_shop if kind == KIND_SHOP else enable_customer
    await _run(callback.message, session, db_user, kind, target, lambda staff: action(session, staff, target),
               ENABLE_DONE, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id)


async def _run(message: Message, session: AsyncSession, db_user: BotUser, kind: str, target: int,
               call: Callable[[dict[str, Any]], Awaitable[None]], done: str, *, is_reseller_bot: bool,
               reseller_owner_id: int | None) -> None:
    staff = await _actor(session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id)
    if staff is None or not target:
        await message.answer(feedback.NO_ACCESS)
        return
    markup = InlineKeyboardMarkup(inline_keyboard=[[_back(kind, target, staff)]])
    try:
        await call(staff)
    except PermissionError:
        await rollback_quiet(session)
        await message.answer(feedback.NO_ACCESS)
        return
    except ValueError as exc:
        await rollback_quiet(session)
        await message.answer(html.escape(str(exc)), reply_markup=markup)
        return
    except Exception:  # noqa: BLE001 - handler of last resort; the hold keeps its saved state
        logger.exception("account hold bot action failed kind=%s target=%s", kind, target)
        await rollback_quiet(session)
        await message.answer(FAILED, reply_markup=markup)
        return
    await message.answer(done, reply_markup=markup)
