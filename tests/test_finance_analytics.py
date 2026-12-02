"""Finance charts tab: sums and counts per bar, every filter, shop isolation, ranges and permissions."""

from __future__ import annotations

import json
import unittest
from datetime import date, datetime, timedelta, timezone
from typing import Any
from unittest.mock import patch

from pydantic import ValidationError
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import (
    Base,
    BotUser,
    Order,
    Payment,
    Plan,
    PlanCategory,
    ResellerProfile,
    ServiceCancellation,
    UserService,
)
from app.services.dashboard_trend import TEHRAN
from app.services.finance_analytics import (
    CHART_BUILDERS,
    ChartUnavailableError,
    UnknownChartError,
    chart_payload,
)
from app.services.finance_analytics_filters import ChartQuery, chart_window
from app.services.finance_analytics_options import charts_overview, customer_lookup
from app.services.finance_panel import FinanceScopeError
from tests.pgtest import pg_engine

NOW = datetime(2026, 10, 17, 12, 0, tzinfo=TEHRAN)
OWNER = {"role": "admin", "web_owner": True, "permissions": []}
SHOP_A, SHOP_B = 10, 20
SHOP_B_SECRET_AMOUNTS = ("7777", "5555", "6666", "8888")


def shop_staff(shop_id: int | None, permissions: list[str] | None = None) -> dict[str, Any]:
    perms = ["orders", "payments"] if permissions is None else permissions
    return {"role": "reseller", "bot_user_id": shop_id, "permissions": perms}


def at(days_ago: int, hour: int = 12) -> datetime:
    day = (NOW - timedelta(days=days_ago)).replace(hour=hour, minute=0, second=0, microsecond=0)
    return day.astimezone(timezone.utc)


def order(order_id: int, user_id: int, plan_id: int | None, amount: int, status: str, method: str, days_ago: int, *, shop: int | None = None, note: str | None = None) -> Order:
    return Order(
        id=order_id, user_id=user_id, plan_id=plan_id, amount=amount, status=status, payment_method=method,
        reseller_id=shop, note=note, created_at=at(days_ago),
    )


def payment(payment_id: int, user_id: int, amount: int, status: str, days_ago: int, *, order_id: int | None = None, topup_shop: int | None = None, topup: bool = False) -> Payment:
    return Payment(
        id=payment_id, order_id=order_id, user_id=user_id, amount=amount, method="card", status=status,
        is_wallet_topup=topup, wallet_shop_id=topup_shop, created_at=at(days_ago),
    )


class FinanceAnalyticsCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        self.session_factory = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.session_factory() as session:
            await self.seed(session)

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def seed(self, s: AsyncSession) -> None:
        s.add_all([
            BotUser(id=SHOP_A, telegram_id=5010, referral_code="shopa", role="reseller", full_name="Shop A"),
            BotUser(id=SHOP_B, telegram_id=5020, referral_code="shopb", role="reseller", full_name="Shop B"),
            PlanCategory(id=1, name="VIP"),
            PlanCategory(id=2, name="Basic"),
        ])
        await s.flush()
        s.add_all([
            ResellerProfile(user_id=SHOP_A),
            ResellerProfile(user_id=SHOP_B),
            Plan(id=1, name="Monthly", price=1000, category_id=1),
            Plan(id=2, name="Weekly", price=500, category_id=2),
            Plan(id=3, name="Custom", price=300),
            BotUser(id=1, telegram_id=9001, referral_code="c1", full_name="Platform buyer", username="PBuyer"),
            BotUser(id=2, telegram_id=9002, referral_code="c2", full_name="Second buyer", username="second"),
            BotUser(id=11, telegram_id=9011, referral_code="c11", full_name="Shop A buyer", reseller_id=SHOP_A),
            BotUser(id=21, telegram_id=9021, referral_code="c21", full_name="Shop B buyer", reseller_id=SHOP_B),
            BotUser(id=99, telegram_id=9099, referral_code="c99", full_name="Demo", is_demo=True),
        ])
        await s.flush()
        s.add_all([
            order(101, 1, 1, 1000, "delivered", "card", 0),
            order(102, 1, 1, 2000, "delivered", "wallet", 0, note="renew:5"),
            order(103, 2, 2, 500, "delivered", "card", 1),
            order(104, 2, 2, 700, "pending", "card", 1),
            order(105, 1, 3, 300, "cancelled", "psp", 2),
            order(106, 2, 1, 4000, "delivered", "psp", 10),
            order(107, 99, 1, 9999, "delivered", "card", 0),
            order(108, 1, 2, 800, "rejected", "card", 3),
            order(109, 2, 1, 600, "paid", "card", 0),
            order(201, 11, 1, 3000, "delivered", "card", 0, shop=SHOP_A),
            order(202, 11, 2, 1500, "delivered", "wallet", 1, shop=SHOP_A, note="svc_addon:3"),
            order(203, 11, 1, 3000, "awaiting_approval", "card", 0, shop=SHOP_A),
            order(301, 21, 1, 7777, "delivered", "card", 0, shop=SHOP_B),
            order(302, 21, 2, 5555, "cancelled", "card", 0, shop=SHOP_B),
            UserService(id=1, bot_user_id=1, plan_id=1, pg_username="svc1"),
            UserService(id=2, bot_user_id=2, plan_id=2, pg_username="svc2"),
            UserService(id=3, bot_user_id=11, plan_id=1, pg_username="svc3", shop_id=SHOP_A),
            UserService(id=4, bot_user_id=21, plan_id=1, pg_username="svc4", shop_id=SHOP_B),
        ])
        await s.flush()
        s.add_all([
            payment(1, 1, 1000, "approved", 0, order_id=101),
            payment(2, 2, 700, "pending", 1, order_id=104),
            payment(3, 2, 600, "approved", 0, order_id=109),
            payment(4, 1, 5000, "approved", 0, topup=True),
            payment(5, 2, 3000, "rejected", 0, topup=True),
            payment(6, 11, 7000, "approved", 1, topup=True, topup_shop=SHOP_A),
            payment(7, 11, 3000, "approved", 0, order_id=201),
            payment(8, 11, 3000, "pending", 0, order_id=203),
            payment(9, 21, 7777, "approved", 0, order_id=301),
            payment(10, 21, 8888, "approved", 0, topup=True, topup_shop=SHOP_B),
            ServiceCancellation(service_id=1, user_id=1, reseller_id=None, reason="r", pg_user_id=1, status="approved", refund_amount=400, created_at=at(0)),
            ServiceCancellation(service_id=2, user_id=2, reseller_id=None, reason="r", pg_user_id=2, status="pending", created_at=at(1)),
            ServiceCancellation(service_id=3, user_id=11, reseller_id=SHOP_A, reason="r", pg_user_id=3, status="approved", refund_amount=900, created_at=at(0)),
            ServiceCancellation(service_id=4, user_id=21, reseller_id=SHOP_B, reason="r", pg_user_id=4, status="approved", refund_amount=6666, created_at=at(0)),
        ])
        await s.commit()

    async def chart(self, name: str, staff: dict[str, Any] | None = None, **params: str) -> dict[str, Any]:
        async with self.session_factory() as session:
            return await chart_payload(session, staff or OWNER, name, ChartQuery.model_validate(params), now=NOW)

    async def platform(self, name: str, **params: str) -> dict[str, Any]:
        return await self.chart(name, OWNER, shop="platform", range="7", **params)


