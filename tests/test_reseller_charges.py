"""Shop charges: a shop pays the Owner's discounted price once per order, before the panel call.

Covers the ledger (reserve, settle, refund, review, retry), the discount percent (fixed, levels,
Jalali month), and the charge around new-service, renewal and add-on delivery.
"""

from __future__ import annotations

import asyncio
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db import Base
from app.db.models import (
    BotUser,
    Order,
    OrderStatus,
    Plan,
    ResellerDiscountLevel,
    ResellerOrderCharge,
    ResellerPlanTerm,
    ResellerProfile,
    ServiceAddonPack,
    UserService,
    WalletTransaction,
)
from app.services.jalali_month import month_key
from app.services.pasarguard import PasarGuardError
from app.services.reseller_charge_gate import (
    ShopChargePending,
    new_order_subject,
    precheck_shop_sale,
    renewal_subject,
)
from app.services.reseller_charges import (
    KIND_NEW,
    ChargeSubject,
    ResellerWalletShortfall,
    refund_charge,
    reserve_charge,
    resolve_review_charge,
    review_charge,
    settle_charge,
)
from app.services.reseller_pricing import discount_standing, reseller_cost
from tests.pgtest import pg_engine

SHOP_A, SHOP_B, CUSTOMER = 5, 6, 9
OWNER_PLAN, OTHER_PLAN, SHOP_PLAN, TRIAL_PLAN = 31, 32, 33, 34
PACK = 41
SERVICE = 51


def _panel(**overrides) -> SimpleNamespace:
    calls = {
        "create_user": AsyncMock(return_value={"id": 901, "username": "svc", "subscription_url": "https://x/sub/a"}),
        "get_user_by_id": AsyncMock(return_value={
            "id": 700, "status": "active", "data_limit": 10 * 1024**3, "expire": 2_000_000_000, "used_traffic": 0,
        }),
        "modify_user_by_id": AsyncMock(return_value={"id": 700, "status": "active"}),
        "delete_user_by_id": AsyncMock(),
        "reset_user_by_id": AsyncMock(),
    }
    calls.update(overrides)
    return SimpleNamespace(**calls)


