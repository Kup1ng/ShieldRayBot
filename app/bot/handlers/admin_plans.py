"""Platform admin — plans hub (parity with web /plans modal)."""

from __future__ import annotations

import html
import json

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from datetime import datetime, timezone

from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, User
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import keyboards as kb
from app.bot.auth import is_platform_admin as _is_admin
from app.bot.auth import require_bot_owner_handler
from app.bot.handlers.admin_settings import CUSTOM_PRICE
from app.db.models import BotUser, Plan
from app.services.custom_plans import exclude_custom_order_plans
from app.services.orders import parse_wholesale_tiers, wholesale_description
from app.services.pasarguard import get_pg
from app.bot import menu_nav as nav
from app.bot.list_pages import page_line, page_number, page_of, pager_row
from app.bot.nav_input import PROMPT_MSG_ID, form_origin
from app.bot.tg_utils import parse_bot_float, parse_bot_int
from app.services.users import get_all_settings, get_setting, on, set_setting
from app.services.trial_offer import (
    PLACEMENT_LABELS as TRIAL_PLACEMENT_LABELS,
    TRIAL_SERVICE_OWNERS_KEY,
    TRIAL_SHOW_CLAIMED_KEY,
    next_trial_placement,
    save_trial_placement,
    trial_placement,
    trial_shown_to_claimed,
)
from app.services import bot_feedback_texts as feedback
from app.services.screen_titles import screen_caption, screen_heading, with_caption
import logging

logger = logging.getLogger(__name__)

router = Router(name="admin_plans")

# Kind hub (reply keyboard step) — not the same-kind screen
BACK_USERS_KIND = "adm:plans:aud:users"
USER_PLANS_PAGE_SIZE = 10
PLANS_OVERVIEW_PAGE_SIZE = 10
# Audience hub («مشاهده پلن‌ها» / افزودن / کاتالوگ)
# Re-open a specific kind list/detail screen
BACK_USERS_FIXED_LIST = "adm:plans:kind:users:fixed"

class AdminPlansStates(StatesGroup):
    edit_value = State()
    trial_name = State()
    trial_days = State()
    trial_gb = State()
    wholesale_tier_min = State()
    wholesale_tier_pct = State()

async def sync_plans_reply_keyboard(
    message: Message,
    session: AsyncSession,
    db_user: BotUser,
    state: FSMContext,
    *,
    audience: str | None = None,
    add_type: bool = False,
) -> None:
    """Keep nav aligned after inline «back» on plans screens.

    Option B: edit the same inline panel — never send filler chrome.
    """
    from app.bot.nav_inline import (
        admin_plans_add_type_hub_keyboard,
        admin_plans_audience_hub_keyboard,
        present_inline_only,
    )

    _ = db_user
    if add_type and audience == "users":
        await state.update_data(_adm_plans_aud=audience, _adm_plans_kind=None)
        await nav.set_nav_level(state, nav.NAV_ADMIN_PLANS_ADD_TYPE, push=False)
        level = nav.NAV_ADMIN_PLANS_ADD_TYPE
    elif audience == "users":
        await state.update_data(_adm_plans_aud=audience, _adm_plans_kind=None)
        await nav.set_nav_level(state, nav.NAV_ADMIN_PLANS_KIND, push=False)
        level = nav.NAV_ADMIN_PLANS_KIND
    else:
        await state.update_data(_adm_plans_aud=None, _adm_plans_kind=None)
        await nav.set_nav_level(state, nav.NAV_ADMIN_PLANS_AUDIENCE, push=False)
        level = nav.NAV_ADMIN_PLANS_AUDIENCE
    ui = await get_all_settings(session)
    aud = str((await state.get_data()).get("_adm_plans_aud") or "users")
    if level == nav.NAV_ADMIN_PLANS_ADD_TYPE:
        inline = admin_plans_add_type_hub_keyboard(aud, ui)
        body = feedback.PICK_PLAN_TYPE
    elif level == nav.NAV_ADMIN_PLANS_KIND:
        await present_plans_overview(message, session, state, aud)
        return
    else:
        inline = admin_plans_audience_hub_keyboard(ui)
        body = with_caption(screen_heading(ui, "a.plans"), screen_caption(ui, "a.plans"))
    await present_inline_only(message, text=body, inline=inline)
    return

async def _answer_plans_cancel(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: BotUser | None = None,
) -> None:
    """Cancel free-text plans FSM: reopen the plans hub in place of the prompt."""
    await state.set_state(None)
    if db_user is None:
        tg_id = getattr(getattr(message, "from_user", None), "id", None)
        if tg_id is not None:
            db_user = (
                await session.execute(
                    select(BotUser).where(BotUser.telegram_id == int(tg_id))
                )
            ).scalar_one_or_none()
    if db_user is None:
        await message.answer(feedback.CANCELLED)
        return
    await sync_plans_reply_keyboard(message, session, db_user, state)

async def _prompt_panel(message: Message, state: FSMContext) -> Message:
    """The step's prompt, to redraw the screen in its place; a new bubble when it is unknown."""
    prompt_id = (await state.get_data()).get(PROMPT_MSG_ID)
    if not prompt_id:
        return await message.answer("⏳")
    prompt = Message(
        message_id=int(prompt_id),
        date=datetime.now(timezone.utc),
        chat=message.chat,
        from_user=User(id=message.bot.id, is_bot=True, first_name="bot"),
    )
    return prompt.as_(message.bot)