class ChartFiguresTests(FinanceAnalyticsCase):
    async def test_status_chart_counts_every_order_per_day_and_status_group(self) -> None:
        payload = await self.platform("status")
        series = {item["key"]: item["values"] for item in payload["series"]}
        self.assertEqual(len(payload["buckets"]), 7)
        self.assertEqual(payload["buckets"][-1], {"start": "2026-10-17", "end": "2026-10-17"})
        self.assertEqual(series["delivered"], [0, 0, 0, 0, 0, 1, 2], "the demo customer's order is left out")
        self.assertEqual(series["processing"], [0, 0, 0, 0, 0, 0, 1])
        self.assertEqual(series["waiting"], [0, 0, 0, 0, 0, 1, 0])
        self.assertEqual(series["cancelled"], [0, 0, 0, 0, 1, 0, 0])
        self.assertEqual(series["rejected"], [0, 0, 0, 1, 0, 0, 0])
        self.assertEqual(payload["total"], 7)

    async def test_methods_chart_sums_sales_amount_per_method(self) -> None:
        payload = await self.platform("methods")
        series = {item["key"]: item for item in payload["series"]}
        self.assertEqual([item["key"] for item in payload["series"]], ["wallet", "card"], "largest method first")
        self.assertEqual(series["card"]["values"][-2:], [500, 1000])
        self.assertEqual(series["wallet"]["total"], 2000)
        self.assertEqual(payload["unit"], "amount")

    async def test_kind_chart_tells_renewals_and_packs_from_new_purchases(self) -> None:
        platform = {item["key"]: item["total"] for item in (await self.platform("kind"))["series"]}
        self.assertEqual(platform, {"purchase": 2, "renewal": 1, "addon": 0})
        shop = {item["key"]: item["total"] for item in (await self.chart("kind", shop_staff(SHOP_A), range="7"))["series"]}
        self.assertEqual(shop, {"purchase": 1, "renewal": 0, "addon": 1})

    async def test_average_chart_divides_sales_by_sold_orders(self) -> None:
        payload = await self.platform("average")
        self.assertEqual(payload["series"][0]["values"][-2:], [500, 1500])
        self.assertEqual(payload["counts"][-2:], [1, 2])
        self.assertEqual(payload["total"], 3500 // 3)

    async def test_summary_has_orders_sales_conversion_refunds_and_topups(self) -> None:
        summary = await self.platform("summary")
        self.assertEqual(
            {key: summary[key] for key in ("orders", "delivered", "sales", "sales_count", "average", "conversion_pct", "refunds", "topups")},
            {"orders": 7, "delivered": 3, "sales": 3500, "sales_count": 3, "average": 1166, "conversion_pct": 43, "refunds": 400, "topups": 5000},
        )
        month = await self.chart("summary", OWNER, shop="platform", range="30")
        self.assertEqual(month["sales"], 7500, "the 30-day range reaches the older sale")

    async def test_cashflow_separates_direct_payments_from_wallet_topups(self) -> None:
        payload = await self.platform("cashflow")
        series = {item["key"]: item["values"][-2:] for item in payload["series"]}
        self.assertEqual(series["orders"], [500, 1000], "the wallet-paid sale is not new money")
        self.assertEqual(series["topups"], [0, 5000], "only approved top-ups count")

    async def test_ranked_plans_customers_and_categories(self) -> None:
        plans = await self.platform("plans")
        self.assertEqual([(r["label"], r["count"], r["amount"]) for r in plans["by_amount"]], [("Monthly", 2, 3000), ("Weekly", 1, 500)])
        customers = await self.platform("customers")
        self.assertEqual([(r["id"], r["label"], r["amount"]) for r in customers["by_amount"]], [(1, "Platform buyer", 3000), (2, "Second buyer", 500)])
        categories = await self.platform("categories")
        self.assertEqual([(r["label"], r["amount"]) for r in categories["rows"]], [("VIP", 3000), ("Basic", 500)])
        self.assertEqual((categories["count"], categories["amount"]), (3, 3500))

    async def test_payments_chart_compares_started_and_approved_payments(self) -> None:
        payload = await self.platform("payments")
        self.assertEqual(payload["rows"], [{"key": "card", "label": "کارت به کارت", "started": 3, "approved": 2, "rate_pct": 67}])

    async def test_refunds_chart_counts_requests_and_money_returned(self) -> None:
        payload = await self.platform("refunds")
        series = {item["key"]: item["values"][-2:] for item in payload["series"]}
        self.assertEqual(series, {"requests": [1, 1], "approved": [0, 1]})
        self.assertEqual(payload["refunds"]["total"], 400)

    async def test_the_owner_compares_every_shop_with_the_platform(self) -> None:
        payload = await self.chart("shops", OWNER, range="7", shop="platform")
        by_amount = [(r["label"], r["count"], r["amount"]) for r in payload["by_amount"]]
        self.assertEqual(by_amount, [("Shop B", 1, 7777), ("Shop A", 2, 4500), ("فروشگاه اصلی", 3, 3500)])
        self.assertEqual([r["label"] for r in payload["by_count"]], ["فروشگاه اصلی", "Shop A", "Shop B"])
        self.assertEqual(payload["ignored"], ["shop"])

    async def test_weekly_bars_add_up_the_days_of_each_week(self) -> None:
        payload = await self.chart("status", OWNER, shop="platform", start="2025-10-17", end="2026-10-17")
        delivered = next(item for item in payload["series"] if item["key"] == "delivered")
        self.assertEqual(len(delivered["values"]), 53)
        self.assertEqual(delivered["values"][-1], 3, "today and yesterday fall in the newest week")
        self.assertEqual(delivered["values"][-2], 1, "ten days ago is the week before")

    async def test_every_chart_answers_for_an_empty_range(self) -> None:
        for name in CHART_BUILDERS:
            with self.subTest(chart=name):
                payload = await self.chart(name, OWNER, start="2025-01-01", end="2025-01-31")
                self.assertFalse(payload["has_data"])

    async def test_a_failed_query_is_reported_as_unavailable_without_the_database_text(self) -> None:
        async with self.session_factory() as session:
            with patch.object(session, "execute", side_effect=OperationalError("SELECT secret", {}, Exception("db down"))):
                with self.assertRaises(ChartUnavailableError) as caught:
                    await chart_payload(session, OWNER, "status", ChartQuery(), now=NOW)
        self.assertNotIn("secret", str(caught.exception))


class ChartFilterTests(FinanceAnalyticsCase):
    async def summary(self, **params: str) -> tuple[int, int]:
        payload = await self.platform("summary", **params)
        return payload["orders"], payload["sales"]

    async def test_each_filter_narrows_the_orders(self) -> None:
        self.assertEqual(await self.summary(plan="1"), (3, 3000))
        self.assertEqual(await self.summary(cat="2"), (3, 500))
        self.assertEqual(await self.summary(method="card"), (5, 1500))
        self.assertEqual(await self.summary(status="waiting"), (1, 700), "a picked status is what the money counts")
        self.assertEqual(await self.summary(plan="1", method="wallet"), (1, 2000))

    async def test_customer_filter_takes_a_telegram_id_or_a_username(self) -> None:
        self.assertEqual(await self.summary(customer="9002"), (3, 500))
        self.assertEqual(await self.summary(customer="۹۰۰۲"), (3, 500), "Persian digits name the same customer")
        self.assertEqual(await self.summary(customer="@pbuyer"), (4, 3000), "usernames match without case")
        self.assertEqual(await self.summary(customer="nobody here"), (0, 0))

    async def test_status_filter_keeps_only_that_series(self) -> None:
        payload = await self.platform("status", status="cancelled")
        self.assertEqual([item["key"] for item in payload["series"]], ["cancelled"])
        self.assertEqual(payload["total"], 1)

    async def test_plan_and_customer_filters_reach_refunds_and_topups(self) -> None:
        self.assertEqual((await self.platform("refunds", plan="2"))["refunds"]["total"], 0)
        self.assertEqual((await self.platform("refunds", customer="9001"))["refunds"]["total"], 400)
        cashflow = await self.platform("cashflow", customer="9002")
        self.assertEqual({item["key"]: item["total"] for item in cashflow["series"]}, {"orders": 500, "topups": 0})
        self.assertEqual(cashflow["ignored"], ["cat", "plan", "status"])


class ChartShopIsolationTests(FinanceAnalyticsCase):
    async def test_a_shop_sees_only_its_own_orders_in_every_chart(self) -> None:
        staff = shop_staff(SHOP_A)
        for name in sorted(set(CHART_BUILDERS) - {"shops"}):
            with self.subTest(chart=name):
                text = json.dumps(await self.chart(name, staff, range="30"), ensure_ascii=False)
                for amount in SHOP_B_SECRET_AMOUNTS:
                    self.assertNotIn(amount, text)
                self.assertNotIn("Shop B buyer", text)
                self.assertNotIn("Platform buyer", text)
        summary = await self.chart("summary", staff, range="7")
        self.assertEqual((summary["orders"], summary["sales"], summary["refunds"], summary["topups"]), (3, 4500, 900, 7000))

    async def test_a_shop_cannot_pick_another_shop_or_compare_shops(self) -> None:
        for shop in ("20", "all", "platform"):
            with self.subTest(shop=shop), self.assertRaises(PermissionError):
                await self.chart("summary", shop_staff(SHOP_A), shop=shop)
        with self.assertRaises(PermissionError):
            await self.chart("shops", shop_staff(SHOP_A))

    async def test_another_shops_customer_finds_nothing(self) -> None:
        summary = await self.chart("summary", shop_staff(SHOP_A), range="7", customer="9021")
        self.assertEqual((summary["orders"], summary["sales"]), (0, 0))
        async with self.session_factory() as session:
            self.assertFalse((await customer_lookup(session, shop_staff(SHOP_A), "9021"))["found"])
            own = await customer_lookup(session, shop_staff(SHOP_A), "@")
            self.assertEqual(own, {"found": False, "valid": True})
            found = await customer_lookup(session, shop_staff(SHOP_A), "9011")
            self.assertEqual((found["found"], found["name"]), (True, "Shop A buyer"))
            self.assertTrue((await customer_lookup(session, OWNER, "9021"))["found"])

    async def test_staff_without_a_shop_are_refused(self) -> None:
        with self.assertRaises(FinanceScopeError):
            await self.chart("summary", shop_staff(None))

    async def test_the_owner_filters_by_one_shop_the_platform_or_all(self) -> None:
        self.assertEqual((await self.chart("summary", OWNER, range="7", shop="10"))["sales"], 4500)
        self.assertEqual((await self.chart("summary", OWNER, range="7", shop="20"))["sales"], 7777)
        self.assertEqual((await self.chart("summary", OWNER, range="7", shop="platform"))["sales"], 3500)
        self.assertEqual((await self.chart("summary", OWNER, range="7"))["sales"], 3500 + 4500 + 7777)
        with self.assertRaises(ValueError):
            await self.chart("summary", OWNER, shop="999")

    async def test_overview_offers_shops_to_the_owner_only_and_a_shop_its_own_plans(self) -> None:
        async with self.session_factory() as session:
            owner = await charts_overview(session, OWNER, now=NOW)
            shop = await charts_overview(session, shop_staff(SHOP_A, ["orders"]), now=NOW)
        self.assertEqual([s["label"] for s in owner["shops"]], ["Shop A", "Shop B"])
        self.assertTrue(owner["owner_view"])
        self.assertIn("shops", owner["charts"])
        self.assertEqual(shop["shops"], [])
        self.assertEqual({p["label"] for p in shop["plans"]}, {"Monthly", "Weekly"}, "plans sold in the shop only")
        self.assertNotIn("cashflow", shop["charts"])
        self.assertNotIn("shops", shop["charts"])


class ChartAccessTests(FinanceAnalyticsCase):
    async def test_missing_finance_permission_is_refused(self) -> None:
        for name in ("summary", "status", "plans"):
            with self.subTest(chart=name), self.assertRaises(PermissionError):
                await self.chart(name, shop_staff(SHOP_A, ["tickets"]))
        async with self.session_factory() as session:
            with self.assertRaises(PermissionError):
                await charts_overview(session, shop_staff(SHOP_A, ["tickets"]))
            with self.assertRaises(PermissionError):
                await customer_lookup(session, shop_staff(SHOP_A, ["tickets"]), "9011")

    async def test_payment_charts_need_the_payments_permission(self) -> None:
        orders_only = shop_staff(SHOP_A, ["orders"])
        for name in ("cashflow", "payments"):
            with self.subTest(chart=name), self.assertRaises(PermissionError):
                await self.chart(name, orders_only)
        self.assertIsNone((await self.chart("summary", orders_only, range="7"))["topups"])

    async def test_unknown_chart_is_refused(self) -> None:
        with self.assertRaises(UnknownChartError):
            await self.chart("secrets")


class ChartRangeTests(unittest.TestCase):
    def window(self, **params: Any) -> Any:
        return chart_window(ChartQuery.model_validate(params), now=NOW)

    def test_presets_end_today(self) -> None:
        for days in ("7", "30", "90"):
            with self.subTest(days=days):
                window = self.window(range=days)
                self.assertEqual((window.last_day, window.span_days, window.step_days, window.bucket_count), (date(2026, 10, 17), int(days), 1, int(days)))
        self.assertEqual(self.window().span_days, 30)
        year = self.window(range="365")
        self.assertEqual((year.first_day, year.step_days, year.bucket_count), (date(2025, 10, 18), 7, 53))

    def test_long_custom_ranges_are_drawn_per_week(self) -> None:
        window = self.window(start="2025-10-17", end="2026-10-17")
        self.assertEqual((window.span_days, window.step_days, window.bucket_count), (366, 7, 53))
        buckets = window.buckets()
        self.assertEqual(buckets[-1], {"start": "2026-10-11", "end": "2026-10-17"}, "the newest bar is a whole week")
        self.assertEqual(buckets[0], {"start": "2025-10-17", "end": "2025-10-18"})
        self.assertEqual((window.bucket_index(date(2025, 10, 18)), window.bucket_index(date(2025, 10, 19))), (0, 1))

    def test_bad_ranges_are_refused(self) -> None:
        bad = [
            {"start": "2025-10-16", "end": "2026-10-17"},
            {"start": "2026-10-10", "end": "2026-10-18"},
            {"start": "2026-10-10", "end": "2026-10-01"},
            {"start": "2026-10-10"},
            {"start": "2026-02-30", "end": "2026-03-01"},
        ]
        for params in bad:
            with self.subTest(params=params), self.assertRaises(ValueError):
                self.window(**params)

    def test_bad_parameters_are_refused(self) -> None:
        bad = [
            {"range": "45"}, {"range": "true"}, {"range": True}, {"range": "nan"}, {"range": 7.0}, {"range": "-7"},
            {"plan": "-1"}, {"plan": "0"}, {"plan": "true"}, {"plan": "nan"}, {"plan": "1.5"}, {"plan": "9999999999"},
            {"cat": "2147483648"}, {"shop": "-3"}, {"shop": "3 OR 1=1"}, {"method": "cash"}, {"status": "paid"},
            {"start": "17-10-2026"}, {"customer": "x" * 65},
        ]
        for params in bad:
            with self.subTest(params=params), self.assertRaises(ValidationError):
                ChartQuery.model_validate(params)
