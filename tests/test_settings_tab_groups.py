"""Bot settings tabs are grouped without changing which tabs a role holds."""

from __future__ import annotations

import unittest


from app.services.resellers import RESELLER_SETTINGS_TABS
from app.services.settings_tab_groups import (
    FALLBACK_GROUP_KEY,
    group_settings_tabs,
    settings_area_of,
)
from app.services.users import SETTINGS_TABS


def _flat_keys(groups) -> list[str]:
    """Every tab key a page can open: plain tabs and the sections of merged tabs."""
    return [s.key for group in groups for tab in group.tabs for s in (tab.sections or (tab,))]


class GroupSettingsTabsTests(unittest.TestCase):
    def test_owner_tabs_are_all_present_exactly_once(self):
        groups = group_settings_tabs(SETTINGS_TABS, "welcome")
        keys = _flat_keys(groups)
        self.assertEqual(sorted(keys), sorted(key for key, _ in SETTINGS_TABS))
        self.assertEqual(len(keys), len(set(keys)))

    def test_shop_owner_tabs_are_all_present_exactly_once(self):
        groups = group_settings_tabs(RESELLER_SETTINGS_TABS, "welcome")
        keys = _flat_keys(groups)
        self.assertEqual(sorted(keys), sorted(key for key, _ in RESELLER_SETTINGS_TABS))
        self.assertEqual(len(keys), len(set(keys)))

    def test_no_group_is_ever_empty_and_the_fallback_is_unused_today(self):
        for tabs in (SETTINGS_TABS, RESELLER_SETTINGS_TABS):
            groups = group_settings_tabs(tabs, "welcome")
            self.assertTrue(all(group.tabs for group in groups))
            self.assertNotIn(FALLBACK_GROUP_KEY, [group.key for group in groups])

    def test_a_role_never_gains_a_tab_it_was_not_given(self):
        subset = [("welcome", "خوش‌آمد"), ("limits", "محدودیت")]
        groups = group_settings_tabs(subset, "welcome")
        self.assertEqual(sorted(_flat_keys(groups)), ["limits", "welcome"])
        self.assertEqual(len(groups), 2)

    def test_unknown_tab_lands_in_the_fallback_group(self):
        tabs = [*SETTINGS_TABS, ("brand_new", "تب تازه")]
        groups = group_settings_tabs(tabs, "brand_new")
        self.assertEqual(groups[-1].key, FALLBACK_GROUP_KEY)
        self.assertEqual([tab.key for tab in groups[-1].tabs], ["brand_new"])
        self.assertTrue(groups[-1].is_active)

    def test_exactly_one_group_is_active_for_a_known_tab(self):
        groups = group_settings_tabs(SETTINGS_TABS, "daily_report")
        active = [group.key for group in groups if group.is_active]
        self.assertEqual(active, ["alerts"])

    def test_unknown_active_tab_activates_no_group(self):
        groups = group_settings_tabs(SETTINGS_TABS, "nope")
        self.assertFalse(any(group.is_active for group in groups))

    def test_labels_come_from_the_tab_list_the_role_received(self):
        groups = group_settings_tabs(RESELLER_SETTINGS_TABS, "bot")
        labels = {tab.key: tab.label for group in groups for tab in group.tabs}
        self.assertEqual(labels["bot"], "ربات اختصاصی")

    def test_empty_input_gives_no_groups(self):
        self.assertEqual(group_settings_tabs([], "welcome"), ())


if __name__ == "__main__":
    unittest.main()


class RegroupedLayoutTests(unittest.TestCase):
    def test_owner_tabs_are_grouped_by_what_they_change(self):
        groups = group_settings_tabs(SETTINGS_TABS, "welcome", area="bot")
        layout = {g.label: [t.key for t in g.tabs] for g in groups}
        self.assertEqual(list(layout), ["ظاهر ربات", "متن‌ها", "هشدار و گزارش"])
        self.assertEqual(layout["متن‌ها"], ["messages", "buttons", "screens"])
        self.assertNotIn("links", layout["ظاهر ربات"])
        self.assertNotIn("bot", [k for keys in layout.values() for k in keys])

    def test_customer_and_service_tabs_are_their_own_area(self):
        for tabs in (SETTINGS_TABS, RESELLER_SETTINGS_TABS):
            groups = group_settings_tabs(tabs, "naming", area="customer")
            layout = {g.label: [t.key for t in g.tabs] for g in groups}
            self.assertEqual(layout, {"مشتری": ["links", "limits"], "سرویس": ["delivery", "customer_services"]})
            self.assertEqual([g.label for g in groups if g.is_active], ["سرویس"])

    def test_every_tab_is_in_exactly_one_area_and_none_is_lost(self):
        for tabs in (SETTINGS_TABS, RESELLER_SETTINGS_TABS):
            every = group_settings_tabs(tabs, "")
            split = (*group_settings_tabs(tabs, "", area="bot"), *group_settings_tabs(tabs, "", area="customer"))
            keys = lambda groups: sorted(t.key for g in groups for t in g.tabs)  # noqa: E731 - tiny local reader
            self.assertEqual(keys(split), keys(every))
            self.assertEqual(len(keys(split)), len(set(keys(split))))

    def test_each_key_names_its_area(self):
        for key in ("customer", "links", "limits", "delivery", "naming", "qr", "guides", "customer_services", "service_import"):
            self.assertEqual(settings_area_of(key), "customer", key)
        for key in ("", "welcome", "identity", "messages", "variables", "notifications", "bot", "unknown"):
            self.assertEqual(settings_area_of(key), "bot", key)

    def test_a_reseller_keeps_their_own_bot_in_its_own_group(self):
        groups = group_settings_tabs(RESELLER_SETTINGS_TABS, "bot")
        own = [g for g in groups if [t.key for t in g.tabs] == ["bot"]]
        self.assertEqual([(g.label, g.is_active) for g in own], [("ربات اختصاصی", True)])

    def test_no_label_is_shared_with_the_sidebar_action_centre(self):
        labels = {g.label for g in group_settings_tabs(SETTINGS_TABS, "welcome")}
        self.assertNotIn("اعلان‌ها", labels)
