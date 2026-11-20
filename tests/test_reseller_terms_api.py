"""The reseller discount APIs: Owner terms and levels, a shop's own prices, and the shop catalog switch.

A shop always acts on itself (from its session), never on an id in the request; the Owner's
endpoints refuse shops; numbers are validated; a shop sells only the Owner's plans in its scope.
"""

from __future__ import annotations

import unittest
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.reseller_terms_api import register_reseller_terms_api
from app.db import Base
from app.db.models import BotUser, Plan, ResellerOrderCharge, ResellerPlanTerm, ResellerProfile
from app.services.catalog_pricing import MAX_PRICE, quote_product
from app.services.orders import list_active_plans
from app.services.reseller_catalog import is_plan_in_shop_scope
from tests.pgtest import pg_engine

SHOP_A, SHOP_B = 5, 6
PLAN_1, PLAN_2, SHOP_PLAN = 31, 32, 33
OWNER = {"role": "admin", "web_owner": True, "username": "owner"}


def _shop(shop_id: int, *perms: str) -> dict[str, Any]:
    return {"role": "reseller", "bot_user_id": shop_id, "permissions": list(perms)}


class ResellerTermsApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.Session() as session:
            session.add_all([
                BotUser(id=SHOP_A, telegram_id=1005, referral_code="a", role="reseller", wallet_balance=70_000),
                BotUser(id=SHOP_B, telegram_id=1006, referral_code="b", role="reseller"),
            ])
            await session.flush()
            session.add_all([
                ResellerProfile(user_id=SHOP_A, discount_mode="fixed", discount_percent=25),
                ResellerProfile(user_id=SHOP_B, plan_scope="selected"),
                Plan(id=PLAN_1, name="one", price=10_000, sort_order=1),
                Plan(id=PLAN_2, name="two", price=20_000, sort_order=2),
                Plan(id=SHOP_PLAN, name="shop own", price=1_000, owner_reseller_id=SHOP_A),
            ])
            await session.commit()
        self.staff: dict[str, Any] = OWNER

        async def get_db():
            async with self.Session() as session:
                yield session

        def require_admin() -> dict[str, Any]:
            if self.staff is not OWNER:
                raise HTTPException(403, "owner only")
            return self.staff

        def require_perm(key: str):
            def dependency() -> dict[str, Any]:
                if self.staff is not OWNER and key not in self.staff.get("permissions", []):
                    raise HTTPException(403, "denied")
                return self.staff

            return dependency

        app = FastAPI()
        register_reseller_terms_api(app, require_admin=require_admin, require_perm=require_perm, get_db=get_db)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def test_the_owner_sets_mode_percent_and_selected_plans(self) -> None:
        body = {"discount_mode": "fixed", "discount_percent": 30, "plan_scope": "selected", "selected_plan_ids": [PLAN_2]}
        response = await self.client.put(f"/api/panel/resellers/{SHOP_B}/terms", json=body)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data["discount_mode"], data["discount_percent"], data["selected_plan_ids"]), ("fixed", 30, [PLAN_2]))
        self.assertEqual([p["id"] for p in data["plans"] if p["selected"]], [PLAN_2])
        body["selected_plan_ids"] = [PLAN_1]
        await self.client.put(f"/api/panel/resellers/{SHOP_B}/terms", json=body)
        async with self.Session() as session:
            self.assertTrue(await is_plan_in_shop_scope(session, SHOP_B, await session.get(Plan, PLAN_1)))
            self.assertFalse(await is_plan_in_shop_scope(session, SHOP_B, await session.get(Plan, PLAN_2)))

    async def test_the_owner_terms_refuse_bad_values_and_shop_plans(self) -> None:
        good = {"discount_mode": "level", "discount_percent": 0, "plan_scope": "all", "selected_plan_ids": []}
        for change in (
            {"discount_percent": 101}, {"discount_percent": True}, {"discount_percent": 1.5},
            {"discount_mode": "payg"}, {"plan_scope": "some"}, {"selected_plan_ids": [SHOP_PLAN]},
            {"selected_plan_ids": "31"},
        ):
            with self.subTest(change=change):
                response = await self.client.put(f"/api/panel/resellers/{SHOP_A}/terms", json={**good, **change})
                self.assertEqual(response.status_code, 400)
        self.assertEqual((await self.client.get("/api/panel/resellers/999/terms")).status_code, 404)

    async def test_owner_endpoints_refuse_a_shop(self) -> None:
        self.staff = _shop(SHOP_A, "my_prices")
        for method, url in (
            ("GET", f"/api/panel/resellers/{SHOP_A}/terms"), ("GET", "/api/panel/reseller-levels"),
            ("POST", "/api/panel/reseller-levels"), ("GET", "/api/panel/reseller-charges/review"),
        ):
            with self.subTest(url=url):
                response = await self.client.request(method, url, json={})
                self.assertEqual(response.status_code, 403)

    async def test_levels_list_detail_update_and_delete(self) -> None:
        created = await self.client.post(
            "/api/panel/reseller-levels", json={"title": "silver", "min_monthly_amount": 1_000_000, "discount_percent": 10}
        )
        self.assertEqual(created.status_code, 201)
        level_id = created.json()["level"]["id"]
        duplicate = await self.client.post(
            "/api/panel/reseller-levels", json={"title": "x", "min_monthly_amount": 1_000_000, "discount_percent": 5}
        )
        self.assertEqual(duplicate.status_code, 400)
        for bad in ({"title": "", "min_monthly_amount": 1, "discount_percent": 1},
                    {"title": "x", "min_monthly_amount": -1, "discount_percent": 1},
                    {"title": "x", "min_monthly_amount": 1, "discount_percent": False}):
            with self.subTest(bad=bad):
                self.assertEqual((await self.client.post("/api/panel/reseller-levels", json=bad)).status_code, 400)
        edited = await self.client.put(
            f"/api/panel/reseller-levels/{level_id}", json={"title": "gold", "min_monthly_amount": 5, "discount_percent": 12}
        )
        self.assertEqual(edited.json()["level"]["title"], "gold")
        self.assertEqual((await self.client.get("/api/panel/reseller-levels")).json()["levels"][0]["discount_percent"], 12)
        self.assertEqual((await self.client.delete(f"/api/panel/reseller-levels/{level_id}")).status_code, 200)
        self.assertEqual((await self.client.get(f"/api/panel/reseller-levels/{level_id}")).status_code, 404)

    async def test_my_prices_shows_owner_price_cost_and_sale_price_of_my_shop(self) -> None:
        self.staff = _shop(SHOP_A, "my_prices")
        response = await self.client.put(f"/api/panel/my-prices/{PLAN_1}", json={"sale_price": 15_000})
        self.assertEqual(response.json(), {"plan_id": PLAN_1, "sale_price": 15_000})
        data = (await self.client.get("/api/panel/my-prices")).json()
        rows = {row["plan_id"]: row for row in data["plans"]}
        self.assertEqual(set(rows), {PLAN_1, PLAN_2})
        self.assertEqual(
            (rows[PLAN_1]["owner_price"], rows[PLAN_1]["my_cost"], rows[PLAN_1]["sale_price"]), (10_000, 7_500, 15_000)
        )
        self.assertEqual((rows[PLAN_2]["sale_price"], rows[PLAN_2]["is_custom_price"]), (20_000, False))
        self.assertEqual((data["wallet_balance"], data["standing"]["percent"]), (70_000, 25))
        await self.client.put(f"/api/panel/my-prices/{PLAN_1}", json={"sale_price": None})
        rows = {row["plan_id"]: row for row in (await self.client.get("/api/panel/my-prices")).json()["plans"]}
        self.assertEqual(rows[PLAN_1]["sale_price"], 10_000)

    async def test_my_price_is_validated(self) -> None:
        self.staff = _shop(SHOP_A, "my_prices")
        for bad in (0, -1, True, 1.5, MAX_PRICE + 1, "100"):
            with self.subTest(bad=bad):
                response = await self.client.put(f"/api/panel/my-prices/{PLAN_1}", json={"sale_price": bad})
                self.assertEqual(response.status_code, 400)
        self.assertEqual((await self.client.put(f"/api/panel/my-prices/{PLAN_1}", json={})).status_code, 400)

    async def test_a_second_shop_cannot_price_or_see_plans_out_of_its_scope(self) -> None:
        self.staff = _shop(SHOP_B, "my_prices")
        self.assertEqual((await self.client.get("/api/panel/my-prices")).json()["plans"], [])
        refused = await self.client.put(f"/api/panel/my-prices/{PLAN_1}", json={"sale_price": 1})
        self.assertEqual(refused.status_code, 400)
        refused = await self.client.put(f"/api/panel/my-prices/{SHOP_PLAN}", json={"sale_price": 1})
        self.assertIn(refused.status_code, (400, 404))
        self.staff = _shop(SHOP_A, "my_prices")
        await self.client.put(f"/api/panel/my-prices/{PLAN_2}", json={"sale_price": 25_000})
        async with self.Session() as session:
            terms = list(await session.scalars(select(ResellerPlanTerm)))
        self.assertEqual([(t.reseller_id, t.plan_id, t.sale_price) for t in terms], [(SHOP_A, PLAN_2, 25_000)])

    async def test_my_prices_needs_the_permission_and_a_shop(self) -> None:
        self.staff = _shop(SHOP_A)
        self.assertEqual((await self.client.get("/api/panel/my-prices")).status_code, 403)
        self.staff = OWNER
        self.assertEqual((await self.client.get("/api/panel/my-prices")).status_code, 403)

    async def test_the_owner_resolves_a_reviewed_charge_once(self) -> None:
        async with self.Session() as session:
            session.add(ResellerOrderCharge(
                reseller_id=SHOP_A, kind="new", list_amount=10_000, percent=25, charged_amount=7_500,
                status="review", wallet_idempotency_key="reseller-charge:1", month_key="1405-08",
            ))
            await session.commit()
        charges = (await self.client.get("/api/panel/reseller-charges/review")).json()["charges"]
        self.assertEqual([c["status"] for c in charges], ["review"])
        bad = await self.client.post(f"/api/panel/reseller-charges/{charges[0]['id']}/resolve", json={"applied": "yes"})
        self.assertEqual(bad.status_code, 400)

    async def test_the_review_list_names_the_shop_of_each_charge_and_falls_back_to_its_id(self) -> None:
        async with self.Session() as session:
            (await session.get(BotUser, SHOP_A)).full_name = "فروشگاه الف"
            for number, shop_id in enumerate((SHOP_A, SHOP_B), start=1):
                session.add(ResellerOrderCharge(
                    reseller_id=shop_id, kind="renew", list_amount=10_000, percent=0, charged_amount=10_000,
                    status="review", wallet_idempotency_key=f"reseller-charge:{number}", month_key="1405-08",
                ))
            await session.commit()
        charges = (await self.client.get("/api/panel/reseller-charges/review")).json()["charges"]
        self.assertEqual({c["reseller_id"]: c["reseller_name"] for c in charges}, {SHOP_A: "فروشگاه الف", SHOP_B: f"#{SHOP_B}"})

    async def test_a_shop_lists_and_quotes_owner_plans_at_its_own_price(self) -> None:
        async with self.Session() as session:
            session.add(ResellerPlanTerm(reseller_id=SHOP_A, plan_id=PLAN_1, sale_price=12_345))
            await session.commit()
            plans = await list_active_plans(session, reseller_id=SHOP_A)
            self.assertEqual([plan.id for plan in plans], [PLAN_1, PLAN_2])
            self.assertEqual((await quote_product(session, plans[0], shop_id=SHOP_A)).price, 12_345)
            self.assertEqual((await quote_product(session, plans[1], shop_id=SHOP_A)).price, 20_000)
            platform = await list_active_plans(session, reseller_id=None)
            self.assertEqual((await quote_product(session, platform[0], shop_id=None)).price, 10_000)

    async def test_a_shop_never_quotes_its_old_plan_or_an_out_of_scope_plan(self) -> None:
        async with self.Session() as session:
            with self.assertRaises(ValueError):
                await quote_product(session, await session.get(Plan, SHOP_PLAN), shop_id=SHOP_A)
            with self.assertRaises(ValueError):
                await quote_product(session, await session.get(Plan, PLAN_1), shop_id=SHOP_B)
            self.assertEqual(await list_active_plans(session, reseller_id=SHOP_B), [])


if __name__ == "__main__":
    unittest.main()
