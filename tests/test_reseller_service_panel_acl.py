"""Service changes from the shop bot reach the panel only for services this shop sold.

A shop has no panel role of its own: it works through the main panel client, so the local
ownership check is the isolation boundary and must refuse before any panel call.
"""

from __future__ import annotations

import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy.ext.asyncio import async_sessionmaker

from tests.reason_support import ReasonedState
from app.bot.handlers import reseller_customer_services as handler
from app.db.models import Base, BotUser, Plan, ResellerProfile, Role, UserService
from app.services import bot_feedback_texts as feedback
from app.services import bot_principal_identity as identity
from tests.pgtest import pg_engine

SHOP_ID = 2
CUSTOMER_ID = 4
OTHER_SHOP_ID = 3
OTHER_CUSTOMER_ID = 5
SOLD_SERVICE_ID = 11
IMPORTED_SERVICE_ID = 13
FOREIGN_SERVICE_ID = 21
OTHER_CUSTOMER_SERVICE_ID = 22


def shop_staff() -> dict:
    return {
        "role": "reseller",
        "bot_user_id": SHOP_ID,
        "permissions": ["dashboard", "customer_services"],
    }


class ShopBotServiceScopeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.session = async_sessionmaker(self.engine, expire_on_commit=False)()
        self.shop = BotUser(id=SHOP_ID, telegram_id=1002, referral_code="shop2", role=Role.RESELLER.value)
        customer = BotUser(
            id=CUSTOMER_ID, telegram_id=1004, referral_code="c4", role=Role.USER.value, reseller_id=SHOP_ID
        )
        other_shop = BotUser(id=OTHER_SHOP_ID, telegram_id=1003, referral_code="shop3", role=Role.RESELLER.value)
        other_customer = BotUser(
            id=OTHER_CUSTOMER_ID, telegram_id=1005, referral_code="c5", role=Role.USER.value, reseller_id=OTHER_SHOP_ID
        )
        self.session.add_all([self.shop, other_shop, customer, other_customer])
        await self.session.flush()
        self.session.add_all(
            [
                ResellerProfile(
                    user_id=shop_id,
                    is_active=True,
                    web_permissions="dashboard,customer_services",
                    bot_permissions="dashboard,customer_services",
                )
                for shop_id in (SHOP_ID, OTHER_SHOP_ID)
            ]
        )
        self.session.add(Plan(id=1, name="Gold", price=100, duration_days=30, data_limit_gb=10))
        await self.session.flush()
        self.session.add_all(
            [
                UserService(
                    id=SOLD_SERVICE_ID,
                    bot_user_id=CUSTOMER_ID,
                    plan_id=1,
                    pg_user_id=501,
                    pg_username="sold-svc",
                    shop_id=SHOP_ID,
                ),
                UserService(
                    id=IMPORTED_SERVICE_ID,
                    bot_user_id=CUSTOMER_ID,
                    pg_user_id=503,
                    pg_username="imported-svc",
                    remark="imported",
                    shop_id=SHOP_ID,
                ),
                # Held by this shop's customer but sold by the other shop.
                UserService(
                    id=FOREIGN_SERVICE_ID,
                    bot_user_id=CUSTOMER_ID,
                    plan_id=1,
                    pg_user_id=521,
                    pg_username="foreign-svc",
                    shop_id=OTHER_SHOP_ID,
                ),
                UserService(
                    id=OTHER_CUSTOMER_SERVICE_ID,
                    bot_user_id=OTHER_CUSTOMER_ID,
                    plan_id=1,
                    pg_user_id=522,
                    pg_username="other-customer-svc",
                    shop_id=OTHER_SHOP_ID,
                ),
            ]
        )
        await self.session.commit()

    async def asyncTearDown(self) -> None:
        await self.session.close()
        await self.engine.dispose()
        self.tmp.cleanup()

    def fsm(self, callback: MagicMock) -> ReasonedState:
        return ReasonedState(callback.data)

    def callback(self, data: str) -> MagicMock:
        return MagicMock(data=data, answer=AsyncMock(), message=MagicMock())

    def with_panel_staff(self, staff: dict | None):
        return patch.object(handler, "shop_bot_panel_staff", AsyncMock(return_value=staff))

    def with_main_panel(self):
        """The main panel client every shop works through, with its lookup observable."""
        self.panel = MagicMock(
            delete_user_by_id=AsyncMock(),
            get_user_by_id=AsyncMock(return_value={"data_limit": 0, "expire": None}),
            modify_user_by_id=AsyncMock(return_value={}),
        )
        self.get_pg = MagicMock(return_value=self.panel)
        return patch("app.services.bot_user_admin.get_pg", self.get_pg)

    def assert_panel_untouched(self) -> None:
        self.get_pg.assert_not_called()
        self.assertEqual(self.panel.mock_calls, [])

    async def run_delete(self, data: str, staff: dict | None) -> MagicMock:
        callback = self.callback(data)
        with self.with_panel_staff(staff), patch.object(handler, "safe_edit_text", AsyncMock()):
            await handler.res_user_service_delete(
                callback, self.session, self.shop, is_reseller_bot=True, reseller_owner_id=SHOP_ID,
                state=self.fsm(callback),
            )
        return callback

    async def service_exists(self, service_id: int) -> bool:
        async with async_sessionmaker(self.engine)() as fresh:
            return await fresh.get(UserService, service_id) is not None

    async def test_detach_of_an_imported_service_never_calls_the_panel(self) -> None:
        with self.with_main_panel():
            await self.run_delete(f"res:svcdel:{CUSTOMER_ID}:{IMPORTED_SERVICE_ID}", shop_staff())

        self.assertFalse(await self.service_exists(IMPORTED_SERVICE_ID))
        self.assert_panel_untouched()

    async def test_delete_of_an_own_sold_service_removes_the_panel_user(self) -> None:
        with self.with_main_panel():
            await self.run_delete(f"res:svcdel:{CUSTOMER_ID}:{SOLD_SERVICE_ID}", shop_staff())

        self.panel.delete_user_by_id.assert_awaited_once_with(501)
        self.assertFalse(await self.service_exists(SOLD_SERVICE_ID))

    async def test_delete_of_a_service_sold_by_another_shop_is_refused_before_the_panel(self) -> None:
        with self.with_main_panel():
            callback = await self.run_delete(f"res:svcdel:{CUSTOMER_ID}:{FOREIGN_SERVICE_ID}", shop_staff())

        self.assertTrue(await self.service_exists(FOREIGN_SERVICE_ID))
        self.assertTrue(callback.answer.await_args.kwargs.get("show_alert"))
        self.assert_panel_untouched()

    async def test_delete_for_another_shops_customer_is_refused_before_the_panel(self) -> None:
        with self.with_main_panel():
            callback = await self.run_delete(
                f"res:svcdel:{OTHER_CUSTOMER_ID}:{OTHER_CUSTOMER_SERVICE_ID}", shop_staff()
            )

        self.assertTrue(await self.service_exists(OTHER_CUSTOMER_SERVICE_ID))
        self.assertEqual(callback.answer.await_args.args[0], feedback.NO_ACCESS)
        self.assert_panel_untouched()

    async def test_nothing_changes_when_the_shop_staff_cannot_be_resolved(self) -> None:
        callback = await self.run_delete(f"res:svcdel:{CUSTOMER_ID}:{IMPORTED_SERVICE_ID}", None)

        self.assertTrue(await self.service_exists(IMPORTED_SERVICE_ID))
        self.assertEqual(callback.answer.await_args.args[0], feedback.NO_ACCESS)

    async def test_renew_passes_the_shop_staff_to_the_service_helper(self) -> None:
        staff = shop_staff()
        renew = AsyncMock()
        callback = self.callback(f"res:svcrenew:{CUSTOMER_ID}:{SOLD_SERVICE_ID}")
        with (
            self.with_panel_staff(staff),
            patch.object(handler, "admin_renew_service", renew),
            patch.object(handler, "service_snapshot", AsyncMock()),
            patch.object(handler, "snapshot_telegram_lines", return_value=""),
            patch.object(handler, "safe_edit_text", AsyncMock()),
        ):
            await handler.res_user_service_renew(
                callback, self.fsm(callback), self.session, self.shop, is_reseller_bot=True, reseller_owner_id=SHOP_ID
            )

        renew.assert_awaited_once()
        self.assertIs(renew.await_args.kwargs["staff"], staff)

    async def test_renew_changes_nothing_when_the_shop_staff_cannot_be_resolved(self) -> None:
        renew = AsyncMock()
        callback = self.callback(f"res:svcrenew:{CUSTOMER_ID}:{SOLD_SERVICE_ID}")
        state = self.fsm(callback)
        with (
            self.with_panel_staff(None),
            patch.object(handler, "admin_renew_service", renew),
            patch.object(handler, "safe_edit_text", AsyncMock()),
        ):
            await handler.res_user_service_renew(
                callback, state, self.session, self.shop, is_reseller_bot=True, reseller_owner_id=SHOP_ID
            )

        renew.assert_not_awaited()
        self.assertEqual(callback.answer.await_args.args[0], feedback.NO_ACCESS)
        busy = {key for key in await state.get_data() if key.startswith("rsvcbusy:")}
        self.assertEqual(busy, set(), "the in-flight flag is released")

    async def adjust(self, service_id: int) -> MagicMock:
        callback = self.callback(f"res:svcadj:{CUSTOMER_ID}:{service_id}:confirm")
        state = self.fsm(callback)
        await state.update_data(**{f"rsvcadj:{CUSTOMER_ID}:{service_id}": {"days": 5, "gb": 0}})
        with (
            self.with_panel_staff(shop_staff()),
            patch.object(handler, "service_snapshot", AsyncMock()),
            patch.object(handler, "snapshot_telegram_lines", return_value=""),
            patch.object(handler, "safe_edit_text", AsyncMock()),
        ):
            await handler.res_user_service_adjust(
                callback, state, self.session, self.shop, is_reseller_bot=True, reseller_owner_id=SHOP_ID
            )
        return callback

    async def test_extend_of_an_own_service_goes_through_the_main_panel(self) -> None:
        with self.with_main_panel():
            await self.adjust(SOLD_SERVICE_ID)

        self.panel.modify_user_by_id.assert_awaited_once()
        self.assertEqual(self.panel.modify_user_by_id.await_args.args[0], 501)

    async def test_extend_of_a_service_sold_by_another_shop_is_refused_before_the_panel(self) -> None:
        with self.with_main_panel():
            callback = await self.adjust(FOREIGN_SERVICE_ID)

        self.assertTrue(callback.answer.await_args.kwargs.get("show_alert"))
        self.assert_panel_untouched()

    async def test_renew_of_a_service_sold_by_another_shop_is_refused_before_the_panel(self) -> None:
        callback = self.callback(f"res:svcrenew:{CUSTOMER_ID}:{FOREIGN_SERVICE_ID}")
        with (
            self.with_main_panel(),
            self.with_panel_staff(shop_staff()),
            patch.object(handler, "safe_edit_text", AsyncMock()),
        ):
            await handler.res_user_service_renew(
                callback, self.fsm(callback), self.session, self.shop, is_reseller_bot=True, reseller_owner_id=SHOP_ID
            )

        self.assertTrue(callback.answer.await_args.kwargs.get("show_alert"))
        self.assert_panel_untouched()


class ShopBotPanelStaffTests(unittest.IsolatedAsyncioTestCase):
    async def test_staff_comes_from_this_shops_principal(self) -> None:
        profile = MagicMock(id=7, user_id=SHOP_ID)
        resolution = MagicMock(staff=shop_staff())
        bridge = AsyncMock(return_value=resolution)
        with patch.object(identity, "resolve_bot_principal_bridge", bridge):
            staff = await identity.shop_bot_panel_staff(MagicMock(), profile=profile, db_user=MagicMock())

        self.assertEqual(staff, resolution.staff)
        self.assertIsNot(staff, resolution.staff)
        kwargs = bridge.await_args.kwargs
        self.assertTrue(kwargs["is_reseller_bot"])
        self.assertEqual(kwargs["reseller_profile_id"], 7)
        self.assertEqual(kwargs["reseller_owner_id"], SHOP_ID)

    async def test_no_staff_without_a_resolved_principal(self) -> None:
        with patch.object(identity, "resolve_bot_principal_bridge", AsyncMock(return_value=None)):
            staff = await identity.shop_bot_panel_staff(
                MagicMock(), profile=MagicMock(id=7, user_id=SHOP_ID), db_user=MagicMock()
            )

        self.assertIsNone(staff)
