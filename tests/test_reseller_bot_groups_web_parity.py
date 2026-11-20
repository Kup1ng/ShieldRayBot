"""Group/template catalog scoping must match between the bot and the web panel.

A panel principal with its own credentials and an open allow-list keeps its own
client's groups on both surfaces. A shop has no panel role: its plan forms read
the main admin's catalog and an open allow-list never denies a pick. Staff
without credentials stay fail-closed.
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.services.bot_pg_catalog_authz import (
    BotPgCatalogGate,
    catalog_groups_allowed,
    catalog_template_allowed,
    list_scoped_pg_catalog,
)
from app.services.pg_read import trust_pg_list_scope
from app.services.plans_catalog import (
    filter_groups_for_staff,
    filter_templates_for_staff,
    load_pg_plan_options,
)



def _principal(pg_access: dict) -> dict:
    return {
        "role": "principal",
        "pg_admin_username": "ops",
        "pg_credentials_ready": True,
        "pg_access": pg_access,
    }


class CatalogScopeParityTests(unittest.TestCase):
    def test_principal_open_allow_list_keeps_own_client_groups(self):
        staff = _principal({})  # allowed_group_ids none -> open on own client
        self.assertTrue(trust_pg_list_scope(staff))
        items = [{"id": 1, "name": "g1"}, {"id": 2, "name": "g2"}]
        self.assertEqual(filter_groups_for_staff(items, staff), items)
        self.assertEqual(filter_templates_for_staff([{"id": 9}], staff), [{"id": 9}])

    def test_catalog_select_follows_the_allow_list(self):
        staff = _principal({})
        self.assertTrue(catalog_groups_allowed(staff, [7, 8]))
        self.assertTrue(catalog_template_allowed(staff, 10))
        staff_empty = _principal({"allowed_group_ids": [], "allowed_template_ids": []})
        self.assertFalse(catalog_groups_allowed(staff_empty, [7]))
        self.assertFalse(catalog_template_allowed(staff_empty, 10))
        staff_lim = _principal({"allowed_group_ids": [2], "allowed_template_ids": [9]})
        self.assertTrue(catalog_groups_allowed(staff_lim, [2]))
        self.assertFalse(catalog_groups_allowed(staff_lim, [1]))
        self.assertTrue(catalog_template_allowed(staff_lim, 9))
        self.assertFalse(catalog_template_allowed(staff_lim, 10))

    def test_shop_staff_open_allow_list_permits_catalog_picks(self):
        staff = {"role": "reseller", "bot_user_id": 42, "pg_access": {}}
        self.assertFalse(trust_pg_list_scope(staff))
        self.assertTrue(catalog_groups_allowed(staff, [7, 8]))
        self.assertTrue(catalog_template_allowed(staff, 10))

    def test_pg_staff_without_credentials_still_fail_closed(self):
        staff = {"role": "pg_staff", "pg_access": {}, "pg_credentials_ready": False}
        self.assertFalse(trust_pg_list_scope(staff))
        self.assertEqual(filter_groups_for_staff([{"id": 1}], staff), [])
        self.assertFalse(catalog_groups_allowed(staff, [1]))


class ShopPlanOptionsTests(unittest.IsolatedAsyncioTestCase):
    async def test_shop_plan_form_lists_main_admin_groups_and_templates(self):
        pg = SimpleNamespace(
            ensure_token=AsyncMock(),
            get_groups_simple=AsyncMock(return_value=[{"id": 7}, {"id": 8}]),
            get_user_templates=AsyncMock(return_value=[{"id": 9}]),
            get_user_templates_simple=AsyncMock(return_value=[]),
        )
        staff = {"role": "reseller", "bot_user_id": 42, "pg_access": {}}
        with patch("app.services.plans_catalog.get_pg", return_value=pg):
            templates, groups, error = await load_pg_plan_options(staff)

        self.assertIsNone(error)
        self.assertEqual([t["id"] for t in templates], [9])
        self.assertEqual({g["id"] for g in groups}, {7, 8})


class ListScopedCatalogTrustTests(unittest.IsolatedAsyncioTestCase):
    async def test_list_groups_keeps_items_for_principal_open_access(self):
        pg = SimpleNamespace(
            get_groups=AsyncMock(
                return_value=[{"id": 7, "name": "shop-group"}, {"id": 8, "name": "g2"}]
            ),
            get_groups_simple=AsyncMock(return_value=[]),
        )
        gate = BotPgCatalogGate(
            allowed=True,
            reason="ok",
            user_message="",
            resolution=None,
            staff=_principal({}),
            pg_object=None,
            pg_client=pg,
            kind="groups",
            as_owner_client=False,
        )
        rows = await list_scoped_pg_catalog(gate, kind="groups")
        self.assertEqual({int(r["id"]) for r in rows}, {7, 8})
        pg.get_groups.assert_awaited()

    async def test_list_groups_empty_full_falls_back_to_simple(self):
        pg = SimpleNamespace(
            get_groups=AsyncMock(return_value=[]),
            get_groups_simple=AsyncMock(return_value=[{"id": 3, "name": "simple"}]),
        )
        gate = BotPgCatalogGate(
            allowed=True,
            reason="ok",
            user_message="",
            resolution=None,
            staff=_principal({}),
            pg_object=None,
            pg_client=pg,
            kind="groups",
            as_owner_client=False,
        )
        rows = await list_scoped_pg_catalog(gate, kind="groups")
        self.assertEqual([int(r["id"]) for r in rows], [3])
        pg.get_groups_simple.assert_awaited()

    async def test_list_groups_respects_explicit_allow_list(self):
        pg = SimpleNamespace(
            get_groups=AsyncMock(
                return_value=[{"id": 1}, {"id": 2}, {"id": 3}]
            ),
            get_groups_simple=AsyncMock(return_value=[]),
        )
        gate = BotPgCatalogGate(
            allowed=True,
            reason="ok",
            user_message="",
            resolution=None,
            staff=_principal({"allowed_group_ids": [2]}),
            pg_object=None,
            pg_client=pg,
            kind="groups",
            as_owner_client=False,
        )
        rows = await list_scoped_pg_catalog(gate, kind="groups")
        self.assertEqual([int(r["id"]) for r in rows], [2])


if __name__ == "__main__":
    unittest.main()
