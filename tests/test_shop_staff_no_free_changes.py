"""A shop's staff cannot give its customers volume, time or a service without a charged order."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db import Base
from app.db.models import BotUser, Plan, UserService
from app.services.bot_user_admin import (
    SHOP_FREE_CHANGE_REFUSED,
    admin_extend_service,
    admin_provision_service,
    admin_renew_service,
    admin_set_service_quota,
    staff_service_actions,
)
from app.services.users_quick import quick_renew_user
from tests.pgtest import pg_engine

SHOP, CUSTOMER, SERVICE, PLAN = 5, 9, 51, 31
SHOP_STAFF = {"role": "reseller", "bot_user_id": SHOP, "permissions": ["customer_services"]}


class ShopStaffActionTests(unittest.TestCase):
    def test_shop_staff_keep_read_disable_revoke_and_delete_only(self) -> None:
        actions = staff_service_actions(SHOP_STAFF)
        self.assertEqual({key for key, allowed in actions.items() if allowed},
                         {"read", "delete", "revoke_sub", "disable", "enable"})
        for denied in ("create", "update", "reset_usage"):
            self.assertFalse(actions[denied], denied)


class ShopStaffRefusalTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.Session() as session:
            session.add_all([
                BotUser(id=SHOP, telegram_id=1005, referral_code="a", role="reseller"),
                BotUser(id=CUSTOMER, telegram_id=1009, referral_code="c", reseller_id=SHOP),
            ])
            await session.flush()
            session.add(Plan(id=PLAN, name="owner", price=10_000, duration_days=30, data_limit_gb=10, pg_group_ids="1"))
            await session.flush()
            session.add(UserService(
                id=SERVICE, bot_user_id=CUSTOMER, plan_id=PLAN, pg_user_id=700, pg_username="svc", shop_id=SHOP,
            ))
            await session.commit()
        self.panel = MagicMock()
        for name in ("get_user_by_id", "modify_user_by_id", "reset_user_by_id", "create_user"):
            setattr(self.panel, name, AsyncMock(return_value={"id": 700}))
        patcher = patch("app.services.pasarguard.get_pg", return_value=self.panel)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def test_extend_renew_quota_and_reset_are_refused_before_the_panel(self) -> None:
        async with self.Session() as session:
            service = await session.get(UserService, SERVICE)
            plan = await session.get(Plan, PLAN)
            attempts = (
                admin_extend_service(session, service, extra_days=30, staff=SHOP_STAFF),
                admin_extend_service(session, service, extra_gb=50, staff=SHOP_STAFF),
                admin_renew_service(session, service, plan=plan, staff=SHOP_STAFF),
                admin_set_service_quota(session, service, data_limit_bytes=10**12, staff=SHOP_STAFF),
                admin_set_service_quota(session, service, reset_traffic=True, staff=SHOP_STAFF),
            )
            for attempt in attempts:
                with self.subTest(attempt=attempt.__qualname__), self.assertRaisesRegex(ValueError, SHOP_FREE_CHANGE_REFUSED):
                    await attempt
        for name in ("get_user_by_id", "modify_user_by_id", "reset_user_by_id"):
            getattr(self.panel, name).assert_not_awaited()

    async def test_a_shop_cannot_assign_a_plan_or_quick_renew(self) -> None:
        async with self.Session() as session:
            customer = await session.get(BotUser, CUSTOMER)
            plan = await session.get(Plan, PLAN)
            with self.assertRaisesRegex(ValueError, SHOP_FREE_CHANGE_REFUSED):
                await admin_provision_service(session, customer, plan, shop_id=SHOP)
            with self.assertRaisesRegex(ValueError, SHOP_FREE_CHANGE_REFUSED):
                await admin_provision_service(session, customer, plan, shop_id=None, staff=SHOP_STAFF)
            with self.assertRaisesRegex(ValueError, SHOP_FREE_CHANGE_REFUSED):
                await quick_renew_user(session, customer, shop_id=SHOP)
        self.panel.create_user.assert_not_awaited()
        self.panel.modify_user_by_id.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
