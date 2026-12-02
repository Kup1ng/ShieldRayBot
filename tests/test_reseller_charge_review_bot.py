"""The Owner's bot queue «هزینه‌های منتظر تصمیم»: Owner-only, confirmed, and one money movement per charge."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bot.handlers import reseller_charge_review as view
from app.db import Base
from app.db.models import BotUser, Order, OrderStatus, Plan, ResellerOrderCharge, ResellerProfile
from app.services import bot_feedback_texts as feedback
from app.services.reseller_charges import KIND_NEW, ChargeSubject, refund_charge, reserve_charge, review_charge
from tests.pgtest import pg_engine

SHOP, OTHER_SHOP, CUSTOMER, PLAN = 5, 6, 9, 31
CALLBACK_DATA_MAX_BYTES = 64


def callbacks(markup) -> list[str]:
    return [b.callback_data for row in markup.inline_keyboard for b in row if b.callback_data]


class ChargeReviewBotTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        self.session = self.Session()
        self.session.add_all([
            BotUser(id=SHOP, telegram_id=1005, referral_code="a", role="reseller", wallet_balance=100_000, full_name="<Shop A>"),
            BotUser(id=OTHER_SHOP, telegram_id=1006, referral_code="b", role="reseller", wallet_balance=100_000),
            BotUser(id=CUSTOMER, telegram_id=1009, referral_code="c", role="user", reseller_id=SHOP),
        ])
        await self.session.flush()
        self.session.add_all([
            ResellerProfile(user_id=SHOP, discount_mode="fixed", discount_percent=20),
            ResellerProfile(user_id=OTHER_SHOP, discount_mode="fixed", discount_percent=0),
            Plan(id=PLAN, name="owner", price=10_000, duration_days=30, data_limit_gb=10),
        ])
        await self.session.commit()
        self.addAsyncCleanup(self.engine.dispose)
        self.addAsyncCleanup(self.session.close)

    async def charge_in_review(self, order_id: int, shop: int = SHOP) -> int:
        self.session.add(Order(
            id=order_id, user_id=CUSTOMER, plan_id=PLAN, reseller_id=shop, amount=12_000, status=OrderStatus.PAID.value,
        ))
        await self.session.commit()
        charge = await reserve_charge(
            self.session, order_id=order_id, reseller_id=shop, subject=ChargeSubject(KIND_NEW, 10_000, plan_id=PLAN)
        )
        await review_charge(self.session, order_id)
        return int(charge.id)

    async def press(self, data: str, *, owner: bool = True, shop_bot: bool = False):
        handler = {"l": view.show_list, "v": view.show_charge, "a": view.confirm_decision, "n": view.confirm_decision, "x": view.run_decision}[
            data.split(":")[1]
        ]
        callback = AsyncMock()
        callback.data = data
        callback.message = AsyncMock()
        with patch.object(view, "is_bot_owner", return_value=owner), patch.object(view, "safe_edit_text", AsyncMock()) as edit:
            await handler(callback, session=self.session, db_user=SimpleNamespace(id=1), is_reseller_bot=shop_bot)
        return callback, edit

    async def wallet(self, user_id: int) -> int:
        async with self.Session() as fresh:
            return int((await fresh.get(BotUser, user_id)).wallet_balance)

    async def status(self, charge_id: int) -> str:
        async with self.Session() as fresh:
            return (await fresh.get(ResellerOrderCharge, charge_id)).status

    async def test_everyone_but_the_owner_is_refused_every_step_and_nothing_moves(self) -> None:
        charge_id = await self.charge_in_review(1)
        before = await self.wallet(SHOP)
        for data in ("rch:l:0", f"rch:v:{charge_id}", f"rch:a:{charge_id}", f"rch:n:{charge_id}", f"rch:x:n:{charge_id}", f"rch:x:a:{charge_id}"):
            for owner, shop_bot in ((False, False), (False, True)):
                with self.subTest(data=data, shop_bot=shop_bot):
                    callback, edit = await self.press(data, owner=owner, shop_bot=shop_bot)
                    callback.answer.assert_awaited_once_with(feedback.NO_ACCESS, show_alert=True)
                    edit.assert_not_awaited()
        self.assertEqual(await self.status(charge_id), "review")
        self.assertEqual(await self.wallet(SHOP), before)

    async def test_the_owner_check_runs_with_the_bot_it_arrived_on(self) -> None:
        callback = AsyncMock(data="rch:l:0", message=AsyncMock())
        with patch.object(view, "is_bot_owner", return_value=False) as check, patch.object(view, "safe_edit_text", AsyncMock()):
            await view.show_list(callback, session=self.session, db_user=SimpleNamespace(id=1), is_reseller_bot=True)
        check.assert_called_once()
        self.assertTrue(check.call_args.kwargs["is_reseller_bot"])

    async def test_the_list_shows_every_shops_open_charges_with_escaped_names_and_short_callbacks(self) -> None:
        mine = await self.charge_in_review(1)
        theirs = await self.charge_in_review(2, shop=OTHER_SHOP)
        _, edit = await self.press("rch:l:0")
        markup = edit.await_args.kwargs["reply_markup"]
        found = callbacks(markup)
        self.assertIn(f"rch:v:{mine}", found)
        self.assertIn(f"rch:v:{theirs}", found)
        for data in found:
            self.assertLessEqual(len(data.encode()), CALLBACK_DATA_MAX_BYTES, data)
        card = await self.press(f"rch:v:{mine}")
        self.assertIn("&lt;Shop A&gt;", card[1].await_args.args[1])
        self.assertNotIn("<Shop A>", card[1].await_args.args[1])

    async def test_an_empty_queue_says_so(self) -> None:
        _, edit = await self.press("rch:l:0")
        self.assertIn("هزینه‌ای منتظر تصمیم نیست", edit.await_args.args[1])

    async def test_each_decision_asks_first_and_states_the_money_effect_without_changing_anything(self) -> None:
        charge_id = await self.charge_in_review(1)
        _, edit = await self.press(f"rch:a:{charge_id}")
        self.assertIn("قطعی", edit.await_args.args[1])
        self.assertIn(f"rch:x:a:{charge_id}", callbacks(edit.await_args.kwargs["reply_markup"]))
        _, edit = await self.press(f"rch:n:{charge_id}")
        self.assertIn("برمی‌گردد", edit.await_args.args[1])
        self.assertIn(f"rch:x:n:{charge_id}", callbacks(edit.await_args.kwargs["reply_markup"]))
        self.assertEqual(await self.status(charge_id), "review")
        self.assertEqual(await self.wallet(SHOP), 92_000)

    async def test_applied_settles_the_charge_and_the_shop_keeps_paying_it(self) -> None:
        charge_id = await self.charge_in_review(1)
        callback, _ = await self.press(f"rch:x:a:{charge_id}")
        self.assertEqual(await self.status(charge_id), "settled")
        self.assertEqual(await self.wallet(SHOP), 92_000)
        self.assertNotEqual(callback.answer.await_args.args[0], view.NO_LONGER_OPEN)

    async def test_not_applied_refunds_the_shop_exactly_once_even_when_tapped_twice(self) -> None:
        charge_id = await self.charge_in_review(1)
        first, _ = await self.press(f"rch:x:n:{charge_id}")
        second, _ = await self.press(f"rch:x:n:{charge_id}")
        self.assertEqual(await self.status(charge_id), "refunded")
        self.assertEqual(await self.wallet(SHOP), 100_000)
        self.assertNotEqual(first.answer.await_args.args[0], view.NO_LONGER_OPEN)
        self.assertEqual(second.answer.await_args.args[0], view.NO_LONGER_OPEN)

    async def test_a_decided_or_forged_charge_cannot_be_opened_or_decided(self) -> None:
        charge_id = await self.charge_in_review(1)
        async with self.Session() as fresh:
            await refund_charge(fresh, 1, reason="x", allowed=("review",))
        for data in (f"rch:v:{charge_id}", f"rch:a:{charge_id}", "rch:v:999999"):
            callback, edit = await self.press(data)
            callback.answer.assert_awaited_once_with(view.NO_LONGER_OPEN, show_alert=True)
            edit.assert_not_awaited()
        callback, _ = await self.press("rch:x:a:999999")
        self.assertEqual(callback.answer.await_args.args[0], view.NO_LONGER_OPEN)
        self.assertEqual(await self.wallet(SHOP), 100_000)

    async def test_the_queue_lists_only_charges_that_wait_for_a_decision(self) -> None:
        await self.charge_in_review(1)
        self.session.add(Order(id=2, user_id=CUSTOMER, plan_id=PLAN, reseller_id=SHOP, amount=12_000, status=OrderStatus.PAID.value))
        await self.session.commit()
        fresh_reservation = await reserve_charge(
            self.session, order_id=2, reseller_id=SHOP, subject=ChargeSubject(KIND_NEW, 10_000, plan_id=PLAN)
        )
        _, edit = await self.press("rch:l:0")
        found = callbacks(edit.await_args.kwargs["reply_markup"])
        self.assertNotIn(f"rch:v:{fresh_reservation.id}", found)
        async with self.Session() as fresh:
            open_ids = [c.id for c in await fresh.scalars(select(ResellerOrderCharge).where(ResellerOrderCharge.status == "review"))]
        self.assertEqual([int(cid) for cid in open_ids], [int(data.split(":")[2]) for data in found if data.startswith("rch:v:")])


if __name__ == "__main__":
    unittest.main()
