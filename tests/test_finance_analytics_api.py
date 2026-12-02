"""JSON endpoints of the finance charts tab: status codes, shop scope from the session, bad input refused."""

from __future__ import annotations

import unittest
from collections.abc import AsyncIterator, Callable
from datetime import datetime, timedelta, timezone
from typing import Any
from unittest.mock import patch

import httpx
from fastapi import FastAPI
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.panel_finance_api import register_panel_finance_api
from app.db.models import Base, BotUser, Order, ResellerProfile
from tests.pgtest import pg_engine

OWNER = {"role": "admin", "web_owner": True, "permissions": []}
SHOP_A, SHOP_B = 10, 20


def shop_staff(shop_id: int, permissions: list[str] | None = None) -> dict[str, Any]:
    return {"role": "reseller", "bot_user_id": shop_id, "permissions": ["orders", "payments"] if permissions is None else permissions}


class FinanceChartsApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        self.session = async_sessionmaker(self.engine, expire_on_commit=False)()
        await self.seed()
        self.staff: dict[str, Any] = dict(OWNER)
        app = FastAPI()

        async def get_db() -> AsyncIterator[AsyncSession]:
            yield self.session

        async def require_staff() -> dict[str, Any]:
            return self.staff

        def require_perm(_perm: str) -> Callable[..., Any]:
            return require_staff

        register_panel_finance_api(app, require_staff=require_staff, require_admin=require_staff, require_perm=require_perm, get_db=get_db)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://panel.test")

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        await self.session.close()
        await self.engine.dispose()

    async def seed(self) -> None:
        s = self.session
        recent = datetime.now(timezone.utc) - timedelta(seconds=5)
        s.add_all([
            BotUser(id=SHOP_A, telegram_id=5010, referral_code="shopa", role="reseller"),
            BotUser(id=SHOP_B, telegram_id=5020, referral_code="shopb", role="reseller"),
        ])
        await s.flush()
        s.add_all([
            ResellerProfile(user_id=SHOP_A),
            ResellerProfile(user_id=SHOP_B),
            BotUser(id=11, telegram_id=9011, referral_code="c11", full_name="Shop A buyer", reseller_id=SHOP_A),
            BotUser(id=21, telegram_id=9021, referral_code="c21", full_name="Shop B buyer", reseller_id=SHOP_B),
        ])
        await s.flush()
        s.add_all([
            Order(id=1, user_id=11, amount=3000, status="delivered", payment_method="card", reseller_id=SHOP_A, created_at=recent),
            Order(id=2, user_id=21, amount=7777, status="delivered", payment_method="card", reseller_id=SHOP_B, created_at=recent),
        ])
        await s.commit()

    async def get(self, path: str, staff: dict[str, Any] | None = None) -> httpx.Response:
        self.staff = dict(staff or OWNER)
        return await self.client.get(path)

    async def test_a_shop_gets_its_own_figures_and_no_store_header(self) -> None:
        response = await self.get("/api/panel/finance/charts/summary?range=7", shop_staff(SHOP_A))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "private, no-store")
        self.assertEqual((response.json()["orders"], response.json()["sales"]), (1, 3000))
        owner = await self.get("/api/panel/finance/charts/summary?range=7&shop=all")
        self.assertEqual(owner.json()["sales"], 3000 + 7777)

    async def test_a_shop_cannot_name_another_shop(self) -> None:
        for query in ("shop=20", "shop=all", "shop=platform"):
            with self.subTest(query=query):
                response = await self.get(f"/api/panel/finance/charts/summary?{query}", shop_staff(SHOP_A))
                self.assertEqual(response.status_code, 403)
        lookup = await self.get("/api/panel/finance/charts/customer?customer=9021", shop_staff(SHOP_A))
        self.assertEqual(lookup.json(), {"found": False, "valid": True})

    async def test_missing_permission_and_unknown_chart(self) -> None:
        no_finance = shop_staff(SHOP_A, ["tickets"])
        for path in ("/api/panel/finance/charts", "/api/panel/finance/charts/status", "/api/panel/finance/charts/customer?customer=1"):
            with self.subTest(path=path):
                self.assertEqual((await self.get(path, no_finance)).status_code, 403)
        self.assertEqual((await self.get("/api/panel/finance/charts/shops", shop_staff(SHOP_A))).status_code, 403)
        self.assertEqual((await self.get("/api/panel/finance/charts/payments", shop_staff(SHOP_A, ["orders"]))).status_code, 403)
        self.assertEqual((await self.get("/api/panel/finance/charts/nope")).status_code, 404)

    async def test_bad_parameters_are_refused(self) -> None:
        for query in ("range=true", "range=nan", "range=45", "plan=-1", "plan=1e3", "cat=99999999999", "method=cash", "status=paid", "shop=1;drop"):
            with self.subTest(query=query):
                self.assertEqual((await self.get(f"/api/panel/finance/charts/status?{query}")).status_code, 422)
        too_long = await self.get("/api/panel/finance/charts/status?start=2000-01-01&end=2001-12-31")
        self.assertEqual(too_long.status_code, 400)
        self.assertEqual(too_long.json()["detail"], "بازهٔ زمانی حداکثر ۳۶۶ روز است")
        self.assertEqual((await self.get("/api/panel/finance/charts/status?shop=999")).status_code, 400)

    async def test_a_failed_query_answers_503_with_a_safe_message(self) -> None:
        for path in ("/api/panel/finance/charts/status", "/api/panel/finance/charts/summary?shop=10", "/api/panel/finance/charts", "/api/panel/finance/charts/customer?customer=9011"):
            with self.subTest(path=path):
                failure = OperationalError("SELECT secret", {}, Exception("db down"))
                with patch.object(self.session, "execute", side_effect=failure), patch.object(self.session, "scalar", side_effect=failure):
                    response = await self.get(path)
                self.assertEqual(response.status_code, 503)
                self.assertNotIn("secret", response.text)

    async def test_overview_lists_charts_and_filter_choices(self) -> None:
        owner = (await self.get("/api/panel/finance/charts")).json()
        self.assertIn("shops", owner["charts"])
        self.assertEqual([shop["id"] for shop in owner["shops"]], [str(SHOP_A), str(SHOP_B)])
        shop = (await self.get("/api/panel/finance/charts", shop_staff(SHOP_A))).json()
        self.assertEqual(shop["shops"], [])
        self.assertFalse(shop["owner_view"])
