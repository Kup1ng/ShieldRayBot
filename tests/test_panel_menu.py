"""The React panel sidebar offers a page only to staff whose route would open it."""

from __future__ import annotations

import unittest

from app.services.panel_menu import panel_nav

OWNER = {"role": "admin", "permissions": [], "org_principal_id": 1, "org_depth": 0, "org_status": "active"}


def _item_ids(staff: dict, *, is_owner: bool = False) -> list[str]:
    sections = panel_nav(staff, identity={}, is_owner=is_owner)
    return [item["id"] for section in sections for item in section["items"]]


class ServiceCleanupItemTests(unittest.TestCase):
    def test_owner_and_granted_shop_see_service_cleanup(self) -> None:
        self.assertIn("service-cleanup", _item_ids(OWNER, is_owner=True))
        shop = {"role": "reseller", "bot_user_id": 2, "permissions": ["service_cleanup"]}
        self.assertIn("service-cleanup", _item_ids(shop))

    def test_shop_without_the_permission_or_a_shop_does_not_see_it(self) -> None:
        for staff in (
            {"role": "reseller", "bot_user_id": 2, "permissions": ["orders"]},
            {"role": "reseller", "permissions": ["service_cleanup"]},
            {"role": "pg_staff", "permissions": [], "pg_permissions": ["pg_users"]},
        ):
            with self.subTest(staff=staff):
                self.assertNotIn("service-cleanup", _item_ids(staff))


class PasarGuardSectionTests(unittest.TestCase):
    def test_owner_sees_only_the_panel_connection_entry(self) -> None:
        owner = {**OWNER, "pg_permissions": ["pg_overview", "pg_users", "pg_admins", "pg_nodes"]}
        sections = {s["id"]: s for s in panel_nav(owner, identity={}, is_owner=True)}
        pg = sections["pg"]
        self.assertEqual(pg["label"], "پنل پاسارگارد")
        self.assertEqual([(i["label"], i["href"]) for i in pg["items"]], [("اتصال پنل", "/settings?tab=bot")])

    def test_no_menu_entry_opens_a_pasarguard_management_page(self) -> None:
        pg_perms = ["pg_overview", "pg_users", "pg_nodes", "pg_templates"]
        for staff, is_owner in (
            ({**OWNER, "pg_permissions": pg_perms}, True),
            ({"role": "reseller", "bot_user_id": 2, "permissions": ["dashboard"], "pg_permissions": pg_perms}, False),
        ):
            sections = panel_nav(staff, identity={}, is_owner=is_owner)
            hrefs = [item["href"] for section in sections for item in section["items"]]
            with self.subTest(role=staff["role"]):
                self.assertFalse([h for h in hrefs if h == "/pg" or h.startswith("/pg/")])
                if not is_owner:
                    self.assertNotIn("pg", [section["id"] for section in sections])


if __name__ == "__main__":
    unittest.main()
