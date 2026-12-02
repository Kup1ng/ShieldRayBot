"""Group/template catalog scoping must match between the bot and the web panel.

The Owner sees the whole catalog on both surfaces. A shop has no panel role: its
plan forms read the main admin's catalog and an open allow-list never denies a
pick. A removed panel role (`pg_staff`) stays fail-closed.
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



OWNER = {"role": "admin", "web_owner": True}


class CatalogScopeParityTests(unittest.TestCase):
    def test_the_owner_keeps_every_group_and_template(self):
        self.assertTrue(trust_pg_list_scope(OWNER))
        items = [{"id": 1, "name": "g1"}, {"id": 2, "name": "g2"}]
        self.assertEqual(filter_groups_for_staff(items, OWNER), items)
        self.assertEqual(filter_templates_for_staff([{"id": 9}], OWNER), [{"id": 9}])
        self.assertTrue(catalog_groups_allowed(OWNER, [7, 8]))
        self.assertTrue(catalog_template_allowed(OWNER, 10))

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


def _owner_gate(pg: SimpleNamespace) -> BotPgCatalogGate:
    return BotPgCatalogGate(
        allowed=True,
        reason="ok",
        user_message="",
        resolution=None,
        staff=OWNER,
        pg_object=None,
        pg_client=pg,
        kind="groups",
        as_owner_client=False,
    )


class ListScopedCatalogTrustTests(unittest.IsolatedAsyncioTestCase):
    async def test_list_groups_keeps_every_item_for_the_owner(self):
        pg = SimpleNamespace(
            get_groups=AsyncMock(
                return_value=[{"id": 7, "name": "shop-group"}, {"id": 8, "name": "g2"}]
            ),
            get_groups_simple=AsyncMock(return_value=[]),
        )
        rows = await list_scoped_pg_catalog(_owner_gate(pg), kind="groups")
        self.assertEqual({int(r["id"]) for r in rows}, {7, 8})
        pg.get_groups.assert_awaited()

    async def test_list_groups_empty_full_falls_back_to_simple(self):
        pg = SimpleNamespace(
            get_groups=AsyncMock(return_value=[]),
            get_groups_simple=AsyncMock(return_value=[{"id": 3, "name": "simple"}]),
        )
        rows = await list_scoped_pg_catalog(_owner_gate(pg), kind="groups")
        self.assertEqual([int(r["id"]) for r in rows], [3])
        pg.get_groups_simple.assert_awaited()


if __name__ == "__main__":
    unittest.main()
