"""A shop that requires a service name gets it with a card/gateway order too, scoped to the buyer and the shop."""

from __future__ import annotations

import json

from sqlalchemy import update

from app.db.models import Order, ResellerProfile
from app.services import custom_service_name as naming
from tests.test_miniapp_order_payments import SHOP_PLAN, OrderPaymentFixture, new_key
from tests.test_miniapp_shop_readonly import PERMS, SHOP


class OrderPayServiceNameTests(OrderPaymentFixture):
    async def require_name(self, enabled: bool = True) -> None:
        permissions = json.dumps([*json.loads(PERMS), *(["custom_service_name"] if enabled else [])])
        async with self.Session() as session:
            await session.execute(
                update(ResellerProfile)
                .where(ResellerProfile.user_id == SHOP)
                .values(web_permissions=permissions, bot_permissions=permissions)
            )
            await session.commit()

    async def test_a_missing_or_invalid_name_is_refused_before_any_order_exists(self) -> None:
        await self.require_name()
        for extra in ({}, {"service_name": ""}, {"service_name": "علی"}, {"service_name": "ab"}, {"service_name": 12}):
            with self.subTest(extra=extra):
                self.assertEqual((await self.pay(**extra)).status_code, 400)
        self.assertEqual(await self.count(Order), 0)

    async def test_a_refused_name_carries_its_message_and_the_field_code(self) -> None:
        await self.require_name()
        cases = {
            "": naming.NAME_REQUIRED,
            "has space": naming.NAME_HAS_SPACE,
            "ali_1": naming.NAME_BAD_CHARACTERS,
            "ab": naming.NAME_TOO_SHORT,
            "a" * 17: naming.NAME_TOO_LONG,
        }
        for name, message in cases.items():
            with self.subTest(name=name):
                response = await self.pay(service_name=name)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["detail"], message)
                self.assertEqual(response.headers.get("X-Mini-Error"), "service_name")

    async def test_a_name_taken_by_another_customer_of_the_shop_is_refused_with_the_field_code(self) -> None:
        await self.require_name()
        async with self.Session() as session:
            session.add(Order(user_id=11, plan_id=SHOP_PLAN, reseller_id=SHOP, amount=4_000, requested_username="ali"))
            await session.commit()

        response = await self.pay(service_name="ALI")

        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["detail"], naming.NAME_TAKEN)
        self.assertEqual(response.headers.get("X-Mini-Error"), "service_name")
        mine = [o for o in await self.rows(Order) if o.user_id != 11]
        self.assertTrue(all(o.requested_username is None for o in mine))

    async def test_the_name_is_stored_on_the_order_before_its_payment_opens(self) -> None:
        await self.require_name()
        response = await self.pay(service_name=" @CardSvc ")
        self.assertEqual(response.status_code, 200, response.text)
        [order] = await self.rows(Order)
        self.assertEqual((order.requested_username, order.status), ("cardsvc", "awaiting_receipt"))

    async def test_a_repeated_request_keeps_the_first_name_and_the_same_order(self) -> None:
        await self.require_name()
        key = new_key()
        first = await self.pay(request_key=key, service_name="firstname")
        again = await self.pay(request_key=key, service_name="secondname")
        self.assertEqual(again.json(), first.json())
        [order] = await self.rows(Order)
        self.assertEqual(order.requested_username, "firstname")

    async def test_a_buyer_may_name_the_service_where_the_shop_does_not_require_one(self) -> None:
        await self.require_name(False)
        self.assertEqual((await self.pay(service_name="ownname")).status_code, 200)
        [order] = await self.rows(Order)
        self.assertEqual(order.requested_username, "ownname")

    async def test_without_a_name_the_order_keeps_the_shop_pattern_where_none_is_required(self) -> None:
        await self.require_name(False)
        self.assertEqual((await self.pay()).status_code, 200)
        [order] = await self.rows(Order)
        self.assertIsNone(order.requested_username)

    async def test_another_customers_checkout_order_is_neither_paid_nor_named(self) -> None:
        await self.require_name()
        async with self.Session() as session:
            theirs = Order(user_id=11, plan_id=SHOP_PLAN, reseller_id=SHOP, amount=4_000, discount_amount=1_000,
                           discount_code="OFF", status="pending")
            session.add(theirs)
            await session.commit()
            order_id = int(theirs.id)
        response = await self.pay(order_id=order_id, price=4_000, service_name="stolenname")
        self.assertEqual(response.status_code, 404)
        [stored] = await self.rows(Order)
        self.assertIsNone(stored.requested_username)
        self.assertEqual(stored.status, "pending")