def _kb(rows: list[list[InlineKeyboardButton]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)

def _kind_btn_style(ui: dict | None, kind: str) -> str | None:
    from app.services.button_styles import plan_kind_style_id

    sid = plan_kind_style_id(kind)
    if not sid:
        return None
    return kb._style(ui, sid, fallback="primary")

def _ib(text: str, cb: str, style: str | None = None) -> InlineKeyboardButton:
    return kb._ikb(text, callback_data=cb, style=style)

def _back_row(cb: str, ui: dict | None = None) -> list[InlineKeyboardButton]:
    return [kb.back_button(ui, cb)]

async def _persist(session: AsyncSession) -> None:
    await session.commit()

async def _ensure_trial(session: AsyncSession) -> Plan:
    trial = (
        await session.execute(select(Plan).where(Plan.is_trial.is_(True)))
    ).scalar_one_or_none()
    if trial:
        return trial
    trial = Plan(
        name="تست رایگان",
        price=0,
        duration_days=1,
        is_trial=True,
        is_active=False,
        description="پلن تست رایگان",
    )
    session.add(trial)
    await session.flush()
    await session.refresh(trial)
    await _persist(session)
    return trial

async def send_audience_hub(
    message: Message,
    session: AsyncSession,
    *,
    edit: bool = False,
) -> None:
    text = "💎 <b>پلن‌ها</b>\nمخاطب را از دکمه‌های زیر انتخاب کنید:"
    if edit and message.text:
        try:
            await message.edit_text(text, reply_markup=None)
            return
        except Exception:
            logger.debug("send_audience_hub: ignored failure", exc_info=True)
    await message.answer(text)

async def send_kind_hub(
    message: Message,
    session: AsyncSession,
    audience: str,
    *,
    edit: bool = False,
) -> None:
    _ = audience
    text = "💎 <b>پلن‌های کاربران</b>\nنوع پلن را از دکمه‌های زیر انتخاب کنید:"
    if edit:
        try:
            await message.edit_text(text, reply_markup=None)
            return
        except Exception:
            logger.debug("send_kind_hub: ignored failure", exc_info=True)
    await message.answer(text)

def _audience_heading(ui: dict) -> str:
    return with_caption(screen_heading(ui, "a.plans.users"), screen_caption(ui, "a.plans.users"))


async def users_plans_overview_view(session: AsyncSession, page_index: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    """User plans in one screen: add / catalog actions, a page of fixed plans, the other kinds."""
    from app.bot.nav_inline import admin_plans_audience_keyboard

    ui = await get_all_settings(session)
    result = await session.execute(exclude_custom_order_plans(select(Plan)).order_by(Plan.sort_order, Plan.id))
    plans = list(result.scalars().all())
    fixed = [p for p in plans if not p.is_trial]
    trial = [p for p in plans if p.is_trial][:1]
    page = page_of(fixed, page_index, PLANS_OVERVIEW_PAGE_SIZE)
    plan_rows = kb.admin_users_plans_overview_keyboard(page.items + trial, ui, back_callback=None).inline_keyboard
    text = (
        f"{_audience_heading(ui)}\n\n"
        f"پلن‌های ثابت: <b>{len(fixed)}</b>\n"
        "برای ویرایش یا حذف، روی پلن بزنید. برای پلن تازه «افزودن پلن» را بزنید."
        + page_line(page)
    )
    markup = admin_plans_audience_keyboard(
        "users", ui, plan_rows=list(plan_rows), pager=pager_row(page, "nv:adm:plans:aud:users")
    )
    return text, markup


async def present_plans_overview(
    message: Message,
    session: AsyncSession,
    state: FSMContext | None,
    audience: str,
    page_index: int = 0,
) -> None:
    """Show the customer plans by editing the live panel."""
    from app.bot.nav_inline import present_nav_panel

    text, markup = await users_plans_overview_view(session, page_index)
    if state is not None:
        await state.update_data(_adm_plans_aud=audience, _adm_plans_kind=None)
    await present_nav_panel(message, text=text, inline=markup, state=state)


async def send_users_plans_overview(
    message: Message, session: AsyncSession, state: FSMContext | None = None
) -> None:
    await present_plans_overview(message, session, state, "users")


async def users_fixed_list_view(session: AsyncSession, page_index: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    """One page of the platform's fixed plans: cards in the text, a button per plan."""
    from app.bot.handlers.admin import _plan_line  # admin imports this module

    ui = await get_all_settings(session)
    result = await session.execute(
        exclude_custom_order_plans(select(Plan).where(Plan.is_trial.is_(False))).order_by(Plan.sort_order, Plan.id)
    )
    page = page_of(list(result.scalars().all()), page_index, USER_PLANS_PAGE_SIZE)
    if not page.total:
        text = "📦 <b>پلن ثابت</b>\n\nهنوز پلن ثابتی ثبت نشده است."
    else:
        cards = "\n\n".join(_plan_line(p) for p in page.items)
        text = f"📦 <b>پلن‌های ثابت</b>\n\n{cards}" + page_line(page)
    markup = kb.admin_plans_list_keyboard(
        page.items,
        ui,
        back_callback=BACK_USERS_KIND,
        kind="fixed",
        pager=pager_row(page, "adm:plans:kind:users:fixed"),
    )
    return text, markup


async def send_users_fixed_list(message: Message, session: AsyncSession, page_index: int = 0) -> None:
    from app.bot.nav_inline import present_inline_only

    text, markup = await users_fixed_list_view(session, page_index)
    await present_inline_only(message, text=text, inline=markup)

async def _build_custom_screen(session: AsyncSession) -> tuple[str, InlineKeyboardMarkup]:
    ui = await get_all_settings(session)
    st = _kind_btn_style(ui, "custom")
    rows: list[list[InlineKeyboardButton]] = [
        [
            _ib(
                f"{'✅' if on(ui.get('custom_plan_enabled')) else '⬜️'} فعال در فروشگاه",
                "adm:plans:tog:custom_plan_enabled",
                st,
            )
        ],
    ]
    for key, label, kind in CUSTOM_PRICE:
        if kind == "toggle":
            mark = "✅" if on(ui.get(key)) else "⬜️"
            rows.append([_ib(f"{mark} {label}", f"adm:plans:tog:{key}", st)])
        else:
            rows.append([_ib(label, f"adm:plans:edit:{key}", st)])
    rows.append([_ib("🔗 اتصال پاسارگارد", "adm:plans:custom:pg", st)])
    rows.append(_back_row(BACK_USERS_KIND, ui))
    tpl = (ui.get("custom_plan_template_id") or "").strip()
    groups = (ui.get("custom_plan_group_ids") or "").strip()
    link = f"تمپلیت #{tpl}" if tpl else (f"گروه {groups}" if groups else "بدون اتصال")
    text = (
        "✨ <b>پلن دلخواه</b>\n"
        f"فروش: {'فعال' if on(ui.get('custom_plan_enabled')) else 'خاموش'}\n"
        f"پاسارگارد: {link}"
    )
    return text, _kb(rows)

async def send_users_custom(message: Message, session: AsyncSession) -> None:
    from app.bot.nav_inline import present_inline_only

    text, markup = await _build_custom_screen(session)
    await present_inline_only(message, text=text, inline=markup)

async def _build_trial_screen(session: AsyncSession) -> tuple[str, InlineKeyboardMarkup]:
    trial = (
        await session.execute(select(Plan).where(Plan.is_trial.is_(True)))
    ).scalar_one_or_none()
    ui = await get_all_settings(session)
    if trial:
        gb = (
            f"{trial.data_limit_gb:g} گیگ"
            if trial.data_limit_gb is not None
            else "نامحدود"
        )
        if trial.pg_template_id:
            link = f"تمپلیت #{trial.pg_template_id}"
        elif trial.pg_group_ids:
            link = f"گروه {trial.pg_group_ids}"
        else:
            link = "بدون اتصال"
        body = (
            f"نام: <b>{trial.name}</b>\n"
            f"مدت: {trial.duration_days} روز · حجم: {gb}\n"
            f"اتصال: {link}"
        )
    else:
        body = feedback.NOT_CREATED_YET
    st = _kind_btn_style(ui, "trial")
    rows = [
        [
            _ib(
                f"{'✅' if on(ui.get('trial_enabled')) else '⬜️'} نمایش در فروشگاه",
                "adm:plans:tog:trial_enabled",
                st,
            )
        ],
        [_ib(f"📍 محل دکمه: {TRIAL_PLACEMENT_LABELS[trial_placement(ui)]}", TRIAL_PLACE_CALLBACK, st)],
        [
            _ib(
                f"{'✅' if on(ui.get(TRIAL_SERVICE_OWNERS_KEY)) else '⬜️'} نمایش به کاربران دارای سرویس",
                f"adm:plans:tog:{TRIAL_SERVICE_OWNERS_KEY}",
                st,
            )
        ],
        [
            _ib(
                f"{'✅' if trial_shown_to_claimed(ui) else '⬜️'} نمایش به کاربران محدود",
                f"adm:plans:tog:{TRIAL_SHOW_CLAIMED_KEY}",
                st,
            )
        ],
        [_ib("نام", "adm:plans:trial:name", st)],
        [_ib("مدت (روز)", "adm:plans:trial:days", st)],
        [_ib("حجم (گیگ)", "adm:plans:trial:gb", st)],
        [_ib("تمپلیت پاسارگارد", "adm:plans:trial:tpl", st)],
        [_ib("گروه پاسارگارد", "adm:plans:trial:grp", st)],
        _back_row(BACK_USERS_KIND, ui),
    ]
    return f"🧪 <b>پلن تست</b>\n\n{body}", _kb(rows)

async def send_users_trial(message: Message, session: AsyncSession) -> None:
    from app.bot.nav_inline import present_inline_only

    text, markup = await _build_trial_screen(session)
    await present_inline_only(message, text=text, inline=markup)

async def _build_wholesale_screen(session: AsyncSession) -> tuple[str, InlineKeyboardMarkup]:
    ui = await get_all_settings(session)
    st = _kind_btn_style(ui, "wholesale")
    tiers = parse_wholesale_tiers(ui.get("wholesale_tiers"))
    tier_lines = (
        "\n".join(f"از {t['min']} عدد → {t['percent']}٪" for t in tiers)
        if tiers
        else "پله‌ای تعریف نشده"
    )
    rows: list[list[InlineKeyboardButton]] = [
        [
            _ib(
                f"{'✅' if on(ui.get('wholesale_enabled')) else '⬜️'} فعال در فروشگاه",
                "adm:plans:tog:wholesale_enabled",
                st,
            )
        ],
        [_ib("حداقل تعداد", "adm:plans:edit:wholesale_min_qty", st)],
        [_ib("حداکثر تعداد", "adm:plans:edit:wholesale_max_qty", st)],
        [_ib("متن دکمه ربات", "adm:plans:edit:btn_wholesale", st)],
        [_ib("➕ پله تخفیف", "adm:plans:wholesale:add_tier", st)],
    ]
    for i, t in enumerate(tiers[:6]):
        rows.append(
            [_ib(f"🗑 پله {t['min']}→{t['percent']}٪", f"adm:plans:wholesale:del:{i}", st)]
        )
    rows.append(_back_row(BACK_USERS_KIND, ui))
    text = (
        "📦 <b>فروش عمده</b>\n"
        f"{wholesale_description(ui)}\n\n"
        f"<b>پله‌ها:</b>\n{tier_lines}"
    )
    return text, _kb(rows)

async def send_users_wholesale(message: Message, session: AsyncSession) -> None:
    from app.bot.nav_inline import present_inline_only

    text, markup = await _build_wholesale_screen(session)
    await present_inline_only(message, text=text, inline=markup)

async def open_kind_screen(
    message: Message,
    session: AsyncSession,
    audience: str,
    kind: str,
    page_index: int = 0,
) -> None:
    if audience == "users" and kind == "fixed":
        await send_users_fixed_list(message, session, page_index)
    elif audience == "users" and kind == "custom":
        await send_users_custom(message, session)
    elif audience == "users" and kind == "trial":
        await send_users_trial(message, session)
    elif audience == "users" and kind == "wholesale":
        await send_users_wholesale(message, session)
    else:
        await message.answer("نوع پلن نامعتبر است.")

async def open_add_kind_action(
    message: Message,
    session: AsyncSession,
    db_user: BotUser,
    state: FSMContext,
    audience: str,
    kind: str,
) -> None:
    """Route add-type selection — mirrors web modal submit for each kind."""
    from app.bot.handlers.admin import AdminStates

    await state.update_data(_adm_plans_aud=audience, _adm_plans_kind=kind)
    await nav.set_nav_level(state, nav.NAV_ADMIN_PLANS_KIND, push=False)
    if audience == "users" and kind == "fixed":
        from app.bot.nav_input import ask_text

        await ask_text(
            message,
            state,
            prompt="➕ <b>پلن ثابت جدید</b>\nنام پلن را بفرستید:",
            cancel_code="adm_pln",
            return_to=f"adm:plans:aud:{audience}",
            fsm_state=AdminStates.add_plan_name,
            edit=False,
        )
        return
    # Settings-based kinds — open configure screen on the same panel.
    _ = db_user
    await open_kind_screen(message, session, audience, kind)

async def _rerender_plans_screen(
    callback: CallbackQuery,
    session: AsyncSession,
    aud: str,
    kind: str,
) -> None:
    if not callback.message:
        return
    if aud == "users" and kind == "custom":
        text, markup = await _build_custom_screen(session)
        await callback.message.edit_text(text, reply_markup=markup)
    elif aud == "users" and kind == "trial":
        text, markup = await _build_trial_screen(session)
        await callback.message.edit_text(text, reply_markup=markup)
    elif aud == "users" and kind == "wholesale":
        text, markup = await _build_wholesale_screen(session)
        await callback.message.edit_text(text, reply_markup=markup)
    elif aud == "users" and kind == "fixed":
        text, markup = await users_fixed_list_view(session)
        await callback.message.edit_text(text, reply_markup=markup)

@router.callback_query(F.data == "adm:plans:noop")
@require_bot_owner_handler
async def plans_noop(callback: CallbackQuery, db_user: BotUser):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    await callback.answer("از کیبورد «افزودن پلن» استفاده کنید", show_alert=True)

@router.callback_query(F.data.startswith("adm:plans:add:"))
@require_bot_owner_handler
async def plans_add_kind_cb(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    state: FSMContext,
):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    parts = callback.data.split(":")
    if len(parts) < 5:
        await callback.answer(feedback.INVALID, show_alert=True)
        return
    aud, kind = parts[3], parts[4]
    if aud != "users":
        await callback.answer(feedback.INVALID, show_alert=True)
        return
    await callback.answer()
    if callback.message:
        try:
            await callback.message.delete()
        except Exception:
            logger.debug("plans_add_kind_cb: ignored failure", exc_info=True)
        await open_add_kind_action(callback.message, session, db_user, state, aud, kind)

@router.callback_query(F.data == "adm:plans")
@require_bot_owner_handler
async def plans_hub(callback: CallbackQuery, session: AsyncSession, db_user: BotUser, state: FSMContext):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    await state.clear()
    await callback.answer()
    if callback.message:
        try:
            await callback.message.edit_text(
                "💎 <b>پلن‌ها</b>",
                reply_markup=None,
            )
        except Exception:
            logger.debug("plans_hub: ignored failure", exc_info=True)
        await sync_plans_reply_keyboard(callback.message, session, db_user, state)

@router.callback_query(F.data.startswith("adm:plans:aud:"))
@require_bot_owner_handler
async def plans_aud_inline_back(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    state: FSMContext,
):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    aud = callback.data.rsplit(":", 1)[-1]
    if aud != "users":
        await callback.answer(feedback.INVALID, show_alert=True)
        return
    # Back out of an unfinished plan prompt: a later message must not be read as its answer.
    await state.set_state(None)
    await state.update_data(_adm_plans_aud=aud, _adm_plans_kind=None)
    await nav.set_nav_level(state, nav.NAV_ADMIN_PLANS_KIND, push=False)
    await callback.answer()
    if callback.message:
        await send_users_plans_overview(callback.message, session, state)

@router.callback_query(F.data.startswith("adm:plans:kind:"))
@require_bot_owner_handler
async def plans_kind_cb(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    state: FSMContext,
):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    parts = callback.data.split(":")
    if len(parts) < 5:
        await callback.answer(feedback.INVALID, show_alert=True)
        return
    aud, kind = parts[3], parts[4]
    if aud != "users":
        await callback.answer(feedback.INVALID, show_alert=True)
        return
    await state.update_data(_adm_plans_aud=aud, _adm_plans_kind=kind)
    await callback.answer()
    if callback.message:
        # The kind screen replaces this panel in place.
        await open_kind_screen(callback.message, session, aud, kind, page_number(callback.data))

@router.callback_query(F.data.startswith("adm:plans:tog:"))
@require_bot_owner_handler
async def plans_toggle(
    callback: CallbackQuery,
    session: AsyncSession,
    db_user: BotUser,
    state: FSMContext,
):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    key = callback.data.split("adm:plans:tog:", 1)[-1]
    cur = await get_setting(session, key)
    new_val = "0" if on(cur) else "1"
    await set_setting(session, key, new_val)
    if key == "trial_enabled":
        trial = await _ensure_trial(session)
        trial.is_active = new_val == "1"
        await _persist(session)
    await callback.answer(feedback.SAVED)
    data = await state.get_data()
    aud = data.get("_adm_plans_aud") or "users"
    kind = data.get("_adm_plans_kind") or (
        "custom" if key.startswith("custom_plan") else "trial" if key.startswith("trial_") else "wholesale"
    )
    if key.startswith("custom_plan"):
        kind = "custom"
    if key.startswith("wholesale"):
        kind = "wholesale"
    await _rerender_plans_screen(callback, session, aud, kind)

@router.callback_query(F.data.startswith("adm:plans:edit:"))
@require_bot_owner_handler
async def plans_edit_ask(
    callback: CallbackQuery,
    session: AsyncSession,
    state: FSMContext,
    db_user: BotUser,
):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    key = callback.data.split("adm:plans:edit:", 1)[-1]
    cur = await get_setting(session, key)
    await callback.answer()
    await state.update_data(plans_edit_key=key, _adm_plans_aud="users")
    kind = "wholesale" if key.startswith("wholesale") or key == "btn_wholesale" else "custom"
    await state.update_data(_adm_plans_kind=kind)
    from app.bot.nav_input import ask_text

    await ask_text(
        callback,
        state,
        prompt=f"مقدار جدید برای <b>{key}</b>\nفعلی: <code>{html.escape((cur or '')[:200])}</code>",
        cancel_code="adm_pln",
        return_to=f"adm:plans:kind:users:{kind}",
        fsm_state=AdminPlansStates.edit_value,
        edit=True,
    )

@router.message(AdminPlansStates.edit_value)
@require_bot_owner_handler
async def plans_edit_save(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: BotUser,
):
    if not _is_admin(db_user):
        await state.clear()
        return
    if kb.is_cancel_text(message.text):
        from app.bot.nav_input import try_legacy_cancel

        if await try_legacy_cancel(message, state, session, db_user):
            return
        await state.set_state(None)
        await _answer_plans_cancel(message, state, session)
        return
    data = await state.get_data()
    key = data.get("plans_edit_key")
    text = (message.text or "").strip()
    if not key:
        await state.clear()
        return
    if key in {
        "wholesale_min_qty",
        "wholesale_max_qty",
        "custom_plan_price_per_gb",
        "custom_plan_price_per_day",
        "custom_plan_min_gb",
        "custom_plan_max_gb",
        "custom_plan_min_days",
        "custom_plan_max_days",
    }:
        try:
            float(text.replace(",", "").replace("٬", ""))
        except ValueError:
            await message.answer(feedback.ENTER_VALID_NUMBER)
            return
    await set_setting(session, key, text.replace(",", "").replace("٬", ""))
    await state.set_state(None)
    aud = data.get("_adm_plans_aud") or "users"
    kind = data.get("_adm_plans_kind") or "custom"
    bubble = await _prompt_panel(message, state)
    await open_kind_screen(bubble, session, aud, kind)

@router.callback_query(F.data == "adm:plans:wholesale:add_tier")
@require_bot_owner_handler
async def wholesale_add_tier_ask(callback: CallbackQuery, state: FSMContext, db_user: BotUser):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    await callback.answer()
    await state.update_data(_adm_plans_aud="users", _adm_plans_kind="wholesale")
    from app.bot.nav_input import ask_text

    await ask_text(
        callback,
        state,
        prompt="حداقل تعداد برای پله جدید:",
        cancel_code="adm_pln",
        return_to="adm:plans:kind:users:wholesale",
        fsm_state=AdminPlansStates.wholesale_tier_min,
        edit=True,
    )

@router.message(AdminPlansStates.wholesale_tier_min)
@require_bot_owner_handler
async def wholesale_tier_min_entered(
    message: Message, state: FSMContext, session: AsyncSession, db_user: BotUser
):
    if not _is_admin(db_user):
        await state.clear()
        return
    if kb.is_cancel_text(message.text):
        from app.bot.nav_input import try_legacy_cancel

        if await try_legacy_cancel(message, state, session, db_user):
            return
        await state.set_state(None)
        await _answer_plans_cancel(message, state, session)
        return
    try:
        mn = parse_bot_int(message.text)
    except ValueError:
        await message.answer(feedback.ENTER_VALID_NUMBER)
        return
    await state.update_data(tier_min=mn)
    from app.bot.nav_input import ask_text

    await ask_text(
        message,
        state,
        prompt="درصد تخفیف (۰–۱۰۰):",
        cancel_code="adm_pln",
        return_to=await form_origin(state),
        fsm_state=AdminPlansStates.wholesale_tier_pct,
        edit=False,
    )

@router.message(AdminPlansStates.wholesale_tier_pct)
@require_bot_owner_handler
async def wholesale_tier_pct_entered(
    message: Message, state: FSMContext, session: AsyncSession, db_user: BotUser
):
    if not _is_admin(db_user):
        await state.clear()
        return
    if kb.is_cancel_text(message.text):
        from app.bot.nav_input import try_legacy_cancel

        if await try_legacy_cancel(message, state, session, db_user):
            return
        await state.set_state(None)
        await _answer_plans_cancel(message, state, session)
        return
    try:
        pct = int((message.text or "").strip())
        pct = max(0, min(100, pct))
    except ValueError:
        await message.answer(feedback.ENTER_VALID_NUMBER)
        return
    data = await state.get_data()
    mn = int(data.get("tier_min") or 1)
    ui = await get_all_settings(session)
    tiers = parse_wholesale_tiers(ui.get("wholesale_tiers"))
    tiers.append({"min": mn, "percent": pct})
    tiers.sort(key=lambda t: t["min"])
    await set_setting(session, "wholesale_tiers", json.dumps(tiers, ensure_ascii=False))
    await state.set_state(None)
    bubble = await _prompt_panel(message, state)
    await send_users_wholesale(bubble, session)

@router.callback_query(F.data.startswith("adm:plans:wholesale:del:"))
@require_bot_owner_handler
async def wholesale_del_tier(
    callback: CallbackQuery, session: AsyncSession, db_user: BotUser, state: FSMContext
):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    idx = int(callback.data.rsplit(":", 1)[-1])
    ui = await get_all_settings(session)
    tiers = parse_wholesale_tiers(ui.get("wholesale_tiers"))
    if 0 <= idx < len(tiers):
        tiers.pop(idx)
    await set_setting(session, "wholesale_tiers", json.dumps(tiers, ensure_ascii=False))
    await state.update_data(_adm_plans_aud="users", _adm_plans_kind="wholesale")
    await callback.answer(feedback.DELETED)
    await _rerender_plans_screen(callback, session, "users", "wholesale")

# —— Trial (plans context) ——

TRIAL_PLACE_CALLBACK = "adm:plans:trial:place"


@router.callback_query(F.data == TRIAL_PLACE_CALLBACK)
@require_bot_owner_handler
async def trial_cycle_placement(
    callback: CallbackQuery, session: AsyncSession, db_user: BotUser, state: FSMContext
) -> None:
    """Each tap moves «دریافت تست» to the next place: home offer → main keyboard → both."""
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    ui = await get_all_settings(session)
    await save_trial_placement(session, next_trial_placement(trial_placement(ui)), reseller_id=None)
    await callback.answer(feedback.SAVED)
    await state.update_data(_adm_plans_aud="users", _adm_plans_kind="trial")
    await _rerender_plans_screen(callback, session, "users", "trial")


@router.callback_query(F.data == "adm:plans:trial:name")
@require_bot_owner_handler
async def trial_ask_name(callback: CallbackQuery, state: FSMContext, db_user: BotUser):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    await callback.answer()
    await state.update_data(_adm_plans_aud="users", _adm_plans_kind="trial")
    from app.bot.nav_input import ask_text

    await ask_text(
        callback,
        state,
        prompt="نام پلن تست:",
        cancel_code="adm_pln",
        return_to="adm:plans:kind:users:trial",
        fsm_state=AdminPlansStates.trial_name,
        edit=True,
    )

@router.message(AdminPlansStates.trial_name)
@require_bot_owner_handler
async def trial_save_name(message: Message, state: FSMContext, session: AsyncSession, db_user: BotUser):
    if not _is_admin(db_user):
        await state.set_state(None)
        await _answer_plans_cancel(message, state, session)
        return
    if kb.is_cancel_text(message.text):
        from app.bot.nav_input import try_legacy_cancel

        if await try_legacy_cancel(message, state, session, db_user):
            return
        await state.set_state(None)
        await _answer_plans_cancel(message, state, session)
        return
    trial = await _ensure_trial(session)
    trial.name = (message.text or "").strip()[:128]
    await _persist(session)
    await state.set_state(None)
    bubble = await _prompt_panel(message, state)
    await send_users_trial(bubble, session)

@router.callback_query(F.data == "adm:plans:trial:days")
@require_bot_owner_handler
async def trial_ask_days(callback: CallbackQuery, state: FSMContext, db_user: BotUser):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    await callback.answer()
    await state.update_data(_adm_plans_aud="users", _adm_plans_kind="trial")
    from app.bot.nav_input import ask_text

    await ask_text(
        callback,
        state,
        prompt="مدت به روز:",
        cancel_code="adm_pln",
        return_to="adm:plans:kind:users:trial",
        fsm_state=AdminPlansStates.trial_days,
        edit=True,
    )

@router.message(AdminPlansStates.trial_days)
@require_bot_owner_handler
async def trial_save_days(message: Message, state: FSMContext, session: AsyncSession, db_user: BotUser):
    if not _is_admin(db_user):
        await state.set_state(None)
        await _answer_plans_cancel(message, state, session)
        return
    if kb.is_cancel_text(message.text):
        from app.bot.nav_input import try_legacy_cancel

        if await try_legacy_cancel(message, state, session, db_user):
            return
        await state.set_state(None)
        await _answer_plans_cancel(message, state, session)
        return
    try:
        days = max(1, parse_bot_int(message.text))
    except ValueError:
        await message.answer(feedback.ENTER_VALID_NUMBER)
        return
    trial = await _ensure_trial(session)
    trial.duration_days = days
    await _persist(session)
    await state.set_state(None)
    bubble = await _prompt_panel(message, state)
    await send_users_trial(bubble, session)

@router.callback_query(F.data == "adm:plans:trial:gb")
@require_bot_owner_handler
async def trial_ask_gb(callback: CallbackQuery, state: FSMContext, db_user: BotUser):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    await callback.answer()
    await state.update_data(_adm_plans_aud="users", _adm_plans_kind="trial")
    from app.bot.nav_input import ask_text

    await ask_text(
        callback,
        state,
        prompt="حجم را به گیگابایت بفرستید. برای نامحدود <code>0</code> بفرستید:",
        cancel_code="adm_pln",
        return_to="adm:plans:kind:users:trial",
        fsm_state=AdminPlansStates.trial_gb,
        edit=True,
    )

@router.message(AdminPlansStates.trial_gb)
@require_bot_owner_handler
async def trial_save_gb(message: Message, state: FSMContext, session: AsyncSession, db_user: BotUser):
    if not _is_admin(db_user):
        await state.set_state(None)
        await _answer_plans_cancel(message, state, session)
        return
    if kb.is_cancel_text(message.text):
        from app.bot.nav_input import try_legacy_cancel

        if await try_legacy_cancel(message, state, session, db_user):
            return
        await state.set_state(None)
        await _answer_plans_cancel(message, state, session)
        return
    try:
        gb = parse_bot_float(message.text)
    except ValueError:
        await message.answer(feedback.ENTER_VALID_NUMBER)
        return
    trial = await _ensure_trial(session)
    trial.data_limit_gb = None if gb <= 0 else gb
    await _persist(session)
    await state.set_state(None)
    bubble = await _prompt_panel(message, state)
    await send_users_trial(bubble, session)

@router.callback_query(F.data == "adm:plans:trial:tpl")
@require_bot_owner_handler
async def trial_pick_tpl(callback: CallbackQuery, db_user: BotUser):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    try:
        templates = await get_pg().get_user_templates_simple()
    except Exception:
        templates = []
    rows: list[list[InlineKeyboardButton]] = []
    for t in templates[:20]:
        tid = t.get("id")
        if tid is None:
            continue
        rows.append(
            [
                InlineKeyboardButton(
                    text=str(t.get("name") or tid)[:40],
                    callback_data=f"adm:plans:trial:settpl:{tid}",
                )
            ]
        )
    if not rows:
        rows.append(
            [InlineKeyboardButton(text=feedback.NO_TEMPLATES, callback_data=BACK_USERS_KIND)]
        )
    rows.append(_back_row(BACK_USERS_KIND))
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(feedback.PICK_TEMPLATE, reply_markup=_kb(rows))

@router.callback_query(F.data.startswith("adm:plans:trial:settpl:"))
@require_bot_owner_handler
async def trial_set_tpl(callback: CallbackQuery, session: AsyncSession, db_user: BotUser):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    tid = int(callback.data.rsplit(":", 1)[-1])
    trial = await _ensure_trial(session)
    trial.pg_template_id = tid
    trial.pg_group_ids = None
    await _persist(session)
    await callback.answer(feedback.SAVED)
    bubble = await callback.message.answer("⏳") if callback.message else None
    if bubble:
        await send_users_trial(bubble, session)

@router.callback_query(F.data == "adm:plans:trial:grp")
@require_bot_owner_handler
async def trial_pick_grp(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: BotUser
):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    trial = await _ensure_trial(session)
    selected: list[int] = []
    if trial.pg_group_ids:
        for part in str(trial.pg_group_ids).split(","):
            if part.strip().isdigit():
                selected.append(int(part.strip()))
    await state.update_data(trial_groups=selected, _adm_plans_kind="trial")
    await callback.answer()
    await _show_trial_groups_plans(callback, state)

async def _show_trial_groups_plans(callback: CallbackQuery, state: FSMContext) -> None:
    selected = [int(x) for x in ((await state.get_data()).get("trial_groups") or [])]
    try:
        groups = await get_pg().get_groups_simple()
    except Exception:
        groups = []
    rows: list[list[InlineKeyboardButton]] = []
    for g in groups[:20]:
        gid = g.get("id")
        if gid is None:
            continue
        gid = int(gid)
        mark = "✅ " if gid in selected else ""
        name = g.get("name") or f"گروه {gid}"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{mark}{name}"[:40],
                    callback_data=f"adm:plans:trial:toggrp:{gid}",
                )
            ]
        )
    if rows:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"تأیید ({len(selected)})",
                    callback_data="adm:plans:trial:grpdone",
                )
            ]
        )
    else:
        rows.append([InlineKeyboardButton(text=feedback.NO_GROUPS, callback_data=BACK_USERS_KIND)])
    rows.append(_back_row(BACK_USERS_KIND))
    if callback.message:
        await callback.message.edit_text(feedback.PICK_GROUPS, reply_markup=_kb(rows))

