"""The Mini App service page shows what was bought: the plan's category, length and volume."""

from __future__ import annotations

import unittest

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Base, Plan, PlanCategory
from app.services.miniapp_service_plan import PurchasedPlan, purchased_plan
from tests.pgtest import pg_engine


class PurchasedPlanTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.Session() as session:
            session.add(PlanCategory(id=1, name="یک سوم بها", is_active=True))
            await session.flush()
            session.add_all([
                Plan(id=1, name="۲۰ گیگ یک‌ماهه", price=25_000, duration_days=30, data_limit_gb=20, category_id=1),
                Plan(id=2, name="<b>نامحدود</b>", price=90_000, duration_days=0, data_limit_gb=None),
                Plan(id=3, name="بدون حجم", price=10_000, duration_days=7, data_limit_gb=0),
            ])
            await session.commit()

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def test_reports_the_category_length_and_volume_of_the_plan(self) -> None:
        async with self.Session() as session:
            plan = await purchased_plan(session, 1)
        self.assertEqual(plan, PurchasedPlan(name="۲۰ گیگ یک‌ماهه", category="یک سوم بها", days=30, gb=20.0))
        self.assertEqual(plan.payload(), {"name": "۲۰ گیگ یک‌ماهه", "category": "یک سوم بها", "days": 30, "gb": 20.0})

    async def test_a_plan_without_a_category_or_limits_reads_as_unlimited(self) -> None:
        async with self.Session() as session:
            unlimited = await purchased_plan(session, 2)
            no_volume = await purchased_plan(session, 3)
        # The name is data for the page to escape, sent as stored.
        self.assertEqual(unlimited, PurchasedPlan(name="<b>نامحدود</b>", category=None, days=None, gb=None))
        self.assertIsNone(no_volume.gb)
        self.assertEqual(no_volume.days, 7)

    async def test_a_service_without_a_plan_or_with_a_deleted_one_has_none(self) -> None:
        async with self.Session() as session:
            self.assertIsNone(await purchased_plan(session, None))
            self.assertIsNone(await purchased_plan(session, 0))
            self.assertIsNone(await purchased_plan(session, 999))


if __name__ == "__main__":
    unittest.main()
