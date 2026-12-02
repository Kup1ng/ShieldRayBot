"""Loyalty wheel payloads carry their full shape."""

from __future__ import annotations

import tempfile
import unittest

from tests.pgtest import pg_engine


class LoyaltyPageRenderTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from sqlalchemy.ext.asyncio import async_sessionmaker

        from app.db import Base
        import app.db.models  # noqa: F401

        self._tmpdir = tempfile.TemporaryDirectory()
        self.engine = pg_engine()
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)

    async def asyncTearDown(self):
        await self.engine.dispose()
        self._tmpdir.cleanup()

    async def test_wheel_settings_payload_shape(self):
        from app.services.loyalty_panel import wheel_settings

        async with self.Session() as session:
            wheel = await wheel_settings(session, None)
        for key in (
            "degraded",
            "enabled",
            "spin_cost",
            "daily_limit",
            "cooldown_seconds",
            "free_spins_daily",
            "submenu_active",
            "submenu_hidden",
            "prizes",
            "spins",
        ):
            self.assertIn(key, wheel)
        self.assertFalse(wheel["degraded"])

    async def test_wheel_summary_for_the_overview_card(self):
        from app.services.loyalty_panel import loyalty_overview

        async with self.Session() as session:
            overview = await loyalty_overview(session, {"role": "admin", "permissions": ["loyalty"]}, None)
        self.assertEqual(set(overview["wheel"]), {"wheel_enabled", "active_prizes", "total_spins", "spin_cost"})


if __name__ == "__main__":
    unittest.main()