@router.callback_query(F.data.startswith("adm:plans:trial:toggrp:"))
@require_bot_owner_handler
async def trial_tog_grp_plans(callback: CallbackQuery, state: FSMContext, db_user: BotUser):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    gid = int(callback.data.split(":")[-1])
    selected = [int(x) for x in ((await state.get_data()).get("trial_groups") or [])]
    if gid in selected:
        selected = [x for x in selected if x != gid]
    else:
        selected.append(gid)
    await state.update_data(trial_groups=selected)
    await callback.answer()
    await _show_trial_groups_plans(callback, state)

@router.callback_query(F.data == "adm:plans:trial:grpdone")
@require_bot_owner_handler
async def trial_grp_done_plans(
    callback: CallbackQuery, session: AsyncSession, state: FSMContext, db_user: BotUser
):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    selected = [int(x) for x in ((await state.get_data()).get("trial_groups") or [])]
    if not selected:
        await callback.answer("دست‌کم یک گروه انتخاب کنید", show_alert=True)
        return
    trial = await _ensure_trial(session)
    trial.pg_group_ids = ",".join(str(x) for x in selected)
    trial.pg_template_id = None
    await _persist(session)
    await state.update_data(trial_groups=[])
    await callback.answer(feedback.SAVED)
    if callback.message:
        text, markup = await _build_trial_screen(session)
        await callback.message.edit_text(text, reply_markup=markup)

