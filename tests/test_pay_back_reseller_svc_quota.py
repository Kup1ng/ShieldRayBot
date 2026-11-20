"""The pay-step Back button returns to the list or the service card the order came from."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch


class PayMethodsBackKeyboardTests(unittest.TestCase):
    def test_pay_methods_includes_back_above_cancel(self):
        from app.bot.keyboards import pay_methods

        markup = pay_methods(
            38,
            {
                "pay_wallet_enabled": "1",
                "btn_pay_wallet": "پرداخت از کیف پول",
                "btn_back": "⬅️ بازگشت",
                "btn_cancel": "❌ انصراف",
            },
        )
        data = [b.callback_data for row in markup.inline_keyboard for b in row]
        self.assertIn("pay:back:38", data)
        self.assertIn("menu:home", data)
        self.assertLess(data.index("pay:back:38"), data.index("menu:home"))


class NavigateOrderPayBackTests(unittest.IsolatedAsyncioTestCase):
    async def test_fixed_plan_returns_to_the_plan_list(self):
        from app.bot.handlers.shop import navigate_order_pay_back
        from app.db.models import OrderStatus

        message = AsyncMock()
        session = AsyncMock()
        db_user = MagicMock()
        db_user.id = 7
        state = AsyncMock()
        order = SimpleNamespace(
            id=38,
            user_id=7,
            plan_id=12,
            service_id=None,
            note=None,
            status=OrderStatus.PENDING.value,
        )

        with (
            patch(
                "app.bot.menu_nav.clear_checkout_nav",
                new_callable=AsyncMock,
            ),
            patch(
                "app.bot.handlers.shop.shop_kind_fixed",
                new_callable=AsyncMock,
            ) as plan_list,
        ):
            await navigate_order_pay_back(
                message, session, db_user, order, state
            )

        # The plan details live on the payment screen; back goes to the list, not a new order.
        plan_list.assert_awaited()
        cb = plan_list.await_args.args[0]
        self.assertEqual(cb.data, "shop:kind:fixed")

    async def test_renew_reopens_service_card(self):
        from app.bot.handlers.shop import navigate_order_pay_back
        from app.db.models import OrderStatus

        message = AsyncMock()
        session = AsyncMock()
        db_user = MagicMock()
        db_user.id = 7
        state = AsyncMock()
        order = SimpleNamespace(
            id=9,
            user_id=7,
            plan_id=1,
            service_id=55,
            note="renew:55",
            status=OrderStatus.PENDING.value,
        )

        with (
            patch(
                "app.bot.menu_nav.clear_checkout_nav",
                new_callable=AsyncMock,
            ),
            patch(
                "app.bot.handlers.services.svc_view",
                new_callable=AsyncMock,
            ) as svc_view,
        ):
            await navigate_order_pay_back(
                message, session, db_user, order, state
            )

        svc_view.assert_awaited()
        self.assertEqual(svc_view.await_args.args[0].data, "svc:view:55")


if __name__ == "__main__":
    unittest.main()
