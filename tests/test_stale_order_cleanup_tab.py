"""Legacy soft-cancel retirement: disable without enabling purge, and the cleanup tab UI."""

from __future__ import annotations

import unittest

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Base, BotUser
from app.services.stale_order_cleanup import (
    KEY_RETIRED_NOTICE,
    disable_all_legacy_soft_cancel,
    disable_legacy_soft_cancel,
    soft_cancel_retired_notice_on,
)
from app.services.users import _SETTINGS_CACHE, get_all_settings, set_settings_bulk
from tests.pgtest import pg_engine


class SoftCancelRetirementTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = pg_engine()
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        self.session = async_sessionmaker(self.engine, expire_on_commit=False)()
        self.session.add(BotUser(id=2, telegram_id=102, referral_code="shop", role="reseller"))
        await self.session.commit()
        _SETTINGS_CACHE.clear()

    async def asyncTearDown(self) -> None:
        await self.session.close()
        await self.engine.dispose()

    async def test_disable_soft_cancel_sets_notice_without_enabling_purge(self) -> None:
        from app.services.order_purge import KEY_AUTO, KEY_TAGS

        await set_settings_bulk(
            self.session,
            {"pending_order_cleanup_enabled": "1", "pending_order_ttl_hours": "48"},
            reseller_id=2,
        )
        self.assertTrue(await disable_legacy_soft_cancel(self.session, 2))
        values = await get_all_settings(self.session, reseller_id=2)
        self.assertEqual(values["pending_order_cleanup_enabled"], "0")
        self.assertTrue(soft_cancel_retired_notice_on(values))
        self.assertEqual(values[KEY_RETIRED_NOTICE], "1")
        self.assertNotEqual(values.get(KEY_AUTO), "1")
        self.assertFalse(bool(str(values.get(KEY_TAGS) or "").strip()))
        self.assertFalse(await disable_legacy_soft_cancel(self.session, 2))

    async def test_disable_all_pages_past_the_first_batch(self) -> None:
        from app.services import stale_order_cleanup as soc

        original = soc.SHOP_SCAN_PAGE
        soc.SHOP_SCAN_PAGE = 2
        try:
            for shop_id in (10, 11, 12):
                self.session.add(
                    BotUser(id=shop_id, telegram_id=shop_id * 10, referral_code=f"s{shop_id}", role="reseller")
                )
            await self.session.commit()
            for shop_id in (10, 11, 12):
                await set_settings_bulk(
                    self.session, {"pending_order_cleanup_enabled": "1"}, reseller_id=shop_id
                )
            await set_settings_bulk(self.session, {"pending_order_cleanup_enabled": "1"}, reseller_id=None)
            self.assertEqual(await disable_all_legacy_soft_cancel(self.session), 4)
            for shop_id in (None, 10, 11, 12):
                values = await get_all_settings(self.session, reseller_id=shop_id)
                self.assertEqual(values["pending_order_cleanup_enabled"], "0", shop_id)
                self.assertTrue(soft_cancel_retired_notice_on(values), shop_id)
        finally:
            soc.SHOP_SCAN_PAGE = original


if __name__ == "__main__":
    unittest.main()
