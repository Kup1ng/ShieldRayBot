"""«درخواست نمایندگی»: a customer asks the owner to open a shop, with an optional short note.

Approval only: no package, price or payment. The owner approves or rejects the
application from the notice it receives (``adm:resapp:*`` in ``admin.py``).
"""

from __future__ import annotations

import html
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import keyboards as kb
from app.bot.handlers.terms import prompt_terms_if_needed
from app.bot.nav_input import CancelEntry, ask_text, register_cancel_code
from app.bot.tg_utils import safe_edit_text
from app.config import get_settings
from app.db.models import BotUser, ResellerApplication, Role
from app.services import bot_feedback_texts as feedback
from app.services.chat_records import keep_sent
from app.services.formatting import format_message
from app.services.notice_links import notice_markup
from app.services.numbers import to_fa_digits
from app.services.redact import user_safe_error
from app.services.reseller_access import load_reseller_actor
from app.services.resellers import APPLICATION_NOTE_MAX, create_application
from app.services.users import get_all_settings

logger = logging.getLogger(__name__)
router = Router(name="reseller_apply")

APPLY_HOME = "resapply:home"
APPLY_NOTE = "resapply:note"
APPLY_SEND = "resapply:send"
CANCEL_CODE = "rs_apply"
TERMS_GATE = "buy_reseller"
MENU_KEY = "reseller_apply"
TITLE = "درخواست نمایندگی"
MENU_OFF_TEXT = "درخواست نمایندگی در منو فعال نیست"
SHOP_BOT_TEXT = "درخواست نمایندگی فقط در ربات اصلی ثبت می‌شود"
INTRO_TEXT = (
    "با ثبت درخواست، مالک شیلدری آن را بررسی می‌کند و پس از تأیید، "
    "اطلاعات ورود پنل فروشگاه برایتان فرستاده می‌شود.\n\n"
    f"می‌توانید یک توضیح کوتاه (حداکثر {to_fa_digits(APPLICATION_NOTE_MAX)} نویسه) "
    "درباره خودتان و فروشتان بنویسید."
)
NOTE_PROMPT = (
    "✍️ توضیح کوتاه درخواست نمایندگی را بنویسید "
    f"(حداکثر {to_fa_digits(APPLICATION_NOTE_MAX)} نویسه):"
)
NOTE_TOO_LONG = (
    f"توضیح حداکثر {to_fa_digits(APPLICATION_NOTE_MAX)} نویسه باشد. کوتاه‌تر بنویسید یا انصراف بزنید:"
)
NOTE_EMPTY = "متن توضیح را بنویسید یا انصراف بزنید:"
SENT_TEXT = "درخواست شما برای بررسی ارسال شد.\nپس از تأیید، اطلاعات ورود پنل فروشگاه برایتان فرستاده می‌شود."


class ResellerApplyStates(StatesGroup):
    note = State()


