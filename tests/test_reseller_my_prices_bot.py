"""«قیمت‌های من» on the shop bot: needs the permission, shows only this shop's numbers, never edits."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bot.handlers import reseller_my_prices as view
from app.db import Base
from app.db.models import BotUser, Plan, ResellerDiscountLevel, ResellerPlanTerm, ResellerProfile
from app.services import bot_feedback_texts as feedback
from tests.pgtest import pg_engine

SHOP, OTHER_SHOP = 5, 6
OWNER_STAFF = {"role": "admin", "web_owner": True, "username": "owner"}
WEB_URL = "https://panel.example/my-prices"


def callbacks(markup) -> list[str]:
    return [b.callback_data for row in markup.inline_keyboard for b in row if b.callback_data]


class MyPricesBotTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        self.session = self.Session()
        self.session.add_all([
            BotUser(id=SHOP, telegram_id=1005, referral_code="a", role="reseller", wallet_balance=70_000),
            BotUser(id=OTHER_SHOP, telegram_id=1006, referral_code="b", role="reseller", wallet_balance=5),
        ])
        await self.session.flush()
        self.session.add_all([
            ResellerProfile(user_id=SHOP, discount_mode="fixed", discount_percent=20, web_permissions="dashboard,my_prices", is_active=True),
            ResellerProfile(user_id=OTHER_SHOP, discount_mode="fixed", discount_percent=50, web_permissions="dashboard,my_prices", is_active=True),
            Plan(id=31, name="ماهانه <b>", price=100_000, duration_days=30, data_limit_gb=50, sort_order=1),
            Plan(id=32, name="سه‌ماهه", price=250_000, duration_days=90, data_limit_gb=None, sort_order=2),
        ])
        await self.session.flush()
        self.session.add(ResellerPlanTerm(reseller_id=SHOP, plan_id=31, sale_price=130_000))
        self.session.add(ResellerPlanTerm(reseller_id=OTHER_SHOP, plan_id=31, sale_price=999_999))
        await self.session.commit()
        self.addAsyncCleanup(self.engine.dispose)
        self.addAsyncCleanup(self.session.close)

    async def shop_profile(self) -> ResellerProfile:
        return await self.session.scalar(select(ResellerProfile).where(ResellerProfile.user_id == SHOP))

    async def press(self, data: str, *, user_id: int = SHOP, shop_bot: bool = True, owner_id: int | None = SHOP, url: str | None = WEB_URL):
        callback = AsyncMock()
        callback.data = data
        callback.message = AsyncMock()
        db_user = await self.session.get(BotUser, user_id)
        with patch.object(view, "safe_edit_text", AsyncMock()) as edit, patch.object(view, "panel_page_url", return_value=url):
            await view.show_my_prices(callback, self.session, db_user, is_reseller_bot=shop_bot, reseller_owner_id=owner_id)
        return callback, edit

    async def test_the_shop_sees_its_wallet_standing_and_each_plan_with_owner_price_cost_and_sale_price(self) -> None:
        callback, edit = await self.press("mpr:v:0")
        text = edit.await_args.args[1]
        self.assertIn("70٬000", text)
        self.assertIn("20٪", text)
        self.assertIn("ماهانه &lt;b&gt;", text)
        self.assertNotIn("<b>ماهانه <b>", text)
        self.assertIn("100٬000", text)
        self.assertIn("80٬000", text)
        self.assertIn("130٬000", text)
        self.assertIn("نامحدود", text)
        callback.answer.assert_awaited_once_with()

    async def test_another_shops_sale_price_and_discount_never_appear(self) -> None:
        _, edit = await self.press("mpr:v:0")
        text = edit.await_args.args[1]
        self.assertNotIn("999٬999", text)
        self.assertNotIn("50٪", text)

    async def test_it_offers_the_web_panel_and_a_way_back_but_no_price_editing(self) -> None:
        _, edit = await self.press("mpr:v:0")
        markup = edit.await_args.kwargs["reply_markup"]
        urls = [b.url for row in markup.inline_keyboard for b in row if b.url]
        self.assertEqual(urls, [WEB_URL])
        self.assertEqual(callbacks(markup), ["nv:res:grp:shop"])

    async def test_without_the_permission_nothing_is_shown(self) -> None:
        profile = await self.shop_profile()
        profile.web_permissions = "dashboard,orders"
        await self.session.commit()
        callback, edit = await self.press("mpr:v:0")
        callback.answer.assert_awaited_once_with(feedback.NO_ACCESS, show_alert=True)
        edit.assert_not_awaited()

    async def test_the_platform_owner_has_no_shop_and_is_refused(self) -> None:
        callback = AsyncMock(data="mpr:v:0", message=AsyncMock())
        with patch.object(view, "resolve_feature_staff", AsyncMock(return_value=OWNER_STAFF)), patch.object(view, "safe_edit_text", AsyncMock()) as edit:
            await view.show_my_prices(callback, self.session, SimpleNamespace(id=1), is_reseller_bot=False)
        callback.answer.assert_awaited_once_with(feedback.NO_ACCESS, show_alert=True)
        edit.assert_not_awaited()

    async def test_a_customer_or_a_stranger_on_the_shop_bot_is_refused(self) -> None:
        self.session.add(BotUser(id=20, telegram_id=2020, referral_code="x", role="user", reseller_id=SHOP))
        await self.session.commit()
        callback, edit = await self.press("mpr:v:0", user_id=20)
        callback.answer.assert_awaited_once_with(feedback.NO_ACCESS, show_alert=True)
        edit.assert_not_awaited()

    async def test_the_shop_comes_from_the_bot_it_arrived_on_not_from_the_callback(self) -> None:
        # Another shop's staff on the same data cannot ask for this shop's prices: the callback carries only a page.
        callback, edit = await self.press("mpr:v:0", user_id=OTHER_SHOP, owner_id=OTHER_SHOP)
        text = edit.await_args.args[1]
        self.assertIn("999٬999", text)
        self.assertNotIn("130٬000", text)

    async def test_a_long_list_is_paged_and_a_page_beyond_the_end_shows_the_last(self) -> None:
        self.session.add_all([Plan(id=100 + n, name=f"extra {n}", price=1_000 * (n + 1), duration_days=30, sort_order=10 + n) for n in range(8)])
        await self.session.commit()
        _, first = await self.press("mpr:v:0")
        self.assertIn("mpr:v:1", callbacks(first.await_args.kwargs["reply_markup"]))
        _, beyond = await self.press("mpr:v:99")
        last_text = beyond.await_args.args[1]
        self.assertIn("extra 7", last_text)
        self.assertNotIn("ماهانه", last_text)
        for data in callbacks(first.await_args.kwargs["reply_markup"]):
            self.assertLessEqual(len(data.encode()), 64)

    async def test_level_mode_shows_the_next_level_and_what_is_left(self) -> None:
        profile = await self.shop_profile()
        profile.discount_mode = "level"
        self.session.add(ResellerDiscountLevel(title="نقره‌ای", min_monthly_amount=1_000_000, discount_percent=10))
        await self.session.commit()
        _, edit = await self.press("mpr:v:0")
        text = edit.await_args.args[1]
        self.assertIn("تا سطح بعدی", text)
        self.assertIn("1٬000٬000", text)

    async def test_an_empty_scope_says_the_owner_has_selected_no_plan(self) -> None:
        profile = await self.shop_profile()
        profile.plan_scope = "selected"
        await self.session.commit()
        _, edit = await self.press("mpr:v:0")
        self.assertIn(view.EMPTY_PLANS, edit.await_args.args[1])


if __name__ == "__main__":
    unittest.main()
