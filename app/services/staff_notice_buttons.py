"""Buttons under staff reports and alerts that open the screen to follow up from.

Each button opens its screen in a panel under the notice (``notice_links``), so the report or alert
stays readable. The screens re-check the person's access, as on any tap.
"""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.services.notice_links import notice_markup

PLATFORM_DASHBOARD = ("📊 داشبورد", "adm:dash")
SHOP_PANEL = ("🤝 پنل نماینده", "nv:res:home")
PASARGUARD_HUB = ("🖥 پاسارگارد", "nv:adm:pg")
RESELLER_CARD_LABEL = "🤝 نماینده"


def _one(label_and_data: tuple[str, str]) -> InlineKeyboardMarkup:
    text, data = label_and_data
    markup = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=text, callback_data=data)]])
    return notice_markup(markup) or markup


def platform_report_markup() -> InlineKeyboardMarkup:
    return _one(PLATFORM_DASHBOARD)


def shop_panel_markup() -> InlineKeyboardMarkup:
    return _one(SHOP_PANEL)


def pasarguard_markup() -> InlineKeyboardMarkup:
    return _one(PASARGUARD_HUB)


def reseller_card_markup(user_id: int) -> InlineKeyboardMarkup:
    return _one((RESELLER_CARD_LABEL, f"adm:resellers:view:{int(user_id)}"))
