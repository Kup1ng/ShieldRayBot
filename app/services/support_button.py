"""The «تماس با پشتیبانی» inline button for customer messages that tell the customer to ask for help."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.services.miniapp_support_link import normalize_support_url
from app.services.notice_links import notice_open_data

SUPPORT_HOME_CALLBACK = "nv:s:home"
SUPPORT_BUTTON_LABEL = "✉️ تماس با پشتیبانی"
SUPPORT_CHAT_LABEL = "💬 گفتگو با پشتیبانی"
# These buttons sit under notices, so support opens in a panel under the notice instead of replacing it.
SUPPORT_NOTICE_CALLBACK = notice_open_data(SUPPORT_HOME_CALLBACK)


def support_row() -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton(text=SUPPORT_BUTTON_LABEL, callback_data=SUPPORT_NOTICE_CALLBACK)]


def direct_support_button(url: str) -> InlineKeyboardButton:
    """The URL button of a shop in link mode; the link is normalized again, so only a clean one is sent."""
    link = normalize_support_url(url)
    if not link:
        raise ValueError("the support link is empty")
    return InlineKeyboardButton(text=SUPPORT_CHAT_LABEL, url=link)


def support_markup() -> InlineKeyboardMarkup:
    """A keyboard with only the support button (opens the support home of the bot the customer is in)."""
    return InlineKeyboardMarkup(inline_keyboard=[support_row()])


def with_support_row(markup: InlineKeyboardMarkup | None) -> InlineKeyboardMarkup:
    """``markup`` plus a support row at the bottom, unless it already has the support button."""
    rows = [list(row) for row in markup.inline_keyboard] if markup else []
    if any(b.callback_data in (SUPPORT_HOME_CALLBACK, SUPPORT_NOTICE_CALLBACK) for row in rows for b in row):
        return InlineKeyboardMarkup(inline_keyboard=rows)
    rows.append(support_row())
    return InlineKeyboardMarkup(inline_keyboard=rows)