# —— Custom PG (plans context) ——

async def _custom_pg_summary(session: AsyncSession) -> tuple[str, InlineKeyboardMarkup]:
    ui = await get_all_settings(session)
    enabled = on(ui.get("custom_plan_enabled"))
    tpl = (ui.get("custom_plan_template_id") or "").strip()
    groups = (ui.get("custom_plan_group_ids") or "").strip()
    if tpl:
        link = f"تمپلیت #{tpl}"
    elif groups:
        link = f"گروه‌ها: {groups}"
    else:
        link = "⚠️ بدون اتصال"
    text = (
        "🔗 <b>اتصال پلن دلخواه</b>\n\n"
        f"فروش: {'فعال' if enabled else 'خاموش'}\n"
        f"پاسارگارد: {link}"
    )
    rows = [
        [
            InlineKeyboardButton(
                text="خاموش کردن فروش" if enabled else "روشن کردن فروش",
                callback_data="adm:plans:custom:toggle",
            )
        ],
        [InlineKeyboardButton(text="تمپلیت", callback_data="adm:plans:custom:picktpl")],
        [InlineKeyboardButton(text="گروه", callback_data="adm:plans:custom:pickgrp")],
    ]
    if tpl or groups:
        rows.append(
            [InlineKeyboardButton(text="حذف اتصال", callback_data="adm:plans:custom:clearlink")]
        )
    rows.append(_back_row(BACK_USERS_KIND, ui))
    return text, _kb(rows)

