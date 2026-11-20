"""Delivery guide audience follows purchase context, not BotUser.role."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, MagicMock, patch



class DeliveryGuideAudienceTests(unittest.IsolatedAsyncioTestCase):
    async def test_subscription_delivery_sends_user_guides_for_reseller_buyer(self):
        from app.services.delivery import _send_delivery_guides

        bot = AsyncMock()
        session = AsyncMock()
        order = MagicMock(user_id=7, note=None)
        ui = {"btn_guides": "📘 آموزش اتصال"}
        captured: dict = {}

        def fake_kb(ui_arg, *, audience="user"):
            captured["audience"] = audience
            return MagicMock()

        with (
            patch(
                "app.bot.handlers.guides.delivery_guides_keyboard",
                side_effect=fake_kb,
            ),
            patch(
                "app.services.connection_guides.get_connection_guides",
                new=AsyncMock(
                    return_value=[
                        {"id": "u", "audience": "user", "enabled": True},
                        {"id": "r", "audience": "reseller", "enabled": True},
                    ]
                ),
            ),
        ):
            await _send_delivery_guides(
                bot, 1, session, order=order, ui=ui, shop_rid=None
            )

        self.assertEqual(captured.get("audience"), "user")
        bot.send_message.assert_awaited()

    async def test_service_card_guide_uses_user_for_reseller(self):
        from app.bot.handlers.services import svc_guide

        callback = AsyncMock()
        callback.data = "guide:svc:5"
        callback.message = AsyncMock()
        callback.answer = AsyncMock()
        session = AsyncMock()
        svc = MagicMock()
        svc.id = 5
        svc.bot_user_id = 1
        session.get = AsyncMock(return_value=svc)
        db_user = MagicMock()
        db_user.id = 1
        db_user.role = "reseller"

        with (
            patch(
                "app.bot.handlers.services.customer_may_use_service",
                new=AsyncMock(return_value=True),
            ),
            patch(
                "app.services.connection_guides.get_connection_guides",
                new=AsyncMock(
                    return_value=[
                        {"id": "g1", "audience": "user", "enabled": True},
                        {"id": "panel", "audience": "reseller", "enabled": True},
                    ]
                ),
            ),
            patch(
                "app.bot.handlers.guides.show_guides_list",
                new=AsyncMock(),
            ) as show,
        ):
            await svc_guide(callback, session, db_user)

        self.assertEqual(show.await_args.kwargs.get("audience"), "user")


if __name__ == "__main__":
    unittest.main()
