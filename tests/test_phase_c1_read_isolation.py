"""Phase C1 — PasarGuard read isolation tests."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.pg_read import (
    PgReadDenied,
    staff_pg_read_client,
    trust_pg_list_scope,
)
from app.services.plans_catalog import filter_groups_for_staff, filter_templates_for_staff


class StaffPgReadClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_admin_uses_owner_client(self):
        fake = object()
        owner = {
            "role": "admin",
            "web_owner": True,
            "pg_is_owner": True,
        }
        with patch("app.services.pg_read.get_pg", return_value=fake):
            client = await staff_pg_read_client(None, owner)
        self.assertIs(client, fake)
        with self.assertRaises(PgReadDenied):
            await staff_pg_read_client(None, {"role": "admin"})

    async def test_shop_staff_never_gets_a_panel_client(self):
        with patch("app.services.pg_read.get_pg") as owner_client:
            with self.assertRaises(PgReadDenied):
                await staff_pg_read_client(
                    MagicMock(), {"role": "reseller", "bot_user_id": 9}
                )
        owner_client.assert_not_called()

    async def test_removed_roles_never_get_a_panel_client(self):
        with patch("app.services.pg_read.get_pg") as owner_client:
            for role in ("pg_staff", "principal"):
                with self.assertRaises(PgReadDenied):
                    await staff_pg_read_client(
                        MagicMock(),
                        {
                            "role": role,
                            "pg_admin_username": "staff1",
                            "pg_credentials_ready": True,
                            "pg_is_owner": True,
                        },
                    )
        owner_client.assert_not_called()

    async def test_reseller_without_shop_denied(self):
        with self.assertRaises(PgReadDenied):
            await staff_pg_read_client(
                MagicMock(),
                {"role": "reseller", "bot_user_id": None},
            )


class FilterFailClosedTests(unittest.TestCase):
    def test_none_allow_list_fail_closed_without_trust(self):
        staff = {"role": "pg_staff", "pg_access": {}}
        items = [{"id": 1}, {"id": 2}]
        self.assertEqual(
            filter_templates_for_staff(items, staff, trust_client_scope=False),
            [],
        )
        self.assertEqual(
            filter_groups_for_staff(items, staff, trust_client_scope=False),
            [],
        )

    def test_removed_role_scope_is_not_trusted(self):
        staff = {"role": "pg_staff", "pg_admin_username": "staff1", "pg_credentials_ready": True}
        self.assertFalse(trust_pg_list_scope(staff))

    def test_shop_staff_scope_is_not_trusted(self):
        staff = {"role": "reseller", "bot_user_id": 3, "pg_access": {}}
        self.assertFalse(trust_pg_list_scope(staff))

    def test_explicit_allow_list(self):
        staff = {
            "role": "reseller",
            "bot_user_id": 3,
            "pg_access": {"allowed_template_ids": [2]},
        }
        items = [{"id": 1}, {"id": 2}]
        self.assertEqual(
            filter_templates_for_staff(items, staff),
            [{"id": 2}],
        )


class SourceGuardReadPathsTests(unittest.TestCase):

    def test_overview_no_unscoped_user_fallback(self):
        src = Path("app/services/pg_overview.py").read_text(encoding="utf-8")
        self.assertIn("never fall back to an unscoped", src)
        # The dangerous pattern: get_users without admin= after empty filtered list
        self.assertNotIn("get_users(limit=stats", src)


class OwnedUserStatsIsolationTests(unittest.IsolatedAsyncioTestCase):
    async def test_no_unscoped_fallback(self):
        from app.services.pg_overview import _owned_user_stats

        pg = MagicMock()
        pg.get_users = AsyncMock(side_effect=Exception("no admin filter"))
        stats = await _owned_user_stats(pg, "alice", fallback_total=5)
        self.assertEqual(stats["total"], 5)
        self.assertEqual(stats["online"], 0)
        # Only one attempt — with admin=
        pg.get_users.assert_awaited()
        kwargs = pg.get_users.await_args.kwargs
        self.assertEqual(kwargs.get("admin"), "alice")


if __name__ == "__main__":
    unittest.main()
