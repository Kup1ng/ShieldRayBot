"""Reseller hub taps edit the tapped panel; denials keep a way back."""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.bot.handlers import reply_nav
from app.bot.nav_inline import reseller_access_card_keyboard


def _callbacks(markup) -> list[str]:
    return [b.callback_data for row in markup.inline_keyboard for b in row if b.callback_data]


def _panel_message() -> MagicMock:
    return MagicMock(
        from_user=SimpleNamespace(is_bot=True),
        bot=MagicMock(),
        answer=AsyncMock(),
        edit_text=AsyncMock(),
    )


def _user_message() -> MagicMock:
    bubble = _panel_message()
    return MagicMock(
        from_user=SimpleNamespace(is_bot=False),
        bot=MagicMock(),
        answer=AsyncMock(return_value=bubble),
    )


async def _tap_shop_settings(message: MagicMock) -> AsyncMock:
    handler = AsyncMock()
    user = SimpleNamespace(id=5, role="reseller", telegram_id=1)
    with (
        patch("app.services.reseller_access.load_reseller_actor",
              new=AsyncMock(return_value=(5, MagicMock()))),
        patch("app.bot.handlers.reseller_settings.settings_section", new=handler),
    ):
        await reply_nav._soft_reseller(
            message, MagicMock(), user, "res_st_shop", None,
            is_reseller_bot=True, reseller_owner_id=5,
        )
    return handler


class HubTapTests(unittest.IsolatedAsyncioTestCase):
    async def test_inline_tap_reuses_the_hub_message(self) -> None:
        message = _panel_message()
        handler = await _tap_shop_settings(message)
        message.answer.assert_not_awaited()
        handler.assert_awaited_once()
        self.assertIs(handler.await_args.args[0].message, message)

    async def test_reply_keyboard_tap_still_sends_one_bubble(self) -> None:
        message = _user_message()
        handler = await _tap_shop_settings(message)
        message.answer.assert_awaited_once()
        self.assertIs(handler.await_args.args[0].message, message.answer.return_value)

    async def test_denial_keeps_a_back_button_on_the_panel(self) -> None:
        message = _panel_message()
        cb = reply_nav._SoftCallback(message, "res:st:sec:shop", back_callback="nv:res:home")
        await cb.answer("فقط نمایندگان", show_alert=True)
        markup = message.edit_text.await_args.kwargs["reply_markup"]
        self.assertEqual(_callbacks(markup), ["nv:res:home"])


class MainBotHubTests(unittest.IsolatedAsyncioTestCase):
    async def test_main_bot_hub_tap_opens_only_the_access_card(self) -> None:
        message = _panel_message()
        user = SimpleNamespace(id=5, role="reseller", telegram_id=1)
        opener = AsyncMock()
        with patch.object(reply_nav, "open_reseller_creds", new=opener):
            await reply_nav._soft_reseller(
                message, MagicMock(), user, "res_st_shop", None,
                is_reseller_bot=False, reseller_owner_id=None,
            )
        opener.assert_awaited_once()


class AccessCardTests(unittest.IsolatedAsyncioTestCase):
    def test_card_keyboard_has_back_to_hub(self) -> None:
        profile = SimpleNamespace(bot_username="shop_bot", plan=None)
        cbs = _callbacks(reseller_access_card_keyboard(profile, {}))
        self.assertEqual(cbs, ["nv:res:home"])

    def test_card_keyboard_without_bot_still_has_back(self) -> None:
        profile = SimpleNamespace(bot_username=None, plan=None)
        self.assertEqual(
            _callbacks(reseller_access_card_keyboard(profile, {})), ["nv:res:home"]
        )

    async def test_open_creds_edits_panel_with_back(self) -> None:
        user = SimpleNamespace(id=5, role="reseller")
        profile = SimpleNamespace(is_active=True, bot_username="b", plan=None)
        present = AsyncMock()
        with (
            patch("app.bot.menu_nav.build_main_reply_keyboard",
                  new=AsyncMock(return_value=(MagicMock(), {}, "user"))),
            patch("app.services.resellers.get_reseller_profile", new=AsyncMock(return_value=profile)),
            patch("app.services.resellers.format_reseller_access_card", new=AsyncMock(return_value="card")),
            patch.object(reply_nav, "get_all_settings", new=AsyncMock(return_value={})),
            patch("app.bot.nav_inline.present_nav_panel", new=present),
        ):
            await reply_nav.open_reseller_creds(MagicMock(), MagicMock(), user)
        present.assert_awaited_once()
        self.assertIn("nv:res:home", _callbacks(present.await_args.kwargs["inline"]))


if __name__ == "__main__":
    unittest.main()