class _ShopDb(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.Session() as session:
            session.add_all([
                BotUser(id=SHOP_A, telegram_id=1005, referral_code="a", role="reseller", wallet_balance=100_000),
                BotUser(id=SHOP_B, telegram_id=1006, referral_code="b", role="reseller", wallet_balance=100_000),
                BotUser(id=CUSTOMER, telegram_id=1009, referral_code="c", role="user", reseller_id=SHOP_A),
            ])
            await session.flush()
            session.add_all([
                ResellerProfile(user_id=SHOP_A, discount_mode="fixed", discount_percent=20),
                ResellerProfile(user_id=SHOP_B, discount_mode="level", plan_scope="selected"),
                Plan(id=OWNER_PLAN, name="owner", price=10_000, duration_days=30, data_limit_gb=10, pg_group_ids="1"),
                Plan(id=OTHER_PLAN, name="owner 2", price=20_000, duration_days=30, data_limit_gb=20, pg_group_ids="1"),
                Plan(id=SHOP_PLAN, name="old shop plan", price=5_000, owner_reseller_id=SHOP_A, is_active=False),
                ServiceAddonPack(id=PACK, name="5 GB", kind="volume", amount=5, price=3_000),
            ])
            await session.flush()
            session.add(UserService(
                id=SERVICE, bot_user_id=CUSTOMER, plan_id=OWNER_PLAN, pg_user_id=700, pg_username="svc",
                remark="order:999", shop_id=SHOP_A,
            ))
            await session.commit()
        alerts = patch("app.services.reseller_charge_gate.schedule_sales_blocked_alert")
        self.alert = alerts.start()
        self.addCleanup(alerts.stop)

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def balance(self, user_id: int) -> int:
        async with self.Session() as session:
            return int((await session.get(BotUser, user_id)).wallet_balance)

    async def charges(self) -> list[ResellerOrderCharge]:
        async with self.Session() as session:
            return list(await session.scalars(select(ResellerOrderCharge).order_by(ResellerOrderCharge.id)))

    async def add_order(self, order_id: int, *, shop: int | None = SHOP_A, plan: int = OWNER_PLAN, **extra) -> None:
        async with self.Session() as session:
            session.add(Order(
                id=order_id, user_id=CUSTOMER, plan_id=plan, reseller_id=shop, amount=12_000,
                status=OrderStatus.PAID.value, **extra,
            ))
            await session.commit()

    async def set_shop(self, shop: int, **values) -> None:
        async with self.Session() as session:
            profile = await session.scalar(select(ResellerProfile).where(ResellerProfile.user_id == shop))
            for key, value in values.items():
                setattr(profile, key, value)
            await session.commit()


def _subject(amount: int = 10_000) -> ChargeSubject:
    return ChargeSubject(KIND_NEW, amount, plan_id=OWNER_PLAN)


class LedgerTests(_ShopDb):
    async def reserve(self, order_id: int, shop: int = SHOP_A, amount: int = 10_000) -> ResellerOrderCharge:
        async with self.Session() as session:
            return await reserve_charge(session, order_id=order_id, reseller_id=shop, subject=_subject(amount))

    async def test_cost_is_floored_integer_toman(self) -> None:
        self.assertEqual(reseller_cost(9_999, 15), 8_499)
        self.assertEqual(reseller_cost(10_000, 100), 0)
        for bad in (True, -1, 1.5):
            with self.assertRaises(ValueError):
                reseller_cost(bad, 10)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            reseller_cost(100, 101)

    async def test_fixed_mode_debits_the_discounted_price_once_for_a_repeated_reservation(self) -> None:
        await self.add_order(1)
        first = await self.reserve(1)
        second = await self.reserve(1)
        self.assertEqual(first.id, second.id)
        self.assertEqual((first.list_amount, first.percent, first.charged_amount), (10_000, 20, 8_000))
        self.assertEqual(await self.balance(SHOP_A), 92_000)
        async with self.Session() as session:
            keys = list(await session.scalars(select(WalletTransaction.idempotency_key)))
        self.assertEqual(keys, ["reseller-charge:1"])

    async def test_concurrent_reservations_of_one_order_debit_once(self) -> None:
        await self.add_order(1)
        results = await asyncio.gather(self.reserve(1), self.reserve(1), self.reserve(1))
        self.assertEqual(len({charge.id for charge in results}), 1)
        self.assertEqual(await self.balance(SHOP_A), 92_000)
        self.assertEqual(len(await self.charges()), 1)

    async def test_shortfall_writes_nothing_and_keeps_the_wallet(self) -> None:
        await self.add_order(1)
        async with self.Session() as session:
            shop = await session.get(BotUser, SHOP_A)
            shop.wallet_balance = 7_999
            await session.commit()
        with self.assertRaises(ResellerWalletShortfall):
            await self.reserve(1)
        self.assertEqual(await self.balance(SHOP_A), 7_999)
        self.assertEqual(await self.charges(), [])

    async def test_settle_and_refund_move_money_once(self) -> None:
        await self.add_order(1)
        await self.add_order(2)
        await self.reserve(1)
        await self.reserve(2)
        async with self.Session() as session:
            self.assertTrue(await settle_charge(session, 1))
            self.assertFalse(await settle_charge(session, 1))
            self.assertFalse(await refund_charge(session, 1, reason="x"))
            self.assertTrue(await refund_charge(session, 2, reason="x"))
            self.assertFalse(await refund_charge(session, 2, reason="x"))
        self.assertEqual(await self.balance(SHOP_A), 92_000)
        self.assertEqual([c.status for c in await self.charges()], ["settled", "refunded"])

    async def test_review_is_never_refunded_by_delivery_and_the_owner_resolves_it_once(self) -> None:
        await self.add_order(1)
        charge = await self.reserve(1)
        async with self.Session() as session:
            self.assertTrue(await review_charge(session, 1))
            self.assertFalse(await refund_charge(session, 1, reason="x"))
            self.assertTrue(await resolve_review_charge(session, charge.id, applied=False))
            self.assertFalse(await resolve_review_charge(session, charge.id, applied=False))
        self.assertEqual(await self.balance(SHOP_A), 100_000)

    async def test_a_refunded_charge_is_taken_again_as_the_next_attempt(self) -> None:
        await self.add_order(1)
        await self.reserve(1)
        async with self.Session() as session:
            await refund_charge(session, 1, reason="x")
        again = await self.reserve(1)
        self.assertEqual((again.attempt, again.status, again.wallet_idempotency_key), (2, "reserved", "reseller-charge:1#2"))
        self.assertEqual(await self.balance(SHOP_A), 92_000)


class LevelTests(_ShopDb):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        async with self.Session() as session:
            session.add_all([
                ResellerDiscountLevel(title="bronze", min_monthly_amount=0, discount_percent=5),
                ResellerDiscountLevel(title="silver", min_monthly_amount=15_000, discount_percent=10),
            ])
            await session.commit()
        await self.set_shop(SHOP_A, discount_mode="level")

    async def standing(self, now: datetime | None = None):
        async with self.Session() as session:
            profile = await session.scalar(select(ResellerProfile).where(ResellerProfile.user_id == SHOP_A))
            return await discount_standing(session, profile, now=now)

    async def deliver_charge(self, order_id: int) -> ResellerOrderCharge:
        await self.add_order(order_id)
        async with self.Session() as session:
            charge = await reserve_charge(session, order_id=order_id, reseller_id=SHOP_A, subject=_subject())
            await settle_charge(session, order_id)
            return charge

    async def test_crossing_a_threshold_changes_the_percent_of_the_next_order_only(self) -> None:
        first = await self.deliver_charge(1)
        second = await self.deliver_charge(2)
        third = await self.deliver_charge(3)
        self.assertEqual([first.percent, second.percent, third.percent], [5, 5, 10])
        standing = await self.standing()
        self.assertEqual((standing.monthly_total, standing.level_title, standing.next_level_min), (30_000, "silver", None))

    async def test_reserved_and_refunded_charges_do_not_count(self) -> None:
        await self.add_order(1)
        async with self.Session() as session:
            await reserve_charge(session, order_id=1, reseller_id=SHOP_A, subject=_subject(50_000))
        standing = await self.standing()
        self.assertEqual((standing.monthly_total, standing.percent, standing.next_level_min), (0, 5, 15_000))

    async def test_a_new_jalali_month_starts_from_zero(self) -> None:
        await self.deliver_charge(1)
        await self.deliver_charge(2)
        async with self.Session() as session:
            charges = list(await session.scalars(select(ResellerOrderCharge)))
            for charge in charges:
                charge.month_key = "1405-07"
            await session.commit()
        # 1 Aban 1405 00:00 Tehran = 2026-10-22 20:30 UTC.
        late_mehr = await self.standing(datetime(2026, 10, 22, 20, 29, tzinfo=timezone.utc))
        early_aban = await self.standing(datetime(2026, 10, 22, 20, 31, tzinfo=timezone.utc))
        self.assertEqual((late_mehr.month_key, late_mehr.percent), ("1405-07", 10))
        self.assertEqual((early_aban.month_key, early_aban.percent, early_aban.monthly_total), ("1405-08", 5, 0))

    async def test_no_level_reached_means_no_discount(self) -> None:
        async with self.Session() as session:
            level = await session.scalar(select(ResellerDiscountLevel).where(ResellerDiscountLevel.title == "bronze"))
            await session.delete(level)
            await session.commit()
        self.assertEqual((await self.standing()).percent, 0)


class CheckoutPrecheckTests(_ShopDb):
    async def test_out_of_scope_plan_is_refused_for_a_selected_scope_shop(self) -> None:
        async with self.Session() as session:
            with self.assertRaises(ValueError):
                await renewal_subject(session, SHOP_B, await session.get(Plan, OWNER_PLAN))
            session.add(ResellerPlanTerm(reseller_id=SHOP_B, plan_id=OWNER_PLAN, owner_selected=True))
            await session.commit()
            subject = await renewal_subject(session, SHOP_B, await session.get(Plan, OWNER_PLAN))
            self.assertEqual(subject.list_amount, 10_000)
            with self.assertRaises(ValueError):
                await renewal_subject(session, SHOP_B, await session.get(Plan, OTHER_PLAN))
            with self.assertRaises(ValueError):
                await renewal_subject(session, SHOP_A, await session.get(Plan, SHOP_PLAN))

    async def test_a_short_wallet_refuses_the_sale_and_alerts_the_shop(self) -> None:
        async with self.Session() as session:
            (await session.get(BotUser, SHOP_A)).wallet_balance = 100
            await session.commit()
            with self.assertRaises(ValueError):
                await precheck_shop_sale(session, SHOP_A, _subject())
        self.alert.assert_called_once_with(SHOP_A)

    async def test_the_platform_is_never_checked(self) -> None:
        async with self.Session() as session:
            await precheck_shop_sale(session, None, _subject(10**9))
        self.alert.assert_not_called()

    async def test_the_owner_trial_plan_follows_the_shop_scope_and_costs_the_shop_nothing(self) -> None:
        from app.services.orders import list_active_plans

        async with self.Session() as session:
            session.add(Plan(id=TRIAL_PLAN, name="trial", price=0, duration_days=1, data_limit_gb=1, is_trial=True))
            await session.commit()
            trial = await session.get(Plan, TRIAL_PLAN)
            subject = await new_order_subject(session, SHOP_A, trial)
            self.assertEqual(subject.list_amount, 0)
            with self.assertRaises(ValueError):
                await new_order_subject(session, SHOP_B, trial)
            self.assertNotIn(TRIAL_PLAN, {plan.id for plan in await list_active_plans(session, reseller_id=SHOP_B)})
            session.add(ResellerPlanTerm(reseller_id=SHOP_B, plan_id=TRIAL_PLAN, owner_selected=True))
            await session.commit()
            self.assertIn(TRIAL_PLAN, {plan.id for plan in await list_active_plans(session, reseller_id=SHOP_B)})
            await precheck_shop_sale(session, SHOP_B, subject)
        self.alert.assert_not_called()


class NewServiceDeliveryTests(_ShopDb):
    async def deliver(self, order_id: int, panel: SimpleNamespace):
        from app.services.orders import DeliveryAttempt, deliver_order

        attempt = DeliveryAttempt()
        async with self.Session() as session:
            order = await session.get(Order, order_id)
            with (
                patch("app.services.orders.get_pg", return_value=panel),
                patch("app.services.loyalty.on_order_delivered", AsyncMock()),
            ):
                return await deliver_order(session, order, attempt=attempt), attempt

    async def order_status(self, order_id: int) -> str:
        async with self.Session() as session:
            return (await session.get(Order, order_id)).status

    async def test_a_shop_delivery_is_charged_and_settled_once(self) -> None:
        await self.add_order(1)
        panel = _panel()
        order, _ = await self.deliver(1, panel)
        self.assertEqual(order.status, OrderStatus.DELIVERED.value)
        await self.deliver(1, panel)
        panel.create_user.assert_awaited_once()
        self.assertEqual([(c.status, c.charged_amount) for c in await self.charges()], [("settled", 8_000)])
        self.assertEqual(await self.balance(SHOP_A), 92_000)

    async def test_a_platform_delivery_is_never_charged(self) -> None:
        await self.add_order(1, shop=None)
        await self.deliver(1, _panel())
        self.assertEqual(await self.charges(), [])
        self.assertEqual(await self.balance(SHOP_A), 100_000)

    async def test_a_short_wallet_makes_no_panel_call_and_keeps_the_order_paid(self) -> None:
        await self.add_order(1)
        async with self.Session() as session:
            (await session.get(BotUser, SHOP_A)).wallet_balance = 10
            await session.commit()
        panel = _panel()
        with self.assertRaises(ShopChargePending):
            await self.deliver(1, panel)
        panel.create_user.assert_not_awaited()
        self.assertEqual(await self.order_status(1), OrderStatus.PAID.value)
        self.assertEqual(await self.charges(), [])
        self.alert.assert_called_with(SHOP_A)
        # After a top-up the same paid order is delivered.
        async with self.Session() as session:
            (await session.get(BotUser, SHOP_A)).wallet_balance = 100_000
            await session.commit()
        order, _ = await self.deliver(1, panel)
        self.assertEqual(order.status, OrderStatus.DELIVERED.value)

    async def test_a_definite_panel_refusal_refunds_once(self) -> None:
        await self.add_order(1)
        refusing = _panel(create_user=AsyncMock(side_effect=PasarGuardError("bad", status_code=422)))
        with self.assertRaises(PasarGuardError):
            await self.deliver(1, refusing)
        self.assertEqual([c.status for c in await self.charges()], ["refunded"])
        self.assertEqual(await self.balance(SHOP_A), 100_000)
        async with self.Session() as session:
            refunds = list(await session.scalars(
                select(WalletTransaction).where(WalletTransaction.idempotency_key == "reseller-refund:1")
            ))
        self.assertEqual(len(refunds), 1)

    async def test_an_unknown_outcome_goes_to_review_and_the_retry_reuses_the_charge(self) -> None:
        await self.add_order(1)
        lost = _panel(create_user=AsyncMock(side_effect=httpx.ReadTimeout("lost")))
        with self.assertRaises(httpx.ReadTimeout):
            await self.deliver(1, lost)
        self.assertEqual([c.status for c in await self.charges()], ["review"])
        self.assertEqual(await self.balance(SHOP_A), 92_000)
        order, _attempt = await self.deliver(1, _panel())
        self.assertEqual(order.status, OrderStatus.DELIVERED.value)
        self.assertEqual([c.status for c in await self.charges()], ["settled"])
        self.assertEqual(await self.balance(SHOP_A), 92_000)

    async def test_an_out_of_scope_plan_never_reaches_the_panel(self) -> None:
        await self.add_order(1, shop=SHOP_B)
        panel = _panel()
        with self.assertRaises(ValueError):
            await self.deliver(1, panel)
        panel.create_user.assert_not_awaited()
        self.assertEqual(await self.charges(), [])
        self.assertEqual(await self.balance(SHOP_B), 100_000)

    async def test_a_wholesale_order_is_charged_for_every_service(self) -> None:
        await self.add_order(1, quantity=3)
        panel = _panel(create_user=AsyncMock(side_effect=[
            {"id": 901 + i, "username": f"s{i}", "subscription_url": f"https://x/sub/{i}"} for i in range(3)
        ]))
        await self.deliver(1, panel)
        self.assertEqual([(c.list_amount, c.charged_amount, c.quantity) for c in await self.charges()], [(30_000, 24_000, 3)])


class RenewalAndAddonChargeTests(_ShopDb):
    async def test_a_renewal_is_charged_before_the_panel_write_and_settled(self) -> None:
        from app.services.orders import apply_renewal

        await self.add_order(1, note=f"renew:{SERVICE}", service_id=SERVICE)
        panel = _panel()
        async with self.Session() as session:
            order = await session.get(Order, 1)
            with patch("app.services.orders.get_pg", return_value=panel), \
                    patch("app.services.loyalty.on_order_delivered", AsyncMock()):
                done = await apply_renewal(
                    session, order, await session.get(UserService, SERVICE), await session.get(Plan, OWNER_PLAN)
                )
        self.assertEqual(done.status, OrderStatus.DELIVERED.value)
        self.assertEqual([(c.kind, c.status, c.charged_amount) for c in await self.charges()], [("renew", "settled", 8_000)])

    async def test_a_renewal_the_shop_cannot_pay_never_writes_to_the_panel(self) -> None:
        from app.services.orders import apply_renewal

        await self.add_order(1, note=f"renew:{SERVICE}", service_id=SERVICE)
        async with self.Session() as session:
            (await session.get(BotUser, SHOP_A)).wallet_balance = 0
            await session.commit()
        panel = _panel()
        async with self.Session() as session:
            order = await session.get(Order, 1)
            with patch("app.services.orders.get_pg", return_value=panel), self.assertRaises(ShopChargePending):
                await apply_renewal(
                    session, order, await session.get(UserService, SERVICE), await session.get(Plan, OWNER_PLAN)
                )
        panel.modify_user_by_id.assert_not_awaited()
        async with self.Session() as session:
            order = await session.get(Order, 1)
            self.assertEqual((order.status, order.service_mutation_pending), (OrderStatus.PAID.value, False))

    async def test_a_refused_reset_after_a_legacy_renewal_write_keeps_the_charge_for_review(self) -> None:
        from app.services.orders import apply_renewal

        await self.add_order(1, note=f"renew:{SERVICE}", service_id=SERVICE)
        panel = _panel(reset_user_by_id=AsyncMock(side_effect=PasarGuardError("gone", status_code=404)))
        async with self.Session() as session:
            order = await session.get(Order, 1)
            with patch("app.services.orders.get_pg", return_value=panel), self.assertRaises(PasarGuardError):
                await apply_renewal(
                    session, order, await session.get(UserService, SERVICE), await session.get(Plan, OWNER_PLAN),
                    reset_traffic=True,
                )
        panel.modify_user_by_id.assert_awaited()
        self.assertEqual([(c.status, c.charged_amount) for c in await self.charges()], [("review", 8_000)])
        self.assertEqual(await self.balance(SHOP_A), 92_000)

    async def test_an_addon_is_charged_at_the_owner_pack_price(self) -> None:
        from app.services.service_addons import apply_service_addon, format_addon_note

        note = format_addon_note(PACK, SERVICE, kind="volume", amount=5)
        await self.add_order(1, note=note, service_id=SERVICE)
        panel = _panel()
        async with self.Session() as session:
            order = await session.get(Order, 1)
            with patch("app.services.pasarguard.get_pg", return_value=panel):
                done = await apply_service_addon(session, order)
        self.assertEqual(done.status, OrderStatus.DELIVERED.value)
        self.assertEqual([(c.kind, c.status, c.list_amount, c.charged_amount) for c in await self.charges()],
                         [("addon", "settled", 3_000, 2_400)])
        self.assertEqual(await self.balance(SHOP_A), 97_600)


class JalaliMonthTests(unittest.TestCase):
    def test_month_edges_in_tehran(self) -> None:
        from app.services.jalali_month import jalali_month_bounds, jalali_to_gregorian

        # Esfand 1403 is a leap Esfand (30 days): 1404-01-01 is 2025-03-21.
        self.assertEqual(jalali_to_gregorian(1403, 12, 30), (2025, 3, 20))
        self.assertEqual(jalali_to_gregorian(1404, 1, 1), (2025, 3, 21))
        start, end = jalali_month_bounds(datetime(2025, 3, 20, 12, tzinfo=timezone.utc))
        self.assertEqual((start, end), (
            datetime(2025, 2, 18, 20, 30, tzinfo=timezone.utc), datetime(2025, 3, 20, 20, 30, tzinfo=timezone.utc),
        ))
        # Tehran midnight, not UTC midnight, starts Farvardin.
        self.assertEqual(month_key(datetime(2025, 3, 20, 20, 29, tzinfo=timezone.utc)), "1403-12")
        self.assertEqual(month_key(datetime(2025, 3, 20, 20, 30, tzinfo=timezone.utc)), "1404-01")
        with self.assertRaises(ValueError):
            month_key(datetime(2025, 3, 20))

    def test_conversion_round_trips_for_decades(self) -> None:
        from datetime import date, timedelta

        from app.services.daily_report import gregorian_to_jalali
        from app.services.jalali_month import jalali_to_gregorian

        day = date(2000, 1, 1)
        for offset in range(0, 40 * 366, 7):
            current = day + timedelta(days=offset)
            jalali = gregorian_to_jalali(current.year, current.month, current.day)
            self.assertEqual(jalali_to_gregorian(*jalali), (current.year, current.month, current.day))


if __name__ == "__main__":
    unittest.main()
