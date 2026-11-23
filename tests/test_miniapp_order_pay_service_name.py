"""A shop that requires a service name gets it with a card/gateway order too, scoped to the buyer and the shop."""

from __future__ import annotations

import json

from sqlalchemy import update

from app.db.models import Order, Payment, ResellerProfile
from app.services import custom_service_name as naming
from tests.test_miniapp_order_payments import SECOND_CUSTOMER, SHOP_PLAN, OrderPaymentFixture, new_key
from tests.test_miniapp_shop_readonly import OTHER_KEY, PERMS, SHOP
from tests.test_miniapp_shop_scope import OTHER_SHOP_TOKEN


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

    async def mine(self) -> Order:
        """The one order of the paying customer (user 10)."""
        [order] = [o for o in await self.rows(Order) if o.user_id == 10 and o.reseller_id == SHOP]
        return order

    async def test_a_missing_or_invalid_name_is_refused_before_any_order_exists(self) -> None:
        await self.require_name()
        for extra in ({"name": False}, {"service_name": ""}, {"service_name": "علی"}, {"service_name": "ab"}, {"service_name": 12}):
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

    async def test_the_same_request_key_with_a_new_name_renames_the_order_and_returns_the_same_payment(self) -> None:
        await self.require_name()
        key = new_key()
        first = await self.pay(request_key=key, service_name="firstname")
        again = await self.pay(request_key=key, service_name="SecondName")
        self.assertEqual(again.status_code, 200, again.text)
        self.assertEqual(again.json(), first.json())
        [order] = await self.rows(Order)
        [payment] = await self.rows(Payment)
        self.assertEqual((order.requested_username, order.status), ("secondname", "awaiting_receipt"))
        self.assertEqual((payment.order_id, payment.status), (order.id, "pending"))

    async def test_a_repeat_with_the_same_name_changes_nothing(self) -> None:
        await self.require_name()
        key = new_key()
        first = await self.pay(request_key=key, service_name="samename")
        again = await self.pay(request_key=key, service_name="samename")
        self.assertEqual(again.json(), first.json())
        [order] = await self.rows(Order)
        self.assertEqual(order.requested_username, "samename")
        self.assertEqual(await self.count(Payment), 1)

    async def test_a_rename_to_a_taken_name_is_refused_with_the_field_code_and_keeps_the_order(self) -> None:
        await self.require_name()
        key = new_key()
        first = await self.pay(request_key=key, service_name="firstname")
        async with self.Session() as session:
            session.add(Order(user_id=11, plan_id=SHOP_PLAN, reseller_id=SHOP, amount=4_000, requested_username="ali"))
            await session.commit()

        refused = await self.pay(request_key=key, service_name="ali")

        self.assertEqual(refused.status_code, 400, refused.text)
        self.assertEqual(refused.json()["detail"], naming.NAME_TAKEN)
        self.assertEqual(refused.headers.get("X-Mini-Error"), "service_name")
        mine = await self.mine()
        self.assertEqual((mine.id, mine.requested_username), (first.json()["order_id"], "firstname"))
        self.assertEqual(await self.count(Payment), 1)

    async def test_a_paid_order_is_not_renamed_by_a_repeat(self) -> None:
        await self.require_name()
        key = new_key()
        first = await self.pay(request_key=key, service_name="firstname")
        async with self.Session() as session:
            await session.execute(update(Order).where(Order.id == first.json()["order_id"]).values(status="paid"))
            await session.commit()

        await self.pay(request_key=key, service_name="latename")

        self.assertEqual((await self.mine()).requested_username, "firstname")

    async def test_another_customer_or_shop_cannot_rename_the_order(self) -> None:
        await self.require_name()
        key = new_key()
        first = await self.pay(request_key=key, service_name="firstname")

        theirs = await self.pay(request_key=key, service_name="stolenname", telegram_id=SECOND_CUSTOMER)
        other_shop = await self.pay(
            request_key=key, service_name="stolenname", key=OTHER_KEY, token=OTHER_SHOP_TOKEN
        )

        self.assertNotEqual(theirs.status_code, 200)
        self.assertNotEqual(other_shop.status_code, 200)
        mine = await self.mine()
        self.assertEqual((mine.id, mine.requested_username), (first.json()["order_id"], "firstname"))
        self.assertTrue(all(o.requested_username != "stolenname" for o in await self.rows(Order)))
        self.assertEqual(await self.count(Payment), 1)

    async def test_a_name_sent_empty_is_refused_and_the_stored_one_kept_even_without_the_bot_name_step(self) -> None:
        await self.require_name(False)
        key = new_key()
        await self.pay(request_key=key, service_name="ownname")

        refused = await self.pay(request_key=key, service_name="")

        self.assertEqual(refused.status_code, 400)
        self.assertEqual(refused.json()["detail"], naming.NAME_REQUIRED)
        self.assertEqual(refused.headers.get("X-Mini-Error"), "service_name")
        self.assertEqual((await self.mine()).requested_username, "ownname")
        self.assertEqual(await self.count(Payment), 1)

    async def test_a_buyer_may_name_the_service_where_the_shop_does_not_require_one(self) -> None:
        await self.require_name(False)
        self.assertEqual((await self.pay(service_name="ownname")).status_code, 200)
        [order] = await self.rows(Order)
        self.assertEqual(order.requested_username, "ownname")

    async def test_without_a_name_nothing_starts_even_where_the_bot_asks_for_none(self) -> None:
        await self.require_name(False)
        response = await self.pay(name=False)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], naming.NAME_REQUIRED)
        self.assertEqual(await self.rows(Order), [])
        self.assertEqual(await self.count(Payment), 0)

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