@router.callback_query(F.data == "adm:plans:custom:pg")
@require_bot_owner_handler
async def custom_pg_hub(callback: CallbackQuery, session: AsyncSession, db_user: BotUser):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    await callback.answer()
    text, markup = await _custom_pg_summary(session)
    if callback.message:
        await callback.message.edit_text(text, reply_markup=markup)

@router.callback_query(F.data == "adm:plans:custom:toggle")
@require_bot_owner_handler
async def custom_pg_toggle(callback: CallbackQuery, session: AsyncSession, db_user: BotUser):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    cur = await get_setting(session, "custom_plan_enabled")
    await set_setting(session, "custom_plan_enabled", "0" if on(cur) else "1")
    await callback.answer(feedback.UPDATED)
    text, markup = await _custom_pg_summary(session)
    if callback.message:
        await callback.message.edit_text(text, reply_markup=markup)

@router.callback_query(F.data == "adm:plans:custom:clearlink")
@require_bot_owner_handler
async def custom_pg_clear(callback: CallbackQuery, session: AsyncSession, db_user: BotUser):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    await set_setting(session, "custom_plan_template_id", "")
    await set_setting(session, "custom_plan_group_ids", "")
    await callback.answer(feedback.DELETED)
    text, markup = await _custom_pg_summary(session)
    if callback.message:
        await callback.message.edit_text(text, reply_markup=markup)

