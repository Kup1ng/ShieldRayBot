"""Settings areas open on a list of their pages and show their place on each page (DESIGN_SYSTEM.md §6-2)."""

from __future__ import annotations

import unittest


from app.services.resellers import RESELLER_SETTINGS_TABS
from app.services.settings_hub import (
    SYSTEM_DESCRIPTIONS,
    SYSTEM_ICONS,
    TAB_DESCRIPTIONS,
    TAB_ICONS,
    hub_sections,
    settings_place,
    system_hub_sections,
    system_settings_groups,
)
from app.services.settings_tab_groups import group_settings_tabs, tabs_with_message_variables
from app.services.users import PANEL_SETTINGS_TABS, SETTINGS_TABS
from tests.test_message_variables_entry import OWNER

SHOP_WITHOUT_SETTINGS = {"role": "reseller", "permissions": [], "bot_user_id": 5}


def rows(sections) -> list[tuple[str, str]]:
    return [(row.label, row.href) for section in sections for row in section.rows]


class HubSectionTests(unittest.TestCase):
    def test_every_bot_settings_page_has_a_row_description_and_icon(self) -> None:
        groups = group_settings_tabs(tabs_with_message_variables(SETTINGS_TABS, OWNER), "welcome")
        sections = hub_sections(groups, "/settings", area_icon="bot")
        self.assertEqual([s.label for s in sections], [g.label for g in groups])
        for section in sections:
            for row in section.rows:
                with self.subTest(row=row.label):
                    self.assertTrue(row.description)
                    self.assertTrue(row.icon)
        hrefs = [href for _label, href in rows(sections)]
        self.assertIn("/settings?tab=identity", hrefs)
        self.assertIn("/message-variables", hrefs)

    def test_rows_follow_the_base_of_the_area(self) -> None:
        groups = group_settings_tabs(RESELLER_SETTINGS_TABS, "welcome")
        hrefs = [href for _label, href in rows(hub_sections(groups, "/shop-settings", area_icon="bot"))]
        self.assertTrue(all(h.startswith("/shop-settings?tab=") for h in hrefs))
        self.assertIn("/shop-settings?tab=bot", hrefs)

    def test_a_shop_without_the_variables_permission_gets_no_variables_row(self) -> None:
        groups = group_settings_tabs(tabs_with_message_variables(RESELLER_SETTINGS_TABS, SHOP_WITHOUT_SETTINGS), "welcome")
        self.assertNotIn("/message-variables", [h for _l, h in rows(hub_sections(groups, "/shop-settings", area_icon="bot"))])

    def test_the_owner_bot_settings_list_has_no_shop_only_page(self) -> None:
        groups = group_settings_tabs(SETTINGS_TABS, "welcome")
        self.assertNotIn("/settings?tab=bot", [h for _l, h in rows(hub_sections(groups, "/settings", area_icon="bot"))])

    def test_every_described_or_iconed_key_is_a_real_tab(self) -> None:
        keys = {k for k, _ in SETTINGS_TABS} | {k for k, _ in RESELLER_SETTINGS_TABS} | {"identity", "buttons", "delivery", "variables"}
        self.assertLessEqual(set(TAB_DESCRIPTIONS), keys)
        self.assertLessEqual(set(TAB_ICONS), keys)


class SettingsPlaceTests(unittest.TestCase):
    def test_a_section_of_a_merged_tab_is_placed_under_that_tab(self) -> None:
        place = settings_place(group_settings_tabs(SETTINGS_TABS, "appearance"), "appearance")
        self.assertEqual((place.group.label, place.tab.key), ("ظاهر ربات", "identity"))

    def test_an_unknown_tab_has_no_place(self) -> None:
        self.assertIsNone(settings_place(group_settings_tabs(SETTINGS_TABS, "welcome"), "nope"))


class SystemSettingsListTests(unittest.TestCase):
    def test_rows_follow_the_system_tabs_then_security(self) -> None:
        hrefs = [href for _label, href in rows(system_hub_sections())]
        self.assertEqual(hrefs, [f"/settings?tab={key}" for key, _ in PANEL_SETTINGS_TABS] + ["/security"])
        for section in system_hub_sections():
            for row in section.rows:
                self.assertTrue(row.description and row.icon, row.label)

    def test_every_system_description_belongs_to_a_system_page(self) -> None:
        keys = {k for k, _ in PANEL_SETTINGS_TABS} | {"security"}
        self.assertLessEqual(set(SYSTEM_DESCRIPTIONS) | set(SYSTEM_ICONS), keys)

    def test_security_is_placed_in_the_system_area(self) -> None:
        place = settings_place(system_settings_groups("security"), "security")
        self.assertEqual(place.tab.href, "/security")

if __name__ == "__main__":
    unittest.main()
