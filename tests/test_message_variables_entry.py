"""Message variables are reached from a tab of the bot settings pages, not from a sidebar item."""

from __future__ import annotations

import unittest

from app.services.panel_nav import build_sidebar, viewer_from_context

OWNER = {
    "role": "admin",
    "permissions": [],
    "web_owner": True,
}
SHOP_STAFF = {"role": "reseller", "permissions": ["shop_settings"], "bot_user_id": 5}


# The settings entry of each role: the owner's bot settings, a shop's shop settings.
SETTINGS_ITEM = {"admin": "bot_settings", "reseller": "shop_settings"}


def _sidebar_items(staff: dict, path: str) -> dict:
    viewer = viewer_from_context(staff, is_owner=staff is OWNER, marketing_sections=())
    return {item.key: item for section in build_sidebar(viewer, path=path) for item in section.items}


class MessageVariablesEntryTests(unittest.TestCase):
    def test_settings_sidebar_item_stays_active_on_the_variables_page(self):
        for staff in (OWNER, SHOP_STAFF):
            with self.subTest(role=staff["role"]):
                items = _sidebar_items(staff, "/message-variables")
                self.assertTrue(items[SETTINGS_ITEM[staff["role"]]].active)
                self.assertNotIn("message-variables", items)


if __name__ == "__main__":
    unittest.main()