@router.callback_query(F.data == "adm:plans:custom:picktpl")
@require_bot_owner_handler
async def custom_pick_tpl(callback: CallbackQuery, db_user: BotUser):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    try:
        templates = await get_pg().get_user_templates_simple()
    except Exception:
        templates = []
    rows: list[list[InlineKeyboardButton]] = []
    for t in templates[:20]:
        tid = t.get("id")
        if tid is None:
            continue
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"#{tid} — {(t.get('name') or tid)}"[:60],
                    callback_data=f"adm:plans:custom:settpl:{tid}",
                )
            ]
        )
    if not rows:
        rows.append([InlineKeyboardButton(text=feedback.NO_TEMPLATES, callback_data="adm:plans:custom:pg")])
    rows.append(_back_row("adm:plans:custom:pg"))
    await callback.answer()
    if callback.message:
        await callback.message.edit_text("تمپلیت:", reply_markup=_kb(rows))

@router.callback_query(F.data.startswith("adm:plans:custom:settpl:"))
@require_bot_owner_handler
async def custom_set_tpl(callback: CallbackQuery, session: AsyncSession, db_user: BotUser):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    tpl_id = callback.data.rsplit(":", 1)[-1]
    await set_setting(session, "custom_plan_template_id", tpl_id)
    await set_setting(session, "custom_plan_group_ids", "")
    await callback.answer(feedback.SAVED)
    text, markup = await _custom_pg_summary(session)
    if callback.message:
        await callback.message.edit_text(text, reply_markup=markup)

