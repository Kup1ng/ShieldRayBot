"""A service is renewed only onto plans of its own type (category), whichever path asks.

The type is the category of the plan the service was sold on; a service without a known plan has no
type to match and keeps every renewable plan. Shop scope, ownership and the plan checks still apply.
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.miniapp_pages import register_miniapp_pages
from app.db.models import (
    Base, BotUser, Order, Plan, PlanCategory, ResellerPlanTerm, ResellerProfile, UserService,
)
from app.services.orders import renew_service_with_plan
from app.services.service_renewals import RENEWAL_TYPE_MISMATCH, renewal_terms, validate_renewal_selection
from tests.pgtest import pg_engine

SHOP = 900
WALLET = 10_000
PLATFORM_SERVICE, UNCATEGORIZED_SERVICE, UNKNOWN_SERVICE, RETIRED_PLAN_SERVICE, SHOP_SERVICE, OTHER_CUSTOMER_SERVICE = (
    70, 71, 72, 73, 74, 75,
)


class SameTypeRenewalTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.addAsyncCleanup(self.engine.dispose)
        self.session = async_sessionmaker(self.engine, expire_on_commit=False)()
        self.addAsyncCleanup(self.session.close)
        self.user = BotUser(id=1, telegram_id=100, referral_code="u1", role="user", wallet_balance=WALLET)
        self.session.add_all([
            self.user,
            BotUser(id=2, telegram_id=200, referral_code="u2", role="user"),
            BotUser(id=SHOP, telegram_id=9000, referral_code="shop", role="reseller"),
            PlanCategory(id=10, name="اقتصادی", audience="users"),
            PlanCategory(id=11, name="ویژه", audience="users"),
        ])
        await self.session.flush()
        self.session.add_all([
            Plan(id=1, name="ماهانه ۵۰", price=100, data_limit_gb=50, duration_days=30, category_id=10, is_active=True),
            Plan(id=2, name="ماهانه ۲۰", price=80, data_limit_gb=20, duration_days=30, category_id=10, is_active=True),
            Plan(id=3, name="سه‌ماهه", price=300, data_limit_gb=200, duration_days=90, category_id=10, is_active=True),
            Plan(id=4, name="ویژه", price=120, data_limit_gb=50, duration_days=30, category_id=11, is_active=True),
            Plan(id=5, name="بدون دسته", price=90, data_limit_gb=40, duration_days=30, is_active=True),
            Plan(id=6, name="قدیمی", price=70, data_limit_gb=10, duration_days=30, category_id=10, is_active=False),
            Plan(id=7, name="تست", price=0, data_limit_gb=1, duration_days=1, category_id=10, is_active=True, is_trial=True),
            Plan(id=8, name="بدون دسته ۲", price=60, data_limit_gb=10, duration_days=30, is_active=True),
            ResellerProfile(user_id=SHOP, plan_scope="selected"),
        ])
        await self.session.flush()
        self.session.add_all([
            ResellerPlanTerm(reseller_id=SHOP, plan_id=1, owner_selected=True),
            ResellerPlanTerm(reseller_id=SHOP, plan_id=2, owner_selected=True),
            ResellerPlanTerm(reseller_id=SHOP, plan_id=4, owner_selected=True),
            self._service(PLATFORM_SERVICE, plan_id=1),
            self._service(UNCATEGORIZED_SERVICE, plan_id=5),
            self._service(UNKNOWN_SERVICE, plan_id=None),
            self._service(RETIRED_PLAN_SERVICE, plan_id=6),
            self._service(SHOP_SERVICE, plan_id=1, shop_id=SHOP),
            self._service(OTHER_CUSTOMER_SERVICE, plan_id=1, user_id=2),
        ])
        await self.session.commit()

    @staticmethod
    def _service(service_id: int, *, plan_id: int | None, shop_id: int | None = None, user_id: int = 1) -> UserService:
        return UserService(
            id=service_id, bot_user_id=user_id, plan_id=plan_id, shop_id=shop_id,
            pg_user_id=service_id, pg_username=f"svc{service_id}",
        )

    async def validate(self, service_id: int, plan_id: int, *, shop_id: int | None = None, user_id: int = 1) -> dict:
        return await validate_renewal_selection(
            self.session, user_id=user_id, service=await self.session.get(UserService, service_id),
            plan=await self.session.get(Plan, plan_id), shop_id=shop_id,
        )

    async def assertRefusedAsAnotherType(self, service_id: int, plan_id: int) -> None:
        with self.assertRaises(ValueError) as caught:
            await self.validate(service_id, plan_id)
        self.assertEqual(str(caught.exception), RENEWAL_TYPE_MISMATCH)

    async def test_plans_of_the_same_category_are_accepted_including_the_current_one(self) -> None:
        for plan_id in (1, 2, 3):
            with self.subTest(plan_id=plan_id):
                terms = await self.validate(PLATFORM_SERVICE, plan_id)
                self.assertEqual(terms["duration_seconds"], (await self.session.get(Plan, plan_id)).duration_days * 86400)

    async def test_a_plan_of_another_category_is_refused(self) -> None:
        await self.assertRefusedAsAnotherType(PLATFORM_SERVICE, 4)

    async def test_a_plan_without_a_category_is_another_type_than_a_categorized_service(self) -> None:
        await self.assertRefusedAsAnotherType(PLATFORM_SERVICE, 5)

    async def test_an_uncategorized_service_matches_only_uncategorized_plans(self) -> None:
        for plan_id in (5, 8):
            with self.subTest(plan_id=plan_id):
                self.assertIn("duration_seconds", await self.validate(UNCATEGORIZED_SERVICE, plan_id))
        for plan_id in (1, 4):
            with self.subTest(plan_id=plan_id):
                await self.assertRefusedAsAnotherType(UNCATEGORIZED_SERVICE, plan_id)

    async def test_a_service_without_a_known_plan_may_renew_onto_any_renewable_plan(self) -> None:
        for plan_id in (1, 4, 5):
            with self.subTest(plan_id=plan_id):
                self.assertIn("duration_seconds", await self.validate(UNKNOWN_SERVICE, plan_id))

    async def test_a_retired_plan_still_decides_the_type(self) -> None:
        self.assertIn("duration_seconds", await self.validate(RETIRED_PLAN_SERVICE, 2))
        await self.assertRefusedAsAnotherType(RETIRED_PLAN_SERVICE, 4)

    async def test_a_trial_or_inactive_plan_of_the_same_type_is_still_refused(self) -> None:
        for plan_id in (6, 7):
            with self.subTest(plan_id=plan_id), self.assertRaises(ValueError) as caught:
                await self.validate(PLATFORM_SERVICE, plan_id)
            self.assertNotEqual(str(caught.exception), RENEWAL_TYPE_MISMATCH)

    async def test_a_plan_outside_the_shops_scope_is_refused_even_of_the_same_type(self) -> None:
        self.assertIn("duration_seconds", await self.validate(SHOP_SERVICE, 2, shop_id=SHOP))
        with self.assertRaisesRegex(ValueError, "موجود نیست"):
            await self.validate(SHOP_SERVICE, 3, shop_id=SHOP)

    async def test_another_shops_or_customers_service_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "سرویس این فروشگاه نیست"):
            await self.validate(SHOP_SERVICE, 2)
        with self.assertRaisesRegex(ValueError, "سرویس متعلق به شما نیست"):
            await self.validate(OTHER_CUSTOMER_SERVICE, 2)

    async def test_a_renewal_of_another_type_creates_no_order(self) -> None:
        with self.assertRaises(ValueError) as caught:
            await renew_service_with_plan(
                self.session, user_id=1, service=await self.session.get(UserService, PLATFORM_SERVICE),
                plan=await self.session.get(Plan, 4),
            )
        self.assertEqual(str(caught.exception), RENEWAL_TYPE_MISMATCH)
        self.assertEqual(await self.session.scalar(select(func.count()).select_from(Order)), 0)


class MiniAppRenewalRequestTests(unittest.IsolatedAsyncioTestCase):
    """A request that names a plan of another type fails in the Mini App endpoints, before an order or a charge."""

    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.addAsyncCleanup(self.engine.dispose)
        self.session = async_sessionmaker(self.engine, expire_on_commit=False)()
        self.addAsyncCleanup(self.session.close)
        self.user = BotUser(id=1, telegram_id=100, referral_code="u1", role="user", wallet_balance=WALLET)
        self.session.add_all([
            self.user,
            PlanCategory(id=10, name="اقتصادی", audience="users"),
            PlanCategory(id=11, name="ویژه", audience="users"),
        ])
        await self.session.flush()
        self.session.add_all([
            Plan(id=1, name="ماهانه ۵۰", price=100, data_limit_gb=50, duration_days=30, category_id=10, is_active=True),
            Plan(id=4, name="ویژه", price=120, data_limit_gb=50, duration_days=30, category_id=11, is_active=True),
        ])
        await self.session.flush()
        self.session.add(UserService(id=70, bot_user_id=1, plan_id=1, pg_user_id=70, pg_username="svc70"))
        await self.session.commit()
        scope = SimpleNamespace(shop_id=None)
        for target, value in (
            ("app.api.miniapp_pages.load_mini_user", AsyncMock(return_value=self.user)),
            ("app.api.miniapp_pages.assert_mini_force_join", AsyncMock()),
            ("app.api.miniapp_pages.get_all_settings", AsyncMock(return_value={"pay_wallet_enabled": "1"})),
            ("app.api.miniapp_pages.mini_scope", lambda request: scope),
        ):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        app = FastAPI()

        async def get_db():
            yield self.session

        register_miniapp_pages(app, get_db=get_db)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    async def test_the_preview_of_a_plan_of_another_type_is_refused(self) -> None:
        response = await self.client.get("/api/mini/service/70/renewal-preview", params={"plan_id": 4})
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["detail"], RENEWAL_TYPE_MISMATCH)

    async def test_paying_for_a_plan_of_another_type_creates_no_order_and_takes_no_money(self) -> None:
        plan = await self.session.get(Plan, 4)
        preview = {"terms": renewal_terms(plan), "price": plan.price, "request_key": "a" * 32}
        response = await self.client.post(
            "/api/mini/renew", json={"service_id": 70, "plan_id": 4, "preview": preview}
        )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["detail"], RENEWAL_TYPE_MISMATCH)
        self.assertEqual(await self.session.scalar(select(func.count()).select_from(Order)), 0)
        await self.session.refresh(self.user)
        self.assertEqual(self.user.wallet_balance, WALLET)


if __name__ == "__main__":
    unittest.main()
