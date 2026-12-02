"""Buyer-chosen service name: validation, availability, storage and delivery."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db import Base
from app.db.models import BotUser, Order, OrderStatus, Plan, ResellerProfile, UserService
from app.services import custom_service_name as naming
from app.services.orders import create_with_name_fallback, deliver_order, generate_pg_username
from app.services.pasarguard import PasarGuardError
from tests.pgtest import pg_engine, pg_sync_engine

ENABLED = {naming.SETTING_KEY: "1"}


class NameRulesTests(unittest.TestCase):
    def refusal(self, raw: str | None) -> str:
        with self.assertRaises(naming.ServiceNameError, msg=repr(raw)) as caught:
            naming.normalize_service_name(raw)
        return str(caught.exception)

    def test_a_valid_name_is_lower_cased(self) -> None:
        self.assertEqual(naming.normalize_service_name("  @Ali22 "), "ali22")
        self.assertEqual(naming.normalize_service_name("ALI"), "ali")

    def test_a_name_may_start_with_a_digit_and_be_all_digits(self) -> None:
        self.assertEqual(naming.normalize_service_name("1ali"), "1ali")
        self.assertEqual(naming.normalize_service_name("12345"), "12345")

    def test_the_length_limits_are_three_and_sixteen(self) -> None:
        self.assertEqual(naming.normalize_service_name("a" * 3), "aaa")
        self.assertEqual(naming.normalize_service_name("a" * 16), "a" * 16)
        self.assertEqual(self.refusal("ab"), naming.NAME_TOO_SHORT)
        self.assertEqual(self.refusal("a" * 17), naming.NAME_TOO_LONG)
        self.assertEqual(self.refusal("@"), naming.NAME_TOO_SHORT)
        self.assertEqual(self.refusal(""), naming.NAME_TOO_SHORT)
        self.assertEqual(self.refusal(None), naming.NAME_TOO_SHORT)

    def test_a_space_inside_the_name_is_refused_with_its_own_message(self) -> None:
        for raw in ("ali 22", "ali\t22", "a b", "ali\u00a022", "ali\u200322"):
            self.assertEqual(self.refusal(raw), naming.NAME_HAS_SPACE, repr(raw))

    def test_other_characters_are_refused_with_the_letters_and_digits_message(self) -> None:
        for raw in ("ali_22", "ali-22", "علی", "علی۲۲", "ali.22", "ali@22", "ali\u212a22", "ali😀"):
            self.assertEqual(self.refusal(raw), naming.NAME_BAD_CHARACTERS, repr(raw))

    def test_digits_typed_in_persian_or_arabic_script_are_the_same_english_digits(self) -> None:
        self.assertEqual(naming.normalize_service_name("ali۲۲"), "ali22")
        self.assertEqual(naming.normalize_service_name("Ali\u0662\u0662"), "ali22")

    def test_the_rules_are_checked_in_the_documented_order(self) -> None:
        self.assertEqual(self.refusal("a b" + "c" * 20), naming.NAME_HAS_SPACE)
        self.assertEqual(self.refusal("a_" + "c" * 20), naming.NAME_BAD_CHARACTERS)

    def test_the_messages_are_the_agreed_texts(self) -> None:
        self.assertEqual(naming.NAME_HAS_SPACE, "استفاده از فاصله در نام سرویس مجاز نیست.")
        self.assertEqual(naming.NAME_BAD_CHARACTERS, "نام سرویس فقط حروف و اعداد انگلیسی می‌پذیرد.")
        self.assertEqual(naming.NAME_TOO_LONG, "نام سرویس حداکثر ۱۶ کاراکتر است.")
        self.assertEqual(naming.NAME_TOO_SHORT, "نام سرویس دست‌کم ۳ کاراکتر است.")
        self.assertEqual(naming.NAME_TAKEN, "این نام قبلاً استفاده شده است؛ نام دیگری انتخاب کنید.")
        self.assertEqual(
            naming.NAME_RULES.splitlines(),
            [
                "• حداکثر ۱۶ کاراکتر شامل حروف و اعداد انگلیسی",
                "• استفاده از فاصله مجاز نیست",
                "• نام کاربری تکراری مجاز نیست",
            ],
        )

    def test_a_refusal_is_a_value_error_the_customer_sees_unchanged(self) -> None:
        from app.services.redact import user_safe_error

        for message in (
            naming.NAME_HAS_SPACE, naming.NAME_BAD_CHARACTERS, naming.NAME_TOO_LONG, naming.NAME_TOO_SHORT,
            naming.NAME_TAKEN, naming.NAME_REQUIRED,
        ):
            exc = naming.ServiceNameError(message)
            self.assertIsInstance(exc, ValueError)
            self.assertEqual(user_safe_error(exc), message)

    def test_a_random_name_follows_the_rules(self) -> None:
        for _ in range(20):
            name = naming.random_service_name()
            self.assertEqual(naming.normalize_service_name(name), name)


class NamingPatternTests(unittest.IsolatedAsyncioTestCase):
    async def name(self, pattern: str | None, chosen: str | None) -> str:
        plan = SimpleNamespace(data_limit_gb=30, pg_username_prefix="vip", pg_username_suffix="_x",
                               pg_username_pattern=pattern)
        with patch("app.services.users.get_all_settings", AsyncMock(return_value={})), patch(
            "app.services.orders._random_alnum", return_value="a1b2c3d4"
        ):
            return await generate_pg_username(AsyncMock(), user_id=7, plan=plan, chosen_name=chosen)

    async def test_the_chosen_name_takes_the_random_part(self) -> None:
        self.assertEqual(await self.name("{prefix}_{random}{suffix}", "ali"), "vip_ali_x")

    async def test_a_pattern_without_random_still_carries_the_name(self) -> None:
        self.assertEqual(await self.name("{prefix}_{id}", "ali"), "vip_ali_x")

    async def test_without_a_chosen_name_nothing_changes(self) -> None:
        self.assertEqual(await self.name("{prefix}_{id}", None), "vip_7")


class NameFallbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_taken_name_falls_back_to_a_generated_one(self) -> None:
        create = AsyncMock(side_effect=[PasarGuardError("User already exists", status_code=409), {"id": 1}])
        regenerate = AsyncMock(return_value="clk_a1b2c3d4")

        result = await create_with_name_fallback(create, "clk_ali", regenerate=regenerate)

        self.assertEqual(result, ({"id": 1}, "clk_a1b2c3d4"))
        self.assertEqual([call.args[0] for call in create.await_args_list], ["clk_ali", "clk_a1b2c3d4"])

    async def test_other_panel_errors_are_not_retried(self) -> None:
        create = AsyncMock(side_effect=PasarGuardError("bad group", status_code=400))
        with self.assertRaises(PasarGuardError):
            await create_with_name_fallback(create, "clk_ali", regenerate=AsyncMock())
        create.assert_awaited_once()

    async def test_a_generated_name_is_never_retried(self) -> None:
        create = AsyncMock(side_effect=PasarGuardError("User already exists", status_code=409))
        with self.assertRaises(PasarGuardError):
            await create_with_name_fallback(create, "clk_a1b2c3d4", regenerate=None)
        create.assert_awaited_once()


class NameFixture(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.session = async_sessionmaker(self.engine, expire_on_commit=False)()
        self.buyer = BotUser(telegram_id=9001, username="buyer", referral_code="b1")
        self.other = BotUser(telegram_id=9002, username="other", referral_code="b2")
        self.plan = Plan(name="Monthly", price=100, pg_template_id=1, data_limit_gb=30)
        self.session.add_all([self.buyer, self.other, self.plan])
        await self.session.commit()
        patcher = patch("app.services.users.get_all_settings", AsyncMock(return_value={}))
        patcher.start()
        self.addCleanup(patcher.stop)

    async def asyncTearDown(self) -> None:
        await self.session.close()
        await self.engine.dispose()

    async def order(self, user: BotUser, **fields) -> Order:
        order = Order(user_id=user.id, plan_id=self.plan.id, amount=100, **fields)
        self.session.add(order)
        await self.session.commit()
        return order


class NameStepSwitchTests(NameFixture):
    async def shop(self, permissions: str) -> int:
        owner = BotUser(telegram_id=9100, username="shop", referral_code="s1", role="reseller")
        self.session.add(owner)
        await self.session.flush()
        self.session.add(
            ResellerProfile(user_id=owner.id, is_active=True, web_permissions=permissions, bot_permissions=permissions)
        )
        await self.session.commit()
        return owner.id

    async def test_a_shop_order_follows_the_shop_permission(self) -> None:
        granted = await self.shop("dashboard,custom_service_name")
        order = await self.order(self.buyer, reseller_id=granted)
        self.assertTrue(await naming.offers_custom_name(self.session, order))
        self.assertTrue(await naming.needs_service_name(self.session, order))
        order.requested_username = "ali"
        self.assertFalse(await naming.needs_service_name(self.session, order))

    async def test_a_shop_without_the_permission_has_no_name_step(self) -> None:
        shop_id = await self.shop("dashboard")
        order = await self.order(self.buyer, reseller_id=shop_id)
        with patch("app.services.custom_service_name.get_all_settings", AsyncMock(return_value=ENABLED)):
            # The platform bot switch does not turn the step on inside a shop.
            self.assertFalse(await naming.offers_custom_name(self.session, order))

    async def test_a_platform_order_follows_the_platform_switch(self) -> None:
        order = await self.order(self.buyer)
        with patch("app.services.custom_service_name.get_all_settings", AsyncMock(return_value={})):
            self.assertFalse(await naming.offers_custom_name(self.session, order))
        with patch("app.services.custom_service_name.get_all_settings", AsyncMock(return_value=ENABLED)):
            self.assertTrue(await naming.offers_custom_name(self.session, order))

    async def test_only_single_new_unpaid_orders_get_the_step(self) -> None:
        with patch("app.services.custom_service_name.get_all_settings", AsyncMock(return_value=ENABLED)):
            for fields in (
                {"quantity": 3},
                {"note": "renew:5"},
                {"status": OrderStatus.PAID.value},
            ):
                order = await self.order(self.buyer, **fields)
                self.assertFalse(await naming.offers_custom_name(self.session, order), fields)


class StoredNameTests(NameFixture):
    async def test_the_name_is_stored_and_the_final_username_returned(self) -> None:
        order = await self.order(self.buyer)

        username = await naming.set_service_name(self.session, order, buyer_id=self.buyer.id, raw="Ali")

        self.assertEqual(username, "clk_ali")
        self.assertEqual(order.requested_username, "ali")

    async def test_a_username_already_in_use_is_refused_and_nothing_is_stored(self) -> None:
        self.session.add(UserService(bot_user_id=self.other.id, pg_username="CLK_ali"))
        await self.session.commit()
        order = await self.order(self.buyer)

        with self.assertRaises(naming.ServiceNameError) as caught:
            await naming.set_service_name(self.session, order, buyer_id=self.buyer.id, raw="Ali")

        self.assertEqual(str(caught.exception), naming.NAME_TAKEN)
        await self.session.refresh(order)
        self.assertIsNone(order.requested_username)

    async def test_a_name_used_by_a_service_of_another_shop_is_refused(self) -> None:
        shop = BotUser(telegram_id=9300, username="s3", referral_code="s3", role="reseller")
        self.session.add(shop)
        await self.session.commit()
        shop_customer = BotUser(telegram_id=9301, username="c3", referral_code="c3", reseller_id=shop.id)
        self.session.add(shop_customer)
        await self.session.commit()
        self.session.add(UserService(bot_user_id=shop_customer.id, pg_username="clk_ali"))
        await self.session.commit()
        order = await self.order(self.buyer)

        with self.assertRaisesRegex(naming.ServiceNameError, naming.NAME_TAKEN):
            await naming.set_service_name(self.session, order, buyer_id=self.buyer.id, raw="ali")

    async def test_a_similar_but_different_name_is_free(self) -> None:
        self.session.add(UserService(bot_user_id=self.other.id, pg_username="clk_ali"))
        await self.session.commit()
        order = await self.order(self.buyer)

        self.assertEqual(
            await naming.set_service_name(self.session, order, buyer_id=self.buyer.id, raw="mali"), "clk_mali"
        )

    async def test_a_name_held_by_another_open_order_of_the_shop_is_refused(self) -> None:
        await self.order(self.other, requested_username="ali")
        order = await self.order(self.buyer)

        with self.assertRaisesRegex(naming.ServiceNameError, naming.NAME_TAKEN):
            await naming.set_service_name(self.session, order, buyer_id=self.buyer.id, raw="ALI")

        await self.session.refresh(order)
        self.assertIsNone(order.requested_username)

    async def test_the_same_name_is_free_in_another_shops_open_orders(self) -> None:
        shop = BotUser(telegram_id=9400, username="s4", referral_code="s4", role="reseller")
        self.session.add(shop)
        await self.session.commit()
        await self.order(self.other, requested_username="ali")
        order = await self.order(self.buyer, reseller_id=shop.id)

        await naming.set_service_name(self.session, order, buyer_id=self.buyer.id, raw="ali")

        self.assertEqual(order.requested_username, "ali")

    async def test_the_mini_app_checkout_refuses_a_taken_name_and_keeps_the_order_unnamed(self) -> None:
        await self.order(self.other, requested_username="ali")
        order = await self.order(self.buyer)

        with self.assertRaisesRegex(naming.ServiceNameError, naming.NAME_TAKEN):
            await naming.name_order_at_checkout(self.session, order, buyer_id=self.buyer.id, raw="ali")

        await self.session.refresh(order)
        self.assertIsNone(order.requested_username)

    async def test_a_buyer_may_send_the_name_their_own_order_already_holds(self) -> None:
        order = await self.order(self.buyer, requested_username="ali")

        await naming.set_service_name(self.session, order, buyer_id=self.buyer.id, raw="ali")

        self.assertEqual(order.requested_username, "ali")

    async def test_a_taken_name_at_the_longest_length_is_refused(self) -> None:
        wanted = "a" * naming.MAX_LENGTH
        await self.order(self.other, requested_username=wanted)
        order = await self.order(self.buyer)

        with self.assertRaisesRegex(naming.ServiceNameError, naming.NAME_TAKEN):
            await naming.set_service_name(self.session, order, buyer_id=self.buyer.id, raw=wanted)

    async def test_two_open_orders_of_a_shop_cannot_hold_the_same_name(self) -> None:
        from sqlalchemy.exc import IntegrityError

        await self.order(self.other, requested_username="ali")
        with self.assertRaises(IntegrityError):
            await self.order(self.buyer, requested_username="ali")
        await self.session.rollback()

    async def test_the_name_is_free_again_once_the_holding_order_is_closed_or_in_another_shop(self) -> None:
        held = await self.order(self.other, requested_username="ali")
        held.status = OrderStatus.CANCELLED.value
        await self.session.commit()
        await self.order(self.buyer, requested_username="ali")
        shop = BotUser(telegram_id=9200, username="s", referral_code="s9", role="reseller")
        self.session.add(shop)
        await self.session.commit()
        await self.order(self.buyer, requested_username="ali", reseller_id=shop.id)

    async def test_a_lost_race_for_the_name_is_refused_as_taken(self) -> None:
        await self.order(self.other, requested_username="ali")
        order = await self.order(self.buyer)

        # The other buyer stored «ali» between this buyer's check and write.
        with patch.object(naming, "_name_in_use", AsyncMock(return_value=False)):
            with self.assertRaisesRegex(naming.ServiceNameError, naming.NAME_TAKEN):
                await naming.set_service_name(self.session, order, buyer_id=self.buyer.id, raw="ali")

        await self.session.refresh(order)
        self.assertIsNone(order.requested_username)
        # The handler still renders with the buyer it loaded before the lost race.
        self.assertIsNotNone(self.buyer.telegram_id)

    async def test_two_buyers_sending_the_same_name_together_get_one_winner(self) -> None:
        import asyncio

        first = await self.order(self.buyer)
        second = await self.order(self.other)
        maker = async_sessionmaker(self.engine, expire_on_commit=False)

        async def send(order: Order, buyer: BotUser) -> str:
            async with maker() as session:
                row = await session.get(Order, order.id)
                try:
                    await naming.set_service_name(session, row, buyer_id=buyer.id, raw="ali")
                except naming.ServiceNameError as exc:
                    return str(exc)
                return "stored"

        outcomes = sorted(await asyncio.gather(send(first, self.buyer), send(second, self.other)))

        self.assertEqual(outcomes, sorted(["stored", naming.NAME_TAKEN]))

    async def test_someone_elses_or_a_paid_order_cannot_be_renamed(self) -> None:
        theirs = await self.order(self.other)
        paid = await self.order(self.buyer, status=OrderStatus.PAID.value)

        for order in (theirs, paid):
            with self.assertRaisesRegex(ValueError, naming.ORDER_LOCKED):
                await naming.set_service_name(self.session, order, buyer_id=self.buyer.id, raw="ali")

    async def test_delivery_creates_the_service_with_the_chosen_name(self) -> None:
        order = await self.order(self.buyer, status=OrderStatus.PAID.value, requested_username="ali")
        pg = SimpleNamespace(
            create_user_from_template=AsyncMock(return_value={"id": 5, "subscription_url": "https://x/sub/t"})
        )
        with patch("app.services.orders.get_pg", return_value=pg):
            delivered = await deliver_order(self.session, order)

        self.assertEqual(delivered.status, OrderStatus.DELIVERED.value)
        self.assertEqual(pg.create_user_from_template.call_args.args[0]["username"], "clk_ali")
        service = await self.session.get(UserService, delivered.service_id)
        self.assertEqual(service.pg_username, "clk_ali")

    async def test_delivery_still_succeeds_when_the_panel_already_holds_the_name(self) -> None:
        order = await self.order(self.buyer, status=OrderStatus.PAID.value, requested_username="ali")
        pg = SimpleNamespace(
            create_user_from_template=AsyncMock(
                side_effect=[
                    PasarGuardError("User already exists", status_code=409),
                    {"id": 6, "subscription_url": "https://x/sub/u"},
                ]
            )
        )
        with patch("app.services.orders.get_pg", return_value=pg), patch(
            "app.services.orders._random_alnum", return_value="x7k2"
        ):
            delivered = await deliver_order(self.session, order)

        self.assertEqual(delivered.status, OrderStatus.DELIVERED.value)
        service = await self.session.get(UserService, delivered.service_id)
        self.assertEqual(service.pg_username, "clk_ali_x7k2")


class CheckoutRenameTests(NameFixture):
    """The Mini App buyer goes back from the payment step and changes the name of the unpaid order."""

    async def checkout(self, order: Order, raw: str | None, *, buyer: BotUser | None = None) -> None:
        await naming.name_order_at_checkout(self.session, order, buyer_id=(buyer or self.buyer).id, raw=raw)

    async def stored(self, order: Order) -> str | None:
        await self.session.refresh(order)
        return order.requested_username

    async def test_an_order_awaiting_its_receipt_takes_the_new_name(self) -> None:
        order = await self.order(self.buyer, status=OrderStatus.AWAITING_RECEIPT.value, requested_username="first")

        await self.checkout(order, " @Second ")

        self.assertEqual(await self.stored(order), "second")

    async def test_the_name_the_order_already_holds_is_not_written_again(self) -> None:
        order = await self.order(self.buyer, status=OrderStatus.AWAITING_RECEIPT.value, requested_username="ali")

        with patch.object(naming, "_store_name", AsyncMock()) as store:
            await self.checkout(order, "ALI")

        store.assert_not_awaited()
        self.assertEqual(await self.stored(order), "ali")

    async def test_a_taken_name_is_refused_and_the_order_keeps_its_name(self) -> None:
        await self.order(self.other, requested_username="taken")
        order = await self.order(self.buyer, status=OrderStatus.AWAITING_RECEIPT.value, requested_username="first")

        with self.assertRaisesRegex(naming.ServiceNameError, naming.NAME_TAKEN):
            await self.checkout(order, "taken")

        self.assertEqual(await self.stored(order), "first")

    async def test_a_paid_or_delivered_order_keeps_its_name(self) -> None:
        for status in (OrderStatus.PAID, OrderStatus.DELIVERING, OrderStatus.DELIVERED):
            order = await self.order(self.buyer, status=status.value, requested_username=f"kept{status.value[:4]}")

            await self.checkout(order, "renamed")

            self.assertEqual(await self.stored(order), f"kept{status.value[:4]}", status)

    async def test_an_order_paid_after_it_was_loaded_is_not_renamed(self) -> None:
        order = await self.order(self.buyer, status=OrderStatus.AWAITING_RECEIPT.value, requested_username="first")
        maker = async_sessionmaker(self.engine, expire_on_commit=False)
        async with maker() as other_session:
            paid = await other_session.get(Order, order.id)
            paid.status = OrderStatus.PAID.value
            await other_session.commit()

        with self.assertRaisesRegex(naming.ServiceNameError, naming.ORDER_LOCKED):
            await self.checkout(order, "renamed")

        self.assertEqual(await self.stored(order), "first")

    async def test_another_buyers_order_is_not_renamed(self) -> None:
        theirs = await self.order(self.other, status=OrderStatus.AWAITING_RECEIPT.value, requested_username="theirs")

        with self.assertRaisesRegex(naming.ServiceNameError, naming.ORDER_LOCKED):
            await self.checkout(theirs, "mine", buyer=self.buyer)

        self.assertEqual(await self.stored(theirs), "theirs")

    async def test_a_field_sent_empty_is_refused_and_a_missing_field_keeps_the_name(self) -> None:
        # The Mini App needs a name whatever the shop's bot setting.
        order = await self.order(self.buyer, status=OrderStatus.AWAITING_RECEIPT.value, requested_username="ali")

        await self.checkout(order, None)
        self.assertEqual(await self.stored(order), "ali")

        with self.assertRaisesRegex(naming.ServiceNameError, naming.NAME_REQUIRED):
            await self.checkout(order, "  ")
        self.assertEqual(await self.stored(order), "ali")

    async def test_a_required_name_cannot_be_dropped(self) -> None:
        order = await self.order(self.buyer, status=OrderStatus.AWAITING_RECEIPT.value, requested_username="ali")

        with patch("app.services.custom_service_name.get_all_settings", AsyncMock(return_value=ENABLED)):
            with self.assertRaisesRegex(naming.ServiceNameError, naming.NAME_REQUIRED):
                await self.checkout(order, "")
            await self.checkout(order, None)

        self.assertEqual(await self.stored(order), "ali")

    async def test_two_orders_renamed_to_the_same_name_together_get_one_winner(self) -> None:
        import asyncio

        first = await self.order(self.buyer, status=OrderStatus.AWAITING_RECEIPT.value, requested_username="one")
        second = await self.order(self.other, status=OrderStatus.AWAITING_RECEIPT.value, requested_username="two")
        maker = async_sessionmaker(self.engine, expire_on_commit=False)

        async def rename(order: Order, buyer: BotUser) -> str:
            async with maker() as session:
                row = await session.get(Order, order.id)
                try:
                    await naming.name_order_at_checkout(session, row, buyer_id=buyer.id, raw="ali")
                except naming.ServiceNameError as exc:
                    return str(exc)
                return "renamed"

        outcomes = sorted(await asyncio.gather(rename(first, self.buyer), rename(second, self.other)))

        self.assertEqual(outcomes, sorted(["renamed", naming.NAME_TAKEN]))
        names = sorted([await self.stored(first), await self.stored(second)])
        self.assertIn(names, (["ali", "two"], ["ali", "one"]))


class NameStepHandlerTests(NameFixture):
    async def enter(self, order: Order, text: str):
        from unittest.mock import MagicMock

        from app.bot.handlers import custom_service_name as handler

        state = MagicMock(
            get_data=AsyncMock(return_value={handler.ORDER_KEY: order.id}),
            set_state=AsyncMock(),
            update_data=AsyncMock(),
            clear=AsyncMock(),
        )
        message = MagicMock(text=text, answer=AsyncMock())
        with (
            patch.object(handler, "is_customer_order_in_current_shop", return_value=True),
            patch.object(handler, "present_order_pay", AsyncMock()) as shown,
        ):
            await handler.service_name_entered(message, state, self.session, self.buyer)
        return message, state, shown

    async def test_typed_cancel_leaves_the_step_without_naming(self) -> None:
        from app.bot.handlers import custom_service_name as handler

        order = await self.order(self.buyer)
        with patch.object(handler, "restore_main_reply", AsyncMock()) as home:
            _message, state, shown = await self.enter(order, "❌ انصراف")

        shown.assert_not_awaited()
        state.clear.assert_awaited()
        home.assert_awaited_once()
        await self.session.refresh(order)
        self.assertIsNone(order.requested_username)

    async def test_the_random_button_names_the_order_and_opens_payment(self) -> None:
        from unittest.mock import MagicMock

        from app.bot.handlers import custom_service_name as handler

        order = await self.order(self.buyer)
        callback = MagicMock(data=f"pay:namernd:{order.id}", answer=AsyncMock(), message=MagicMock())
        state = MagicMock(set_state=AsyncMock())
        with (
            patch.object(handler, "is_customer_order_in_current_shop", return_value=True),
            patch("app.services.custom_service_name.get_all_settings", AsyncMock(return_value=ENABLED)),
            patch.object(handler, "present_order_pay", AsyncMock()) as shown,
        ):
            await handler.random_service_name_chosen(callback, state, self.session, self.buyer)

        shown.assert_awaited_once()
        await self.session.refresh(order)
        self.assertRegex(order.requested_username, r"^[a-z][a-z0-9]{7}$")

    async def test_the_payment_screen_asks_for_the_name_first(self) -> None:
        from unittest.mock import MagicMock

        from app.bot import menu_nav

        order = await self.order(self.buyer)
        state = MagicMock(set_state=AsyncMock(), update_data=AsyncMock(), get_data=AsyncMock(return_value={}))
        with (
            patch.object(menu_nav, "get_all_settings", AsyncMock(return_value={})),
            patch("app.services.custom_service_name.get_all_settings", AsyncMock(return_value=ENABLED)),
            patch.object(menu_nav, "set_nav_level", AsyncMock()),
            patch("app.bot.nav_inline.present_inline_only", AsyncMock()) as shown,
        ):
            await menu_nav.present_order_pay(
                MagicMock(), self.session, self.buyer, order.id, state=state, summary="S",
                is_reseller_bot=False, reseller_owner_id=None,
            )
            markup = shown.await_args.kwargs["inline"]
            buttons = [b.callback_data for row in markup.inline_keyboard for b in row]
            self.assertEqual(buttons, [f"pay:namernd:{order.id}", f"pay:back:{order.id}"])

            order.requested_username = "ali"
            await self.session.commit()
            await menu_nav.present_order_pay(
                MagicMock(), self.session, self.buyer, order.id, state=state, summary="S",
                is_reseller_bot=False, reseller_owner_id=None,
            )
            buttons = [b.callback_data for row in shown.await_args.kwargs["inline"].inline_keyboard for b in row]
            self.assertNotIn(f"pay:namernd:{order.id}", buttons)

    async def test_an_invalid_name_keeps_the_step_open(self) -> None:
        message, state, shown = await self.enter(await self.order(self.buyer), "علی")

        shown.assert_not_awaited()
        state.set_state.assert_not_awaited()
        self.assertEqual(message.answer.await_args.args[0], naming.NAME_BAD_CHARACTERS)

    async def test_a_taken_name_keeps_the_step_open_and_says_so(self) -> None:
        await self.order(self.other, requested_username="ali")
        message, state, shown = await self.enter(await self.order(self.buyer), "ali")

        shown.assert_not_awaited()
        state.set_state.assert_not_awaited()
        self.assertEqual(message.answer.await_args.args[0], naming.NAME_TAKEN)

    async def test_a_valid_name_returns_to_the_payment_screen(self) -> None:
        order = await self.order(self.buyer)

        _message, _state, shown = await self.enter(order, "ali")

        shown.assert_awaited_once()
        summary = shown.await_args.kwargs["summary"]
        self.assertEqual(summary.count("clk_ali"), 1)
        await self.session.refresh(order)
        self.assertEqual(order.requested_username, "ali")


class RequestedUsernameMigrationTests(unittest.TestCase):
    def test_upgrade_twice_and_downgrade_keep_existing_orders(self) -> None:
        import importlib.util
        from pathlib import Path

        import sqlalchemy as sa
        from alembic.migration import MigrationContext
        from alembic.operations import Operations

        path = Path(__file__).resolve().parents[1] / "alembic/versions/0092_order_requested_username.py"
        spec = importlib.util.spec_from_file_location("requested_username_migration", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        engine = pg_sync_engine()
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "CREATE TABLE orders "
                    "(id INTEGER PRIMARY KEY, amount INTEGER, reseller_id INTEGER, status VARCHAR(32))"
                )
            )
            conn.execute(sa.text("INSERT INTO orders (id, amount) VALUES (1, 500)"))
            with Operations.context(MigrationContext.configure(conn)):
                migration.upgrade()
                migration.upgrade()
                self.assertEqual(conn.execute(sa.text("SELECT requested_username FROM orders")).scalar(), None)
                indexes = {index["name"] for index in sa.inspect(conn).get_indexes("orders")}
                self.assertTrue({"ix_orders_requested_username", "uq_orders_open_requested_username"} <= indexes)
                migration.downgrade()
                columns = {column["name"] for column in sa.inspect(conn).get_columns("orders")}
                self.assertNotIn("requested_username", columns)
                self.assertEqual(conn.execute(sa.text("SELECT amount FROM orders")).scalar(), 500)
                migration.downgrade()
        engine.dispose()
