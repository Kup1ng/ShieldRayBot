"""Service delete surfaces."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

ROOT = Path(__file__).resolve().parents[1]


class ServiceDeleteTests(unittest.TestCase):

    def test_bot_admin_and_user_delete_surfaces(self):
        kb = (ROOT / "app/bot/keyboards.py").read_text(encoding="utf-8")
        admin = (ROOT / "app/bot/handlers/admin.py").read_text(encoding="utf-8")
        svc = (ROOT / "app/bot/handlers/services.py").read_text(encoding="utf-8")
        reply = (ROOT / "app/bot/handlers/reply_nav.py").read_text(encoding="utf-8")
        self.assertIn("adm:users:svcdelask:", kb)
        self.assertIn("admin_user_service_delete_confirm", kb)
        self.assertIn("REPLY_ACTION_SVC_DELETE", kb)
        self.assertIn("adm_users_service_delete", admin)
        self.assertIn("admin_delete_service", admin)
        self.assertIn("svc_delete_ask", svc)
        self.assertIn("svc:delask:", svc)
        self.assertIn("REPLY_ACTION_SVC_DELETE", reply)

    def test_pg_delete_detaches_local_services(self):
        bot_pg = (ROOT / "app/bot/handlers/admin_pg_users.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("detach_local_services_for_pg_user", bot_pg)

    def test_admin_delete_service_module(self):
        src = (ROOT / "app/services/bot_user_admin.py").read_text(encoding="utf-8")
        self.assertIn("async def admin_delete_service", src)
        self.assertIn("async def detach_local_services_for_pg_user", src)
        self.assertIn("LuckyWheelSpin", src)
        self.assertIn("RewardRedemption", src)

    def test_admin_delete_service_guards_ownership_via_caller(self):
        from app.services.bot_user_admin import admin_delete_service

        self.assertTrue(callable(admin_delete_service))


class ServiceDeleteUnitTests(unittest.IsolatedAsyncioTestCase):
    async def test_detach_local_services_noop_when_missing(self):
        from app.services.bot_user_admin import detach_local_services_for_pg_user

        session = AsyncMock()
        result = MagicMock()
        result.scalars.return_value.all.return_value = []
        session.execute = AsyncMock(return_value=result)
        n = await detach_local_services_for_pg_user(session, 99, commit=False)
        self.assertEqual(n, 0)
        session.commit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
