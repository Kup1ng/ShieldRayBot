"""Capsule num-stepper + signed day/GB service adjust (web + bot)."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]


class AdminExtendNegativesTests(unittest.IsolatedAsyncioTestCase):
    async def _run_extend(self, *, info: dict, days: int = 0, gb: float = 0):
        from app.services.bot_user_admin import admin_extend_service

        session = AsyncMock()
        svc = MagicMock(pg_user_id=7, id=3)
        pg = AsyncMock()
        pg.get_user_by_id = AsyncMock(return_value=info)
        snap = MagicMock()
        with (
            patch(
                "app.services.bot_user_admin._pg_client_for_bot_service",
            AsyncMock(return_value=pg),
            ),
            patch(
                "app.services.bot_user_admin.admin_set_service_quota",
                AsyncMock(return_value=snap),
            ) as set_quota,
        ):
            out = await admin_extend_service(
                session, svc, extra_days=days, extra_gb=gb
            )
        return out, set_quota

    async def test_both_zero_error(self):
        from app.services.bot_user_admin import admin_extend_service

        with self.assertRaises(ValueError) as ctx:
            await admin_extend_service(
                AsyncMock(), MagicMock(pg_user_id=1), extra_days=0, extra_gb=0
            )
        self.assertIn("غیرصفر", str(ctx.exception))

    async def test_negative_days_allows_past_expire(self):
        now = datetime.now(timezone.utc)
        future = now + timedelta(days=10)
        _, set_quota = await self._run_extend(
            info={"expire": future.isoformat(), "data_limit": 5 * (1024**3)},
            days=-3,
        )
        kwargs = set_quota.await_args.kwargs
        expire_ts = kwargs["expire_ts"]
        expected = int(future.timestamp()) - 3 * 86400
        self.assertEqual(expire_ts, expected)
        # May be in the past relative to now if we had fewer days — still valid
        self.assertGreaterEqual(expire_ts, 0)

    async def test_negative_gb_floors_at_zero(self):
        from app.services.bot_user_admin import GB

        _, set_quota = await self._run_extend(
            info={"expire": None, "data_limit": int(2 * GB)},
            gb=-5,
        )
        kwargs = set_quota.await_args.kwargs
        self.assertEqual(kwargs["data_limit_bytes"], 0)

    async def test_reduce_unlimited_gb_errors(self):
        from app.services.bot_user_admin import admin_extend_service

        session = AsyncMock()
        svc = MagicMock(pg_user_id=7)
        pg = AsyncMock()
        pg.get_user_by_id = AsyncMock(return_value={"data_limit": 0})
        with patch(
            "app.services.bot_user_admin._pg_client_for_bot_service",
            AsyncMock(return_value=pg),
        ):
            with self.assertRaises(ValueError) as ctx:
                await admin_extend_service(
                    session, svc, extra_days=0, extra_gb=-1
                )
        self.assertIn("نامحدود", str(ctx.exception))

    async def test_positive_still_works(self):
        from app.services.bot_user_admin import GB

        now = datetime.now(timezone.utc)
        future = now + timedelta(days=5)
        _, set_quota = await self._run_extend(
            info={"expire": future.isoformat(), "data_limit": int(10 * GB)},
            days=2,
            gb=1.5,
        )
        kwargs = set_quota.await_args.kwargs
        self.assertEqual(kwargs["expire_ts"], int(future.timestamp()) + 2 * 86400)
        self.assertEqual(kwargs["data_limit_bytes"], int(10 * GB) + int(1.5 * GB))


class BotCallbackParsingTests(unittest.TestCase):
    def test_user_service_adjust_callbacks(self):
        kb = (ROOT / "app/bot/keyboards.py").read_text(encoding="utf-8")
        self.assertIn("adm:users:svcadj:", kb)
        self.assertIn("admin_user_service_adjust_keyboard", kb)
        self.assertIn(":days:+", kb)
        self.assertIn(":days:-", kb)
        self.assertIn(":gb:+", kb)
        self.assertIn(":confirm", kb)
        self.assertNotIn("svcext:", kb)
        self.assertNotIn(":d30", kb)
        self.assertNotIn(":g10", kb)
        admin = (ROOT / "app/bot/handlers/admin.py").read_text(encoding="utf-8")
        self.assertIn('F.data.startswith("adm:users:svcadj:")', admin)
        self.assertNotIn("adm:users:svcext:", admin)
        self.assertIn("svc_adjust_days_input", admin)
        self.assertIn('detail in {"+", "-"}', admin)


if __name__ == "__main__":
    unittest.main()