@router.callback_query(F.data == "adm:plans:custom:pickgrp")
@require_bot_owner_handler
async def custom_pick_grp(callback: CallbackQuery, state: FSMContext, db_user: BotUser):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    await state.update_data(custom_selected_groups=[])
    await callback.answer()
    await _show_custom_groups_plans(callback, state)

async def _show_custom_groups_plans(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    selected = [int(x) for x in (data.get("custom_selected_groups") or [])]
    try:
        groups = await get_pg().get_groups_simple()
    except Exception:
        groups = []
    rows: list[list[InlineKeyboardButton]] = []
    for g in groups[:25]:
        gid = g.get("id")
        if gid is None:
            continue
        gid = int(gid)
        mark = "✅ " if gid in selected else ""
        name = g.get("name") or f"گروه {gid}"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{mark}#{gid} — {name}"[:60],
                    callback_data=f"adm:plans:custom:toggrp:{gid}",
                )
            ]
        )
    if rows:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"✅ تأیید ({len(selected)})",
                    callback_data="adm:plans:custom:grpdone",
                )
            ]
        )
    else:
        rows.append([InlineKeyboardButton(text=feedback.NO_GROUPS, callback_data="adm:plans:custom:pg")])
    rows.append(_back_row("adm:plans:custom:pg"))
    if callback.message:
        await callback.message.edit_text(
            f"گروه‌ها:\nانتخاب: {', '.join(str(x) for x in selected) or '—'}",
            reply_markup=_kb(rows),
        )

