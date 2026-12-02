"""The bot side of the support-button choice: a direct chat link, or the ticket desk.

A shop (or the platform) in link mode sends its customers to one chat link instead of the
ticket screens. The choice is read from the settings of the bot the customer is in, so a shop's
bot never follows another shop's choice.
"""

from __future__ import annotations

from collections.abc import Mapping

from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup, Message

from app.bot import keyboards as kb
from app.bot import menu_nav as nav
from app.bot.nav_inline import present_inline_only
from app.services.formatting import format_message
from app.services.miniapp_support_link import TICKETS_OFF, direct_support_url
from app.services.support_button import direct_support_button

DESK_TITLE = "🎧 پشتیبانی"
DIRECT_TEXT = "برای گفتگو با پشتیبانی، دکمهٔ زیر را بزنید."
HOME_CALLBACK = "menu:home"


def direct_support_keyboard(ui: Mapping[str, str], url: str) -> InlineKeyboardMarkup:
    """The chat link button with the usual back button under it."""
    return InlineKeyboardMarkup(inline_keyboard=[[direct_support_button(url)], [kb.back_button(dict(ui), HOME_CALLBACK)]])


async def open_direct_support(
    message: Message, ui: Mapping[str, str], state: FSMContext | None = None, *, push: bool = True
) -> bool:
    """Show the chat link panel when this bot's support button is in link mode; False means ticket mode."""
    url = direct_support_url(ui)
    if not url:
        return False
    await nav.set_nav_level(state, nav.NAV_SUPPORT, push=push)
    await present_inline_only(message, text=format_message(DESK_TITLE, DIRECT_TEXT), inline=direct_support_keyboard(ui, url))
    return True


async def refuse_ticket_start(message: Message, ui: Mapping[str, str]) -> bool:
    """Answer with the safe refusal and the chat link when tickets are off; False means a ticket may start."""
    url = direct_support_url(ui)
    if not url:
        return False
    await present_inline_only(message, text=format_message(DESK_TITLE, TICKETS_OFF), inline=direct_support_keyboard(ui, url))
    return True