def apply_intro_keyboard(ui: dict) -> InlineKeyboardMarkup:
    rows = [
        [kb._ikb("✍️ نوشتن توضیح", callback_data=APPLY_NOTE)],
        [kb._ikb("📨 ارسال بدون توضیح", callback_data=APPLY_SEND, style=kb._style(ui, "confirm", fallback="success"))],
        [
            kb._ikb(
                kb._label_or(ui, "btn_back", "بازگشت"),
                callback_data="menu:home",
                ui=ui,
                label_key="btn_back",
                style_id="back",
            )
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def apply_intro_text() -> str:
    return format_message(TITLE, INTRO_TEXT)


def is_apply_in_menu(ui: dict) -> bool:
    order_keys = {p.strip() for p in (ui.get("menu_order") or "").split(",") if p.strip()}
    return MENU_KEY in order_keys


async def apply_deny_reason(
    session: AsyncSession,
    db_user: BotUser,
    *,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
) -> str | None:
    """Persian reason the user cannot apply, or None when they can."""
    owner_id, _profile = await load_reseller_actor(
        session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if owner_id or db_user.role == Role.RESELLER.value:
        return "شما هم‌اکنون نماینده هستید"
    if db_user.role == Role.ADMIN.value:
        return "ادمین نیاز به درخواست ندارد"
    return None


def _owner_notice_text(app: ResellerApplication, db_user: BotUser) -> str:
    note = html.escape((app.note or "").strip()) or "—"
    who = html.escape(str(db_user.full_name or db_user.telegram_id))
    return (
        f"🤝 درخواست نمایندگی جدید #{app.id}\n"
        f"کاربر: {who}\n"
        f"تلگرام: <code>{int(db_user.telegram_id)}</code>\n\n"
        f"توضیح متقاضی:\n{note}"
    )


async def _notify_owners(bot: Bot, app: ResellerApplication, db_user: BotUser) -> None:
    text = _owner_notice_text(app, db_user)
    markup = notice_markup(kb.reseller_app_review(app.id, user_id=db_user.id))
    for admin_id in get_settings().admin_ids:
        try:
            with keep_sent():  # a notice or review item, never a temporary panel
                await bot.send_message(admin_id, text, reply_markup=markup)
        except TelegramAPIError:
            logger.warning("reseller application %s notice not sent to %s", app.id, admin_id, exc_info=True)


async def _submit(bot: Bot, session: AsyncSession, db_user: BotUser, note: str | None) -> str:
    """Record the application and tell the owners; returns the text to show the applicant."""
    try:
        app = await create_application(session, user=db_user, note=note)
    except ValueError as exc:
        return format_message(TITLE, html.escape(user_safe_error(exc)))
    await _notify_owners(bot, app, db_user)
    return format_message("✅ درخواست ثبت شد", f"درخواست #{app.id} — {SENT_TEXT}")


async def _gate(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    *,
    is_reseller_bot: bool,
    reseller_owner_id: int | None,
) -> dict | None:
    """Settings when the user may apply now; None after answering why not."""
    if is_reseller_bot:
        await callback.answer(SHOP_BOT_TEXT, show_alert=True)
        return None
    ui = await get_all_settings(session)
    if not is_apply_in_menu(ui):
        await callback.answer(MENU_OFF_TEXT, show_alert=True)
        return None
    deny = await apply_deny_reason(
        session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if deny:
        await callback.answer(deny, show_alert=True)
        return None
    return ui


@router.callback_query(F.data == APPLY_HOME)
async def resapply_home(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    ui = await _gate(
        callback, session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if ui is None:
        return
    await callback.answer()
    if callback.message:
        await safe_edit_text(callback.message, apply_intro_text(), reply_markup=apply_intro_keyboard(ui))


async def _terms_block(
    callback: CallbackQuery, session: AsyncSession, db_user: BotUser, state: FSMContext, ui: dict,
    reseller_owner_id: int | None,
) -> bool:
    return await prompt_terms_if_needed(
        callback, session, db_user, state, ui, TERMS_GATE, reseller_owner_id=reseller_owner_id
    )


@router.callback_query(F.data == APPLY_SEND)
async def resapply_send(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    state: FSMContext,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    """Send the application without a note."""
    ui = await _gate(
        callback, session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if ui is None or await _terms_block(callback, session, db_user, state, ui, reseller_owner_id):
        return
    await callback.answer()
    text = await _submit(callback.bot, session, db_user, None)
    if callback.message:
        await safe_edit_text(callback.message, text, reply_markup=kb.back_home(ui))


@router.callback_query(F.data == APPLY_NOTE)
async def resapply_note_ask(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    state: FSMContext,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
    ui = await _gate(
        callback, session, db_user, is_reseller_bot=is_reseller_bot, reseller_owner_id=reseller_owner_id
    )
    if ui is None or await _terms_block(callback, session, db_user, state, ui, reseller_owner_id):
        return
    await callback.answer()
    await ask_text(
        callback,
        state,
        prompt=NOTE_PROMPT,
        cancel_code=CANCEL_CODE,
        return_to=APPLY_HOME,
        fsm_state=ResellerApplyStates.note,
        edit=True,
    )


@router.message(ResellerApplyStates.note)
async def resapply_note_save(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: BotUser,
    is_reseller_bot: bool = False,
    reseller_owner_id: int | None = None,
):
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
    note = (message.text or "").strip()
    if not note:
        await message.answer(NOTE_EMPTY)
        return
    if len(note) > APPLICATION_NOTE_MAX:
        await message.answer(NOTE_TOO_LONG)
        return
    await state.clear()
    ui = await get_all_settings(session)
    text = await _submit(message.bot, session, db_user, note)
    await message.answer(text, reply_markup=kb.back_home(ui))


async def _reopen_apply(message, session, db_user, state, **kw) -> None:
    from app.bot.handlers.reply_nav import open_reseller_apply

    await open_reseller_apply(
        message,
        session,
        db_user,
        state,
        push=False,
        is_reseller_bot=bool(kw.get("is_reseller_bot")),
        reseller_owner_id=kw.get("reseller_owner_id"),
    )


register_cancel_code(CANCEL_CODE, CancelEntry(reopen=_reopen_apply))