@router.callback_query(F.data.startswith("adm:plans:custom:toggrp:"))
@require_bot_owner_handler
async def custom_tog_grp(callback: CallbackQuery, state: FSMContext, db_user: BotUser):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    gid = int(callback.data.rsplit(":", 1)[-1])
    data = await state.get_data()
    selected = [int(x) for x in (data.get("custom_selected_groups") or [])]
    if gid in selected:
        selected = [x for x in selected if x != gid]
    else:
        selected.append(gid)
    await state.update_data(custom_selected_groups=selected)
    await callback.answer()
    await _show_custom_groups_plans(callback, state)

@router.callback_query(F.data == "adm:plans:custom:grpdone")
@require_bot_owner_handler
async def custom_grp_done(
    callback: CallbackQuery, session: AsyncSession, state: FSMContext, db_user: BotUser
):
    if not _is_admin(db_user):
        await callback.answer(feedback.NOT_ADMIN, show_alert=True)
        return
    selected = [int(x) for x in ((await state.get_data()).get("custom_selected_groups") or [])]
    if not selected:
        await callback.answer("دست‌کم یک گروه انتخاب کنید", show_alert=True)
        return
    await set_setting(session, "custom_plan_group_ids", ",".join(str(x) for x in selected))
    await set_setting(session, "custom_plan_template_id", "")
    await state.update_data(custom_selected_groups=[])
    await callback.answer(feedback.SAVED)
    text, markup = await _custom_pg_summary(session)
    if callback.message:
        await callback.message.edit_text(text, reply_markup=markup)
