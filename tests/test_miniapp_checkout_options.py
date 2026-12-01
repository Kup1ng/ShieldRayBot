"""A shop's Mini App: required service name and staff free checkout, with the bot's rules."""

from __future__ import annotations

import json

from unittest.mock import AsyncMock, patch

from sqlalchemy import select, update

from app.db.models import BotUser, Order, OrderStatus, Payment, ResellerProfile
from app.services import custom_service_name as naming
from app.services.users import clear_settings_cache, set_setting
from tests.test_miniapp_shop_purchase import SHOP_PLAN, ShopPurchaseTests
from tests.test_miniapp_shop_readonly import CUSTOMER, KEY, PERMS, SHOP
from tests.test_miniapp_shop_scope import MAIN_TOKEN, SHOP_TOKEN, signed

# The fixture's shop owner (BotUser SHOP) in Telegram.
OWNER_TELEGRAM_ID = 5005


class MiniCheckoutOptionsTests(ShopPurchaseTests):
    """Built on the shop purchase fixture (plans, purses, a stubbed panel delivery)."""

    async def grant(self, extra: str, *, staff: bool = False) -> None:
        """The fixture's shop permissions plus ``extra`` (comma separated)."""
        permissions = json.dumps([*json.loads(PERMS), *(k for k in extra.split(",") if k)])
        async with self.Session() as session:
            await session.execute(
                update(ResellerProfile)
                .where(ResellerProfile.user_id == SHOP)
                .values(
                    web_permissions=permissions,
                    bot_permissions=permissions,
                    bot_admin_ids=str(CUSTOMER) if staff else None,
                )
            )
            await session.commit()

    async def as_owner(self, method: str, path: str, body: dict | None = None):
        """The shop owner opening their own shop's Mini App."""
        headers = {"X-Telegram-Init-Data": signed(SHOP_TOKEN, OWNER_TELEGRAM_ID), "X-Mini-Shop": KEY}
        return await self.client.request(method, path, json=body, headers=headers)

    async def orders(self) -> list[Order]:
        async with self.Session() as session:
            return list((await session.scalars(select(Order).order_by(Order.id))).all())

    async def test_me_reports_the_checkout_options_and_the_name_is_always_required(self) -> None:
        await self.grant("custom_service_name,free_checkout")
        options = (await self.as_owner("GET", "/api/mini/me")).json()["customer"]["checkout"]
        self.assertEqual(
            options, {"service_name_required": True, "staff_free": True, "discount_code_enabled": True}
        )

        # Without the bot's name step the Mini App still asks for a name.
        await self.grant("")
        options = (await self.as_owner("GET", "/api/mini/me")).json()["customer"]["checkout"]
        self.assertEqual(
            options, {"service_name_required": True, "staff_free": False, "discount_code_enabled": True}
        )

    async def test_me_reports_the_shops_own_discount_code_switch(self) -> None:
        async with self.Session() as session:
            await set_setting(session, "pay_discount_enabled", "0", reseller_id=SHOP)
        clear_settings_cache()
        shop = (await self.shop_get("/api/mini/me")).json()["customer"]["checkout"]
        platform = await self.client.get(
            "/api/mini/me", headers={"X-Telegram-Init-Data": signed(MAIN_TOKEN, CUSTOMER)}
        )
        self.assertFalse(shop["discount_code_enabled"])
        self.assertTrue(platform.json()["customer"]["checkout"]["discount_code_enabled"])

    async def test_a_code_is_refused_when_the_shop_turned_codes_off(self) -> None:
        async with self.Session() as session:
            await set_setting(session, "pay_discount_enabled", "0", reseller_id=SHOP)
        clear_settings_cache()
        response = await self.post("/api/mini/checkout", {"plan_id": SHOP_PLAN, "price": 5_000, "code": "OFF"})
        self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(response.json()["detail"], "کد تخفیف غیرفعال است")
        self.assertEqual(await self.orders(), [])
        plain = await self.post("/api/mini/buy", {"plan_id": SHOP_PLAN, "price": 5_000})
        self.assertEqual(plain.status_code, 200, "buying without a code still works")

    async def test_a_shop_bot_admin_is_not_offered_free_checkout(self) -> None:
        await self.grant("free_checkout", staff=True)
        options = (await self.shop_get("/api/mini/me")).json()["customer"]["checkout"]
        self.assertFalse(options["staff_free"])

    async def test_a_required_name_is_checked_before_any_order_exists(self) -> None:
        await self.grant("custom_service_name")
        for body in ({"plan_id": SHOP_PLAN, "price": 5_000}, {"plan_id": SHOP_PLAN, "price": 5_000, "service_name": "علی"}):
            with self.subTest(body=body):
                self.assertEqual((await self.post("/api/mini/buy", body, name=False)).status_code, 400)
        self.assertEqual(await self.orders(), [])
        self.assertEqual(await self.purses(), (50_000, 7_000))

    async def test_the_name_is_stored_on_the_paid_order(self) -> None:
        await self.grant("custom_service_name")
        response = await self.post("/api/mini/buy", {"plan_id": SHOP_PLAN, "price": 5_000, "service_name": "Ali"})
        self.assertEqual(response.status_code, 200, response.text)
        [order] = await self.orders()
        self.assertEqual(order.requested_username, "ali")

    async def test_a_name_that_is_not_text_is_refused_before_any_order_exists(self) -> None:
        await self.grant("custom_service_name")
        for name in (12345, ["ali"], {"name": "ali"}, True):
            with self.subTest(name=name):
                body = {"plan_id": SHOP_PLAN, "price": 5_000, "service_name": name}
                self.assertEqual((await self.post("/api/mini/buy", body)).status_code, 400)
        self.assertEqual(await self.orders(), [])
        self.assertEqual(await self.purses(), (50_000, 7_000))

    async def test_a_shop_without_the_bot_name_step_takes_the_name_too(self) -> None:
        await self.grant("")
        response = await self.post("/api/mini/buy", {"plan_id": SHOP_PLAN, "price": 5_000, "service_name": "ali"})
        self.assertEqual(response.status_code, 200, response.text)
        [order] = await self.orders()
        self.assertEqual(order.requested_username, "ali")

    async def test_a_blank_or_missing_name_is_refused_even_without_the_bot_name_step(self) -> None:
        await self.grant("")
        for body in ({"plan_id": SHOP_PLAN, "price": 5_000, "service_name": "  "}, {"plan_id": SHOP_PLAN, "price": 5_000}):
            with self.subTest(body=body):
                response = await self.post("/api/mini/buy", body, name=False)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["detail"], naming.NAME_REQUIRED)
                self.assertEqual(response.headers.get("X-Mini-Error"), "service_name")
        self.assertEqual(await self.orders(), [])
        self.assertEqual(await self.purses(), (50_000, 7_000))

    async def test_an_invalid_name_is_refused_before_any_order_exists_without_the_bot_name_step(self) -> None:
        await self.grant("")
        body = {"plan_id": SHOP_PLAN, "price": 5_000, "service_name": "has space"}
        self.assertEqual((await self.post("/api/mini/buy", body)).status_code, 400)
        self.assertEqual(await self.orders(), [])
        self.assertEqual(await self.purses(), (50_000, 7_000))

    async def hold_name(self, name: str) -> None:
        """Another open order of this shop already chose ``name``."""
        async with self.Session() as session:
            session.add(Order(user_id=SHOP, plan_id=SHOP_PLAN, reseller_id=SHOP, amount=5_000, requested_username=name))
            await session.commit()

    def assert_name_refusal(self, response, message: str) -> None:
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["detail"], message)
        self.assertEqual(response.headers.get("X-Mini-Error"), "service_name")

    async def test_every_name_rule_is_refused_with_its_message_and_the_field_code(self) -> None:
        await self.grant("custom_service_name")
        cases = {
            "has space": naming.NAME_HAS_SPACE,
            "ali_1": naming.NAME_BAD_CHARACTERS,
            "علی": naming.NAME_BAD_CHARACTERS,
            "ab": naming.NAME_TOO_SHORT,
            "a" * 17: naming.NAME_TOO_LONG,
            "": naming.NAME_REQUIRED,
        }
        for name, message in cases.items():
            with self.subTest(name=name):
                body = {"plan_id": SHOP_PLAN, "price": 5_000, "service_name": name}
                self.assert_name_refusal(await self.post("/api/mini/buy", body), message)
        self.assertEqual(await self.orders(), [])

    async def test_a_name_taken_by_another_open_order_is_refused_and_nothing_is_charged(self) -> None:
        await self.grant("")
        await self.hold_name("ali")
        body = {"plan_id": SHOP_PLAN, "price": 5_000, "service_name": "Ali"}

        self.assert_name_refusal(await self.post("/api/mini/buy", body), naming.NAME_TAKEN)

        self.assertEqual(await self.purses(), (50_000, 7_000))
        self.assertEqual([o.requested_username for o in await self.orders()], ["ali", None])

    async def test_the_discounted_checkout_refuses_a_taken_name_with_the_field_code(self) -> None:
        await self.grant("custom_service_name")
        await self.hold_name("ali")
        async with self.Session() as session:
            order = Order(user_id=10, plan_id=SHOP_PLAN, reseller_id=SHOP, amount=4_000, discount_amount=1_000)
            session.add(order)
            await session.commit()
            order_id = order.id
        pay = AsyncMock()
        with patch("app.api.miniapp_codes.pay_checkout", pay):
            taken = await self.post(f"/api/mini/checkout/{order_id}/pay", {"service_name": "ali"})
            invalid = await self.post(f"/api/mini/checkout/{order_id}/pay", {"service_name": "a b"})
        self.assert_name_refusal(taken, naming.NAME_TAKEN)
        self.assert_name_refusal(invalid, naming.NAME_HAS_SPACE)
        pay.assert_not_awaited()

    async def test_a_customer_cannot_take_an_order_free(self) -> None:
        await self.grant("free_checkout")
        response = await self.post("/api/mini/buy", {"plan_id": SHOP_PLAN, "mode": "staff_free"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(await self.orders(), [])

    async def test_a_shop_bot_admin_cannot_take_an_order_free(self) -> None:
        await self.grant("free_checkout", staff=True)
        response = await self.post("/api/mini/buy", {"plan_id": SHOP_PLAN, "mode": "staff_free"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(await self.orders(), [])

    async def test_the_owner_cannot_take_an_order_free_without_the_permission(self) -> None:
        await self.grant("")
        response = await self.as_owner("POST", "/api/mini/buy", {"plan_id": SHOP_PLAN, "mode": "staff_free"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(await self.orders(), [])

    async def test_the_shop_owner_takes_their_order_free_without_touching_a_purse(self) -> None:
        await self.grant("free_checkout")
        deliver = AsyncMock(side_effect=lambda _session, order, **_kw: order)
        with patch("app.services.staff_free_checkout.deliver_order", deliver):
            response = await self.as_owner("POST", "/api/mini/buy", {"plan_id": SHOP_PLAN, "mode": "staff_free", "service_name": "ownerfree"})
        self.assertEqual(response.status_code, 200, response.text)
        [order] = await self.orders()
        self.assertEqual(
            (order.user_id, order.amount, order.payment_method, order.status),
            (SHOP, 0, "staff_free", OrderStatus.PAID.value),
        )
        deliver.assert_awaited_once()
        async with self.Session() as session:
            # The checkout itself leaves the owner's platform wallet as the fixture set it.
            self.assertEqual(int((await session.get(BotUser, SHOP)).wallet_balance), 100_000)
        self.assertEqual(await self.purses(), (50_000, 7_000))

    async def test_a_failed_free_delivery_cancels_the_order_and_says_so(self) -> None:
        await self.grant("free_checkout")
        with patch("app.services.staff_free_checkout.deliver_order", AsyncMock(side_effect=ValueError("no group"))):
            response = await self.as_owner("POST", "/api/mini/buy", {"plan_id": SHOP_PLAN, "mode": "staff_free", "service_name": "ownerfree"})
        self.assertEqual(response.status_code, 502)
        [order] = await self.orders()
        self.assertEqual(order.status, OrderStatus.CANCELLED.value)

    async def test_the_discounted_checkout_needs_the_name_before_paying(self) -> None:
        await self.grant("custom_service_name")
        async with self.Session() as session:
            order = Order(user_id=10, plan_id=SHOP_PLAN, reseller_id=SHOP, amount=4_000, discount_amount=1_000)
            session.add(order)
            await session.commit()
            order_id = order.id
        pay = AsyncMock(side_effect=lambda session, **kw: order)
        with patch("app.api.miniapp_codes.pay_checkout", pay):
            missing = await self.post(f"/api/mini/checkout/{order_id}/pay", {}, name=False)
            named = await self.post(f"/api/mini/checkout/{order_id}/pay", {"service_name": "ali"})
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(named.status_code, 200, named.text)
        self.assertEqual(pay.await_count, 1)
        [stored] = await self.orders()
        self.assertEqual(stored.requested_username, "ali")
        async with self.Session() as session:
            self.assertEqual(await session.scalar(select(Payment.id).limit(1)), None)

