"""Switches whose background work is heavy are tagged «پر مصرف» with a one-line reason."""

from __future__ import annotations

import unittest

from app.services.resource_cost import CONNECTION_MONITOR_COST, HEAVY_SETTINGS, heavy_setting_note
from app.services.settings_form_payload import field_payload as shop_field_payload
from app.services.settings_panel import field_payload as owner_field_payload
from app.services.users import SETTING_GROUPS
from tests.settings_json import settings_fields, settings_url
from tests.test_update_owner_only import OWNER_SESSION, SHOP_SESSION, RoutesHarness


def _field(key: str) -> tuple:
    return next(f for fields in SETTING_GROUPS.values() for f in fields if f[0] == key)


class HeavyRegistryTests(unittest.TestCase):
    def test_every_tagged_key_is_a_switch_shown_in_settings(self) -> None:
        for key in HEAVY_SETTINGS:
            with self.subTest(key=key):
                self.assertEqual(_field(key)[2], "toggle")

    def test_untagged_setting_has_no_note(self) -> None:
        self.assertEqual(heavy_setting_note("menu_order"), "")


class HeavyFieldPayloadTests(unittest.TestCase):
    def test_a_heavy_switch_carries_its_reason_for_the_owner_and_a_shop(self) -> None:
        key = "user_alert_low_enabled"
        owner = owner_field_payload(_field(key), {key: "1"}, {})
        shop = shop_field_payload(_field(key), {key: "1"})
        self.assertEqual((owner["heavy"], shop["heavy"]), (HEAVY_SETTINGS[key], HEAVY_SETTINGS[key]))

    def test_an_ordinary_switch_carries_none(self) -> None:
        field = ("one_tap_renew_enabled", "دکمهٔ تمدید", "toggle", "")
        self.assertIsNone(owner_field_payload(field, {}, {})["heavy"])
        self.assertIsNone(shop_field_payload(field, {})["heavy"])


class HeavyPagesTests(RoutesHarness):
    async def test_the_notifications_tab_tags_both_heavy_switches(self) -> None:
        owner = settings_fields((await self.call(OWNER_SESSION, "GET", settings_url("notifications"))).json())
        shop_body = (await self.call(SHOP_SESSION, "GET", "/api/panel/shop-settings?tab=notifications")).json()
        shop = {field["key"]: field for section in shop_body["sections"] for field in section["fields"]}
        for key, note in HEAVY_SETTINGS.items():
            with self.subTest(key=key):
                self.assertEqual(owner[key]["heavy"], note)
                self.assertEqual(shop[key]["heavy"], note)

    async def test_the_connection_test_page_says_what_the_automatic_test_costs(self) -> None:
        body = (await self.call(OWNER_SESSION, "GET", "/api/panel/connection-status")).json()
        self.assertEqual(body["heavy_note"], CONNECTION_MONITOR_COST)


if __name__ == "__main__":
    unittest.main()
