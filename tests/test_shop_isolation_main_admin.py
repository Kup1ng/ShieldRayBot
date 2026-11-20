"""Every shop works on the one main PasarGuard admin, so the shop fence lives in the database.

Before the main client touches a service, the service row must belong to the shop that acts:
a second shop can neither read nor change it through view, renew, add-on, cancellation,
payment void or import, and the platform Owner's personal bot never lists a shop's services.
"""

from __future__ import annotations

import json
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db import Base
from app.db.models import (
    BotUser,
    Order,
    OrderStatus,
    Plan,
    ServiceAddonPack,
    ServiceCancellation,
    UserService,
)
from app.services.bot_pg_user_authz import BotPgUserGate, list_scoped_pg_users, shop_service_panel_ids
from app.services.bot_user_admin import get_owned_service, staff_service_actions
from app.services.service_scope import SERVICE_OUTSIDE_SHOP_MESSAGE
from tests.pgtest import pg_engine

SHOP_A, SHOP_B = 5, 6
CUSTOMER = 7
SERVICE_A, SERVICE_PLATFORM = 21, 22
PANEL_ID_A, PANEL_ID_PLATFORM = 301, 302


def _panel() -> MagicMock:
    panel = MagicMock()
    for name in ("get_user_by_id", "modify_user_by_id", "set_disabled_by_id", "reset_user_by_id", "get_users"):
        setattr(panel, name, AsyncMock(return_value={}))
    return panel


class MainAdminShopFenceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.Session() as session:
            session.add_all([
                BotUser(id=SHOP_A, telegram_id=1005, referral_code="shopa", role="reseller"),
                BotUser(id=SHOP_B, telegram_id=1006, referral_code="shopb", role="reseller"),
                BotUser(id=CUSTOMER, telegram_id=1007, referral_code="cust", role="user", reseller_id=SHOP_A),
            ])
            await session.flush()
            session.add_all([
                Plan(id=31, name="shop b plan", price=100, duration_days=30, data_limit_gb=10, owner_reseller_id=SHOP_B),
                ServiceAddonPack(id=41, name="b pack", kind="volume", amount=5, price=50, owner_reseller_id=SHOP_B),
            ])
            await session.flush()
            session.add_all([
                UserService(
                    id=SERVICE_A, bot_user_id=CUSTOMER, pg_user_id=PANEL_ID_A, pg_username="svc_a",
                    remark="order:1", shop_id=SHOP_A,
                ),
                UserService(
                    id=SERVICE_PLATFORM, bot_user_id=CUSTOMER, pg_user_id=PANEL_ID_PLATFORM, pg_username="svc_p",
                    remark="order:2", shop_id=None,
                ),
            ])
            await session.commit()
        self.panel = _panel()
        patcher = patch("app.services.pasarguard.get_pg", return_value=self.panel)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    def assert_panel_untouched(self) -> None:
        for name in ("get_user_by_id", "modify_user_by_id", "set_disabled_by_id", "reset_user_by_id"):
            getattr(self.panel, name).assert_not_awaited()

    async def test_a_second_shop_cannot_open_the_service(self) -> None:
        async with self.Session() as session:
            with self.assertRaisesRegex(ValueError, SERVICE_OUTSIDE_SHOP_MESSAGE):
                await get_owned_service(session, bot_user_id=CUSTOMER, service_id=SERVICE_A, shop_id=SHOP_B)
            with self.assertRaisesRegex(ValueError, SERVICE_OUTSIDE_SHOP_MESSAGE):
                await get_owned_service(session, bot_user_id=CUSTOMER, service_id=SERVICE_A, shop_id=None)
            self.assertEqual(
                (await get_owned_service(session, bot_user_id=CUSTOMER, service_id=SERVICE_A, shop_id=SHOP_A)).id,
                SERVICE_A,
            )
        self.assert_panel_untouched()

    async def test_a_renewal_paid_in_another_shop_never_reaches_the_panel(self) -> None:
        from app.services.orders import apply_renewal

        async with self.Session() as session:
            session.add(Order(
                id=51, user_id=CUSTOMER, plan_id=31, reseller_id=SHOP_B, amount=100,
                status=OrderStatus.PAID.value, note=f"renew:{SERVICE_A}", service_id=SERVICE_A,
            ))
            await session.commit()
            order = await session.get(Order, 51)
            with self.assertRaises(ValueError):
                await apply_renewal(session, order, await session.get(UserService, SERVICE_A), await session.get(Plan, 31))
        self.assert_panel_untouched()
        async with self.Session() as session:
            self.assertEqual((await session.get(Order, 51)).status, OrderStatus.PAID.value)

    async def test_a_renewal_snapshot_of_another_shop_is_refused_before_the_panel(self) -> None:
        from app.services.orders import apply_renewal

        snapshot = {"version": 1, "target": {"data_limit": 1, "expire": 2, "status": "active"}}
        async with self.Session() as session:
            session.add(Order(
                id=52, user_id=CUSTOMER, plan_id=31, reseller_id=SHOP_B, amount=100, status=OrderStatus.PAID.value,
                note=f"renew:{SERVICE_A}", service_id=SERVICE_A, renewal_snapshot=json.dumps(snapshot),
            ))
            await session.commit()
            order = await session.get(Order, 52)
            with self.assertRaises(ValueError):
                await apply_renewal(session, order, await session.get(UserService, SERVICE_A), await session.get(Plan, 31))
        self.assert_panel_untouched()

    async def test_a_renewal_preview_in_another_shop_never_reads_the_panel(self) -> None:
        from app.services.service_renewals import preview_renewal
        from app.services.users import set_shop_reseller_id

        token = set_shop_reseller_id(SHOP_B)
        try:
            async with self.Session() as session:
                with self.assertRaises(ValueError):
                    await preview_renewal(
                        session, user_id=CUSTOMER, service=await session.get(UserService, SERVICE_A),
                        plan=await session.get(Plan, 31),
                    )
        finally:
            from app.services.users import _shop_reseller_id

            _shop_reseller_id.reset(token)
        self.assert_panel_untouched()

    async def test_an_addon_paid_in_another_shop_never_reaches_the_panel(self) -> None:
        from app.services.service_addons import apply_service_addon

        async with self.Session() as session:
            session.add(Order(
                id=53, user_id=CUSTOMER, reseller_id=SHOP_B, amount=50, status=OrderStatus.PAID.value,
                note=f"svc_addon:41:{SERVICE_A}:volume:5", service_id=SERVICE_A,
            ))
            await session.commit()
            with self.assertRaises(ValueError):
                await apply_service_addon(session, await session.get(Order, 53))
        self.assert_panel_untouched()
        async with self.Session() as session:
            self.assertEqual((await session.get(Order, 53)).status, OrderStatus.PAID.value)

    async def test_an_addon_preview_in_another_shop_never_reads_the_panel(self) -> None:
        from app.services.service_addons import preview_addon
        from app.services.users import _shop_reseller_id, set_shop_reseller_id

        token = set_shop_reseller_id(SHOP_B)
        try:
            async with self.Session() as session:
                with self.assertRaises(ValueError):
                    await preview_addon(
                        session, user_id=CUSTOMER, service=await session.get(UserService, SERVICE_A),
                        pack=await session.get(ServiceAddonPack, 41),
                    )
        finally:
            _shop_reseller_id.reset(token)
        self.assert_panel_untouched()

    async def test_a_cancellation_of_another_shops_service_never_reaches_the_panel(self) -> None:
        from app.services.service_cancellations import approve_cancellation

        async with self.Session() as session:
            session.add(ServiceCancellation(
                id=61, user_id=CUSTOMER, service_id=SERVICE_A, pg_user_id=PANEL_ID_A, reseller_id=SHOP_B,
                status="pending", reason="x",
            ))
            await session.commit()
            with self.assertRaises(ValueError):
                await approve_cancellation(session, 61, shop_id=SHOP_B, amount=0, actor="shop b")
        self.assert_panel_untouched()
        async with self.Session() as session:
            self.assertEqual((await session.get(ServiceCancellation, 61)).status, "pending")

    async def test_a_payment_void_of_another_shop_never_disables_the_service(self) -> None:
        from app.db.models import PaymentVoid
        from app.services.payment_voids import _disable_panel_services

        async with self.Session() as session:
            order = Order(id=54, user_id=CUSTOMER, reseller_id=SHOP_B, amount=1, status=OrderStatus.DELIVERED.value)
            session.add(order)
            await session.flush()
            void = PaymentVoid(shop_id=SHOP_B, service_ids=json.dumps([SERVICE_A]))
            with self.assertRaisesRegex(ValueError, SERVICE_OUTSIDE_SHOP_MESSAGE):
                await _disable_panel_services(session, void, order)
        self.assert_panel_untouched()

    async def test_a_shop_cannot_import_any_panel_user(self) -> None:
        from app.services.service_import import Reason, ServiceImportError, verify_link, verify_panel_username
        from app.services.service_import_config import read_settings

        config = read_settings({"service_import_enabled": "1"})
        async with self.Session() as session:
            with self.assertRaises(ServiceImportError) as raised:
                await verify_link(session, raw_link="https://panel.example/sub/abcdefgh123", shop_id=SHOP_B, config=config)
            self.assertEqual(raised.exception.reason, Reason.SHOP_CLOSED)
            with self.assertRaises(ServiceImportError) as raised:
                await verify_panel_username(session, username="svc_a", shop_id=SHOP_B, config=config)
            self.assertEqual(raised.exception.reason, Reason.SHOP_CLOSED)
        self.panel.get_user_by_id.assert_not_awaited()

    async def test_the_owner_bot_hides_services_a_shop_row_holds(self) -> None:
        async with self.Session() as session:
            held = await shop_service_panel_ids(session, [PANEL_ID_A, PANEL_ID_PLATFORM, 999])
            self.assertEqual(held, frozenset({PANEL_ID_A}))
            self.panel.get_users = AsyncMock(return_value={"users": [
                {"id": PANEL_ID_A, "username": "svc_a", "admin": {"username": "main"}},
                {"id": PANEL_ID_PLATFORM, "username": "svc_p", "admin": {"username": "main"}},
            ]})
            gate = BotPgUserGate(
                allowed=True, reason="ok", user_message="", staff={"role": "admin", "pg_is_owner": True},
                pg_client=self.panel, hide_shop_services=True, session=session,
            )
            users, _total = await list_scoped_pg_users(gate)
            self.assertEqual([u["id"] for u in users], [PANEL_ID_PLATFORM])

    async def test_the_owner_bot_without_a_session_shows_no_users(self) -> None:
        self.panel.get_users = AsyncMock(return_value={"users": [{"id": PANEL_ID_PLATFORM, "admin": {"username": "main"}}]})
        gate = BotPgUserGate(
            allowed=True, reason="ok", user_message="", staff={"role": "admin", "pg_is_owner": True},
            pg_client=self.panel, hide_shop_services=True, session=None,
        )
        users, _total = await list_scoped_pg_users(gate)
        self.assertEqual(users, [])

    def test_shop_staff_act_on_their_services_without_a_panel_role(self) -> None:
        actions = staff_service_actions({"role": "reseller", "bot_user_id": SHOP_A, "permissions": ["customer_services"]})
        # Without a panel role, but never a free volume, time or service change (only a charged order).
        self.assertTrue(all(actions[key] for key in ("read", "disable", "enable", "revoke_sub", "delete")))
        self.assertFalse(any(actions[key] for key in ("create", "update", "reset_usage")))
        self.assertFalse(any(staff_service_actions({"role": "pg_staff", "pg_user_actions": {}}).values()))

    async def test_rows_of_both_shops_stay_where_they_were(self) -> None:
        async with self.Session() as session:
            shops = dict((await session.execute(select(UserService.id, UserService.shop_id))).all())
        self.assertEqual(shops, {SERVICE_A: SHOP_A, SERVICE_PLATFORM: None})


if __name__ == "__main__":
    unittest.main()
