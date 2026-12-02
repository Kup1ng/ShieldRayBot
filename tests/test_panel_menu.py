"""The React panel sidebar offers a page only to staff whose route would open it."""

from __future__ import annotations

import unittest

from app.services.marketing_nav import marketing_sections
from app.services.marketing_panel import marketing_tabs
from app.services.panel_menu import panel_nav

OWNER = {"role": "admin", "permissions": [], "web_owner": True}


def _item_ids(staff: dict, *, is_owner: bool = False) -> list[str]:
    sections = panel_nav(staff, is_owner=is_owner)
    return [item["id"] for section in sections for item in section["items"]]


class ToolsItemTests(unittest.TestCase):
    """Cleanup and maintenance share the «ابزار و پاکسازی» entry, shown when one of its tools admits the person."""

    def test_owner_and_a_shop_with_a_tool_see_the_tools_entry(self) -> None:
        self.assertIn("tools", _item_ids(OWNER, is_owner=True))
        shop = {"role": "reseller", "bot_user_id": 2, "permissions": ["service_cleanup"]}
        self.assertIn("tools", _item_ids(shop))
        self.assertNotIn("service-cleanup", _item_ids(shop))

    def test_the_entry_opens_the_list_and_stays_lit_on_the_service_cleanup_page(self) -> None:
        sections = panel_nav(OWNER, is_owner=True)
        item = next(i for section in sections for i in section["items"] if i["id"] == "tools")
        self.assertEqual((item["href"], item["label"]), ("/tools", "ابزار و پاکسازی"))
        self.assertIn("/service-cleanup", item["match"])

    def test_staff_without_any_tool_do_not_see_it(self) -> None:
        for staff in (
            {"role": "reseller", "bot_user_id": 2, "permissions": ["orders"]},
            {"role": "reseller", "permissions": ["service_cleanup"]},
            {"role": "pg_staff", "permissions": [], "pg_permissions": ["pg_users"]},
        ):
            with self.subTest(staff=staff):
                self.assertNotIn("tools", _item_ids(staff))


class MyPricesItemTests(unittest.TestCase):
    def test_a_shop_with_the_permission_sees_my_prices_and_nobody_else_does(self) -> None:
        self.assertIn("my-prices", _item_ids({"role": "reseller", "bot_user_id": 2, "permissions": ["my_prices"]}))
        self.assertNotIn("my-prices", _item_ids({"role": "reseller", "bot_user_id": 2, "permissions": ["orders"]}))
        self.assertNotIn("my-prices", _item_ids({**OWNER, "permissions": ["my_prices"]}, is_owner=True))

    def test_the_item_opens_the_page_and_stays_lit_on_it(self) -> None:
        sections = panel_nav({"role": "reseller", "bot_user_id": 2, "permissions": ["my_prices"]}, is_owner=False)
        item = next(i for section in sections for i in section["items"] if i["id"] == "my-prices")
        self.assertEqual((item["href"], item["match"]), ("/my-prices", ["/my-prices"]))


class PasarGuardSectionTests(unittest.TestCase):
    def test_owner_sees_only_the_panel_connection_entry(self) -> None:
        owner = {**OWNER, "pg_permissions": ["pg_overview", "pg_users", "pg_admins", "pg_nodes"]}
        sections = {s["id"]: s for s in panel_nav(owner, is_owner=True)}
        pg = sections["pg"]
        self.assertEqual(pg["label"], "پنل پاسارگارد")
        self.assertEqual([(i["label"], i["href"]) for i in pg["items"]], [("اتصال پنل", "/settings?tab=bot")])

    def test_no_menu_entry_opens_a_pasarguard_management_page(self) -> None:
        pg_perms = ["pg_overview", "pg_users", "pg_nodes", "pg_templates"]
        for staff, is_owner in (
            ({**OWNER, "pg_permissions": pg_perms}, True),
            ({"role": "reseller", "bot_user_id": 2, "permissions": ["dashboard"], "pg_permissions": pg_perms}, False),
        ):
            sections = panel_nav(staff, is_owner=is_owner)
            hrefs = [item["href"] for section in sections for item in section["items"]]
            with self.subTest(role=staff["role"]):
                self.assertFalse([h for h in hrefs if h == "/pg" or h.startswith("/pg/")])
                if not is_owner:
                    self.assertNotIn("pg", [section["id"] for section in sections])


if __name__ == "__main__":
    unittest.main()


class GroupMessageItemTests(unittest.TestCase):
    """Group messages are their own sidebar entry, not a page inside «بازاریابی و وفاداری»."""

    def items(self, staff: dict, *, is_owner: bool) -> dict[str, dict]:
        sections = panel_nav(staff, is_owner=is_owner, marketing=marketing_sections(staff))
        return {item["id"]: item for section in sections for item in section["items"]}

    def test_the_owner_gets_the_platform_page_and_marketing_no_longer_lights_on_it(self) -> None:
        items = self.items(OWNER, is_owner=True)
        self.assertEqual((items["broadcast"]["href"], items["broadcast"]["label"]), ("/broadcast", "پیام گروهی"))
        self.assertNotIn("/broadcast", items["marketing"]["match"])
        self.assertNotEqual(items["marketing"]["href"], "/broadcast")

    def test_a_shop_with_only_group_messages_gets_its_page_and_no_empty_marketing_entry(self) -> None:
        items = self.items({"role": "reseller", "bot_user_id": 2, "permissions": ["broadcast"]}, is_owner=False)
        self.assertEqual(items["broadcast"]["href"], "/shop-broadcast")
        self.assertNotIn("marketing", items)

    def test_a_shop_without_the_permission_has_no_group_message_entry(self) -> None:
        items = self.items({"role": "reseller", "bot_user_id": 2, "permissions": ["orders"]}, is_owner=False)
        self.assertNotIn("broadcast", items)

    def test_the_marketing_tab_strip_leaves_group_messages_out(self) -> None:
        keys = {tab["key"] for tab in marketing_tabs(OWNER)}
        self.assertNotIn("broadcast", keys)
        self.assertNotIn("shop_broadcast", keys)

    def test_campaigns_light_group_messages_for_the_owner_and_stay_under_marketing_without_them(self) -> None:
        owner = self.items(OWNER, is_owner=True)
        self.assertIn("/campaigns", owner["broadcast"]["match"])
        self.assertNotIn("/campaigns", owner["marketing"]["match"])
        self.assertNotIn("campaigns", {tab["key"] for tab in marketing_tabs(OWNER)})
        campaigns_only = {"role": "reseller", "bot_user_id": 2, "permissions": ["campaigns"]}
        items = self.items(campaigns_only, is_owner=False)
        self.assertNotIn("broadcast", items)
        self.assertEqual(items["marketing"]["href"], "/campaigns")
        self.assertIn("campaigns", {tab["key"] for tab in marketing_tabs(campaigns_only)})
