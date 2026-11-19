"""Owner bot: a reseller package's «دسترسی به پاسارگارد» switch on the package screen."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bot.handlers import admin_plans
from app.db.models import Base, BotUser, ResellerPlan
from tests.pgtest import pg_engine


def _callbacks(plan: ResellerPlan) -> list[str]:
    markup = admin_plans._resplan_detail_keyboard(plan)
    return [button.callback_data for row in markup.inline_keyboard for button in row]


class PackagePgAccessSwitchTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.Session() as session:
            session.add_all([
                ResellerPlan(id=1, name="<b>pkg</b>", plan_kind="subscription", allow_pg_panel_access=True),
                ResellerPlan(id=2, name="pack", plan_kind="addon_volume", addon_gb=10),
            ])
            await session.commit()

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def _tap(self, plan_id: int, *, owner: bool = True) -> AsyncMock:
        callback = AsyncMock()
        callback.data = f"adm:resplan:flag:pgaccess:{plan_id}"
        callback.message = MagicMock()
        with (
            patch("app.bot.auth.require_bot_owner", AsyncMock(return_value=True)),
            patch.object(admin_plans, "_is_admin", MagicMock(return_value=owner)),
            patch.object(admin_plans, "safe_edit_text", AsyncMock()),
        ):
            async with self.Session() as session:
                await admin_plans.resplan_flag_toggle(callback, session=session, db_user=BotUser(id=1))
        return callback

    async def _access(self, plan_id: int) -> bool:
        async with self.Session() as session:
            return (await session.get(ResellerPlan, plan_id)).allow_pg_panel_access

    async def test_each_tap_flips_the_switch_and_saves_it(self) -> None:
        await self._tap(1)
        self.assertFalse(await self._access(1))
        await self._tap(1)
        self.assertTrue(await self._access(1))

    async def test_a_non_owner_changes_nothing(self) -> None:
        callback = await self._tap(1, owner=False)
        self.assertTrue(await self._access(1))
        callback.answer.assert_awaited()

    async def test_an_addon_pack_has_no_access_switch(self) -> None:
        await self._tap(2)
        self.assertTrue(await self._access(2))

    async def test_the_package_screen_offers_the_switch_and_escapes_the_name(self) -> None:
        async with self.Session() as session:
            plan = await session.get(ResellerPlan, 1)
        callbacks = _callbacks(plan)
        self.assertIn("adm:resplan:flag:pgaccess:1", callbacks)
        self.assertFalse(any(data.startswith("adm:rpg:") for data in callbacks))
        self.assertTrue(all(len(data.encode()) <= 64 for data in callbacks))
        self.assertNotIn("<b>pkg</b>", admin_plans._resplan_detail_text(plan))


if __name__ == "__main__":
    unittest.main()
