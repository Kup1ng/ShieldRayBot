"""Reseller application entry: one inline message, never the main menu chrome."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from app.bot.handlers import reseller_apply
from app.bot.handlers.reply_nav import open_reseller_apply
from app.db.models import Role


def _db_user() -> MagicMock:
    user = MagicMock()
    user.role = Role.USER.value
    return user


class ResellerApplyEntryTests(unittest.IsolatedAsyncioTestCase):
    async def _open(self, *, ui: dict, deny: str | None = None):
        message = AsyncMock()
        message.answer = AsyncMock(return_value=AsyncMock())
        state = AsyncMock()
        present = AsyncMock()
        with (
            patch(
                "app.bot.menu_nav.build_main_reply_keyboard",
                new=AsyncMock(return_value=("MAIN", None, None)),
            ),
            patch("app.bot.handlers.reply_nav.get_all_settings", new=AsyncMock(return_value=ui)),
            patch(
                "app.bot.handlers.reseller_apply.apply_deny_reason",
                new=AsyncMock(return_value=deny),
            ),
            patch("app.bot.nav_inline.present_inline_only", new=present),
            patch("app.bot.handlers.reply_nav.nav.set_nav_level", new=AsyncMock()) as set_nav,
        ):
            await open_reseller_apply(message, AsyncMock(), _db_user(), state)
        return message, present, set_nav

    async def test_open_shows_one_inline_panel_without_main_menu(self):
        message, present, set_nav = await self._open(
            ui={"nav_mode": "classic", "menu_order": "shop,reseller_apply"}
        )

        set_nav.assert_awaited()
        present.assert_awaited_once()
        kwargs = present.await_args.kwargs
        self.assertIn("درخواست نمایندگی", kwargs["text"])
        buttons = [b.callback_data for row in kwargs["inline"].inline_keyboard for b in row]
        self.assertIn(reseller_apply.APPLY_NOTE, buttons)
        self.assertIn(reseller_apply.APPLY_SEND, buttons)
        message.answer.assert_not_awaited()

    async def test_open_refuses_when_apply_is_not_in_the_menu(self):
        message, present, set_nav = await self._open(ui={"menu_order": "shop"})

        present.assert_not_awaited()
        set_nav.assert_not_awaited()
        message.answer.assert_awaited_once()
        self.assertEqual(message.answer.await_args.kwargs["reply_markup"], "MAIN")

    async def test_open_refuses_a_user_who_cannot_apply(self):
        message, present, _ = await self._open(
            ui={"menu_order": "shop,reseller_apply"}, deny="شما هم‌اکنون نماینده هستید"
        )

        present.assert_not_awaited()
        self.assertIn("نماینده", message.answer.await_args.args[0])


if __name__ == "__main__":
    unittest.main()
